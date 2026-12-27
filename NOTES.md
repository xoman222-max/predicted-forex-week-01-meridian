# Design notes — Meridian Carry Compass

## Why this shape

MPPM(gamma=10) over five daily splits annualises at 260 periods and
penalises variance at (gamma/2)·sigma². Two earlier predicted.gg races
taught the same lesson: freezing exposure at 35–45% produced tiny
drawdowns and mid-pack ranks (57/1,101 and 70/1,066) because the return
magnitude never reached the prize line. The gate carried into this
entry: **70–85% diversified gross exposure, adjustable by config, never
a low cap frozen in code**. Default here is 0.80, spread over five pairs
with a 30% per-pair cap, so no single pair can dominate a daily split.

## Signal choice

Forex over one holiday week is mostly drift and mean-reversion noise;
hourly EMA trend + 24h momentum, vol-scaled, is a deliberately plain
direction picker. The edge sought is not prediction brilliance but
being fully invested in the week's dominant USD direction across five
correlated-but-not-identical pairs, rebalanced as the trend estimate
moves. Long and short are both used (predicted.gg positions can be
negative), so a USD-up week is as tradeable as a USD-down week.

## Risk controls

- Inverse-vol weighting: quieter pairs (USD-CHF, USD-CAD) carry more
  weight per unit of signal than jumpier ones (GBP-USD).
- Drawdown guard at −4%/−7% peak drawdown cuts gross to 60%/35%:
  with gamma=10, avoiding one −3% day is worth more than chasing the
  last 0.3% of drift.
- 0.6%-of-equity rebalance band + 20-minute interval: enough fills to
  clear the ≥10 window-fills gate many times over, without paying the
  spread on noise.
- Market-hours guard prevents rejected orders during the weekend,
  the daily rollover pause and the New Year closure; the book is left
  open across closures as the rules score the final 17:00 cut.

## Hard gates checklist

- Fresh agent created after opening, `pre_window_fills == 0`.
- Custom display name + custom avatar, kept through the deadline.
- Forex only (`out_of_class_fills == 0`); the BTC-USD bind order is a
  $1 resting limit that never fills.
- ≥10 window fills; ≥80% of accepted orders tagged `mf1.<commit8>.<n>`
  (this bot tags 100%).
- `PREDICTED.json` bind-by-receipt at repo root; `main.py` copies it to
  `/output`. No secrets in the repo; sandbox runs `env_secrets: false`.
