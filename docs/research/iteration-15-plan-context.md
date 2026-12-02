# Iteration 15 — Agent-runnable deterministic workflow

**Historical context:** Detailed planning background; the concise plan and hash-bound approval record are authoritative.
**Plan date:** 2026-12-01.
**Baseline:** `14093cbfebe5786cb2cc058b9fc67497f9e648f1` (`main`, clean at planning).
**Product:** OpenEnergy Intelligence, clean-room and local-first.

## Amendment 1 — host-constrained receipt delivery

**Reason:** The accepted plan treated a local JSON write as part of agent completion. The Codex host used for the real run rejected the agent's file write even after a supported `workspace-write` run was requested. Do not bypass that host approval policy or substitute a supervisor-created file for agent persistence.

**Observed Iteration 15 evidence:** The scoped code candidate `b3d820f222ec18d100a7064475c4a8b35045a90c` passed 137 backend tests; the matched synthetic evaluator passed 12/12 cases, including 4/4 held-out cases, 36/36 paired API/MCP runs, stable digests, both malformed controls and zero MCP database calls. Codex completed workflow list, describe and run through the local MCP server and returned a structured receipt that exactly matched the independently verified supervisor copy. The attempt to save the receipt was rejected with `patch rejected: writing is blocked by read-only sandbox; rejected by user approval settings`. The agent did not author a saved receipt. The full checks, model route, receipt hashes and host rejection are recorded in [`iteration-15-evaluation.md`](../research/iteration-15-evaluation.md) and the ignored raw run transcript. The original full-task run used `gpt-5.6-luna` because direct ChatGPT-account access rejected `gpt-6-luna`. Follow-up verification confirms Subroute exposes `gpt-6-luna` through `http://127.0.0.1:4000/v1/models`, and its `/v1/responses` route returned `SUBROUTE_GPT_6_LUNA_OK` with model `gpt-6-luna`; this short model-route smoke does not retroactively change the model used for the full-task run.

**Amended acceptance:** The complete structured receipt in the agent's final response is the required task deliverable. Local persistence is attempted only when the host permits it and is reported as a separate capability result. If writes are blocked, the agent must say the file was not saved and include the complete receipt in its response. A supervisor-side copy can verify returned content but never counts as agent persistence. This amendment changes the previous plan's local-write acceptance; it does not claim persistence passed, and it still requires exact Advisor plan sign-off and separate final QA on one unchanged candidate revision.

## Decision

Build one first-class MCP execution path for an existing deterministic workflow, starting with `production-history-backtest`. The path must let an AI agent discover the contract, submit user-owned or synthetic data, and return independently checkable metrics and provenance as the completed task result without waiting for human approval. The agent may save that result locally only when its host permits writes; the returned structured result is the required deliverable, and blocked persistence must be reported plainly. Treat this as a bounded product trial, not a claim of vendor parity.

### Why this direction

The current repository has 16 deterministic calculation workflows, with strict schemas, examples, versioning, limitations and input/output digests. The workflow catalog is exposed over HTTP and the Workflow Lab, but `backend/app/mcp_server.py` exposes only `search_assets`, `inspect_asset`, and `export_shortlist`; the agent CLI currently screens assets only. The current workflow-run endpoint stores results in PostgreSQL as `pending_review`, and review is required before the run can be approved. This makes calculation capability available to a human/API caller but not yet a complete agent-facing task.

An MCP workflow is a narrow way to reuse code already present and test an end-to-end agent outcome. It does not close the largest commercial data gap. The five market references publicly advertise proprietary data, joined intelligence, forecasts, multi-product workflows, or commercial APIs. We cannot reproduce those data rights or establish product-wide parity from public descriptions. Instead, this iteration tests a defensible, narrower advantage: the agent can run an open, local, deterministic calculation on data it owns, preserve the exact recipe, and replay it without vendor credentials or a human approval gate.

## Product comparison and evidence boundary

The set below is five relevant product surfaces chosen for overlap with energy intelligence, asset/market analysis, and agent workflows. It is not a market-share ranking or a claim that these are objectively the five largest products. Vendor rows are public product claims reviewed 2026-12-01; no paid account, runtime, pricing, accuracy, or same-task vendor benchmark was available.

| Reference product | Publicly advertised capability (not independently tested) | OpenEnergy baseline and gap |
|---|---|---|
| Enverus PRISM / ONE | PRISM describes broad, proprietary energy data; ONE describes end-to-end agent workflows with traceable outputs and human review. | We have local asset screening and deterministic calculations, but no Enverus-scale proprietary data and no MCP workflow execution. A human review state currently gates workflow-run approval. |
| S&P Global Power Evaluator / Energy Delivery | Power Evaluator advertises valuation and scenario analysis through API/MCP and desktop channels; upstream products offer several data-delivery surfaces. | We have several deterministic valuation/scenario workflows and HTTP access, but no licensed S&P data, no callable MCP workflow, and no measured matched-task comparison. |
| Wood Mackenzie Lens Power & Renewables | Advertises connected power-market intelligence, regional forecasts, asset/geospatial coverage and renewable technology data. | Our power workflows are calculation prototypes on supplied inputs; broad regional market data and forecast coverage are absent. |
| Rystad Spektra | Advertises AskRystad, MCP/API and assistant integrations over proprietary energy data. | We have a local MCP adapter for asset search only. There is no workflow execution through MCP or comparable licensed dataset. |
| Yes Energy DataSignals | Advertises normalized, validated market data with continuous updates, history/vintages, API/cloud delivery and AI workflows. | We do not provide a comparable live power-market feed, vintage history, or licensed data pipeline. Our local deterministic calculations can test one bounded task but do not replace that coverage. |

Official product references: [Enverus PRISM](https://www.enverus.com/products/prism/), [Enverus ONE](https://www.enverus.com/products/ai/one/), [S&P Global Power Evaluator](https://www.spglobal.com/energy/en/products-solutions/power-evaluator), [S&P Energy Delivery](https://www.spglobal.com/energy/en/products-solutions/upstream-midstream-oil-gas/upstream-delivery), [Wood Mackenzie Lens](https://www.woodmac.com/lens/power-and-renewables/), [Rystad Spektra](https://www.rystadenergy.com/spektra), and [Yes Energy DataSignals](https://www.yesenergy.com/products/datasignals). These links substantiate advertised positioning only.

**Interpretation:** the strongest visible gap is not interface polish. It is the missing agent execution contract for calculations already implemented. The largest strategic gap remains lawful, timely, joined data and forecasts. Iteration 15 tests whether making one calculation agent-runnable yields a successful, auditable task. It does not establish that workflow execution matters more to target users than data coverage.

## Central claim, task and comparison

**Claim under test:** an agent with `production-history-backtest` available over MCP can complete the fixed forecast-check task with the same correct metrics as the direct API, return a replayable result receipt in its completion, and recover from malformed inputs without human handoff. The agent host may persist that receipt locally where its policy permits. The expected advantage is a simpler local agent path with transparent computation and no approval gate; this advantage is only supported if the experiment measures those outcomes.

### Caller and request

A small oil-and-gas analyst asks Codex to check a frozen synthetic monthly oil forecast against three months of actual production, report central forecast errors and observed low/high interval coverage, preserve source-reference strings, and explain what the calculation cannot establish.

### Invocation

The MCP contract should expose workflow catalog/description and execution tools (final tool names should follow the existing naming convention):

1. List available workflows and find `production-history-backtest`.
2. Read its strict input schema, output/unit contract, example, workflow and engine versions, and limitations.
3. Execute the checked-in example below.
4. Return the complete envelope in the agent's final task response. If the host permits file writes, also save it as JSON in the caller's chosen local workspace, for example `artifacts/production-history-backtest.json`. If the host blocks writes, state that it was not saved and include the complete envelope in the response. The envelope includes normalized input, output, source refs, versions and SHA-256 digests, and can be replayed by resubmitting the inputs to the same workflow version.

```json
{
  "workflow_id": "production-history-backtest",
  "inputs": {
    "series_name": "Synthetic producing well backtest",
    "product": "oil",
    "observations": [
      {"period":"2026-01","actual_volume":"1500","low_forecast_volume":"1400","central_forecast_volume":"1500","high_forecast_volume":"1600","actual_source_ref":"synthetic:actual-2026-01","forecast_source_ref":"synthetic:forecast-2026-01"},
      {"period":"2026-02","actual_volume":"1400","low_forecast_volume":"1300","central_forecast_volume":"1380","high_forecast_volume":"1450","actual_source_ref":"synthetic:actual-2026-02","forecast_source_ref":"synthetic:forecast-2026-02"},
      {"period":"2026-03","actual_volume":"1290","low_forecast_volume":"1200","central_forecast_volume":"1300","high_forecast_volume":"1400","actual_source_ref":"synthetic:actual-2026-03","forecast_source_ref":"synthetic:forecast-2026-03"}
    ]
  }
}
```

### Expected result

A structured result with the normalized input, output metrics, submitted unit basis, workflow and engine versions, method, limitations, preserved source refs, and canonical input/output SHA-256 digests. A separately implemented reference calculator must reproduce every metric from the input. The MCP path must return this complete usable result without human approval. Local file persistence is a separate host capability: attempt it only when permitted and report success or blockage accurately. No database mutation, external service call, vendor credential, or human handoff is part of this task.

For the example, central errors are `central_forecast_volume - actual_volume`: 0, -20, and +10. MAE is 10; RMSE is `sqrt(500/3)`; WAPE is `30/4190 × 100`; signed bias is `-10/4190 × 100`; MAPE is `(0 + 20/1400 + 10/1290)/3 × 100`; observed inclusive low/high coverage is 3/3. These are descriptive calculations for the supplied numbers. They do not prove source truth, forecast calibration, probability coverage, or economic value.

## Adversarial defense

**Strongest objection C-01:** Enverus, S&P, Wood Mackenzie, Rystad, and Yes Energy differentiate through proprietary, current, joined datasets, forecast products, and analyst workflows. Exposing an existing formula through MCP may be a thin wrapper that creates no user value; it may optimize a capability users do not consider their blocker. A synthetic example also cannot establish correctness on messy user data or compare performance with a commercial platform.

**Author response:** conceded in scope. Iteration 15 makes no claim about broad energy-intelligence parity, commercial replacement, or market outperformance. It tests only whether a fixed deterministic task can be completed correctly and repeatably by an agent through the local interface. The smallest discriminating evidence is a held-out matched run with direct API baseline, independent calculator, malformed controls, stable replay, and separately recorded target-user blocker interviews/pilot feedback. The first experiment can justify building more agent-executable workflows, but it cannot close C-01 about the value of the direction relative to better data coverage.

**Independent critic C-02 (Spot Advisor, 2026-12-01):** “MCP may only wrap the workflow API, which leaves runs pending_review and fails to remove the human handoff that motivates this direction.” The critic recommended same-model/same-data/same-revision comparison on 4 held-out cases plus 2 malformed controls; continue only if outputs, controls and hashes pass, and MCP returns local receipts without DB/external mutation or handoff. Risk: four valid cases support only this workflow and are weak broad coverage. Receipt `resp_00c8c16e43abc56f016b0f3e59fa2887d0889bcea83f041cd0`; consultation `ca3bd522c1814b67ad87797323ae0e21`.

**Author response to C-02:** The plan now explicitly prohibits calling the existing POST endpoint and requires the MCP tool to invoke the shared calculation engine in-process. It returns the completed result and saves the requested local receipt without a database write, so `pending_review` is not in the candidate path. The 4 held-out cases and 2 controls match the critic's minimum; 8 development cases and three repeats add debugging/replay evidence, not additional independent units. This answer resolves the plan's architecture ambiguity, not proof that the implementation will meet the contract. Verify this with a database state/read-only query, tool transcript and independent output checker during `/goal`.

**Critic disposition:** Spot Advisor maintained C-02 after the architecture clarification: a plan does not prove that MCP removes the human handoff. It requires one local `production-history-backtest` execution trace with reproducible output and no approval or `pending_review` state. Follow-up receipt `resp_0aac4e5d74b1f91d016b0f3ec02c2887d08d5557b6e471afc8`; consultation `5fa60f5f5d344bf0a83073dfb7a7c081`.

**Author response:** agreed. This is an implementation acceptance condition, not something planning can demonstrate. Keep C-02 open and run that one-call proof before treating the architecture premise as satisfied; the 4-case holdout then tests reliability beyond the smoke. This `/plan` does not authorize claiming the direction already works. Spot Advisor's critique is an independent AI review, not a human analyst evaluation. The coverage objection C-01 also remains open: this bounded experiment cannot show that workflow execution matters more to users than lawful data coverage. Complete a target-user blocker check before adopting or expanding this direction in `/goal`. Do not present the planned experiment as user validation.

### Reversal rule for C-01

Reverse or pause this direction if any of the following occurs: held-out correctness is below 4/4; any reference-calculator mismatch remains; either malformed control fails open or cannot be recovered without an unexplained handoff; replay changes an output digest on the frozen inputs; or target analysts identify lawful data coverage as the blocking need and the bounded workflow trial provides no observed task benefit. In that case preserve the run records and compare the cheapest rights-cleared data-coverage experiment against the measured workflow result before choosing another investment.

## Iteration plan

### Scope

**In scope**

- Add MCP schema discovery and execution for `production-history-backtest` only.
- Reuse the existing workflow contract and calculation engine; do not fork calculation logic.
- Return structured, versioned output, exact limits, source refs, and stable input/output digest material.
- Return actionable validation errors that identify the invalid field/period and acceptable correction.
- Document an agent prompt and runnable local MCP invocation in English and Chinese docs.
- Return the complete run receipt in the agent's final response; save it as a local JSON artifact only when host policy permits, and report blocked persistence without dropping the returned receipt.
- Keep any current workflow review controls for decisions that need human judgment; execution completion and human review must not be conflated.

**Out of scope**

- Adding new source data or claiming any public dataset is licensed for bulk republication.
- Forecast generation, calibration, investment recommendation, source verification, probabilistic coverage, or vendor access.
- Enabling the other 15 workflows before the chosen workflow passes its gates.
- Changing the main UI, multi-user hosting, cloud MCP, pricing, or making a top-5% GitHub rank claim.

### Implementation decisions and checkpoints

1. **Contract and agent path:** catalog/describe the exact existing schema; add an MCP run tool with strict schema and structured output. The MCP tool must invoke the shared workflow definition/`validate_and_run` engine in-process, not call `POST /api/v1/workflow-runs`, because that endpoint persists every run as `pending_review`. Check it rejects unknown keys, missing refs, non-consecutive months, negative values and unordered forecast bounds.
2. **Persistence boundary:** successful execution returns immediately as a complete, replayable agent result. The caller may save a receipt artifact where host policy permits; it is not submitted to `workflow_runs` as `pending_review`. The candidate may not inherit that API review gate. If durable server storage is required by implementation, separate execution completion from optional review state and migrate API semantics deliberately; never make approval a precondition for the agent result. Record the design choice and compatibility impact before coding.
3. **Independent checking:** implement or use a separately authored reference calculator that does not call the application calculation function. Verify all metrics, input normalization and digests from the same pinned JSON. Test the evaluator with known-good output and deliberately corrupted metrics before scoring candidate runs.
4. **Held-out trial:** freeze development and holdout inputs before implementation is tuned against them. Use the 12 valid cases and two controls below; record each attempted case, including invalid attempts, exceptions and exclusions. Do not count a tool call as a completed task unless the expected artifact is returned and independently checked.
5. **Agent behavior:** run the fixed caller request in the same Codex model/client configuration for both paths; record prompt, tool transcript, task time, retries, corrections, handoffs, artifact digest and actual token/model cost if the host exposes it. Agent evaluation is a system comparison, not a blinded human-study claim.
6. **Docs and reproducibility:** publish exact setup, command/config, prompt, case IDs/seeds, expected outputs, evaluator, result table, limitations and failure-reporting instructions. Keep user inputs and raw data out of Git unless they are synthetic or explicitly rights-cleared.

### Comparison protocol

| Element | Precommitted design |
|---|---|
| Baseline | Existing direct HTTP workflow API (`GET /api/v1/workflows` and `POST /api/v1/workflow-runs`) on the same code revision, model/client, frozen inputs and local data. The current pending-review state is recorded as a baseline task limitation. |
| Candidate | New local MCP workflow discovery + execution + complete receipt returned in the agent response; local file persistence is host-dependent and reported separately. |
| Development cases | 8 valid cases for implementation and evaluator debugging; do not include in held-out acceptance. |
| Held-out valid cases | 4 valid cases frozen before candidate tuning, including unit-scale variation, bounded/edge values, and a case with zero actual in at least one period where schema permits. |
| Negative controls | 2 invalid inputs: one non-consecutive period sequence and one low/central/high ordering violation. Both must fail closed with actionable recovery. |
| Repeats | Three runs per valid case for both API and MCP at the same revision and data. Random seeds only where the workflow itself requires them; this workflow is intended deterministic. |
| Independent unit | One frozen input case, not a repeated tool call. Report 4/4 held-out pass per condition; do not inflate n with repeats. |
| Primary correctness | Exact agreement with independently recomputed outputs at the API's documented numeric precision; 12/12 valid cases match across development + holdout. Separately report held-out 4/4. |
| Recovery | Both malformed controls rejected with field/period-specific recovery guidance; no partial artifact emitted. |
| Reproducibility | Each valid case's canonical input/output digests are identical across three repeats and agree between equivalent API/MCP computations after canonicalization. |
| Agent completion | MCP returns the complete receipt without approval, database mutation, external calls or human handoff. A host-permitted local write is useful but is not required to count the returned receipt as the task deliverable; any blocked write is disclosed. |
| Efficiency | Report end-to-end elapsed time, model/token usage when observable, number of tool calls, retries, corrections, and agent handoffs. No speed superiority threshold is claimed in this iteration. |
| Stop/expand | Expand to a second workflow only if every correctness, control, replay and completion threshold passes and no unresolved high-severity defect remains. Any failure blocks expansion and triggers defect repair or direction review. |

Direct API comparison does not isolate MCP's causal contribution if the model sees different tool descriptions or control flow; keep prompts, schemas, data, runtime and model fixed as far as possible and report any mismatch. If host logs do not expose token/cost data, mark it unavailable rather than estimate it. Public competitor offers are not run and cannot be scored in this protocol.

### Example independent check values

For the three-month worked example above: actual total = 4,190; absolute errors = 0, 20, 10; MAE = 10; RMSE = `sqrt(500/3)`; WAPE = approximately 0.71599%; signed bias = approximately -0.23866%; MAPE is computed from the two non-zero per-period ratios; low/high coverage = 100%. Preserve the exact decimal outputs returned by the engine and use its declared rounding/serialization rules when comparing hashes. The independent checker compares numerical values before canonical serialization and separately verifies the digest envelope.

## Risks and controls

| Risk | Control |
|---|---|
| Formula/schema bug creates confident wrong output | Independent implementation; evaluator positive/negative control; explicit formula fixtures. |
| Source refs look verified when they are user annotations | Label as submitted strings; never dereference or certify them; retain limitations in the result. |
| Human review remains a hidden gate | Assert the agent receives a complete usable result before any optional review workflow. Test database state and side-effect count; report local persistence separately against host policy. |
| Synthetic cases overstate user value | Keep synthetic results labeled; interview/pilot feedback and licensed/user-owned data runs remain a separate follow-up gate. |
| MCP tool is a thin wrapper with no differentiated value | Record task completion, time, tool calls, retries, handoffs and user blocker; compare to direct API and existing manual/API path. Reverse on failure or no user benefit. |
| Public vendor descriptions are marketing claims | Cite as vendor-advertised only; do not treat them as observed runtime capabilities or same-task benchmarks. |

## Evidence package and report

Store experiment outputs outside the source tree or in an explicitly ignored run directory. For each run, record baseline/candidate revision, case ID, prompt, input digest, output/receipt digest, independent expected output, status, timings, retries, handoffs, errors, and any cost data. Publish a concise summary under `docs/research/` after the run, with raw receipts addressable and reproducible. Preserve failures. Any claim about target-user time savings, commercial replacement, cost reduction, or superiority requires its own matched user evidence.

## Relation to top-5% goal

This iteration addresses agent task execution and replayability. The repository's GitHub peer cohort and 100-point review in [Iteration 14](iteration-14-top-5-percent-roadmap.md) remain a separate, unrun benchmark: no top-5% or rank claim is authorized. Commercial gap coverage and open-source peer quality are different comparisons and need separate protocols.

## Advisor record

- **Direction review:** Spot Advisor ACCEPTed the bounded direction on 2026-12-01. Receipt: `resp_0e1237e038eeee6b016b0f3c57839887d097a3c6bbe8aae2d6`; consultation `10ad81efdaf54dc589c11ee982a2b02a`.
- **Advisor guidance:** expose deterministic workflow execution through local, reproducible agent execution; verify against direct API on the same model/data with development/holdout cases, invalid controls and repeat hashes; expand only on the stated pass thresholds; reverse if held-out thresholds fail.
- **Final plan QA:** the hash-bound verdict and receipt are recorded in [`iteration-15-agent-workflow-gap-approval.md`](iteration-15-agent-workflow-gap-approval.md). Start implementation only from the exact accepted hash recorded there.
- **Independent critique:** Spot Advisor raised and maintained C-02; the objection and author response are recorded above. Resolution requires a live implementation trace during `/goal`.
- **Human analyst/user evidence:** pending; no analyst pilot or blocker interviews are represented as completed.

## Sources

- Local baseline: [`workflow-engine.md`](../research/workflow-engine.md), [`ai-tool-contract.md`](../research/ai-tool-contract.md), [`product-requirements.md`](../product-requirements.md), `backend/app/mcp_server.py`, `backend/app/workflows/engine.py`, `backend/app/workflows/contracts.py`, `backend/app/main.py`, and `backend/sql/schema.sql` at commit `14093cbfebe5786cb2cc058b9fc67497f9e648f1`.
- Current comparative product claims: official links in the comparison table above, accessed 2026-12-01.
- Existing GitHub cohort and top-5% criteria: [`iteration-14-top-5-percent-roadmap.md`](iteration-14-top-5-percent-roadmap.md).
