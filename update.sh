#!/bin/bash
# Pull the latest code, rebuild the image and run one scan.
# Usage (without sudo, it asks for the password for docker only):
#   ./update.sh          -> dip list
#   ./update.sh weekly   -> weekly scan
#   ./update.sh backtest -> F3 baseline backtest
#   ./update.sh dip-backtest -> backtest of the dip-list rule against F3 (takes a while)
#   ./update.sh web      -> (re)start the web dashboard on port 8787
#   ./update.sh retest   -> F3: entry at the open vs. waiting for the retest (backtest, takes a while)
#   ./update.sh portfolio [KONTO [RISIKO]] -> F3 as a portfolio: max 3 positions, whole shares, selection rule vs random (takes ~1-2 min)
#   ./update.sh big      -> F3 per-trade test on S&P 500 + Nasdaq 100 (~500 stocks; first run downloads everything, takes a long time)
#   ./update.sh regime   -> same universe, F3 only when SPY is above its 200-day average (uses the cache from 'big')
#   ./update.sh weinstein -> Weinstein stage-2 breakout (weekly) on the same universe (uses the cache from 'big')
#   ./update.sh weinstein-regime -> Weinstein only when SPY is in stage 2 (one pre-registered test, uses the cache from 'big')
#   ./update.sh weinstein-portfolio [KONTO [RISIKO]] -> Weinstein as a portfolio with 3 positions (exploratory, takes ~1-2 min)
#   ./update.sh dip-big [--all] -> dip rule on ~250 (or --all ~500) S&P stocks + earnings filter; takes hours, resumable (keep the SSH session open)
#   ./update.sh paper    -> Weinstein paper tracking now (new signals, journal, open/closed results); also runs at the end of 'weekly'
#   ./update.sh zert     -> how many F3 signals are tradable with whole shares at 15 EUR risk (capital check)
#   ./update.sh check SAP.DE [RWE.DE ...] -> check single stocks against F3 and the dip rule
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p data

echo "== Code holen =="
git pull --ff-only

echo "== Image bauen =="
sudo docker build -q -t trading-bot .

start_web() {
  sudo docker rm -f trading-web >/dev/null 2>&1 || true
  sudo docker run -d --name trading-web --restart unless-stopped -p 8787:8000 \
    -v "$PWD/data:/app/data" trading-bot uvicorn src.webapp:app --host 0.0.0.0 --port 8000 >/dev/null
  echo "Dashboard: http://$(hostname):8787 (nur im Heimnetz)"
}

# a running dashboard always gets the freshly built code
if sudo docker ps -q -f name=^trading-web$ | grep -q .; then start_web; fi

case "${1:-dip}" in
  web)      start_web; exit 0 ;;
  weekly)   cmd=(python -m src.weekly_scan) ;;
  dip)      cmd=(python -m src.dip_scan) ;;
  backtest) cmd=(python -m src.backtest) ;;
  dip-backtest) cmd=(python -m src.dip_backtest) ;;
  retest)   cmd=(python -m src.retest_backtest) ;;
  portfolio) shift; cmd=(python -m src.portfolio_backtest "$@") ;;
  zert)     cmd=(python -m src.capital_check) ;;
  regime)   cmd=(python -m src.regime_backtest) ;;
  weinstein) cmd=(python -m src.weinstein_backtest) ;;
  weinstein-regime) cmd=(python -m src.weinstein_regime_backtest) ;;
  weinstein-portfolio) shift; cmd=(python -m src.weinstein_portfolio "$@") ;;
  dip-big)  shift; cmd=(python -m src.dip_big_backtest "$@") ;;
  paper)    cmd=(python -m src.weinstein_paper) ;;
  big)      shift; cmd=(python -m src.big_backtest "$@") ;;
  check)    shift; cmd=(python -m src.check "$@") ;;
  *) echo "Unbekannt: $1 (weekly | dip | backtest | dip-backtest | retest | zert | portfolio | big | regime | weinstein | weinstein-regime | weinstein-portfolio | dip-big | paper | web | check SYMBOL)"; exit 1 ;;
esac

echo "== Lauf: ${cmd[*]} =="
sudo docker run --rm --env-file .env -v "$PWD/data:/app/data" trading-bot "${cmd[@]}"
