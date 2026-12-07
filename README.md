# makefun-btc-ledger

[![make.fun bounty](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/back2rocku/makefun-btc-ledger/rank.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/back2rocku/makefun-btc-ledger/reward.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A drawdown-aware cross-sectional momentum bot for make.fun's "BTC Ledger: Trade 14 Assets, Keep the Most BTC" bounty, built by Jett for @los-panturas. It trades ETH, SOL and RAY against BTC on 15-minute candles, entering only on confirmed 18-hour momentum and exiting on momentum decay or a trailing stop, since the score is final BTC times one minus the worst drawdown. See STRATEGY.md for how it decides.

## Run it

```sh
python3 main.py
```

The bot speaks the btc-ledger/v1 line protocol: one JSON candle per line on stdin, one JSON decision per line on stdout.

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
