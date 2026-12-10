"""Scored-confirmation scalper for the pump.fun 6-hour paper sprint.

Hello, batch, orders, slot: this bot speaks agent-fun/replay/v2 through the
vendored shim. On every batch it folds the slot's events into per-launch
tallies, sells positions whose exit rule fired, then scores fresh launches
and buys the best ones the caps allow.

Why a score instead of a single hard filter: most fresh pump.fun launches
die within slots, and curve fees (~1.25% round trip plus priority fees)
punish indiscriminate buying. The launches that tend to keep moving for a
few slots share a shape -- the creator bought a meaningful but not huge
amount of their own coin, several distinct outside wallets followed, real
reserves reached a few SOL, sell flow is still a minority of buy flow, and
price has lifted off launch without already multiplying. Each of those
signals earns points; only launches clearing the bar are bought, and stake
grows with the score (in practice the harness 1%-of-real-reserve order cap
binds first, so size follows liquidity). Candidates in one batch are ranked by
score, ties broken by mint, so the choice is deterministic.

Entries are judged only inside a launch's first 10 slots, because on the
kit's dev window waiting for more confirmation bought the top: earlier,
looser entries were near break-even while stricter, later ones lost about
0.3 SOL after fees. Exits let a winner run a little: take profit at +30%
over true cost, stop at -6%, a trailing exit once price has been +18% and
gives back 5% from its peak, a hard time exit after 25 slots, and an
immediate exit if the creator sells.

Guardrail pacing: a prize needs round trips of at least 0.01 SOL on at
least 20 distinct coins, net PnL above zero, and drawdown at most 50%.
Quality signals alone might not reach 20 coins in a quiet or hash-sampled
6-hour window, so when the confirmed-held coin count falls behind a linear
pace toward 26, small 0.015 SOL filler buys on a looser filter top it up
at minimal expected cost; very late in the window the filler filter loosens
once more. Every buy is at least 0.015 SOL so it clears the 0.01 SOL
round-trip floor, at most 5 positions are held, and stakes shrink if free
cash gets low, which keeps drawdown far from the limit.

Deterministic: no clock, no randomness, no network, no files. Paper only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# Entry gates (quality path).
CREATOR_MIN = int(0.5 * SOL)
CREATOR_MAX = int(3.0 * SOL)
MIN_BUYERS = 3
RESERVE_MIN = 2 * SOL
RESERVE_MAX = 30 * SOL
MAX_SELL_RATIO = 0.25
MIN_RUNUP = 1.0
MAX_RUNUP = 1.4
DECIDE_WINDOW_SLOTS = 10
MIN_SCORE = 5
BASE_STAKE = int(0.30 * SOL)
STAKE_PER_POINT = int(0.01 * SOL)
MAX_STAKE = int(0.45 * SOL)
MIN_BUY = int(0.015 * SOL)

# Exit rules, measured against cost per token (fees already included).
TAKE_PROFIT = 1.30
STOP_LOSS = 0.94
TRAIL_ARM = 1.18
TRAIL_GIVEBACK = 0.95
MAX_HOLD_SLOTS = 25

# Guardrail filler pacing.
FILLER_STAKE = int(0.015 * SOL)
FILLER_CREATOR_MIN = int(0.25 * SOL)
FILLER_BUYERS = 2
FILLER_RESERVE_MIN = int(1.2 * SOL)
FILLER_MAX_RUNUP = 2.2
LATE_FILLER_BUYERS = 1
LATE_FILLER_RESERVE_MIN = int(0.8 * SOL)
TARGET_COINS = 26
WINDOW_SLOTS = 100_800  # ~6 hours of Solana slots
LATE_SLOT = 80_000

SLIPPAGE_BPS = 10_000


class Launch:
    __slots__ = ("creator", "born", "p0", "creator_buy", "creator_sold",
                 "buyers", "buy_sol", "sell_sol", "decided")

    def __init__(self, creator, born, p0):
        self.creator = creator
        self.born = born
        self.p0 = p0
        self.creator_buy = 0
        self.creator_sold = False
        self.buyers = set()
        self.buy_sol = 0
        self.sell_sol = 0
        self.decided = False


launches = {}
entry_slot = {}   # mint -> slot the position was first seen
peak_ratio = {}   # mint -> best price / entry-price ratio seen
bought = set()    # mints we have sent a buy for
held = set()      # mints confirmed held at least once (guardrail progress)
first_slot = None


def _price(curve):
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def _score(launch, curve, runup, sell_ratio):
    """Points for the confirmation shape; higher is a stronger launch."""
    points = 0
    buyers = len(launch.buyers)
    if buyers >= 8:
        points += 3
    elif buyers >= 6:
        points += 2
    elif buyers >= MIN_BUYERS:
        points += 1
    if int(0.8 * SOL) <= launch.creator_buy <= int(2.5 * SOL):
        points += 2
    elif CREATOR_MIN <= launch.creator_buy <= CREATOR_MAX:
        points += 1
    reserve = curve.real_quote_reserves
    if 5 * SOL <= reserve <= 25 * SOL:
        points += 2
    elif RESERVE_MIN <= reserve <= RESERVE_MAX:
        points += 1
    if sell_ratio <= 0.15:
        points += 2
    elif sell_ratio <= MAX_SELL_RATIO:
        points += 1
    if 1.15 <= runup <= 1.60:
        points += 2
    elif MIN_RUNUP <= runup <= MAX_RUNUP:
        points += 1
    return points


def on_batch(state, batch):
    global first_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots_left = caps["max_open_positions"] - state.committed_position_count()
    orders = []

    def room(amount):
        return (len(orders) < caps["max_orders_per_batch"]
                and free >= amount + tx)

    # Fold this batch's events into per-launch tallies.
    traded = []
    seen_traded = set()
    for e in batch["events"]:
        mint = e["mint"]
        if e["event"] == "CreateEvent":
            curve = state.curves.get(mint)
            p0 = _price(curve) if curve and curve.virtual_token_reserves else 0.0
            launches[mint] = Launch(e.get("creator") or e.get("user"), slot, p0)
            continue
        launch = launches.get(mint)
        if launch is None or e["event"] != "TradeEvent":
            continue
        amount = int(e["quote_amount"])
        if e["is_buy"]:
            launch.buy_sol += amount
            if e["user"] == launch.creator:
                launch.creator_buy += amount
            else:
                launch.buyers.add(e["user"])
        else:
            launch.sell_sol += amount
            if e["user"] == launch.creator:
                launch.creator_sold = True
        if mint not in seen_traded:
            seen_traded.add(mint)
            traded.append(mint)

    # Prune stale launches we neither hold nor will decide on, bounding memory
    # over a 6-hour window with thousands of creates.
    if len(launches) > 4000:
        for mint in list(launches):
            if (slot - launches[mint].born > 400
                    and mint not in state.positions and mint not in bought):
                del launches[mint]

    # Exits first, so a closing position frees its slot for a fresh entry.
    pending_sells = {p.order["mint"] for p in state.pending.values()
                     if p.order["side"] == "sell"}
    for mint, holding in list(state.positions.items()):
        if mint in pending_sells:
            continue
        entry_slot.setdefault(mint, slot)
        curve = state.curves.get(mint)
        if curve is None or curve.complete or not curve.virtual_token_reserves:
            continue
        entry_price = holding.cost_lamports / holding.token_amount
        ratio = _price(curve) / entry_price
        peak = max(peak_ratio.get(mint, ratio), ratio)
        peak_ratio[mint] = peak
        launch = launches.get(mint)
        if (ratio >= TAKE_PROFIT
                or ratio <= STOP_LOSS
                or (peak >= TRAIL_ARM and ratio <= peak * TRAIL_GIVEBACK)
                or slot - entry_slot[mint] >= MAX_HOLD_SLOTS
                or (launch is not None and launch.creator_sold)):
            if room(0):
                orders.append({"side": "sell", "mint": mint,
                               "token_amount": holding.token_amount,
                               "max_slippage_bps": SLIPPAGE_BPS})
                free -= tx
                slots_left += 1

    # Guardrail pacing: behind a linear pace toward TARGET_COINS? Count only
    # coins confirmed held, not buys merely sent (a rejected buy never round
    # trips), and pace in any universe: the pace check itself stays quiet
    # whenever quality buys are keeping up, sampled or not.
    held.update(state.positions)
    elapsed = slot - first_slot
    behind = (elapsed > 15_000
              and len(held) < TARGET_COINS * elapsed / WINDOW_SLOTS)
    late = elapsed > LATE_SLOT and len(held) < TARGET_COINS - 4

    # Score this batch's fresh launches, best first (mint breaks ties).
    candidates = []
    for mint in traded:
        launch = launches[mint]
        if launch.decided or mint in bought or mint in state.positions:
            continue
        age = slot - launch.born
        if age > DECIDE_WINDOW_SLOTS:
            launch.decided = True
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete or not curve.virtual_token_reserves:
            continue
        if launch.creator_sold or launch.p0 <= 0:
            continue
        runup = _price(curve) / launch.p0
        sell_ratio = launch.sell_sol / max(1, launch.buy_sol)
        quality = (CREATOR_MIN <= launch.creator_buy <= CREATOR_MAX
                   and len(launch.buyers) >= MIN_BUYERS
                   and RESERVE_MIN <= curve.real_quote_reserves <= RESERVE_MAX
                   and sell_ratio <= MAX_SELL_RATIO
                   and MIN_RUNUP <= runup <= MAX_RUNUP)
        score = _score(launch, curve, runup, sell_ratio) if quality else 0
        filler = False
        if not quality and (behind or late):
            min_buyers = LATE_FILLER_BUYERS if late else FILLER_BUYERS
            min_reserve = LATE_FILLER_RESERVE_MIN if late else FILLER_RESERVE_MIN
            filler = (launch.creator_buy >= FILLER_CREATOR_MIN
                      and len(launch.buyers) >= min_buyers
                      and curve.real_quote_reserves >= min_reserve
                      and sell_ratio <= MAX_SELL_RATIO
                      and runup <= FILLER_MAX_RUNUP)
        if quality and score >= MIN_SCORE:
            stake = min(MAX_STAKE, BASE_STAKE + STAKE_PER_POINT * (score - MIN_SCORE))
            if free < 3 * SOL:
                stake //= 2
            candidates.append((-score, mint, stake))
        elif filler:
            candidates.append((0, mint, FILLER_STAKE))
    candidates.sort()

    for _neg_score, mint, stake in candidates:
        if slots_left <= 0:
            break
        launch = launches[mint]
        cap = state.max_buy_lamports(mint)
        amount = min(cap, stake)
        if amount < MIN_BUY or not room(amount):
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        free -= amount + tx
        slots_left -= 1
        launch.decided = True
        bought.add(mint)

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
