# Strategies That Did Not Work

A record of the trading ideas tested for this project that failed, so nobody spends time on
the same idea twice. Read it before proposing or tuning a strategy, and add to it when a test
fails (see [Adding an entry](#adding-an-entry)).

This is research, not investment advice. Last updated: 2026-12-31.

## Summary

The bar is high on purpose: a strategy has to beat simply holding a world index fund (VWCE)
clearly, after costs, and without trailing it for years. **Nothing tested so far has cleared it.**

| Idea | Tested | Why it failed |
| --- | --- | --- |
| [Several accounts suddenly mention a stock](#tweets-as-a-signal) | Nov 2026 | Trailed SPY by 10 to 14 points over 60 days: it marks hype peaks |
| [Copying accounts that were early before](#tweets-as-a-signal) | Nov 2026 | Result ranged from -1% to +147% depending only on position size |
| [Dropping or picking accounts by past hit rate](#tweets-as-a-signal) | Nov 2026 | The best and worst accounts change from period to period |
| [Selling on every hype spike](#tweets-as-a-signal) | Dec 2026 | Lowered the portfolio's return in both periods |
| [Skipping hyped stocks](#tweets-as-a-signal) | Dec 2026 | Made almost no difference |
| [Trailing stop after a 50% gain (rule 7)](#sell-rules) | Nov 2026 | Lowered the yearly return in every period |
| [Tight stops](#sell-rules) | Nov 2026 | Worse in every period |
| [Breakout screener as the only source of buys](#sell-rules) | Nov 2026 | No better than buying the accounts' calls |
| [Selling after a run-up instead of on rule 8](#selling-after-a-run-up) | Dec 2026 | Beats a random sell date by about half a point a trade, but made less than rule 8 |
| [Signa score and "most bullish agents"](#signa) | Dec 2026 | No link between the score and later returns |
| [Signa's price formulas, alone and combined](#signa) | Dec 2026 | Unstable, or the edge is smaller than trading costs |
| [Factor ETFs: momentum, quality, value, small value](#factors-and-trend-filters) | Dec 2026 | Leads too small to tell from luck, with years behind VWCE |
| [Trend filters and dual momentum](#factors-and-trend-filters) | Nov and Dec 2026 | Smaller crashes, but no extra return |
| [Momentum stock picks](#momentum-stock-picks) | Nov and Dec 2026 | Great since 2022, level with the S&P 500 on earlier years |
| [Swing trading](#swing-trading) | Dec 2026 | No edge before costs, 15 to 20 points a year lost to costs |
| [Earnings jump, new high or faster sales on their own](#finding-big-winners-early) | Dec 2026 | No lead that held in all three periods |
| [Chip prices and data-centre spending as timing](#finding-big-winners-early) | Dec 2026 | No steady lead for chip stocks |
| [Tuning "faster sales + new high"](#tuning-faster-sales--new-high) | Dec 2026 | Good settings in old years said nothing about later years |
| [Adding company guidance to the earnings signal](#adding-guidance-or-insider-buying) | Dec 2026 | Trades with good guidance did worse |
| [Insider buying](#adding-guidance-or-insider-buying) | Dec 2026 | Too few trades as a filter, about zero on its own |
| [Ten or more small positions instead of five](#more-smaller-positions) | Dec 2026 | Caught more big winners, but each counted for less: 4 to 12 points a year worse |
| [Quality and price together, on single stocks](#quality-and-price-together-on-single-stocks) | Dec 2026 | 1.4 points a year ahead of the world index but 2.5 behind SPY, and behind the world index since November 2021 |
| [Momentum, quality and growth together](#momentum-quality-and-growth-together) | Dec 2026 | 1.2 points a year ahead of the US market since 1973, with 25 years without a new best lead; the 20-stock version was level with SPY |
| [No new buys while SPY is in a downtrend](#no-new-buys-while-spy-is-in-a-downtrend) | Dec 2026 | Did not reliably raise returns or reduce the worst fall |
| [Exposure by market volatility](#ideas-from-portfolio-optimization-papers) | Dec 2026 | 0.4 points a year behind the world index since 1990, 1.6 behind since 2013 |
| [Holding the index with borrowed money](#ideas-from-portfolio-optimization-papers) | Dec 2026 | 0.7 to 1.3 points a year ahead, with falls of 66% to 75% |
| [Half-yearly country momentum](#ideas-from-portfolio-optimization-papers) | Dec 2026 | Level with the world index since 1996, 2.6 points a year behind since 2013 |
| [Optimized weights: minimum variance, risk parity, maximum Sharpe](#ideas-from-portfolio-optimization-papers) | Dec 2026 | Behind the US market since 2013, or no lead on real sector funds |
| [Sizing picks by volatility](#ideas-from-portfolio-optimization-papers) | Dec 2026 | Cost 0.7 points a year and barely softened bad years |
| [Stocks, bonds and gold with borrowed money](#ideas-from-portfolio-optimization-papers) | Dec 2026 | Best of the group, but once 40% behind over three years and sensitive to one setting |

Ideas that are still open are listed under [Not failed, not proven](#not-failed-not-proven).

## How to read the numbers

- **Points** are percentage points of return ahead of (+) or behind (-) the comparison.
- **SPY** is the S&P 500 fund. **World index** is VT (US dollars) or VWCE/VWRL (euros).
- **Median trade** is the middle one. A good average with a negative median means a few big
  winners carry the result.
- **Rules 6, 7 and 8** are the sell rules in `app/services/backtest.py`. Rule 6 sells at 35%
  below cost if the stock is also under its 200-day average. Rule 7 is a trailing stop that
  starts once a position is up 50%. Rule 8 sells when the weekly chart turns to stage 4, a
  downtrend.

## Tweets as a signal

Data: about 667k tweets from 2022 to October 2026
([financial-tweets](https://huggingface.co/datasets/StephanAkkerman/financial-tweets)), with a
gap from January to March 2026.

**Several accounts mention the same stock.** Returns compared with SPY, bought at the next close:

| Variant | After 60 trading days |
| --- | --- |
| Quiet for 90 days, then 2 to 3+ accounts within 10 days | -10 to -14, and about two thirds of trades lost |
| 3+ or 5+ accounts within 10 days, no quiet period needed | -2 to -4, the same as a single mention |
| 2+ followed accounts within 10 days | -0.5 (+5.5 after 120 days) |

- The last variant is the least bad, but not consistent: as a portfolio it made +24% against
  SPY's +14% in 2022–23, then +16% against +48% in 2024–25. The account list was also chosen
  with hindsight.
- The crowd did not find the big winners early. SNDK went from $32 to about $1,100 with two
  mentions in the data. Most accounts only turned up in April 2026, after the move.

**Accounts that were early before.** Accounts were scored on their first mention of each stock
in 2022–24 and checked on 2025–26. The ranking mostly held (rank correlation about 0.75), but only
12 to 13 accounts had enough data, and it did not hold for an earlier split. Even the good
accounts' median pick trailed SPY. Buying all their picks made between -1% and +147% over
2023–26 depending only on position size, against +109% for SPY.

**Picking accounts by past results.** One account trailed SPY by 5 points per call in 2026 but
beat it by 1 point in 2024–25. Advice to drop two accounts, based on 2026 alone, was withdrawn
after more years were added.

**Hype spikes as a reason to sell.** After a hype spike, held stocks trailed SPY by about 5 to 6
points over 20 days in both periods. Selling on every spike still lost money overall, because it
can cut a rare big winner early:

| | Mar 2022–Jun 2024 | Jul 2024–Oct 2026 |
| --- | --- | --- |
| Average effect per affected trade | -24.5 points (13 stocks) | +11.7 points (118 stocks) |
| Portfolio with rule 8 alone | +39% | +82% |
| Portfolio also selling on spikes | +27% | +61% |

A spike is a reason to review a position, not an automatic sale.

**Skipping hyped stocks when buying.** On price-based picks this gave +79% with and without the
filter in the first period, and +65% with it against +68% without in the second.

## Sell rules

Tested with the engine behind `GET /api/advisor/backtest`, on three periods between 2022 and 2026.

- **Rule 7 (trailing stop after +50%)** lowered the yearly return in all three. In 2024–25,
  rule 8 alone made 24.6% a year while invested, against 19.1% for rules 6, 7 and 8 together.
- **Tight stops** did worse than the slow rules in every period.
- **A 20-day time exit and a 15% trailing stop** looked best in the first run (-2.5% and -5.8%,
  against -20.6% for the rules then in use). That run covered only September to November 2026,
  one selloff, so it says nothing about other markets.
- **The breakout screener as the only source of buys** did not beat the accounts' calls. Its
  +5.6% over the same two months came from 6 trades.

### Selling after a run-up

Idea from Algovibes, "I Tested 152 Exit Strategies on 17,768 Stocks": sell when a stock is stretched,
not after it breaks down. Rule 8 is a breakdown exit, so it was tested on 4,124 liquid US stocks,
2011–2026, at 0.3% per side. The pass mark was fixed first: beat rule 8 by 1 point a year in both periods.

The pattern itself repeated, also in the years the video did not cover. Points per trade against
the same stock's sell signals moved to random dates, on 100,000 random buys:

| Exit | 2011–17 | 2018–26 |
| --- | --- | --- |
| Close above the upper Bollinger band | +0.45 | +0.64 |
| RSI falls back below 70 | +0.36 | +0.58 |
| Stochastic above 80 | +0.21 | +0.31 |
| Rule 8 (weekly stage 4) | -0.45 | -2.31 |

It did not make more money. One-year return on 100,000 random buys of stocks in stage 2, with the sale
money moved to the world index:

| Exit | 2011–17 | 2018–26 | Worst 5% of buys, 2018–26 |
| --- | --- | --- | --- |
| Rule 8 | 11.6% | 11.0% | -32% |
| Close above the upper Bollinger band | 9.2% | 10.8% | -22% |
| RSI falls back below 70 | 9.7% | 10.7% | -32% |
| Stochastic above 80 | 8.8% | 10.6% | -18% |
| Never sell | 12.6% | 10.8% | -51% |
| World index all along | 9.3% | 11.1% | -16% |

- Rule 8's score in the first table is harsher than it deserves. With each stock's daily returns
  shuffled, so that no day can be a good one, this method still gave it about -0.6 in most runs. The
  scores of the run-up exits are not explained that way.
- Selling after a run-up mostly means selling early, which gives up the rare big winner.
- Rule 8 costs little on average and softens the worst cases, so it stays.
- Prices for companies delisted before 2024 are mostly missing. That favours holding longer, so the
  2011–17 lead of rule 8 is probably overstated.

## Signa

**Score and agent count.** On a fixed S&P 100 list, from 5 October to 18 December 2026, the score
had no link to returns 5 or 20 days later (rank correlations of 0.00 and -0.05). A weekly
portfolio of the 10 stocks with the most bullish agents lost 4.8%, against 0.9% for all 100 held
equally. Signa changed its engine in October 2026, so only about 10 weeks could be used.

**Alpha Chase, Signa's AI portfolios.** Four of the five could only be estimated: about -4% to +5%
from 29 September to 18 December, with SPY at about -5%. The one that could be rebuilt exactly
lost 1.8%. They got ahead by holding defensive funds in a tech selloff, not through the signals.

**The formulas behind the agents.** Most agents are public price formulas, so 19 of them were
rebuilt and tested on the S&P 100 from 2018 to 2026. Points per year ahead of holding all 100
equally, traded weekly at 0.1% per trade:

| Signal | 2018–20 | 2021–23 | 2024–26 |
| --- | --- | --- | --- |
| 12-month momentum | +5.3 | -1.4 | +9.2 |
| WorldQuant alpha002 | -7.2 | -3.6 | +0.7 |
| Low volatility | -6.8 | -6.1 | -7.1 |
| Near the 52-week high | -6.0 | -3.6 | -5.4 |
| Bollinger position | -12.1 | +5.7 | -8.1 |
| Turtle 55-day breakout | -8.9 | -3.8 | -3.2 |
| Minervini trend template | -0.2 | -8.5 | -0.5 |
| Weinstein stage 2 | +2.5 | -5.8 | +1.1 |

- alpha002 was the only one that ranked stocks consistently (t-statistic 3.1), but it needs so
  much trading that costs remove the gain.
- Letting past results pick and weight the signals gave -2 to +3 points a year on unseen years.
  Counting bullish agents did no better.

## Factors and trend filters

Points per year ahead of the world index, after assumed costs:

| Strategy | 1990–2012 | 2013–2026 | ETFs in euros, Dec 2014–Nov 2026 | Three-year periods behind (ETFs) |
| --- | --- | --- | --- | --- |
| Momentum | +1.0 | -0.1 | +1.8 | 20% |
| Quality | +0.5 | +1.0 | +0.7 | 25% |
| Momentum, quality and value mix | +0.9 | +0.3 | +0.8 | 37% |
| Value | +0.8 | -0.6 | -0.6 | 72% |
| Small value stocks | +2.9 | -2.3 | -0.7 | 73% |
| Switching to the best recent factor | +2.4 | +0.1 | +0.9 | 54% |
| Trend filter, cash in downtrends | 0.0 | -3.2 | -4.1 | 96% |
| Trend filter with 2x leverage | +2.2 | +1.8 | +0.7 | 43% |

- No lead is statistically reliable. The largest one from real ETFs, momentum's +1.8, has a
  t-statistic of 0.7, and about 2 is the usual minimum.
- For both trend rows, the ETF column applies the rule to VWCE's own returns.
- The trend filter does protect: it cut the worst loss since 1990 from 57% to 26%.
- The leveraged version passed at first. In a daily simulation its 1990–2012 lead shrank to 0.7
  points, with a worst loss of 49%.
- ETF dual momentum since 2004 made about 13% a year against 14.5% for holding QQQ. It did
  reduce the 2008 loss from about 50% to 34%.

## Quality and price together, on single stocks

The ETFs above hold hundreds of stocks, so the idea was tested again on 20 stocks picked from company
filings (often called the "magic formula"). The rule and the pass mark were fixed first.

**Rule.** US companies worth $1B or more, without financials, real estate and utilities. Over the last
four quarters they must have an operating profit, positive free cash flow, operating cash flow of at
least net profit, and net debt of at most 3 times operating profit before depreciation. Rank them on
operating profit / capital employed, and on operating profit and free cash flow / enterprise value.
Hold the 20 best, review every quarter, and replace a stock once it drops out of the best 60.

**Result.** March 2011 to December 2026, 0.3% per side, figures as known on the filing date:

| Points per year | Full period | 2011–18 | 2019–22 | 2023–26 |
| --- | --- | --- | --- | --- |
| Against the world index | +1.4 | +5.3 | +0.5 | -5.5 |
| Against SPY | -2.5 | +0.6 | -3.2 | -7.9 |

- It needed 3 points a year over the world index and a lead over SPY too, and got neither. It was
  ahead of the world index in 68% of five-year periods, but ahead of SPY in only 20%.
- **It has been behind the world index since November 2021**, by up to 37%. The lead's
  t-statistic is 0.5.
- The ranking added nothing: random sets of 20 from the companies that met the conditions made the same
  11.0% a year (middle of 300 runs). An equal share in every large company made 12.1%, before costs.
- Without its five best stocks the lead over the world index becomes a 1.1-point lag.
- Other versions, for information only: quality alone +3.6 and 50 stocks +3.5 against the world
  index, but both slightly behind SPY (-0.3 and -0.4). Price alone was +0.6, and 10 stocks -0.1.

**Missing companies.** About half of the picks in 2011–12, and almost none by 2025, would have been
companies that have since left the market and have no prices here. Their values were estimated from the
yearly market value in their own filings. Of the 50 that the rule would have held, 44 were taken over
and one went bankrupt, after it had been sold. With them included, the lead over the world index
drops from 1.4 to 0.0 points. Adding a 30% takeover premium and 2% yearly dividends brings it to 1.2.
The verdict is the same in each case.

**Longer history.** Ken French's US portfolios include delisted companies. The planned group (cheapest
and most profitable quarter of large companies) holds only about 5 stocks, too few to use. The
cheaper and more profitable half, about 90 stocks, beat the US market by 3.7 points a year in
1963–1990 and 4.3 in 1991–2010, then trailed it by 2.3 from 2011 on. The idea worked for decades,
but has not since then.

## Momentum, quality and growth together

Most tests here used one signal at a time, so these three were combined. The rules and the pass mark
were fixed first, and both parts had to pass. Costs are 0.3% per side.

**Part 1: 1973 to 2025, delisted companies included.** One third each in the strongest tenth of US
stocks on 12-month momentum, on cash operating profit / assets, and on sales and earnings growth
surprises. Stocks are weighted by size. Data:
[Open Source Asset Pricing](https://www.openassetpricing.com) (Chen and Zimmermann, CC BY 4.0).

| Points per year against the US market | 1973–2025 | 1973–90 | 1991–2010 | 2011–25 |
| --- | --- | --- | --- | --- |
| **The mix** | **+1.2** | +1.0 | +1.3 | +1.2 |
| Momentum | +2.0 | +3.4 | +2.7 | -0.6 |
| Quality | +1.6 | -1.3 | +2.0 | +4.7 |
| Growth surprises | -0.9 | +0.2 | -1.8 | -1.0 |
| Earnings announcement jump (not in the mix) | +2.2 | +2.2 | +4.7 | -1.3 |

- **Failed.** It needed 3 points a year and got 1.2 (t-statistic 1.3). It was ahead in 65% of
  five-year periods, where two thirds were needed, and once went 25 years without a new best lead.
  The limit was three.
- Costs matter but do not decide it: the lead is 2.3 points at 0.1% per side and 2.8 with no costs.
- The mix is steadier than its parts, but that did not make it a clear winner.
- Quality has done well since 2011, but it trailed in 1973–90 and went 25 years without a new best
  lead. It was one of several rows looked at, so this is not a finding to act on.
- The announcement jump is the idea behind the paper-traded `earnings_momentum`. On its own it has
  stopped working since 2011, as in [the earlier test](#finding-big-winners-early). The paper
  strategy also needs faster sales, which this data cannot show.

**Part 2: one ranking of single stocks, March 2013 to December 2026.** US companies worth $1B or more,
without financials, real estate and utilities, ranked on the sum of the three signals. Hold the best
20, review monthly, and replace a stock once it drops out of the best 60.

| Points per year | Full period | 2013–18 | 2019–22 | 2023–26 |
| --- | --- | --- | --- | --- |
| Against the world index | +4.0 | +2.4 | +0.2 | +10.9 |
| Against SPY | +0.4 | -1.9 | -3.4 | +8.4 |

- This part met its pass mark on paper, but only just, and it does not hold up. The lead over SPY
  has a t-statistic of 0.1, and SPY was ahead in 60% of five-year periods.
- Without its five best stocks it trails SPY by 2.5 points a year.
- Delisted companies have no prices in this part, which flatters it.
- The planned start was 2011, but too few companies had complete figures before 2013. A first run
  started in 2020 because sales were missing for about a quarter of the companies. Those gaps were
  filled from the sales figures of the earlier growth test, without changing the rule.
- Variants, for information only: 50 stocks made +3.1 against SPY, a quarterly review +3.2 and 10
  stocks +2.0. None has a t-statistic above 0.8, so do not pick one from this list.

## Momentum stock picks

Rule: hold the 20 strongest S&P 500 and S&P 400 stocks in an uptrend at 5% each, and sell on
rule 8.

| Period | Picks | S&P 500 |
| --- | --- | --- |
| Mar 2022–Jun 2024, total | +79% | +31% |
| Jul 2024–21 Oct 2026, total | +68% | +45% |
| Same start, held to 24 Dec 2026, total | +32% | +40% |
| **Jan 2012–Feb 2022 (unseen), per year** | **14.6%** | **15.0%** |

It looked excellent until it was tried on years it had not seen, and two more months erased the
recent lead. Its worst loss since 2010 was 55%, against 34% for the S&P 500.

Momentum on only the stocks that the accounts talk about was worse: between -47% and +87%
depending on the settings, with falls of 40 to 60% along the way.

## Swing trading

20-day breakouts, pullbacks in an uptrend and short dips (RSI below 5), on all liquid US stocks
from 2011 to 2026. There was no real edge before costs. About 130 trades a year at 0.3% per side
then cost 15 to 20 points a year. Ten-day trades ended 6 to 25 points a year behind the world index.

## Finding big winners early

The question was whether stocks like MU, SNDK and NVDA can be found before the crowd. Data: all
liquid US stocks and their SEC filings, 2011 to 2026, 0.3% cost per side.

Points per year ahead of SPY, buying every signal and holding about three months:

| Signal on its own | 2011–18 | 2019–22 | 2023–26 |
| --- | --- | --- | --- |
| Earnings jump (up 8%+ on 3x volume) | +0.6 | -2.7 | -6.3 |
| New 52-week high | -3.4 | -1.5 | -7.7 |
| Sales growth speeding up | -3.8 | +10.3 | -0.7 |
| Margin recovery + new high | -4.0 | +10.8 | +7.7 |
| Sales speeding up + new high | +0.5 | +14.8 | +2.6 |

- **False alarms are the core problem.** Sales speeding up plus a new high raised the chance that a
  stock triples within a year from 1.5% to 3.4%. It also raised the chance of a 30% loss from
  11.4% to 19.4%.
- **Chip prices and big-tech data-centre spending** gave no steady lead for chip stocks or MU.
- **SNDK** had already risen more than tenfold before its reported sales showed the speed-up.

### Tuning "faster sales + new high"

This signal bought MU at $195 in October 2025, so 720 variants were compared on 2011–18 and the
chosen one was checked on later years:

| Points per year ahead of SPY | 2011–14 | 2015–18 | 2019–22 | 2023–26 |
| --- | --- | --- | --- | --- |
| Original | +3.0 | -3.7 | +13.0 | +4.1 |
| Chosen variant | +1.3 | +10.2 | +1.2 | +11.0 |

- It had to beat the original in both later periods and did so in only one.
- How well a variant did in 2011–18 said almost nothing about how it did later (rank
  correlations of -0.01 and 0.16). **Do not tune this signal further.**
- The original caught 18 of the 63 liquid stocks that tripled in 2026, but it took 226 trades,
  which on average trailed SPY by 1 point.
- The original's figures differ slightly from the table above because the months are averaged
  differently.

### Adding guidance or insider buying

Both were tried as filters on the earnings signal that is now paper-traded (`earnings_momentum`).
The rules were fixed before looking at any returns. Points per trade against SPY:

| Earnings signal | Trades | Average | Median trade |
| --- | --- | --- | --- |
| With good guidance | 78 | +3.5 | -4.9 |
| Without it | 166 | +9.8 | -2.0 |
| With insider buying (since 2012) | 22 | +13.8 | -3.4 |
| Without it | 223 | +7.4 | -1.8 |

- **Guidance** counted as good if the company raised its forecast, or expected next quarter's
  sales to grow at least as fast as this quarter's. Those trades did worse in all three periods,
  though the gap could be chance.
- **Guidance on every earnings jump** added about 2.5 points per trade over three months, but that
  only lifted the average to 0.7 points ahead of SPY. The median trade was still 0.6 behind.
- **Insider buying as a filter** gave 22 trades where 60 was the minimum set beforehand, so its
  good average proves nothing.
- **Insider buying on its own**, three or more insiders within 30 days, gave +0.4 points on average
  over 1,293 trades and a median of -0.9.

## How the picks are run

Three ways of running the same picks were tested on six sets of US picks, with the rules and pass
marks fixed first. Keeping idle money in the index passed (see
[Not failed, not proven](#not-failed-not-proven)); these two failed. Costs were 0.1% per side plus
order fees on a small account, with idle money in the world index. Each figure is the middle of
300 runs that each skip a random 30% of signals.

### More, smaller positions

Points per year ahead of the world index, on the earnings signal (`earnings_momentum`):

| Positions | 2011–18 | 2019–22 | 2023–26 | Of the 10 best trades, caught |
| --- | --- | --- | --- | --- |
| 5 | +6.8 | +15.2 | +22.9 | 48% |
| 10 | +2.6 | +9.5 | +13.4 | 60% |
| 15 | +1.3 | +5.4 | +8.2 | 64% |
| 20 | +0.7 | +3.3 | +3.8 | 64% |

- This signal is rare, so ten positions leave most of the money idle, and a big winner counts for
  half as much. Ten also lost to five without any fees.
- These years had already been used to find the signal, so its lead is flattered. A smaller stake
  in a flattered signal looks worse than it should.
- Random stocks in an uptrend showed no real difference between 5 and 10 positions after fees
  (+0.2 points a year). The worst fall was about 3 points smaller.
- Faster sales plus a new high did better with ten positions (+2.7 points a year), but still
  trailed the world index.

### No new buys while SPY is in a downtrend

Rule: skip every buy while SPY's last weekly close is below a falling 30-week average. That was the
case on 12% of days since 2011. Effect of the rule in points per year, with 5 positions:

| Picks | 2011–18 | 2019–22 | 2023–26 | Whole span |
| --- | --- | --- | --- | --- |
| Earnings jump + faster sales | 0.0 | +1.2 | -8.5 | -1.6 |
| Faster sales + new high | +1.0 | +12.4 | +10.2 | +6.0 |
| Earnings jump alone | -0.9 | -6.1 | +0.8 | -2.5 |
| New 52-week high | -0.6 | +2.0 | -3.1 | 0.0 |
| Random stocks in an uptrend | +0.8 | -0.5 | -4.9 | -0.3 |
| Followed accounts' picks (from March 2022) | | | +1.1 | +0.8 |

- It had to help the earnings signal and at least four of the six sets, or cut the worst fall by 5
  points at little cost. It did neither: the worst fall changed by between -4 and +4 points.
- It is not proven harmful either. Blocked picks from the followed accounts trailed the world index
  by 7.6 points on average, but that is 51 trades from two downtrends.
- On 25,050 random uptrend picks, the blocked ones trailed the average stock by 2.1 points over 60
  days, but the world index by only 0.4.

## Ideas from portfolio optimization papers

Six ideas from papers published up to 2026, with the rules and pass marks fixed first. The first four
rows had to beat the world index by 2 points a year, by 1 both before and after 2013, and trail it in at
most 20% of three-year periods. Returns are in US dollars after trading costs. Borrowing costs 1.4% a
year above Treasury bills.

| Points per year against the world index | Full period | Up to 2012 | Since 2013 | Three-year periods behind |
| --- | --- | --- | --- | --- |
| Exposure by volatility, 0 to 1.5x (1990–2026) | -0.4 | +0.3 | -1.6 | 45% |
| World index at 1.25x / 1.55x (1990–2026) | +0.7 / +1.3 | +0.1 / -0.1 | +1.8 / +3.9 | 23% / 24% |
| Half-yearly country momentum (1996–2026) | -0.1 | +2.0 | -2.6 | 64% |
| Stocks, bonds and gold at 2x (2006–2025) | +8.8 | +17.0 | +4.4 | 22% |

- **Exposure by volatility** holds more of the index after a calm month and less after a wild one. It cut
  the worst fall from 57% to 44%. On US data since 1926 it led by 0.6 points, the same as a fixed
  loan of the same average size.
- **Half-yearly country momentum**
  ([Estrada, 2025](https://blog.iese.edu/jestrada/files/2025/10/LMMS.pdf)) buys the better half of the
  developed countries every June and December. The paper found +2.75 points before costs on indexes
  since 1970. Real country ETFs did not repeat it, for any start month.
- **Stocks, bonds and gold**
  ([Devanathan, Tzikas and Boyd, 2026](https://arxiv.org/pdf/2609.07946)) picks the monthly mix of SPY,
  AGG and GLD with the best trend at 7% volatility. This is the paper's simpler version, run at 2x.
  - It trailed the world index by up to 40% over three years, to July 2023.
  - The 11-day risk window was chosen partly on performance. With 21 to 126 days, the lead since 2013
    is 0.7 to 2.4 points instead of 4.4.
  - A fixed 50/30/20 mix at 1.8x led by 4.6 points since 2006, so much of the gain came from gold and
    bonds. Since 1971 that mix beat US stocks by only 1.0, with 52% of three-year periods behind.
  - Without borrowing it has trailed by 1.7 points a year since 2013.
- **Optimized weights** on 48 US industries since 1974 had to beat the US market by 1 point in each of three
  periods. Equal weights, inverse volatility, minimum variance and risk parity trailed it by 2.1 to 3.8
  points a year since 2013.
- **Maximum Sharpe ratio on the last year** did meet that mark (+7.9, +1.6 and +5.1). It is
  concentrated industry momentum: with 0.3% costs per side the middle period drops to zero. On funds
  that could be bought since 2000, it made +0.2 points against SPY with 9 sector funds and -1.7 with 24
  sector and industry funds.
- **Sizing picks by volatility** gives calmer stocks more money. On random sets of four S&P 500 stocks held for
  a year, 2006–2026, the worst 5% of years improved by only 1.2 points. The test used today's
  index members, because the history of changes was unavailable. That favours volatile stocks, so
  the 0.7-point cost may be overstated.

## Not failed, not proven

Don't read these as failures, or as recommendations.

- **Earnings jump + faster sales** (`earnings_momentum`) is the best lead so far and is being
  paper-traded. It led in all three periods, but without its 10 best of 257 trades the lead is
  about zero.
- **The other paper strategies** in `PAPER_STRATEGIES` (`app/services/advisor.py`) are still
  collecting trades. `insider_cluster` is close to the insider test above, which found almost
  nothing, but its rules differ: it also needs the stock above its 200-day average.
- **Idle pick money in the world index instead of cash** passed its test. With at most two picks and
  the same trades, it added 4 to 6.5 points a year on the pick money across the six sets. It is not
  a signal: it earns the index return on money that would otherwise earn nothing, and it falls with
  the index too. If the money is nearly always in picks, the extra orders can cancel the gain.
- **Signa's options flow, dark pool, news and AI votes** have no history to test. The Signa
  recorder saves its scans and options flow for a test around March 2027.

## Lessons

1. **Test a winner on years it has not seen, including before 2022.** Momentum picks failed here.
2. **Write the rules and the pass mark down first.** With enough variants, something always looks good.
3. **Look at the median trade, and at the result without the best few trades.**
4. **Never build the stock list from today's data.** A first Signa test looked great only because
   its stocks came from Signa's current scan.
5. **Charge realistic costs.** They sank swing trading and alpha002.
6. **A few months is one market.** The 2026 selloff alone pointed to wrong conclusions about
   accounts and sell rules.
7. **Missing data flatters results.** Prices for delisted companies are incomplete, mostly before
   2024 in the all-US data, so old results look better than they were.
8. **Retest an index result on funds that can be bought.** Country momentum and maximum-Sharpe
   industries both lost their lead there.
9. **Compare a signal with its random twin.** Move the same signals to random later dates on the same
   stock (`app/services/random_twin.py`, shown on /advisor). Earlier dates include the move that set
   the signal off, which fakes a score. Check it on made-up prices, where every rule should score
   zero. Then check the money too: a real edge per trade can still lose to the current rule.

## Adding an entry

When a test fails, add a row to the summary and a short section or bullet with: the rule, the
period and data, the result against SPY or the world index after costs, and why it failed. If a
listed idea is tried again, update its entry instead of adding a second one. This repository is
public, so leave out personal holdings, account values and trades.
