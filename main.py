#!/usr/bin/env python3
"""BTC Ledger bot: confirmed cross-sectional momentum with drawdown-aware exits.

Speaks agent-fun/btc-ledger/v1: one JSON candle line in on stdin, one JSON
decision line out on stdout, flushed at once, until end of input. Prices are
integer pBTC per whole unit; all ledger amounts are exact integers.

Strategy (see STRATEGY.md): every 12 steps, score ETH/SOL/RAY by their 72-step
return; an asset is strong when that return exceeds +3% and its close is above
its 48-step EMA, confirmed at two consecutive rebalances. The strongest gets a
65% target weight, a second confirmed asset 30% (95% cap). Exits are a 3.5%
trailing stop, a 16-step momentum-decay break below -1.5%, or loss of target.
No entries after step 264, no adds while equity drawdown exceeds 5%, and a
failsafe 20% round trip guarantees at least one filled trade.
"""

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
START = 10 ** 12
ASSETS = ("ETH", "SOL", "RAY")
HOLD = {"action": "hold"}

LOOK = 72          # momentum horizon in candles (18 h)
THR = 0.03         # 72-step return needed to count as strong
EMA_SPAN = 48      # trend-alignment EMA
CONFIRM = 2        # consecutive rebalances strength must persist
REBAL = 12         # rebalance every 12 steps (3 h)
CAP = 0.95         # max total exposure
TOP_W = 0.65       # target weight of the strongest confirmed asset
SECOND_W = 0.30    # target weight of a second confirmed asset
TRAIL = 0.035      # trailing stop from peak close since entry
DECAY_SPAN = 16    # momentum-decay horizon (4 h)
DECAY_THR = -0.015
LAST_ENTRY = 264   # no new entries after this step
DD_BLOCK = 0.05    # no adds while equity drawdown exceeds this
BAND = 0.10        # act only when |target - weight| reaches this
FAILSAFE_FROM = 216
FAILSAFE_TO = 252
FAILSAFE_HOLD = 4  # steps to hold the failsafe position


def value(qty, price):
    return qty * price // PBTC


class Bot:
    def __init__(self):
        self.btc = START
        self.pos = {a: 0 for a in ASSETS}
        self.latest = {}
        self.pending = {}          # asset -> order decided on the previous step
        self.waiting_buy_spend = 0
        self.hist = {a: [] for a in ASSETS}
        self.ema = {a: None for a in ASSETS}
        self.peak_close = {a: None for a in ASSETS}
        self.targets = {a: 0.0 for a in ASSETS}
        self.streak = {a: 0 for a in ASSETS}
        self.peak_eq = START
        self.t0 = None
        self.cur_step = -1
        self.last_rebal = -1
        self.trades = 0
        self.failsafe_step = -1

    # --- ledger mirroring -------------------------------------------------
    def total(self):
        e = self.btc
        for a in ASSETS:
            if self.pos[a] and a in self.latest:
                e += value(self.pos[a], self.latest[a])
        return e

    def apply_fill(self, asset, candle):
        """Fill the order decided for this asset on the previous step, at this
        candle's open. An order whose asset skipped a step was rejected."""
        order = self.pending.pop(asset, None)
        if order is None:
            return
        if order["step"] != self.cur_step - 1:
            return  # no candle at the next step: rejected, nothing changed
        open_ = candle["o"]
        if order["action"] == "buy":
            qty = (order["spend"] * 9970 // 10000) * PBTC // open_
            if qty > 0:
                self.btc -= order["spend"]
                self.pos[asset] += qty
                self.trades += 1
        else:
            qty = min(order["qty"], self.pos[asset])
            if qty > 0:
                self.pos[asset] -= qty
                self.btc += value(qty, open_) * 9970 // 10000
                self.trades += 1

    def queue(self, asset, action, pct):
        """Validate an order the way the replay does and queue it for the next
        step's open. Returns the decision to send."""
        e = self.total()
        if action == "buy":
            spend = e * pct // 100
            if spend > self.btc - self.waiting_buy_spend:
                return HOLD
            self.pending[asset] = {"action": "buy", "spend": spend, "step": self.cur_step}
            self.waiting_buy_spend += spend
            return {"action": "buy", "pct": pct}
        # sell
        close = self.latest.get(asset)
        if not close:
            return HOLD
        want = e * pct // 100
        qty = want * PBTC // close
        held = self.pos[asset]
        if asset in self.pending and self.pending[asset]["action"] == "sell":
            held -= self.pending[asset]["qty"]
        qty = min(qty, held)
        if qty <= 0:
            return HOLD
        self.pending[asset] = {"action": "sell", "qty": qty, "step": self.cur_step}
        return {"action": "sell", "pct": pct}

    # --- strategy ---------------------------------------------------------
    def _ret(self, asset, k):
        h = self.hist[asset]
        if len(h) <= k:
            return None
        return h[-1] / h[-1 - k] - 1.0

    def rebalance(self):
        scored = []
        for a in ASSETS:
            r = self._ret(a, LOOK)
            if r is None:
                continue
            aligned = self.ema[a] is not None and self.hist[a][-1] > self.ema[a]
            if r > THR and aligned:
                self.streak[a] += 1
            else:
                self.streak[a] = 0
            if self.streak[a] >= CONFIRM:
                scored.append((r, a))
        scored.sort(reverse=True)
        self.targets = {a: 0.0 for a in ASSETS}
        if scored and self.cur_step <= LAST_ENTRY:
            if len(scored) > 1:
                self.targets[scored[0][1]] = TOP_W
                self.targets[scored[1][1]] = SECOND_W
            else:
                self.targets[scored[0][1]] = CAP

    def decide(self, asset, candle):
        close = candle["c"]
        step = self.cur_step
        eq = self.total()
        self.peak_eq = max(self.peak_eq, eq)
        dd = (self.peak_eq - eq) / self.peak_eq if self.peak_eq else 0.0
        pos_val = value(self.pos[asset], close) if self.pos[asset] else 0
        w = pos_val / eq if eq else 0.0

        # failsafe exit
        if self.failsafe_step >= 0 and w > 0 and step >= self.failsafe_step + FAILSAFE_HOLD:
            self.failsafe_step = -2
            return self.queue(asset, "sell", 100)

        # exits: trailing stop or momentum decay
        if w > 0:
            if self.peak_close[asset] is None or close > self.peak_close[asset]:
                self.peak_close[asset] = close
            dec = self._ret(asset, DECAY_SPAN)
            lost_trend = self.ema[asset] is not None and close / PBTC < self.ema[asset] * 0.99
            if close < self.peak_close[asset] * (1 - TRAIL) or (dec is not None and dec < DECAY_THR) or lost_trend:
                self.peak_close[asset] = None
                self.targets[asset] = 0.0
                return self.queue(asset, "sell", 100)

        tgt = self.targets[asset]
        if step > LAST_ENTRY or dd > DD_BLOCK:
            tgt = min(tgt, w)
        diff = tgt - w
        if diff >= BAND:
            pct = max(20, min(100, int(round(diff * 100))))
            return self.queue(asset, "buy", pct)
        if diff <= -BAND and w > 0:
            if tgt <= 0.001:
                self.peak_close[asset] = None
                return self.queue(asset, "sell", 100)
            pct = max(20, min(100, int(round(-diff * 100))))
            return self.queue(asset, "sell", pct)

        # failsafe entry: guarantee at least one filled trade
        if (self.trades == 0 and self.failsafe_step == -1
                and FAILSAFE_FROM <= step <= FAILSAFE_TO and w == 0
                and not self.pending):
            decision = self.queue(asset, "buy", 20)
            if decision is not HOLD:
                self.failsafe_step = step
            return decision
        return HOLD

    # --- line handling ----------------------------------------------------
    def handle(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        prices = {}
        for k in ("open", "high", "low", "close"):
            v = c.get(k)
            if not (isinstance(v, str) and v.isascii() and v.isdigit() and len(v) <= 20):
                return HOLD
            prices[k] = int(v)
        if self.t0 is None:
            self.t0 = t
        step = (t - self.t0) // STEP_MS
        if step < 0:
            return HOLD
        candle = {"o": prices["open"], "h": prices["high"], "l": prices["low"], "c": prices["close"]}

        if step != self.cur_step:
            # a new step begins: waiting buys from earlier steps no longer wait
            self.waiting_buy_spend = 0
            prev = self.cur_step
            self.cur_step = step
            # rebalance for the step that just ended, on complete data
            if prev >= LOOK and prev % REBAL == 0 and prev != self.last_rebal:
                self.last_rebal = prev
                self.rebalance()
        self.apply_fill(asset, candle)
        self.latest[asset] = candle["c"]
        self.hist[asset].append(candle["c"])
        x = candle["c"] / PBTC
        if self.ema[asset] is None:
            self.ema[asset] = x
        else:
            k = 2.0 / (EMA_SPAN + 1)
            self.ema[asset] = x * k + self.ema[asset] * (1 - k)
        return self.decide(asset, candle)


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.handle(line), separators=(",", ":")) + "\n")
        out.flush()


main()
