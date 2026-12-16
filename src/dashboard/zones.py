"""Port of the Pine indicator "Zone Reversal + CRV" (v4) to pandas.

The logic mirrors /pine/zone-reversal-crv.pine bar by bar:
volume profile approximation (volume of each bar binned at hlc3), zone around VAL or POC,
reversal candles inside the zone (hammer, bullish engulfing, key reversal), confirmation by a close
above the reversal candle's high, and the risk/reward plan. Only bars that are already closed
are fed in, so every bar counts as "confirmed" like barstate.isconfirmed in Pine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

STATUS_LABELS = {0: "Außerhalb", 1: "In der Zone", 2: "Wartet auf Bestätigung", 3: "Umkehr bestätigt"}


@dataclass(frozen=True)
class ZoneParams:
    anchor: str = "VAL"            # "VAL": target is POC. "POC": target is VAH.
    vp_len: int = 120
    vp_rows: int = 40
    va_pct: float = 70.0
    zone_atr: float = 0.5
    use_hammer: bool = True
    use_engulf: bool = True
    use_key_rev: bool = True
    wick_ratio: float = 2.0
    confirm_bars: int = 1
    need_volume: bool = False       # Pine default is off; volume is reported either way.
    min_crv: float = 2.0
    risk_eur: float = 15.0
    fees_eur: float = 2.0
    stop_buf_atr: float = 0.1
    atr_len: int = 14
    sma_len: int = 200
    vol_sma_len: int = 20
    trend_lookback: int = 20


def true_range_atr(df: pd.DataFrame, length: int) -> pd.Series:
    """ATR as Wilder RMA (ta.atr). Seeded with the first true range instead of an SMA, which only
    changes the first few bars."""
    prev_close = df["Close"].shift(1)
    tr = pd.concat(
        [df["High"] - df["Low"], (df["High"] - prev_close).abs(), (df["Low"] - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / length, adjust=False).mean()


def profile_levels(
    high: np.ndarray, low: np.ndarray, close: np.ndarray, volume: np.ndarray, rows: int, va_pct: float
) -> Optional[tuple[float, float, float]]:
    """Returns (val, poc, vah) for one window, or None if the window has no range or no volume."""
    lo, hi = float(low.min()), float(high.max())
    if hi <= lo:
        return None
    step = (hi - lo) / rows
    hlc3 = (high + low + close) / 3.0
    idx = np.clip(np.floor((hlc3 - lo) / step).astype(int), 0, rows - 1)
    vols = np.bincount(idx, weights=np.nan_to_num(volume), minlength=rows).astype(float)
    total = vols.sum()
    if total <= 0:
        return None
    poc_idx = int(np.argmax(vols))
    lo_idx = hi_idx = poc_idx
    acc = vols[poc_idx]
    while acc < total * va_pct / 100 and (lo_idx > 0 or hi_idx < rows - 1):
        below = vols[lo_idx - 1] if lo_idx > 0 else -1.0
        above = vols[hi_idx + 1] if hi_idx < rows - 1 else -1.0
        if above >= below:
            hi_idx += 1
            acc += above
        else:
            lo_idx -= 1
            acc += below
    return lo + lo_idx * step, lo + (poc_idx + 0.5) * step, lo + (hi_idx + 1) * step


def trade_plan(entry: float, stop: float, target: float, atr_sig: float, p: ZoneParams) -> Optional[dict]:
    """Risk/reward box as drawn by the Pine script. None if the setup is not computable."""
    risk_ps = entry - stop
    if risk_ps <= 0 or target <= entry or p.risk_eur <= p.fees_eur:
        return None
    crv = (target - entry) / risk_ps
    crv_fee = (p.min_crv * p.risk_eur + p.fees_eur) / (p.risk_eur - p.fees_eur)
    max_entry = (target + crv_fee * stop) / (1 + crv_fee)
    qty = int(math.floor((p.risk_eur - p.fees_eur) / risk_ps))
    net_crv = (qty * (target - entry) - p.fees_eur) / (qty * risk_ps + p.fees_eur) if qty > 0 else None
    return {
        "entry": entry, "stop": stop, "target": target, "crv": crv, "max_entry": max_entry,
        "qty": qty, "net_crv": net_crv, "ok": bool(entry <= max_entry and qty > 0),
    }


def analyze(df: pd.DataFrame, params: ZoneParams = ZoneParams(), window: int = 130) -> Optional[dict]:
    """Runs the indicator over all bars and returns the state of the last bar plus signals in the last
    `window` bars. Expects columns Open/High/Low/Close/Volume on closed bars. None if too little data."""
    n = len(df)
    p = params
    if n < p.vp_len + 2:
        return None
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    v = np.nan_to_num(df["Volume"].to_numpy(float))
    atr = true_range_atr(df, p.atr_len).to_numpy()
    sma200 = df["Close"].rolling(p.sma_len).mean().to_numpy()
    vol_sma = pd.Series(v).rolling(p.vol_sma_len).mean().to_numpy()

    val = np.full(n, np.nan)
    poc = np.full(n, np.nan)
    vah = np.full(n, np.nan)
    for t in range(p.vp_len, n):
        s = slice(t - p.vp_len + 1, t + 1)
        lv = profile_levels(h[s], l[s], c[s], v[s], p.vp_rows, p.va_pct)
        if lv:
            val[t], poc[t], vah[t] = lv

    mid = val if p.anchor == "VAL" else poc
    z_top = mid + p.zone_atr * atr
    z_bot = mid - p.zone_atr * atr
    tgt = poc if p.anchor == "VAL" else vah

    signals: list[dict] = []
    pend_high = pend_low = atr_sig = np.nan
    pend_bar: Optional[int] = None
    plan: Optional[dict] = None
    confirmed_last = False
    first_shown = max(0, n - window)

    for t in range(p.vp_len, n):
        if np.isnan(z_top[t]):
            continue
        body, rng = abs(c[t] - o[t]), h[t] - l[t]
        low_wick = min(o[t], c[t]) - l[t]
        in_zone = l[t] <= z_top[t] and c[t] >= z_bot[t]
        vol_ratio = v[t] / vol_sma[t] if vol_sma[t] and not np.isnan(vol_sma[t]) else None
        vol_ok = (not p.need_volume) or (vol_ratio is not None and vol_ratio > 1.0)
        is_hammer = p.use_hammer and rng > 0 and low_wick >= p.wick_ratio * max(body, rng * 0.05) and c[t] >= l[t] + rng * 2 / 3
        is_engulf = (
            p.use_engulf and t > 0 and c[t] > o[t] and c[t - 1] < o[t - 1] and c[t] >= o[t - 1] and o[t] <= c[t - 1]
        )
        is_key = p.use_key_rev and t > 0 and l[t] < l[t - 1] and c[t] > h[t - 1]
        reversal = in_zone and vol_ok and (is_hammer or is_engulf or is_key)
        name = "Key Reversal" if is_key else "Engulfing" if is_engulf else "Hammer"

        if reversal:
            pend_high, pend_low, atr_sig, pend_bar = h[t], l[t], atr[t], t
            if t >= first_shown:
                signals.append({"i": t - first_shown, "kind": "reversal", "name": name, "vol_ratio": vol_ratio})

        confirmed = False
        if pend_bar is not None and t > pend_bar:
            if c[t] < pend_low or t - pend_bar > p.confirm_bars:
                pend_bar = None
            elif c[t] > pend_high:
                confirmed = True
        if confirmed:
            if t >= first_shown:
                signals.append({"i": t - first_shown, "kind": "confirmed", "name": "Umkehr bestätigt", "vol_ratio": vol_ratio})
            if t == n - 1:
                plan = trade_plan(c[t], pend_low - p.stop_buf_atr * atr_sig, tgt[t], atr_sig, p)
            pend_bar = None
        confirmed_last = confirmed

    t = n - 1
    if np.isnan(z_top[t]):
        return None
    last_in_zone = bool(l[t] <= z_top[t] and c[t] >= z_bot[t])
    status = 3 if confirmed_last else 2 if pend_bar is not None else 1 if last_in_zone else 0
    ok_trend = bool(c[t] > sma200[t] and (not np.isnan(val[t - p.trend_lookback]) and val[t] > val[t - p.trend_lookback]))
    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "zone": {"top": z_top[t], "bottom": z_bot[t], "val": val[t], "poc": poc[t], "vah": vah[t], "target": tgt[t]},
        "dist_pct": float((c[t] - z_top[t]) / c[t] * 100),
        "trend_ok": ok_trend,
        "vol_ratio": float(v[t] / vol_sma[t]) if vol_sma[t] and not np.isnan(vol_sma[t]) else None,
        "last_close": float(c[t]),
        "signals": signals,
        "pending": {"trigger": float(pend_high), "invalid_below": float(pend_low)} if pend_bar is not None else None,
        "plan": plan,
    }
