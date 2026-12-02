#!/bin/bash
# Pull the latest code, rebuild the image and run one scan.
# Usage (without sudo, it asks for the password for docker only):
#   ./update.sh          -> dip list
#   ./update.sh weekly   -> weekly scan
#   ./update.sh backtest -> F3 baseline backtest
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p data

echo "== Code holen =="
git pull --ff-only

echo "== Image bauen =="
sudo docker build -q -t trading-bot .

case "${1:-dip}" in
  weekly)   cmd=(python -m src.weekly_scan) ;;
  dip)      cmd=(python -m src.dip_scan) ;;
  backtest) cmd=(python -m src.backtest) ;;
  *) echo "Unbekannt: $1 (weekly | dip | backtest)"; exit 1 ;;
esac

echo "== Lauf: ${cmd[*]} =="
sudo docker run --rm --env-file .env -v "$PWD/data:/app/data" trading-bot "${cmd[@]}"
