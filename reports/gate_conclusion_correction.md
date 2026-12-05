# Gate conclusion correction

This note corrects the wording of the STOP conclusion in three Stage 8 reports. It does not change any result, sample, price, cost, hit rate, interval or report id.

The old code used one fixed STOP sentence whenever either gate condition was true. That sentence claimed both conditions were true. The condition test was correct, so every STOP decision was correct. The wording was wrong for two reports.

| Report | Wilson interval | Baseline | Interval contains baseline | Net edge | Correct reason |
|---|---|---:|---|---:|---|
| `backtest_stage1.json` | 0.094531 to 0.905469 | 0.500000 | Yes | -1.343626% | Interval contains baseline and net edge is negative |
| `backtest_stage1_extension.json` | 0.171670 to 0.435672 | 0.571429 | No | -1.527676% | Net edge is negative |
| `backtest_stage1_earlier.json` | 0.252338 to 0.394033 | 0.533742 | No | -1.539880% | Net edge is negative |

The original two-pair result still has both reasons. The extension and earlier results are worse than their baselines, but their Wilson intervals sit below the baseline rather than containing it. They stop because net edge is negative.

`src/app/backtest.py` now builds the conclusion from the conditions that are actually true. A test checks all four combinations. Future reports will state the correct reason. The three existing reports are left unchanged so their content-addressed report ids stay valid.
