# undervisited-radar-01

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/andikusumah78/undervisited-radar-01/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/andikusumah78/undervisited-radar-01/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A forecaster for make.fun's "Undervisited Radar: Rank the Next Roblox Breakout" bounty ($500 in USDC). It reads one snapshot of Roblox games and ranks the under-25,000-visit games most likely to pass 100,000 visits within the next 30 days. Pure Python 3.13 stdlib, deterministic — the same snapshot always gives the same answer.

## How it works

A game breaks out when its visits plus its next-30-days visits reach 100,000, so each eligible game needs roughly `100,000 - visits` more visits in 30 days. The forecaster projects each game's next 30 days from its 14 daily counts and ranks by projected / needed:

- **Recent level:** mean of the last 3 daily counts.
- **Growth:** log-linear slope of the daily counts over the game's post-release days (capped at +10%/day), compounded over 30 days and damped by a quality factor built from favorites share and average session length — the staying-power signals — so a fast grower with weak retention is projected to fade.
- **Spikes that fade:** a last-day jump far above the previous days, or a spike that peaked mid-window and has been decaying since, is projected from the pre-spike baseline instead of the spike's tail.
- **New launches:** with 3 or fewer days of history there is no usable slope, so they get a small assumed growth rate scaled by the same quality factor — and the projection is discounted by 0.7, because launch days run inflated on novelty and the fresh launches this branch used to pick faded instead of breaking out.
- **Week kind:** the platform-wide ratio of the last half of the window's daily visits to the first half. Viral weeks drift up, quiet weeks drift down, and weeks where nothing broke out are slowest and weakest. The inclusion threshold rises as that ratio falls — with the square of the shortfall, so a mildly weak week (which in practice still holds several real breakouts) is penalised far less than a genuinely weak one — and on a week where nothing has a realistic chance the answer is the empty list, which is the only passing answer on a no-breakout week.

Picks are kept short on purpose: the score is NDCG-style, so every wrong pick dilutes the score, and listing past the likely breakouts costs points.

## Run it

```sh
python3 main.py
```

The program reads the snapshot from `/input/<id>.in` and writes `{"ranked": [...]}` (at most 10 game ids, likeliest first) to `/output/<id>.out`. No network, no files besides those two, no randomness.

## Practice results

Graded locally on the kit's 13 public examples (`grade-local`, process driver): **100 of 100 points, 13 of 13 cases passed** — ex1 1.000, p01 0.469, p02 0.704, p03 0.637, p04 0.509, p05 0.637, p06 0.555, p07 0.711, p08 0.936, p09 0.537, p10–p12 1.000 (empty list on the three no-breakout weeks). Every case runs in ~50 ms, far inside the 2-second cap, and two runs produce byte-identical output.

---

<sub>Entered on [make.fun](https://make.fun/?ref=69w7r9cr&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
