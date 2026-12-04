# Stage 8 stage one: daily-resolution backtest

Report id: `78989b3aa5ea179a08280d40090cf53df1d28cbe2ae250eb173f88008f864bc3`

Question: does a stored news cluster on day D predict the sign of the D+1 index move?

- Sample size: 42
- Hits: 12
- Hit rate: 0.285714
- Wilson 95 percent interval: 0.171670 to 0.435672
- Majority-class baseline: 0.571429
- Gross edge: 0.058038 percent
- Modelled cost: 1.585714 percent
- Net edge: -1.527676 percent
- Cost share of gross edge: 27.321996

STOP. The Wilson interval includes the majority-class baseline and net edge is negative. No intraday data purchase and no Stage 9 work.

Costs are a daily proxy, not an intraday fill. No option price or broker fill is simulated.
SENSEX has no performance claim in this report.

## Rows

- nifty 2026-09-02 to 2026-09-03 driver=P:5000000025|NONE predicted=1 actual=-1 hit=0 move=-0.171444 percent
- nifty 2026-09-07 to 2026-09-08 driver=P:4295872696|NONE predicted=-1 actual=-1 hit=1 move=-0.605783 percent
- nifty 2026-09-08 to 2026-09-09 driver=P:4295872696|NONE predicted=-1 actual=-1 hit=1 move=-0.861431 percent
- nifty 2026-09-09 to 2026-09-10 driver=P:4295872565|NONE predicted=0 actual=1 hit=0 move=0.197597 percent
- nifty 2026-09-10 to 2026-09-11 driver=P:4295872929|NONE predicted=-1 actual=-1 hit=1 move=-0.339470 percent
- nifty 2026-09-23 to 2026-09-24 driver=P:4295872565|NONE predicted=1 actual=-1 hit=0 move=-1.636471 percent
- nifty 2026-09-29 to 2026-09-30 driver=P:4295873383|NONE predicted=0 actual=-1 hit=0 move=-0.421505 percent
- nifty 2026-09-30 to 2026-10-01 driver=P:4295873131|NONE predicted=0 actual=-1 hit=0 move=-0.877525 percent
- banknifty 2026-09-30 to 2026-10-01 driver=P:4295873131|NONE predicted=0 actual=-1 hit=0 move=-0.333681 percent
- finnifty 2026-09-30 to 2026-10-01 driver=P:4295873131|NONE predicted=0 actual=-1 hit=0 move=-0.378912 percent
- nifty 2026-10-07 to 2026-10-08 driver=P:4295872683|NONE predicted=1 actual=-1 hit=0 move=-1.642477 percent
- nifty 2026-10-13 to 2026-10-14 driver=P:4295873600|NONE predicted=1 actual=-1 hit=0 move=-0.436802 percent
- nifty 2026-10-14 to 2026-10-15 driver=P:4295872565|NONE predicted=-1 actual=1 hit=0 move=1.656080 percent
- nifty 2026-10-15 to 2026-10-16 driver=P:4295873232|NONE predicted=1 actual=1 hit=1 move=0.647031 percent
- banknifty 2026-10-15 to 2026-10-16 driver=P:4295873232|NONE predicted=1 actual=1 hit=1 move=0.060025 percent
- finnifty 2026-10-15 to 2026-10-16 driver=P:4295873232|NONE predicted=1 actual=1 hit=1 move=0.090285 percent
- nifty 2026-10-21 to 2026-10-22 driver=P:4295872979|NONE predicted=1 actual=-1 hit=0 move=-0.542274 percent
- nifty 2026-10-22 to 2026-10-23 driver=P:4295872979|NONE predicted=1 actual=-1 hit=0 move=-0.386334 percent
- nifty 2026-10-27 to 2026-10-28 driver=P:4295873151|NONE predicted=1 actual=-1 hit=0 move=-0.223739 percent
- nifty 2026-10-28 to 2026-10-29 driver=P:4295872979|NONE predicted=1 actual=1 hit=1 move=1.048071 percent
- finnifty 2026-10-28 to 2026-10-29 driver=P:5000057319|NONE predicted=1 actual=1 hit=1 move=1.172484 percent
- nifty 2026-10-29 to 2026-10-30 driver=P:4295872979|NONE predicted=1 actual=1 hit=1 move=0.507265 percent
- finnifty 2026-10-29 to 2026-10-30 driver=P:5000065333|NONE predicted=-1 actual=1 hit=0 move=0.030966 percent
- nifty 2026-11-03 to 2026-11-04 driver=P:4295872868|NONE predicted=0 actual=1 hit=0 move=0.628915 percent
- nifty 2026-11-04 to 2026-11-05 driver=P:4295872420|NONE predicted=0 actual=1 hit=0 move=2.403946 percent
- nifty 2026-11-05 to 2026-11-06 driver=P:4298008022|NONE predicted=1 actual=1 hit=1 move=2.012300 percent
- finnifty 2026-11-05 to 2026-11-06 driver=P:4298008022|NONE predicted=1 actual=1 hit=1 move=2.569505 percent
- nifty 2026-11-11 to 2026-11-12 driver=P:4295872682|NONE predicted=0 actual=1 hit=0 move=0.175410 percent
- finnifty 2026-11-11 to 2026-11-12 driver=P:4295873624|NONE predicted=0 actual=1 hit=0 move=1.423361 percent
- nifty 2026-11-12 to 2026-11-13 driver=P:4295872565|NONE predicted=0 actual=-1 hit=0 move=-0.612862 percent
- banknifty 2026-11-12 to 2026-11-13 driver=P:4295873396|NONE predicted=0 actual=-1 hit=0 move=-0.787405 percent
- finnifty 2026-11-12 to 2026-11-13 driver=P:4295872608|NONE predicted=0 actual=-1 hit=0 move=-0.718712 percent
- nifty 2026-11-16 to 2026-11-17 driver=P:4295872696|NONE predicted=0 actual=1 hit=0 move=0.380766 percent
- nifty 2026-11-17 to 2026-11-18 driver=P:4295872420|NONE predicted=0 actual=-1 hit=0 move=-0.628067 percent
- banknifty 2026-11-17 to 2026-11-18 driver=P:4295873232|NONE predicted=0 actual=-1 hit=0 move=-0.376727 percent
- finnifty 2026-11-17 to 2026-11-18 driver=P:4295873232|NONE predicted=0 actual=-1 hit=0 move=-0.719099 percent
- nifty 2026-11-25 to 2026-11-26 driver=P:4295872979|NONE predicted=0 actual=1 hit=0 move=0.252718 percent
- nifty 2026-11-26 to 2026-11-27 driver=P:5000846144|NONE predicted=0 actual=-1 hit=0 move=-1.071297 percent
- banknifty 2026-11-26 to 2026-11-27 driver=P:4295872752|NONE predicted=0 actual=-1 hit=0 move=-0.778150 percent
- nifty 2026-12-01 to 2026-12-02 driver=P:4295872706|NONE predicted=1 actual=-1 hit=0 move=-0.862194 percent
- nifty 2026-12-02 to 2026-12-03 driver=P:4295872420|NONE predicted=1 actual=-1 hit=0 move=-0.083755 percent
- nifty 2026-12-03 to 2026-12-04 driver=P:4295872671|NONE predicted=1 actual=1 hit=1 move=0.196503 percent
