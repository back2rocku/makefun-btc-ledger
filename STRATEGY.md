# Strategy

The score is the final BTC times one minus the worst drawdown, so this bot is built to
participate in real trends while giving back as little as possible: it trades rarely,
sizes up only on confirmed momentum, and exits quickly when momentum decays.

## State it tracks

The bot mirrors the ledger exactly in integer pBTC: the BTC balance, each position's
quantity, each asset's latest close, and the orders decided on the previous step. A
pending order fills at the open of the asset's next candle (a gap of more than one step
means it was rejected), with the 0.3% fee applied as `floor(amount * 9970 / 10000)`.
Total holdings E are the balance plus positions at their latest closes. Buys are only
sent when the spend fits the known balance minus other waiting buys, so the replay
never has to reject them for insufficient BTC.

## Entry: confirmed cross-sectional momentum

Every 12 steps (3 hours), once at least 72 candles (18 hours) of history exist, each
asset is scored by its 72-step return. An asset is "strong" when that return exceeds
+3% and its close is above its 48-step EMA. Strength must persist across two
consecutive rebalances before it counts. The strongest confirmed asset gets a target
weight of 65% of holdings; if a second asset is also confirmed it gets 30% (total
exposure capped at 95%). Orders are sent only when the gap between target and current
weight is at least 10% of holdings, which keeps trade count (and fees) low. No new
entries after step 264, and no adds while the equity drawdown from its peak exceeds 5%.

## Exit: decay and trailing stop

A position is closed in full when either:

- its 16-step (4-hour) return falls below −1.5% (momentum decay), or
- its close falls 3.5% below the highest close since entry (trailing stop), or
- its close falls more than 1% below its 48-step EMA (trend alignment lost).

It is also closed when its target weight drops to zero at a rebalance (its momentum no
longer confirms). Positions still open at the end are sold by the replay's closing
sale, which is equivalent to exiting at the last close.

## Failsafe

The bar requires at least one filled trade. If none has filled by step 216, the bot
buys 20% on the next line and sells it four steps later — a small round trip costing
about 0.12% in fees — so a window with no confirmed trend still produces a ranked,
near-untouched result instead of an unranked hold.

## Why these parameters

They were chosen on the practice window (2026-12-01 to 2026-12-04) and checked on its
halves, its chop-only prefix, and time-reversed and return-mirrored copies as regime
stress tests. Faster trend rules churned in the chop (30–70 trades, scores 0.87–0.98);
the confirmed slow-momentum rule traded 4–8 times, kept the worst drawdown near
1–2%, and scored between 0.99 and 1.01 in every world tested, including the mirrored
downtrend. The parameters favour surviving an unknown 72-hour regime over squeezing
the one practice rally.
