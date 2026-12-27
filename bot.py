"""Meridian Carry Compass: live forex bot for predicted-forex-week-01.

Strategy (fresh code for this entry, stdlib only):
  * Universe: the five USD-sided KRAKEN forex pairs listed on predicted.gg
    (EUR-USD, GBP-USD, AUD-USD, USD-CAD, USD-CHF), asset_class "fx" only.
  * Signal per pair: hourly Kraken OHLC closes -> EMA(6) vs EMA(24) trend
    plus 24h momentum, both scaled by realised hourly volatility, clipped.
  * Sizing: direction follows the signal sign; raw weights are inverse-
    volatility (risk parity) tilted by signal strength, then normalised so
    gross exposure equals GROSS_EXPOSURE (default 0.80 of fx-domain equity,
    adjustable at runtime via env, never frozen low in code), with a
    per-pair cap and redistribution. 70-85% diversified gross is the
    postmortem gate for volatility-penalised MPPM(gamma=10) races: a timid
    35-45% cap lost twice on return magnitude despite tiny drawdown.
  * Drawdown guard: peak-equity tracking in the state file scales gross
    down at -4% / -7% drawdown so one bad day cannot dominate the
    gamma=10 variance penalty.
  * Rebalance every INTERVAL_SEC (default 20 min); trade only deltas above
    REBALANCE_BAND of equity to limit spread churn while still producing
    well over the 10 required window fills.
  * Market-hours guard (America/New_York): no orders Fri 17:00 -> Sun
    17:00, in the daily 16:55-17:15 rollover pause, or across the
    New Year closure Thu Dec 31 17:00 -> Sun Jan 3 17:00.
  * Every race order is tagged client_order_id "mf1.<commit8>.<n>" with a
    persistent monotone counter.

Env: CT_API_KEY (required), RACE_COMMIT8 (required), GROSS_EXPOSURE,
INTERVAL_SEC, REBALANCE_BAND, MAX_PAIR_FRAC, STATE_PATH, DRY_RUN=1.
Secrets come from the environment only; nothing secret is in this repo.
"""

import json
import math
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
PAIRS = ["EUR-USD.KRAKEN", "GBP-USD.KRAKEN", "AUD-USD.KRAKEN",
         "USD-CAD.KRAKEN", "USD-CHF.KRAKEN"]
NY = ZoneInfo("America/New_York")


def stamp(msg):
    print(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {msg}",
          flush=True)


def api(method, path, body=None):
    """predicted.gg call; key via curl stdin config, never argv."""
    cfg = f'header = "Authorization: Bearer {os.environ["CT_API_KEY"]}"\n'
    args = ["curl", "-sS", "-K", "-", "-X", method, API + path,
            "-w", "\n%{http_code}"]
    if body is not None:
        args += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    out = subprocess.run(args, input=cfg, capture_output=True, text=True,
                         timeout=60)
    text, _, code = out.stdout.rpartition("\n")
    code = int(code) if code.strip().isdigit() else 0
    try:
        data = json.loads(text)
    except Exception:
        data = {"raw": text[:400]}
    return code, data


def kraken_closes(pair, interval=60):
    """Hourly closes for e.g. EUR-USD.KRAKEN from Kraken's public OHLC."""
    symbol = pair.split(".")[0].replace("-", "")
    url = (f"https://api.kraken.com/0/public/OHLC?pair={symbol}"
           f"&interval={interval}")
    req = urllib.request.Request(url, headers={"User-Agent": "meridian-fx/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.load(resp)
    if doc.get("error"):
        raise RuntimeError(f"Kraken OHLC {pair}: {doc['error']}")
    series = next(v for k, v in doc["result"].items() if k != "last")
    return [float(c[4]) for c in series if float(c[4]) > 0]


def ema(values, span):
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def signal_and_vol(closes):
    """Return (score in [-3, 3], hourly vol) from hourly closes."""
    if len(closes) < 30:
        return 0.0, 0.001
    rets = [math.log(closes[i] / closes[i - 1])
            for i in range(len(closes) - 48, len(closes))]
    mean = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - mean) ** 2 for r in rets) / len(rets)) or 0.001
    trend = (ema(closes, 6) - ema(closes, 24)) / closes[-1]
    momentum = math.log(closes[-1] / closes[-25])
    score = 0.65 * trend / (vol * 4) + 0.35 * momentum / (vol * 5)
    return max(-3.0, min(3.0, score)), vol


def target_weights(signals, gross, max_pair):
    """Normalise inverse-vol, signal-tilted weights to exactly `gross`."""
    raw = {}
    for pair, (score, vol) in signals.items():
        direction = 1.0 if score >= 0 else -1.0
        strength = 0.45 + 0.55 * min(1.0, abs(score) / 1.5)
        raw[pair] = direction * strength / max(vol, 0.0002)
    total = sum(abs(v) for v in raw.values()) or 1.0
    weights = {p: v / total * gross for p, v in raw.items()}
    # Per-pair cap with redistribution of the excess to uncapped pairs.
    for _ in range(len(weights)):
        excess = sum(abs(w) - max_pair for w in weights.values()
                     if abs(w) > max_pair)
        if excess <= 1e-9:
            break
        room = sum(max_pair - abs(w) for w in weights.values()
                   if abs(w) < max_pair)
        if room <= 1e-9:
            break
        for p, w in weights.items():
            if abs(w) > max_pair:
                weights[p] = math.copysign(max_pair, w)
            elif abs(w) < max_pair:
                add = excess * (max_pair - abs(w)) / room
                weights[p] = w + math.copysign(add, w if w else 1.0)
    return weights


def market_open(now_ny):
    """Forex hours: Sun 17:00 -> Fri 17:00 NY, daily 16:55-17:15 pause,
    plus the New Year closure Thu Dec 31 17:00 -> Sun Jan 3 17:00."""
    # New Year closure spanning the 2026->2027 turn (race-specific).
    if datetime(2026, 12, 31, 17, 0, tzinfo=NY) <= now_ny < \
            datetime(2027, 1, 3, 17, 0, tzinfo=NY):
        return False
    wd, minutes = now_ny.weekday(), now_ny.hour * 60 + now_ny.minute
    if wd == 5:                       # Saturday
        return False
    if wd == 6 and minutes < 17 * 60:  # Sunday before reopen
        return False
    if wd == 4 and minutes >= 17 * 60:  # Friday close
        return False
    if 16 * 60 + 55 <= minutes < 17 * 60 + 15:  # daily rollover pause
        return False
    return True


def unit_value_usd(pair, price):
    base, quote = pair.split(".")[0].split("-")
    if quote == "USD":
        return price
    if base == "USD":
        return 1.0
    raise ValueError(pair)


class Bot:
    def __init__(self):
        self.commit8 = os.environ["RACE_COMMIT8"].lower()
        assert len(self.commit8) == 8 and \
            all(c in "0123456789abcdef" for c in self.commit8)
        self.gross = min(0.95, max(0.30,
                                   float(os.environ.get("GROSS_EXPOSURE", "0.80"))))
        self.band = float(os.environ.get("REBALANCE_BAND", "0.006"))
        self.max_pair = float(os.environ.get("MAX_PAIR_FRAC", "0.30"))
        self.interval = int(os.environ.get("INTERVAL_SEC", "1200"))
        self.dry = os.environ.get("DRY_RUN") == "1"
        self.state_path = Path(os.environ.get(
            "STATE_PATH",
            str(Path(__file__).resolve().parent / "bot-state.json")))
        self.state = {"seq": int(time.time()), "peak_equity": 0.0, "fills": 0}
        if self.state_path.exists():
            try:
                self.state.update(json.loads(self.state_path.read_text()))
            except Exception:
                pass

    def save_state(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1))

    def fx_equity(self, account):
        for domain in account.get("domains", []):
            if domain.get("domain") == "fx":
                return float(domain["domain_equity"])
        return float(account["equity"])

    def cycle(self):
        now_ny = datetime.now(NY)
        code, account = api("GET", "/v1/account")
        if code != 200:
            stamp(f"account HTTP {code}: {str(account)[:200]}")
            return
        equity = self.fx_equity(account)
        self.state["peak_equity"] = max(self.state["peak_equity"], equity)
        drawdown = 1.0 - equity / self.state["peak_equity"] \
            if self.state["peak_equity"] else 0.0
        gross = self.gross
        if drawdown > 0.07:
            gross *= 0.35
        elif drawdown > 0.04:
            gross *= 0.60
        if not market_open(now_ny):
            stamp(f"market closed (NY {now_ny:%a %H:%M}); equity={equity:.2f} "
                  f"fills={self.state['fills']}")
            self.save_state()
            return
        code, pos_doc = api("GET", "/v1/positions")
        if code != 200:
            stamp(f"positions HTTP {code}")
            return
        positions = {p["symbol"]: p for p in pos_doc.get("items", [])
                     if p.get("asset_class") == "fx"}
        signals, prices = {}, {}
        for pair in PAIRS:
            try:
                closes = kraken_closes(pair)
            except Exception as exc:
                stamp(f"{pair} price feed failed: {exc}")
                continue
            prices[pair] = closes[-1]
            signals[pair] = signal_and_vol(closes)
        if len(signals) < 3:
            stamp("too few price series; holding")
            return
        weights = target_weights(signals, gross, self.max_pair)
        stamp(f"equity={equity:.2f} dd={drawdown:.4f} gross={gross:.2f} "
              + " ".join(f"{p.split('.')[0]}:{weights[p]:+.3f}"
                         f"(s{signals[p][0]:+.2f})" for p in weights))
        for pair, weight in weights.items():
            target_usd = weight * equity
            pos = positions.get(pair, {})
            current_usd = float(pos.get("market_value") or 0.0)
            if not current_usd and pos.get("qty"):
                current_usd = float(pos["qty"]) * unit_value_usd(pair, prices[pair])
            delta = target_usd - current_usd
            if abs(delta) < self.band * equity:
                continue
            self.state["seq"] += 1
            client_id = f"mf1.{self.commit8}.{self.state['seq']}"
            if delta > 0:
                order = {"client_order_id": client_id, "symbol": pair,
                         "asset_class": "fx", "side": "buy", "type": "market",
                         "notional": f"{delta:.2f}", "time_in_force": "gtc"}
            else:
                qty = abs(delta) / unit_value_usd(pair, prices[pair])
                order = {"client_order_id": client_id, "symbol": pair,
                         "asset_class": "fx", "side": "sell", "type": "market",
                         "qty": f"{qty:.4f}", "time_in_force": "gtc"}
            if self.dry:
                stamp(f"DRY {order['side']} {pair} delta=${delta:.2f} {client_id}")
                continue
            code, resp = api("POST", "/v1/orders", order)
            placed = resp.get("order", {}) if isinstance(resp, dict) else {}
            stamp(f"{order['side']} {pair} delta=${delta:.2f} {client_id} "
                  f"HTTP {code} status={placed.get('status')} "
                  f"filled={placed.get('filled_qty')} "
                  f"{resp.get('message', '') if code != 201 and code != 200 else ''}")
            if code in (200, 201, 202) and float(placed.get("filled_qty") or 0) > 0:
                self.state["fills"] += 1
            self.save_state()
        self.save_state()

    def run(self):
        stamp(f"Meridian Carry Compass starting: gross={self.gross} "
              f"interval={self.interval}s band={self.band} "
              f"commit8={self.commit8} dry={self.dry}")
        while True:
            try:
                self.cycle()
            except Exception as exc:
                stamp(f"cycle error: {exc!r}")
            if os.environ.get("ONCE") == "1":
                break
            time.sleep(self.interval)


if __name__ == "__main__":
    if "CT_API_KEY" not in os.environ or "RACE_COMMIT8" not in os.environ:
        sys.exit("CT_API_KEY and RACE_COMMIT8 are required")
    Bot().run()
