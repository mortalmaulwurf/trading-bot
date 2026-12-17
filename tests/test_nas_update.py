"""DSM-Ablauf mit lokalen Testordnern und simulierten Docker- und Git-Befehlen."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/marktradar-update.sh"

MOCK = """
sudo() {
    case "$*" in
        *abbrev-ref*) echo feature/nas-dashboard ;;
        *rev-parse*) echo abc123 ;;
    esac
}
sleep() { :; }
docker() {
    echo "$1" >> "$base/actions"
    case "$*" in
        *State.Running*) echo true ;;
        *Mounts*) echo marktradar_dashboard-data ;;
        *Config.Image*) echo marktradar-dashboard ;;
        *Labels*) if [ "$scenario" = same ]; then echo abc123; fi ;;
        inspect*|image*) echo image-id ;;
        build*) test "$scenario" != build ;;
        stop*) touch "$base/stopped" ;;
        start*) touch "$base/restarted" ;;
        *'tar -C /data'*)
            test "$scenario" != backup || return 1
            tar -C "$base/data" -cpf - . ;;
        *'tar -xpf -'*)
            tar -C "$base/data" -xpf -
            touch "$base/restored" ;;
        *'compose '*' up '*)
            if [ ! -f "$base/restored" ]; then echo changed > "$base/data/dashboard.sqlite3"; fi ;;
        *urllib.request*)
            if [ "$scenario" = unhealthy ] && [ -f "$base/stopped" ] && [ ! -f "$base/restored" ]; then return 1; fi ;;
    esac
}
"""


class UpdateTest(unittest.TestCase):
    def simulate(self, scenario):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(directory)
        for folder in ("marktradar", "marktradar-git"):
            project = root / folder
            for name in ("config", "dashboard", "src"):
                (project / name).mkdir(parents=True)
            for name in (
                ".env",
                "compose.yaml",
                "Dockerfile",
                ".dockerignore",
                "requirements.txt",
                "requirements-dashboard.txt",
                "src/__init__.py",
                "src/data_fetcher.py",
                "dashboard/app.py",
                "config/dashboard.yaml",
            ):
                (project / name).write_text(folder)
        (root / "marktradar-git/.git").mkdir()
        (root / "data").mkdir()
        (root / "data/dashboard.sqlite3").write_text("original")
        script = (
            SCRIPT.read_text()
            .replace("/volume1/docker", directory)
            .replace("/volume1/marktradar-backups", directory + "/store")
            .replace('cd "$live"', f"scenario={scenario}\n" + MOCK + '\ncd "$live"')
        )
        run = subprocess.run(
            ["sh", "-c", script],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(
            run.returncode == 0, scenario in ("same", "ok"), run.stdout + run.stderr
        )
        self.assertFalse((root / "store/lock").exists())
        for name in (".env", "compose.yaml", "config/dashboard.yaml"):
            self.assertEqual((root / "marktradar" / name).read_text(), "marktradar")
        self.assertEqual(
            (root / "marktradar/dashboard/app.py").read_text(),
            "marktradar-git" if scenario == "ok" else "marktradar",
        )
        return root

    def test_update(self):
        root = self.simulate("ok")
        self.assertTrue(list((root / "store").glob("*/data.tar")))

    def test_unchanged(self):
        self.assertNotIn("build", (self.simulate("same") / "actions").read_text())

    def test_build_failure(self):
        self.assertFalse((self.simulate("build") / "stopped").exists())

    def test_backup_failure(self):
        self.assertTrue((self.simulate("backup") / "restarted").exists())

    def test_rollback(self):
        root = self.simulate("unhealthy")
        self.assertTrue((root / "restored").exists())
        self.assertEqual((root / "data/dashboard.sqlite3").read_text(), "original")
