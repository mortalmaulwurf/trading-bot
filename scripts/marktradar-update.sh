#!/bin/sh
# DSM-Aufgabenplaner: als root manuell starten. Keine Umgebungsdateien einlesen oder ausgeben.
set -eu
umask 077
PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/var/packages/Git/target/bin
export PATH
base=/volume1/docker
live=$base/marktradar
repo=$base/marktradar-git
store=/volume1/marktradar-backups
branch=feature/nas-dashboard
container=marktradar-dashboard-1
volume=marktradar_dashboard-data
stamp=$(date +%Y%m%d-%H%M%S)
backup=$store/$stamp
phase=check
step=Vorprüfung

compose() {
    docker compose -p marktradar -f compose.yaml "$@"
}
source_git() {
    sudo -H -u "$owner" env PATH="$PATH" GIT_TERMINAL_PROMPT=0 git -C "$repo" "$@" 2>/dev/null
}
message() {
    echo "$1"
    docker exec "$container" python -c '
from dashboard import alerts
import sys
if alerts.enabled() and not alerts.send(sys.argv[1]):
    sys.exit(1)
' "$1" >/dev/null 2>&1 || echo "Telegram-Versand nicht möglich."
}
healthy() {
    attempts=0
    while [ "$attempts" -lt 30 ]; do
        if docker exec "$container" python -c '
import json, urllib.request
for path in ("health","api/dashboard"):
    with urllib.request.urlopen("http://127.0.0.1:8090/"+path, timeout=4) as response:
        data=json.load(response)
        assert data.get("ok") if path=="health" else data.get("assets")
' >/dev/null 2>&1; then return 0; fi
        attempts=$((attempts+1))
        sleep 2
    done
    return 1
}
install_code() {
    cp -R "$1/dashboard" . &&
    cp "$1/src/__init__.py" "$1/src/data_fetcher.py" src/ &&
    cp "$1/Dockerfile" "$1/.dockerignore" "$1/requirements.txt" "$1/requirements-dashboard.txt" .
}
rollback() {
    # Das fehlerhafte System darf während der Wiederherstellung nicht schreiben.
    compose stop dashboard >/dev/null 2>&1 &&
    docker run --rm -i --network none --user 0:0 -v "$volume:/data" "$previous" sh -ec '
        cd /data
        failed=$(mktemp -d .failed-XXXXXX)
        for file in dashboard.sqlite3* vapid_private.pem; do
            if [ -f "$file" ]; then mv "$file" "$failed/"; fi
        done
        tar -xpf -
    ' <"$backup/data.tar" &&
    docker tag "$previous" "$image" &&
    compose up -d --force-recreate --no-build dashboard >/dev/null 2>&1 &&
    healthy
}
finish() {
    result=$?
    trap - EXIT INT TERM
    set +e
    if [ "$result" -ne 0 ]; then
        info="Marktradar · Fehler bei $step."
        case $phase in
            stopped)
                if docker start "$container" >/dev/null && healthy; then
                    info="$info Bisherige Version wieder gestartet."
                else info="$info Neustart prüfen."; fi ;;
            switched)
                if rollback; then info="$info Vorversion wieder aktiv."
                else info="$info Wiederherstellung prüfen! Sicherung $backup"; fi ;;
        esac
        if [ -d "$backup/source" ] && [ "$phase" != check ]; then
            install_code "$backup/source" || info="$info Programmdateien prüfen."
        fi
        message "$info"
    fi
    rmdir "$store/lock"
    exit "$result"
}
cd "$live"
mkdir -p "$store"
mkdir "$store/lock" || { echo "Update gesperrt. Laufende Aufgabe prüfen."; exit 1; }
trap finish EXIT
trap 'exit 1' INT TERM
test -f .env && test -f compose.yaml || exit 1
test "$(docker inspect -f '{{.State.Running}}' "$container")" = true
test "$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' "$container")" = "$volume"
compose config --quiet >/dev/null 2>&1
healthy
step=Git
owner=$(stat -c %U "$repo/.git")
test -n "$owner"
clean=$(source_git status --porcelain)
test -z "$clean"
test "$(source_git rev-parse --abbrev-ref HEAD)" = "$branch"
source_git diff --quiet HEAD --
source_git pull --ff-only origin "$branch" >/dev/null
revision=$(source_git rev-parse HEAD)
test "$revision" = "$(source_git rev-parse FETCH_HEAD)"
short=$(source_git rev-parse --short HEAD)
if [ "$(docker inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$container")" = "$revision" ]; then
    echo "Marktradar $short ist bereits installiert."
    exit 0
fi
step=Projektsicherung
mkdir -p "$backup/source/src"
cp -R dashboard config .env compose.yaml Dockerfile .dockerignore requirements*.txt "$backup/source/"
cp src/__init__.py src/data_fetcher.py "$backup/source/src/"
image=$(docker inspect -f '{{.Config.Image}}' "$container")
previous=marktradar-rollback:$stamp
docker tag "$(docker inspect -f '{{.Image}}' "$container")" "$previous"
echo "$previous" > "$backup/image"
step=Imagebau
echo "Baue Marktradar $short. Das bisherige Dashboard läuft weiter."
candidate=marktradar-build:$short
docker build --label "org.opencontainers.image.revision=$revision" --build-arg "MARKTRADAR_VERSION=$short" -t "$candidate" "$repo" >/dev/null 2>&1
docker run --rm --network none "$candidate" python -c 'import dashboard.app' >/dev/null 2>&1
step=Dateiübernahme
phase=files
install_code "$repo"
step=Datensicherung
phase=stopped
docker stop "$container" >/dev/null
docker run --rm --network none --user 0:0 -v "$volume:/data:ro" "$previous" tar -C /data -cpf - . > "$backup/data.tar"
tar -tf "$backup/data.tar" > "$backup/files"
grep -Fxq './dashboard.sqlite3' "$backup/files"
step=Startprüfung
phase=switched
docker tag "$candidate" "$image"
compose up -d --force-recreate --no-build dashboard >/dev/null 2>&1
test "$(docker inspect -f '{{.Image}}' "$container")" = "$(docker image inspect -f '{{.Id}}' "$candidate")"
healthy
phase=done
message "Marktradar $short erfolgreich aktualisiert. Dashboard und API erreichbar."
