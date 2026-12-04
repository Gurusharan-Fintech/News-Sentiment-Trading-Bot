# Stage 8 stage one: daily-resolution backtest

Report id: `57388a269cae9ded16be51564b823685b0f2167e946a6cab03d1b84884562bfc`

Question: does a stored news cluster on day D predict the sign of the D+1 index move?

- Sample size: 2
- Hits: 1
- Hit rate: 0.500000
- Wilson 95 percent interval: 0.094531 to 0.905469
- Majority-class baseline: 0.500000
- Gross edge: 0.056374 percent
- Modelled cost: 1.400000 percent
- Net edge: -1.343626 percent
- Cost share of gross edge: 24.834143

STOP. The Wilson interval includes the majority-class baseline and net edge is negative. No intraday data purchase and no Stage 9 work.

Costs are a daily proxy, not an intraday fill. No option price or broker fill is simulated.
SENSEX has no performance claim in this report.

## Rows

- nifty 2026-12-02 to 2026-12-03 driver=P:4295872420|NONE predicted=1 actual=-1 hit=0 move=-0.083755 percent
- nifty 2026-12-03 to 2026-12-04 driver=P:4295872671|NONE predicted=1 actual=1 hit=1 move=0.196503 percent
