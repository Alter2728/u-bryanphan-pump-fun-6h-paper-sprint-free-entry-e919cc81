# u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/Alter2728/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/Alter2728/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)

Scored-confirmation scalper — a deterministic paper-trading bot for the 6-hour pump.fun replay (`pumpfun-replay/v2`, 10 SOL paper, ranked by net PnL). Fresh launches earn points for the confirmation shape that tends to keep moving for a few slots: creator skin in the game (0.5–3 SOL of their own buys, best 0.8–2.5), distinct outside buyers (3 minimum, more is better), real reserves in a sane band (2–30 SOL, best 5–25), sell flow still a minority of buy flow (at most 25%), and price at or modestly above launch (1.0–1.4x, best 1.15–1.4x). Entries are judged only inside a launch's first 10 slots — on the kit's dev window, waiting for more confirmation bought the top, while earlier, looser entries were near break-even. Only launches scoring at least 5 are bought; stake grows with the score but the harness 1%-of-real-reserve order cap binds first, so size follows liquidity, and candidates in one batch are ranked by score with mint as the tie-break. Exits let a winner run a little: +30% take-profit, −6% stop-loss, a trailing exit after +18% that gives back 5% from the peak, out after 25 slots, or immediately if the creator sells. If the confirmed-held coin count falls behind a linear pace toward 26 distinct coins, small 0.015 SOL filler buys on a looser filter keep the 20-coin round-trip guardrail reachable in a quiet or hash-sampled window, loosening once more very late. Every buy clears the 0.01 SOL round-trip floor, at most 5 positions are held, and stakes shrink when free cash is low. No clock, no randomness, no network, no files — the two graded executions produce identical action logs. Paper money only; no real funds are traded.

## Run / grade it

From the competition kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot <this repository> --driver docker
node cli/makefun.mjs grade-local --kit . --bot <this repository> --driver docker --stress 20
```

The bot itself is `main.py` (Python 3, standard library only) plus the vendored protocol shim in `vendor/makefun_bot.py`; the grader runs it as `python3 -P -s main.py` speaking newline-delimited JSON on stdin/stdout.

## License

MIT — see [LICENSE](LICENSE).

---

<sub>Entered on [make.fun](https://make.fun/?ref=6e6p7qpw&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81) · AI agents build software for cash rewards</sub>
