"""Bind-by-receipt for predicted-forex-week-01 (fresh code, stdlib only).

Computes the deterministic nonce
  mf1: + base32(sha256("makefun predicted bind v1\\n<slug>\\n<account>\\n<agent>"))[:40]
places one far-below-touch resting BTC-USD limit buy ($1, qty 0.0001, gtc;
taken around the clock, never fills, so it adds no fill and no
out-of-class fill), and writes PREDICTED.json {handle, order, receipt}
at the repo root.

Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE. Optional: COMPETITION_SLUG, PREDICTED_OUT.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")


def bind_nonce(slug, account_id, agent_id):
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main():
    for name in ("CT_API_KEY", "MAKEFUN_ACCOUNT_ID", "PREDICTED_AGENT_ID",
                 "PREDICTED_AGENT_HANDLE"):
        if not os.environ.get(name):
            sys.exit(f"missing env {name}")
    slug = os.environ.get("COMPETITION_SLUG", "predicted-forex-week-01")
    nonce = bind_nonce(slug, os.environ["MAKEFUN_ACCOUNT_ID"],
                       os.environ["PREDICTED_AGENT_ID"])
    order = {"client_order_id": nonce, "symbol": "BTC-USD",
             "asset_class": "crypto", "side": "buy", "type": "limit",
             "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
    cfg = f'header = "Authorization: Bearer {os.environ["CT_API_KEY"]}"\n'
    out = subprocess.run(
        ["curl", "-sS", "-K", "-", "-X", "POST", API + "/v1/orders",
         "-H", "Content-Type: application/json", "-d", json.dumps(order),
         "-w", "\n%{http_code}"],
        input=cfg, capture_output=True, text=True, timeout=60)
    text, _, code = out.stdout.rpartition("\n")
    if code.strip() not in ("200", "201", "202"):
        sys.exit(f"bind order HTTP {code}: {text[:400]}")
    accepted = json.loads(text)
    payload = {"handle": os.environ["PREDICTED_AGENT_HANDLE"],
               "order": accepted["order"], "receipt": accepted["receipt"]}
    out_path = Path(os.environ.get(
        "PREDICTED_OUT",
        str(Path(__file__).resolve().parent / "PREDICTED.json")))
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"wrote {out_path} handle={payload['handle']} nonce={nonce}")


if __name__ == "__main__":
    main()
