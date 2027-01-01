"""Does a signal pick better days than chance?

A rule can look good because the stocks went up, not because it picked good
days. So every signal is compared with its *random twins*: the same signals on
the same stocks, moved to random later days. What is left over is the value of the
timing alone. Signals that ignore the price score about zero, which the made-up
sells in ``backtest.exit_study`` check on every run.

Every day is judged by what the stock did over a fixed number of days *after*
it, against the other stocks in the test (``backtest.DayOutcomes``). Giving a random twin the same holding length as the real trade
looks more natural but is wrong: trend rules hold rising stocks longest, so
their twins get the long holds in the best stocks and nearly every rule looks
worse than chance, even on made-up random prices.

Only later days count, for a similar reason. Days before the signal include the
rise or fall that set it off, so a sell after a rise would look clever, and one
after a fall foolish, on random prices too.

In a run, all signals on one stock move by the same share of the days they have
left, so signals that came in a cluster stay one.
"""

from typing import Optional, Sequence

import numpy as np

#: Random runs per test.
RUNS = 500
#: Beating (or trailing) this share of the runs counts as more than luck. Strict
#: because stocks move together, which the runs do not fully capture: on made-up
#: prices with sectors, 0 to 4 rules in 100 got a verdict they had not earned.
CONFIDENT = 0.995
#: Fewer signals than this get no verdict.
MIN_SIGNALS = 20
#: A signal needs this many later days to be compared with.
MIN_LATER_DAYS = 20


def compare_days(
    outcomes: Sequence[np.ndarray], positions: Sequence[int], runs: int = RUNS
) -> Optional[dict]:
    """Average outcome of the days signals fell on against random days.

    :param outcomes: Per signal, the result (percent, higher is better) of
        every eligible day of its stock. Signals on one stock must share the
        same array: that is how they are recognised as one stock.
    :param positions: Per signal, the index of its day in that array.
    :return: ``signals``, ``edge_pct`` (points per signal above the random
        average), ``beats_random`` (share of random runs it beat) and
        ``verdict`` (``better``, ``worse``, ``chance`` or ``too_few``).
    """
    usable = [
        (o, p) for o, p in zip(outcomes, positions) if len(o) - p > MIN_LATER_DAYS
    ]
    if not usable:
        return None
    outcomes, positions = zip(*usable)
    first = np.cumsum([0, *(len(o) for o in outcomes[:-1])])
    count = np.array([len(o) for o in outcomes])
    position = np.array(positions)
    flat = np.concatenate(outcomes)
    ids: dict[int, int] = {}
    stock = np.array([ids.setdefault(id(o), len(ids)) for o in outcomes])

    rng = np.random.default_rng(7)
    random_runs = np.empty(runs)
    for run in range(runs):
        later = (rng.random(len(ids))[stock] * (count - position)).astype(np.int64)
        random_runs[run] = flat[first + position + later].mean()

    actual = float(flat[first + position].mean())
    beats = float(np.mean(actual > random_runs))
    if len(outcomes) < MIN_SIGNALS:
        verdict = "too_few"
    elif beats >= CONFIDENT:
        verdict = "better"
    elif beats <= 1 - CONFIDENT:
        verdict = "worse"
    else:
        verdict = "chance"
    return {
        "signals": len(outcomes),
        "edge_pct": round(actual - float(random_runs.mean()), 2),
        "beats_random": round(beats, 3),
        "verdict": verdict,
    }
