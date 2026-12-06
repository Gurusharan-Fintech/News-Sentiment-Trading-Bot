# V2 stored-news evaluation

Report id: `7ea0fe8a6b780b063677b36158ad7db1d5e9bd1ead00ebe79808be47538b66ae`

Question: does the V2 sentiment score on day D predict the sign of the D+1 index move?

- Sample size: 1
- Hits: 0
- Hit rate: 0.000000
- Wilson 95 percent interval: 0.000000 to 0.793451
- Majority-class baseline: 1.000000
- Gross edge: -1.165038 percent
- Modelled cost: 1.400000 percent
- Net edge: -2.565038 percent
- Cost share of gross edge: None
- Latency p50: 0.011 ms
- Latency p95: 0.042 ms

STOP. the Wilson interval does not lie wholly above the majority-class baseline and net edge is negative. No dashboard, forward test or trading discussion follows.

Costs are a daily proxy, not an intraday fill. Only the three active indices are scored.

## Rejections by reason

- NO_ROUTED_STORIES: 146
- RULE_NOT_PASSED: 146

## Scored rows

- nifty 2024-09-05 to 2024-09-06 predicted=1 actual=-1 hit=0 move=-1.165038 percent
