# Iteration 15 — agent-runnable deterministic workflow

**Status:** Original direction and Amendment 1 accepted by Spot Advisor on 2026-12-01. Implementation/evaluation received three independent final-QA ACCEPTs on frozen candidate tree `0fa7275719961f93c232af9e1556db4042f7b6e3`; receipts are recorded in the [evaluation](../research/iteration-15-evaluation.md#final-qa-sign-offs). **Baseline:** `14093cbfebe5786cb2cc058b9fc67497f9e648f1` (`main`).

## Decision

Expose `production-history-backtest` through local MCP so an agent can run supplied data and return a replayable result without approval. Compare with the same-revision API; claim no parity or user value. Five public comparators and gaps are in [planning context](../research/iteration-15-plan-context.md).

Run the [three-month example](../../README.md). Return normalized input, metrics, units, method, limits, refs, versions and digests; recompute metrics independently. Use the shared engine; no DB mutation, external call or approval gate.

## Experiment gates

Freeze 8 development, 4 held-out cases and 2 invalid controls. Repeat valid cases 3 times on API and MCP. Require 12/12 correct, 4/4 holdout, controls rejected, stable digests and zero MCP DB calls. Report time/calls/retries/model; no speed threshold.

Candidate `b3d820f222ec18d100a7064475c4a8b35045a90c`: 137 tests, 12/12 cases, 4/4 holdout, 36/36 paired runs, stable digests, both controls and zero DB calls passed. Codex list/describe/run receipt matched an independently checked supervisor copy.

## Amendment 1 — receipt delivery

The host rejected the required agent-saved JSON even with `workspace-write`. Agent persistence failed; a supervisor copy is not agent persistence. See [evaluation](../research/iteration-15-evaluation.md).

Required deliverable is now the complete receipt in the agent response. Save only when host policy permits; otherwise disclose the block and return the full receipt. Claim no persistence, real-data accuracy, user benefit, time/cost savings or superiority.

An initial direct ChatGPT-account request rejected `gpt-6-luna`, and an earlier full run used `gpt-5.6-luna`. The later complete Codex MCP run used exact model `gpt-6-luna` through Subroute; the end-to-end evidence is recorded in the [evaluation](../research/iteration-15-evaluation.md#gpt-6-luna-end-to-end-run-2026-12-01).

## Defense and sign-offs

Synthetic feasibility cannot prove demand (C-01); check blockers before expanding. C-02 is closed only for one local host: the exact-model MCP run returned a verified result without approval or `pending_review`; agent-side file saving remains host-policy dependent and was disclosed. Stop on wrong output, accepted invalid input, digest drift or approval/DB side effect. Top-5% rank and user value remain untested.

**Direction:** Spot Advisor ACCEPT, receipt `resp_0e1237e038eeee6b016b0f3c57839887d097a3c6bbe8aae2d6`. **Amendment:** Spot Advisor ACCEPT, receipt `resp_0567fa4a82ea2b6f016b0f65a33bdc87d0b25185f6cda0b25c`. **Final QA:** 3 independent Advisor approvals on one revision. No analyst pilot is claimed.
