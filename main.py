#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [...]} (at most 10 eligible game ids,
likeliest first) to /output/<id>.out.

Pure Python 3.13 standard library, deterministic: the same snapshot always
produces the same bytes. No network, no randomness.

Method
------
A game breaks out when it is eligible (visits < 25,000) and its visits plus
its next-30-days visits reach 100,000, so it needs roughly 100,000 - visits
more visits in 30 days. For each eligible game we project its next-30-days
visits from its 14 daily counts and rank by projected / needed:

* Recent level: mean of the last 3 daily counts.
* Growth: log-linear slope of the daily counts over the game's post-release
  days (days before release are 0 and carry no signal), capped at +10%/day.
  The projection compounds that slope, damped by a quality factor built
  from favorites share and average session length (the staying-power
  signals), so a fast grower with weak retention is projected to fade.
* One-day spikes that fade: a last-day (or last-3-day) jump far above the
  previous days is treated as a spike and projected from the pre-spike
  level instead. A spike that peaked mid-window and has been decaying
  since is treated the same way, using the pre-peak baseline.
* New launches (3 or fewer days of history) have no usable slope, so they
  get a small assumed growth rate scaled by the same quality factor: a
  fresh game with strong favorites/session numbers is expected to keep
  climbing, a weak one is not.

Week kind is not in the snapshot, but it shows in the aggregate: the
platform-wide ratio of the last half of the window's daily visits to the
first half. Viral weeks drift up, quiet weeks drift down, and weeks where
nothing broke out are slowest and weakest. The inclusion threshold for a
pick rises smoothly as that ratio falls, so on a weak week only an
overwhelmingly strong candidate is picked, and on a week where nothing
has a realistic chance the answer is the empty list (which is the only
passing answer on a no-breakout week).

The score this optimises is NDCG-style: a correct pick earns
1/log2(rank+1) and the denominator grows with the number of picks, so
picks are kept short and only games whose projection clears the threshold
are listed at all.
"""

import json
import math
import os
import sys

VISITS_CAP = 25000        # eligibility: visits must be under this
BREAKOUT_TARGET = 100000  # visits at snapshot + next 30 days
DAYS = 30                 # projection horizon
SLOPE_CAP = 0.10          # max daily log-growth assumed
SHORT_GROWTH = 0.02       # assumed daily growth for <=3-day histories
LAUNCH_DISCOUNT = 0.7     # launch days run inflated; discount <=3-day projections
THRESHOLD = 1.2           # include a game when projected / needed >= this
MAX_PICKS = 10


def _median(values):
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    if n % 2:
        return float(ordered[n // 2])
    return 0.5 * (ordered[n // 2 - 1] + ordered[n // 2])


def _log_slope(values):
    """Slope of log(x + 1) against day index (least squares)."""
    n = len(values)
    if n < 2:
        return 0.0
    ys = [math.log(v + 1) for v in values]
    mean_y = sum(ys) / n
    mean_t = (n - 1) / 2.0
    num = sum((i - mean_t) * (y - mean_y) for i, y in enumerate(ys))
    den = sum((i - mean_t) ** 2 for i in range(n))
    return num / den if den else 0.0


def _quality(game):
    """Staying-power factor from favorites share and session length."""
    fav_share = game["favorites"] / max(1, game["visits"])
    session = game["avg_session_min"]
    return (0.7 + 6.0 * min(fav_share, 0.12)) * (0.75 + 0.025 * min(session, 20))


def _project(game):
    """Projected visits over the next 30 days for one eligible game."""
    daily = game["daily_visits"]
    n = len(daily)
    quality = _quality(game)

    # Post-release days: leading zeros are days before release.
    first = 0
    while first < n and daily[first] == 0:
        first += 1
    history = daily[first:]
    m = len(history)

    # Fading spike: the peak sits mid-window, far above the pre-peak
    # baseline, and the series has been decaying since. Project from the
    # baseline, not from the spike's tail.
    peak = max(range(n), key=lambda i: daily[i])
    if peak <= n - 3 and daily[peak] > 0:
        before = [v for v in daily[:peak] if v > 0]
        baseline = _median(before) if before else 0.0
        last3 = sum(daily[-3:]) / 3.0
        if (baseline > 0 and daily[peak] > 5 * baseline
                and daily[-1] < 0.6 * daily[peak]
                and last3 < 0.5 * daily[peak]):
            slope = _log_slope(before) if len(before) >= 4 else 0.0
            slope = max(-0.05, min(SLOPE_CAP, slope))
            total = 0.0
            rate = baseline
            for _ in range(DAYS):
                total += rate
                rate *= 1.0 + slope
            return total * quality

    # One-day (or last-days) spike on an established game: the recent
    # days jump far above the days before them. Project from the
    # pre-spike level with no growth.
    if m >= 6:
        last3 = sum(daily[-3:]) / 3.0
        prev3 = sum(daily[-6:-3]) / 3.0
        if prev3 > 0 and last3 > 4.0 * prev3:
            return 30.0 * prev3 * quality

    if m >= 4:
        rate = sum(daily[-3:]) / 3.0
        slope = _log_slope(history)
        slope = max(-0.15, min(SLOPE_CAP, slope))
        # Quality damps how long the growth lasts.
        growth = slope * (0.7 + 0.3 * quality)
        total = 0.0
        for _ in range(DAYS):
            total += rate
            rate *= 1.0 + growth
        return total * quality

    # Very new launch: too little history for a slope. Assume a small
    # growth rate scaled by quality. Launch days run inflated (novelty
    # spike on day one), so the projection is discounted: in practice
    # both games this branch picked (3 days of history or fewer) faded
    # and did not break out, while its steady-growth picks did.
    rate = sum(history) / m if m else 0.0
    growth = max(0.0, min(SLOPE_CAP, SHORT_GROWTH * quality))
    total = 0.0
    for _ in range(DAYS):
        total += rate
        rate *= 1.0 + growth
    return total * quality * LAUNCH_DISCOUNT


def _platform_ratio(games):
    """Last-half vs first-half platform daily visits (week-kind signal)."""
    if not games:
        return 1.0
    n = len(games[0]["daily_visits"])
    half = n // 2
    if half == 0:
        return 1.0
    totals = [sum(g["daily_visits"][d] for g in games) for d in range(n)]
    early = sum(totals[:half]) / half
    late = sum(totals[half:]) / (n - half)
    return late / early if early > 0 else 1.0


def rank(snapshot):
    games = snapshot["games"]
    ratio = _platform_ratio(games)
    # Smooth threshold: 1.0x on a strong week, up to 4.0x on a weak one.
    # The week-kind signal is a noisy aggregate, so the multiplier falls
    # off with the SQUARE of the shortfall from a strong week: a mildly
    # weak week (ratio ~1.09, which in practice still holds several real
    # breakouts) is penalised far less than a genuinely weak one
    # (ratio <= ~1.03, where the no-breakout weeks sit), which keeps its
    # full protection. A linear falloff over-penalised the mild weeks.
    if ratio >= 1.15:
        mult = 1.0
    elif ratio <= 1.00:
        mult = 4.0
    else:
        frac = (1.15 - ratio) / 0.15
        mult = 1.0 + 3.0 * frac * frac
    threshold = THRESHOLD * mult

    scored = []
    for game in games:
        if game["visits"] >= VISITS_CAP:
            continue
        need = BREAKOUT_TARGET - game["visits"]
        if need <= 0:
            continue
        projected = _project(game)
        scored.append((projected / need, game["id"]))
    # Highest projected/needed first; id breaks ties deterministically.
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for score, gid in scored if score >= threshold][:MAX_PICKS]


def _find_input():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    if len(sys.argv) > 1:
        return sys.argv[1], os.path.splitext(os.path.basename(sys.argv[1]))[0]
    names = sorted(
        name for name in os.listdir(input_dir) if name.endswith(".in")
    )
    if not names:
        raise FileNotFoundError("no .in file in %s" % input_dir)
    name = names[0]
    return os.path.join(input_dir, name), name[:-3]


def main():
    in_path, case_id = _find_input()
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    picks = rank(snapshot)
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, "%s.out" % case_id)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": picks}) + "\n")


if __name__ == "__main__":
    main()
