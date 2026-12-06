# Agent Architecture

How the specified 22-agent structure runs, and what has to be true for it to work and be backtestable.

3 December 2026. Design only. No code.

---

## V2 active contract

The active research branch is sentiment-only V2. It has exactly four active
agents:

| Agent | Job |
|---|---|
| NIFTY sentiment agent | Score routed Reuters news for NIFTY with a local deterministic analyzer |
| BANKNIFTY sentiment agent | Score routed Reuters news for BANKNIFTY with a local deterministic analyzer |
| FINNIFTY sentiment agent | Score routed Reuters news for FINNIFTY with a local deterministic analyzer |
| Main verification and execution agent | Verify schema, source, exact PermID routing, UTC bounds, dedupe and confidence; write the dry-run execution record if the rule passes |

V2 uses news sentiment alone. It has no fundamental analysis, no risk analysis
agent, no RSI, no option-chain enrichment, no event-code inference, no central
collapse agent and no portfolio clearance agent. Mechanical capital and
stop-loss limits remain hard constants in the executor; they are not a
risk-analysis agent. No LLM provider, broker API, live trading or intraday data
purchase is part of this contract.

SENSEX is removed from the active project. There is no SENSEX sentiment agent,
shadow agent, route, runtime path, test target, report target, prompt target or
future work. Historical SENSEX reports, commits and evidence stay immutable for
audit.

The 22-agent contract below sections 1 to 13 is historical reference only. It
is not the active V2 contract and must not be used as a build prompt for V2.

---

## 1. The structure as specified

One Central Main Agent, four index groups of five, one Place Trade Agent. Twenty-two logical agents.

| # | Agent | Scope | Count |
|---|---|---|---|
| 0 | Central Main Agent | System and portfolio oversight | 1 |
| 1 | Sentiment Agent | One per index | 4 |
| 2 | Risk Analysis Agent | One per index | 4 |
| 3 | Decision Agent | One per index | 4 |
| 4 | Position Calculation Agent | One per index | 4 |
| 5 | Main Index Agent | One per index | 4 |
| 6 | Place Trade Agent | All indices | 1 |

Authority chain, as specified: an index Main Agent approves, central risk controls must also be satisfied, and only then may the Place Trade Agent submit an order.

That chain is sound and I am not proposing to change it. What follows is how to make it real rather than nominal.

---

## 2. How it runs

One Python process. Twenty-two objects. One event bus. SQLite as the durable record.

Not twenty-two processes. They share one news feed, one broker session, one risk book and one database. Separate processes would buy crash isolation we do not want, because a crashed NIFTY Sentiment Agent must not leave the NIFTY Main Index Agent approving trades blind. It would cost twenty-two token refreshes and twenty-two log streams on a laptop.

What "agent" buys is a contract. Each one is a class with a typed input and a typed output, no hidden state except where the design says state belongs. That makes each one testable in isolation and replayable in a backtest, which is the only reason the word is worth using.

**The system is event-driven, not continuously thinking.** Agents wake on an event: a new news batch, a cluster reaching threshold, a fill, a timer. They do not run on a loop burning tokens. A quiet hour costs nothing.

---

## 3. Which agents think, and which compute

This is the decision that determines whether the design is affordable, fast, and backtestable. It is also where most multi-agent systems fail.

| Agent | Implementation | Justification |
|---|---|---|
| Sentiment | **LLM, one call per story** | The only genuine language task in the system. Direction is not present in the QCodes. Nothing else can do it. |
| Risk Analysis | **Deterministic rules, plus one optional LLM critique per candidate cluster** | "Assess the risks" as a prompt produces fluent, plausible noise that either always approves or blocks at random. Enumerated failure conditions do not. |
| Decision | **Deterministic thresholds** | A threshold is a number. Asking a model whether a number is large enough is a way of hiding the number. |
| Position Calculation | **Arithmetic** | Contract selection is a filter over a chain. Sizing is division. There is no judgment to delegate. |
| Main Index Agent | **Stateful policy** | Holds the book, the daily budget, the regime view. Its job is context, and context is state, not reasoning. |
| Central Main Agent | **Stateful policy** | Portfolio limits, cross-index collapse, performance ledger. Same reasoning. |
| Place Trade Agent | **I/O state machine** | Broker adapter. Idempotent, reconciling, no opinions. |

The consequence is a system with roughly **300 to 320 model calls per trading day**, not 22 agents times every event. At small-model pricing that is pennies a day, and more importantly it is fast enough to run inside the latency budget and reproducible enough to backtest.

If every one of the 22 agents called a model, the daily cost would rise by an order of magnitude, the pipeline would take minutes instead of seconds, and the backtest would become impossible to reproduce. That trade is not worth making for the appearance of intelligence.

### Why the Risk Analysis Agent must be mechanical

The specified role is to "challenge reliability, identify conflicting information and assess the risks". Written as a prompt, that produces a paragraph. Written as a checklist, it produces a verdict.

The checklist, each item a boolean with a reason code:

| Check | Fails when |
|---|---|
| Conflicting codes | Two stories on the same entity carry opposite direction inside the window |
| Novelty | More than half the cluster's weight comes from duplicate or follow-up stories |
| Metadata integrity | Any contributing story lacks resolved `subject_codes` |
| Source quality | Weighted source score falls below threshold, meaning aggregator content dominates |
| Regime conflict | Blackout window, VIX band, or gap-open condition |
| Correlation conflict | Another index group already holds a position on the same `driver_key` |
| Signal decay | Weighted centroid of evidence older than the configured age |
| Liquidity preview | The intended strike would fail the spread filter at current quotes |

Verdict is `pass`, `flag` or `block`. `block` is a veto the Decision Agent cannot override. `flag` passes with reduced size.

That is a real second opinion. A model asked to "assess risk" is a third opinion that agrees with whoever spoke last.

The optional LLM critique exists for one narrow purpose: when the mechanical checks all pass but the cluster looks strange, a model can write a short paragraph for the log explaining what it thinks is odd. It **cannot approve or block**. It is a narrator, not a gatekeeper. Cap it at twenty calls a day.

---

## 4. Message contracts

Every hop is a typed object, stored before it is consumed. This is what makes the system explainable and replayable.

```
StorySentiment          Sentiment Agent
  story_id, index, direction, confidence, weight, source_type,
  novelty, event_code, entity_permids, model_version, created_at

ClusterSignal           Sentiment Agent, aggregated
  index, driver_key, purity, intensity, breadth,
  supporting_story_ids[], centroid_age_s, created_at

RiskAssessment          Risk Analysis Agent
  cluster_id, verdict (pass|flag|block), checks[], reason_codes[],
  size_multiplier, created_at

OpportunityDecision     Decision Agent
  cluster_id, proceed (bool), conviction, gates_passed[], gates_failed[],
  technical_context {rsi, vwap, atr}, created_at

TradeProposal           Position Calculation Agent
  cluster_id, index, instrument, expiry, strike, option_type,
  delta_target, lots, premium_outlay, stop_level, target_level,
  time_stop_min, expected_slippage, created_at

IndexDecision           Main Index Agent
  proposal_id, verdict (approve|reject|modify), final_size,
  reason_codes[], book_context, created_at

PortfolioClearance      Central Main Agent
  decision_id, cleared (bool), resize_factor, collapse_with[],
  portfolio_context, created_at

ExecutionReport         Place Trade Agent
  client_order_id, broker_order_id, state, filled_qty, avg_price,
  slippage, created_at
```

`driver_key` appears in four of them. It is the thread that lets the Central Main Agent notice that three groups are proposing the same trade.

---

## 5. The pipeline, measured

Per index, worst case, with a candidate cluster already formed:

| Hop | Agent | Budget |
|---|---|---|
| 0 | Sentiment, per story, cached | 200 to 800 ms |
| 1 | Cluster aggregation | under 5 ms |
| 2 | Risk Analysis, mechanical | under 10 ms |
| 3 | Decision, thresholds and technicals | 20 to 60 ms |
| 4 | Position Calculation, chain lookup and arithmetic | 100 to 300 ms |
| 5 | Main Index Agent | under 10 ms |
| 6 | Central Main Agent, portfolio clearance | under 10 ms |
| 7 | Place Trade Agent, order round trip | 100 to 400 ms |

End to end, under one second once a cluster exists. The four groups run concurrently and do not contend, because the expensive step is per story and already done.

Compare with the news pipeline, which is where the real latency lives: 20 second poll plus up to 2 minutes of metadata enrichment. The agent layer is noise against that.

**This is only true because section 3 held.** If Risk and Decision each called a model, hops 2 and 3 become 2 to 5 seconds each, the pipeline becomes 10 to 25 seconds, and the system starts making decisions on prices that have moved. The design's speed is a direct consequence of where the model is allowed to sit.

---

## 6. Authority, veto and override

| Actor | Can approve | Can veto | Can resize | Can collapse |
|---|---|---|---|---|
| Sentiment Agent | proposes only | no | no | no |
| Risk Analysis Agent | no | **yes, hard** | yes, down only | no |
| Decision Agent | yes, to proposal stage | yes | no | no |
| Position Calculation | no | yes, if no contract qualifies | yes, within limits | no |
| Main Index Agent | **yes, required** | yes | yes | no |
| Central Main Agent | no | **yes, required** | yes, down only | **yes** |
| Place Trade Agent | no | yes, on failed pre-trade checks | no | no |

Three rules that follow, and one that corrects the brief.

**Nothing resizes upward.** Risk, central, and the index agent can only reduce size. A pipeline where any stage can increase exposure is a pipeline that can be talked into a position.

**Central clearance is a gate, not an advisory.** As specified, no trade reaches the Place Trade Agent without both approvals. I am keeping that.

**But central must be able to collapse, not only veto.** As written, if three groups propose the same driver, central can approve all three or reject some. Neither is right. The correct action is to merge them into one position at single-trade size and pick the best instrument. Veto is the wrong tool for correlated proposals, and without collapse the four-agent structure multiplies exposure on exactly the days it matters most.

---

## 7. Exits are not decisions

The brief gives the Place Trade Agent responsibility for "managing approved exits". That is correct and I want to strengthen it.

A stop loss is not a proposal. It is an obligation created at entry. If a stop has to travel back through Risk, Decision, Position Calculation, Main Index and Central before it executes, it will execute late by however long that takes, and the latency will be worst exactly when the market is moving fastest.

So:

- **Entries** follow the full chain. Every hop, every approval.
- **Exits** are executed by the Place Trade Agent directly, against the levels recorded in the approved `TradeProposal`, with no further approval.
- Exit events are reported upward after the fact, to the index Main Agent and to central, for the book and the ledger.

The levels were approved once, at entry. Re-approving them under stress is how a stop becomes a hope.

A protective stop is also placed at the broker immediately after every fill, so protection survives the death of the process. That rule stands from the earlier design and matters more here, because a longer chain has more places to fail.

---

## 8. Failure semantics

Every hop fails closed. The pipeline is a chain of ANDs.

| Failure | Behaviour |
|---|---|
| Sentiment model error | Story skipped, logged. No signal from it. |
| Cluster below threshold | No proposal. Normal. |
| Risk verdict `block` | Pipeline ends. Reason logged. |
| Decision gate fails | Pipeline ends. |
| No contract passes filters | Pipeline ends. Never make liquidity. |
| Main Index rejects | Pipeline ends. |
| Central does not clear | Pipeline ends. |
| Place Trade pre-trade check fails | No order. Alert. |
| Any unhandled exception | No new entries for the day. Manage exits. |

The default state of the whole system is `NO_TRADE`. A day where twenty-two agents produce one trade and nineteen rejections is a successful day, and the log must read that way rather than as a failure.

---

## 9. Making it backtestable

This is the part that decides whether the structure survives contact with evidence. A twenty-two agent system with a model in the middle is not backtestable unless determinism is engineered in deliberately.

**Rule one: every agent output is cached by content.**

```
cache_key = sha256(prompt_version + model_id + canonical_json(inputs))
```

Store the key, the input, the output, the model id, the latency and the timestamp. On replay, a cache hit returns the stored output and never calls the model.

**Rule two: backtest is replay, not re-run.** The backtest walks historical news through the same pipeline with the model replaced by the cache. If a story was never seen live, it is classified once and the result is frozen. Re-running the same backtest twice must produce byte-identical output. If it does not, that is a defect, not a quirk.

**Rule three: the model is pinned.** `model_version` goes into every `StorySentiment` row. A backtest run with today's model says nothing about a live run with next quarter's model. Any model change is a new backtest, not a tweak.

**Rule four: agent logic is versioned separately from model behaviour.** `config_hash` covers thresholds and weights. `model_version` covers language. A bad trade must be attributable to one or the other, never to "the system".

**Rule five: the pipeline must be runnable with a synthetic signal.** A stub Sentiment Agent that emits a fixed sequence lets you test Risk, Decision, Position and execution end to end without touching a model. That is how the plumbing gets validated before the strategy is even discussed.

Without these five, backtesting this architecture is impossible in principle, not merely difficult, because the system would produce different answers to the same question.

---

## 10. What does not work as specified

Stated plainly, with the fix attached. None of these is a reason to abandon the structure.

**1. Risk Analysis and Decision will collapse into theatre unless Risk is mechanical.** Two consecutive agents asked to judge the same thing will agree, because there is no information between them. The fix is section 3: Risk enumerates failure conditions, Decision applies thresholds. Different jobs, different outputs, no overlap.

**2. Fundamentals can be sourced from LSEG, but only through resolved RICs.** The earlier negative was caused by guessed RICs. `HDFCBANK.NS`, `ICICIBANK.NS` and `RELIANCE.NS` are wrong; `SBIN.NS` silently resolves to an ETF. `discovery.search` resolves the correct mnemonics, and `TR.PE`, `TR.NetIncome`, `TR.FreeFloat` and other fundamentals then return live values. See `rules.md` 3.7 and 3.10. The static context pack idea was proposed as a workaround for a failed lookup and is withdrawn. The accepted decision is live fundamentals through corrected RIC syntax.

**3. Twenty-two agents each calling a model would be unaffordable, slow and unbacktestable.** Covered in section 3. The fix is one model call per story and none elsewhere.

**4. Central can only veto as specified, and needs to collapse.** Covered in section 6.

**5. Exits cannot travel the chain.** Covered in section 7.

**6. The four groups are not independent.** Correlations run 0.87 to 0.99, and BANKNIFTY sits inside FINNIFTY which sits largely inside NIFTY. Independence is a property of the code structure, not of the risk. The fix is central collapse plus a cluster cap, and it is why `driver_key` exists in the contracts.

**7. The RSI confirmation has no assigned home in the brief.** It belongs in the Decision Agent as a gate, with the veto-only rule from the earlier design: block a long above RSI 78 with price extended over VWAP, block a short below 22, never set direction, never override a top-decile signal.

**8. "Monitors agent performance" is the most valuable under-specified item.** Central should keep a per-agent ledger: proposals, approvals, rejections, realised outcome, veto rate, latency. After a month this tells you which agent is adding value and which is decoration. Build the ledger from day one, because it cannot be reconstructed later.

---

## 11. How this changes the earlier design

| Earlier | Now |
|---|---|
| Five agents: four index, one central | Twenty-two agents: four groups of five, plus central and place trade |
| Central did suppression and selection | Central does clearance, collapse and resize, and keeps a performance ledger |
| Execution was a component | Execution is a named agent with a defined contract and exit authority |
| Risk lived inside the central decision | Risk is a per-index agent with a hard veto, and it is mechanical |
| Position sizing lived in execution | Position sizing is its own agent, upstream of approval, so the index agent approves a complete trade rather than a direction |

The last row is the real improvement in your structure over mine. Approving a fully specified trade, with contract, size, stop and target already attached, is a better decision point than approving a direction and hoping the execution layer sizes it sensibly. That is worth the extra agents.

---

## 12. Decisions recorded

Settled on 3 December 2026.

| Decision | Status |
|---|---|
| One model call per story, deterministic everywhere else | **Accepted** |
| Central may collapse correlated proposals into one position, not only veto | **Accepted** |
| Exits bypass the approval chain and execute directly | **Accepted.** "Set stop loss is set stop loss, no matter what happens it must trigger." |
| Live fundamentals per constituent instead of a static context pack | **Accepted, and better than proposed.** LSEG supplies them via the corrected RIC syntax. See `LSEG-SYNTAX.md`. |
| Backtest by deterministic replay with content-addressed caching | **Accepted** |
| Broker | **Open.** MegaBull key rejected, Dhan sandbox documented and ready |

The collapse decision is the one that changes behaviour most, so it is spelled out here.

Central does not merely reject two of three correlated proposals. It merges them. The mechanics:

1. Group incoming `IndexDecision` rows by `driver_key`.
2. If two or more share a sign, they are one bet. Pick the instrument with the best combination of liquidity and signal sensitivity, discard the rest.
3. Size the survivor at **single-trade size**, not the sum. Three correlated approvals do not become three units of risk.
4. Record the collapsed proposals with reason code `COLLAPSED_INTO:<decision_id>` so the ledger shows what was suppressed and why.
5. If the survivors disagree in sign on the same driver, that is a genuine conflict. Reject all of them. A driver that pushes two indices in opposite directions is not understood well enough to trade.

Point 5 matters and is easy to miss. Collapse assumes agreement. Disagreement on one driver is a signal quality problem, not an opportunity to pick a side.

---

## 13. What I still need

1. **The broker.** MegaBull is blocked pending documentation. Dhan sandbox is ready and documented.
2. **Confirmation that the three active groups are acceptable for the first forward test**, on the 15,00,000 sizing basis recorded in `PROJECT_STATE.md`. SENSEX remains shadow. This is not live-trading approval.
