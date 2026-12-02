# Iteration 15 — MCP production-history backtest evaluation

**Result:** synthetic API/MCP acceptance passed; one Codex agent completed the three MCP calls and returned an independently checkable result. The agent host's read-only sandbox prevented the agent from writing the receipt itself, so the supervising agent saved the exact structured tool response locally from the recorded Codex JSONL event. User value and analyst time/cost remain unmeasured.

- **Baseline source revision:** `14093cbfebe5786cb2cc058b9fc67497f9e648f1`
- **Candidate:** implementation was evaluated before release; no vendor comparison was run.
- **Candidate work:** [`backend/app/mcp_server.py`](../../backend/app/mcp_server.py), [`scripts/iteration15_evaluation.py`](../../scripts/iteration15_evaluation.py), tests, and bilingual quickstarts.
- **Plan and approval:** [`iteration-15-agent-workflow-gap.md`](../plans/iteration-15-agent-workflow-gap.md) and its [hash-bound approval record](../plans/iteration-15-agent-workflow-gap-approval.md).

## Implemented agent contract

The MCP server lists and describes the one enabled workflow, then runs `production-history-backtest` through the shared strict Pydantic contract and deterministic engine in-process. It returns normalized inputs, all output metrics, unit basis, method, limitations, six input source-reference strings, workflow/engine versions, and canonical input/output SHA-256 digests. The tool is annotated read-only, idempotent and closed-world for approval-aware hosts. It does not call the HTTP persistence endpoint, connect to a database, fetch references, or require human review. The calling host may save the envelope only when its policy permits; otherwise it should disclose that it was not saved and return the full receipt.

`POST /api/v1/workflow-runs` remains unchanged as the direct API baseline. It executes the same engine and returns `pending_review`; only the baseline harness substitutes an in-memory recorder for its database connection, so no real database rows were created.

## Matched API/MCP result

Reproduce from the repository root with:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_mcp_server.py backend\tests\test_workflows.py -q
.\.venv\Scripts\python.exe scripts\iteration15_evaluation.py --output data\reference\downloads\iteration15\evaluation.json
.\.venv\Scripts\python.exe scripts\iteration15_evaluation.py --receipt data\reference\downloads\iteration15\production-history-backtest.json
```

The harness fixes 12 synthetic input cases before execution: 8 development and 4 held-out. Each case runs three times through the FastAPI route and local MCP in-memory client. The expected output is computed by a separate Decimal reference implementation; a known-good result must pass its comparator and a deliberately corrupted MAE must fail it.

| Check | Result |
|---|---:|
| Independent valid input cases matching | 12/12 |
| Held-out cases matching | 4/4 |
| Valid paired HTTP/MCP executions | 36/36 |
| Stable MCP input/output digest pairs | 12/12 cases across 3 repeats |
| Non-consecutive-month control | Rejected with consecutive-month recovery detail; no result artifact |
| Unordered forecast-bounds control | Rejected with `low <= central <= high` recovery detail; no result artifact |
| API route baseline state | 36/36 `pending_review` responses; in-memory insert recorder only |
| MCP database calls | 0 |
| Independent evaluator control | Known-good accepted; corrupted MAE rejected |

The evaluator report is written to the ignored `data/reference/downloads/iteration15/evaluation.json` path when the reproduction command above is run. The separate case is the unit of analysis; repeats do not increase the 12-case denominator.

## Real Codex stdio MCP run

The recorded full-task Codex CLI run used `gpt-5.6-luna`, high reasoning, and the default service tier. A direct ChatGPT-account request for `gpt-6-luna` was rejected as unavailable. A later live check found `gpt-6-luna` in the local Subroute model catalog at `http://127.0.0.1:4000/v1/models`; a request to its `/v1/responses` endpoint completed with model `gpt-6-luna` and output `SUBROUTE_GPT_6_LUNA_OK`. This verifies the Subroute model route only; it does not change the model used in the already recorded full-task evaluation. The local MCP host reported safe read-only annotations and required no approval for `list_workflows`, `describe_workflow`, or `run_workflow`.

Codex completed those three tools on the worked example. The structured `run_workflow` result independently reproduced:

| Metric | MCP result | Independent check |
|---|---:|---:|
| MAE | 10 | 10 |
| RMSE | 12.909944 | 12.909944 |
| WAPE | 0.72% | 0.72% |
| Signed bias | -0.24% | -0.24% |
| MAPE | 0.73% | 0.73% |
| Inclusive interval coverage | 100.00% | 100.00% |

The receipt is at the ignored path `data/reference/downloads/iteration15/production-history-backtest.json`. Its file SHA-256 is `e2215cc187872341c1f04e2cbd4bd7a54fa5bc75187f3a66cf291565127aeac6`; its MCP input digest is `68a23ef3d1f08cc219d190fe6a24547f5495999da655fb86e77ee3d0b5005dca`, and output digest is `e9afc42c09ed348ba53de0eb9b9df8b1380fb9a0179470bf0ee813d7fa9a63ff`. `scripts/iteration15_evaluation.py --receipt …` recomputes the metrics and both digests from the saved file.

The Codex run returned its complete MCP result but did **not** save the file: the CLI's local tool sandbox was read-only, and its file-write attempt was rejected. On 2026-12-01, a second CLI attempt explicitly requested `gpt-6-luna` through the direct ChatGPT-account route with `workspace-write`; that route rejected the model. A retry with `gpt-5.6-luna`, high reasoning, and only the local OpenEnergy server configured completed `list_workflows`, `describe_workflow`, and `run_workflow` through stdio. The MCP result had the same input digest `68a23ef3d1f08cc219d190fe6a24547f5495999da655fb86e77ee3d0b5005dca` and output digest `e9afc42c09ed348ba53de0eb9b9df8b1380fb9a0179470bf0ee813d7fa9a63ff`; it returned directly without `pending_review` and made no database call. The subsequent receipt write was still rejected by the host as `patch rejected: writing is blocked by read-only sandbox; rejected by user approval settings`. No agent-authored receipt was created and that persistence acceptance remains **blocked**. A separate Subroute `/v1/responses` smoke succeeded for exact model `gpt-6-luna`; it returned `SUBROUTE_GPT_6_LUNA_OK`, receipt `resp_bGl0ZWxsbTpjdXN0b21fbGxtX3Byb3ZpZGVyOmNvZGV4LXN1YnNjcmlwdGlvbjttb2RlbF9pZDpkNWYxYjhhYTFlNzUyMmFiMGU2Njg0NjZmMTViZTk3YWQ1MjFlN2UyMjNlMzA3MWYyY2Y0ODRhYzBjNmNkZGM3O3Jlc3BvbnNlX2lkOnJlc3BfMGE0YmNlYzk1MzBhMjFjMTAxNmIwZjYxNjhmNzIwODdkMGEzZTBiMzMyNmUwYjZmOTQ=`, and ignored raw response hash `8A54DB03E0E4A90C3CE060ECC1ABDB970CCEC964139C2EE3A60746BD991B278C`. This route check was separate from the full-task run.

The Codex run log is retained locally at the ignored path `data/reference/downloads/iteration15/codex-agent-writable-run.jsonl`, SHA-256 `9e195d88d06e3c927105311d5a929a9175a9d8ea4901fa59c89ad3e62083de4f`. It records the three successful `openenergy` tool calls, the failed write, and no other tool calls. The supervisor had already extracted the exact `structured_content` object from the earlier successful `run_workflow` JSONL event and saved it without changing its fields; the separate receipt checker passed. That file's SHA-256 is `e2215cc187872341c1f04e2cbd4bd7a54fa5bc75187f3a66cf291565127aeac6`. This is independent verification of the returned result, not proof that an agent can persist files under the current host policy. The README save step requires a host with writable caller workspace.

## Limits and decision

- All 12 cases and the example use fabricated values. No public or user-owned production data, analyst holdout, target-user pilot, cost study, or matched time study was run.
- The API baseline uses the actual FastAPI route and workflow engine but an in-memory DB recorder. No durable database integration was exercised in this iteration; the candidate MCP path makes zero DB calls by construction and was checked with a forbidden-connection guard.
- The run proves this bounded calculation works through one local Codex MCP host. It does not show commercial-vendor parity, data coverage, calibration, source truth, analyst value, time/cost superiority, or GitHub top-5% rank.
- Spot Advisor objection C-02 is only partially addressed: real MCP calls succeeded without a human approval state or `pending_review`, while the Codex host could not write the receipt. The agent result was returned and a supervisor-saved equivalent passed independent verification, but agent-side receipt persistence remains unverified. C-01 remains a future target-user blocker check before expanding the workflow; it is not required for the bounded local synthetic acceptance gate.

The C-01 follow-up is recorded in [`docs/TODO.md`](../TODO.md). Human feedback is optional for closing the local agent acceptance checks, but no user-value or time/cost claim is made without it.

**Decision:** keep the MCP backtest as a bounded candidate. Do not expand to a second workflow until C-02 is closed in the target agent host, target users confirm this task is valuable, and the stated gates pass on the frozen held-out cases.

## Addendum — GPT-6 Luna end-to-end run (2026-12-01)

After the host-constrained receipt amendment was accepted, a complete Codex CLI task was run through the local Subroute provider with exact model `gpt-6-luna`, high reasoning, and the OpenEnergy stdio MCP server. This is a separate successful full workflow run; the earlier `gpt-5.6-luna` run and direct ChatGPT-account model rejection above remain historical observations. Subroute `/v1/models` listed `gpt-6-luna`, and the run transcript records successful `list_mcp_resources`, `list_workflows`, `describe_workflow`, and `run_workflow` calls to `openenergy`, followed by a completed agent response. It made zero shell calls. The response included the complete structured receipt and explicitly stated that no file was saved in the read-only invocation.

The response receipt equals the recorded `run_workflow.structured_content` and the supervisor's existing verified receipt byte-for-value. The independent receipt verifier passed again: artifact SHA-256 `08cef7d0f0c196f5e75d2e6bd9add5d4fae479fe44c83808d5750b0270a977dd`, input digest `68a23ef3d1f08cc219d190fe6a24547f5495999da655fb86e77ee3d0b5005dca`, output digest `e9afc42c09ed348ba53de0eb9b9df8b1380fb9a0179470bf0ee813d7fa9a63ff`, six source-reference strings preserved and unverified, independent check `pass`. The full run transcript hash is `6288da6d79c2a3eb18f66c3a5cb8a436b250f5baaaf2bde7eb081fbf478e5daf`; the exact-model Subroute configuration hash is `f91e0b2cc18930a0e779920535a050e296fdeb039d189e36c4dc9b3aaa8f35e8c`.

This closes the bounded C-02 implementation check for one local Codex host: the agent completed the calculation through MCP and returned the complete independently verified receipt without an approval state or `pending_review`. Local agent-side file persistence remains unavailable and is disclosed; it is not claimed. The original synthetic evaluator result is unchanged. C-01 remains open, so no expansion, analyst value, time/cost benefit, vendor parity or top-5% claim is supported.

## Final QA sign-offs

Three independent Spot Advisor reviews returned **ACCEPT** on the same frozen candidate tree `0fa7275719961f93c232af9e1556db4042f7b6e3`. All three used Advisor's configured `gpt-6.1-terra` review route at high effort; the product workflow run above used the explicitly requested `gpt-6-luna` model. The approval receipts below apply to the candidate tree before this QA record was appended.

| Review | Verdict | Request | Consultation |
|---|---|---|---|
| Independent review 1 | ACCEPT | `resp_011af04d50474285016b0f69ba117087d08c62a21ad677d215` | `331f9888dffd4ed9bb56d45260b2a1a0` |
| Independent review 2 | ACCEPT | `resp_0adff6775f139bed016b0f6c61cb4887d08278ba842314f0f2` | `825a68618e0c4934b309b77c79dc7c66` |
| Independent review 3 | ACCEPT | `resp_07bd70a8c10e9207016b0f6d3bfa6487d09bbd98f3a371dbe7` | `0723fbe07b314d85bc310c8fc95622ed` |

The reviews accepted the bounded test and evaluator gates, exact-model MCP run, complete independently checked receipt and no-save disclosure. Their remaining risk is unchanged: evidence covers one local host and synthetic inputs only; C-01, customer value, production-data accuracy, time/cost benefit, vendor parity and top-5% standing remain unverified.
