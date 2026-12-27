# Meridian Carry Compass — predicted-forex-week-01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/xoman222-max/predicted-forex-week-01-meridian/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/xoman222-max/predicted-forex-week-01-meridian/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)

Live forex bot racing the **predicted-forex-week-01** window on
[predicted.gg](https://predicted.gg) for
[make.fun](https://make.fun/bounty/predicted-forex-week-01)
($100, top 25, scored by annualised MPPM(gamma=10) over five forex
trading days, each ending 17:00 New York; paid places need MPPM > 0).

Agent: **Meridian Carry Compass** (`meridian-carry-compass-qanm`), created
fresh after the competition opened, custom name and avatar set, bound to
the make.fun entry by the signed receipt in `PREDICTED.json`.

## Strategy

- Universe: five USD-sided KRAKEN forex pairs (EUR-USD, GBP-USD, AUD-USD,
  USD-CAD, USD-CHF), `asset_class: "fx"` only — no out-of-class fills.
- Signal: hourly Kraken OHLC closes, EMA(6) vs EMA(24) trend plus 24h
  momentum, both scaled by realised hourly volatility.
- Sizing: inverse-volatility (risk-parity) weights tilted by signal
  strength, normalised to **80% gross exposure** of fx-domain equity
  (`GROSS_EXPOSURE` env switch, adjustable live; per-pair cap 30%).
  Postmortem gate from earlier MPPM(gamma=10) races: 35–45% exposure was
  twice too timid — low drawdown did not convert to rank; 70–85%
  diversified gross is the band that lets return magnitude count while
  the variance penalty stays contained.
- Drawdown guard: gross scales to 60% at −4% peak drawdown, 35% at −7%.
- Rebalance every 20 minutes, trading deltas above 0.6% of equity; every
  order tagged `client_order_id = mf1.<commit8>.<n>`.
- Market-hours guard (America/New_York): closed Fri 17:00 → Sun 17:00,
  daily 16:55–17:15 rollover pause, and Thu Dec 31 17:00 → Sun Jan 3
  17:00 for New Year. Positions stay open across closures and are scored
  at the final Monday Jan 4 17:00 cut.

## Files

- `main.py` — sandbox entrypoint (offline, `env_secrets: false`): copies
  `PREDICTED.json` to `/output/PREDICTED.json`.
- `bot.py` — the live bot (stdlib only; `CT_API_KEY` + `RACE_COMMIT8`
  from the environment, never committed).
- `bind.py` — bind-by-receipt helper that produced `PREDICTED.json`.
- `PREDICTED.json` — handle + far-below-touch resting bind order + signed
  predicted.gg receipt.
- `test_bot.py` — unit tests for sizing, signal and market hours.
- `NOTES.md` — design notes and risk gates.

## Run

```sh
CT_API_KEY=... RACE_COMMIT8=<commit8> GROSS_EXPOSURE=0.80 python3 bot.py
python3 -m unittest test_bot -v
```

MIT licensed.
