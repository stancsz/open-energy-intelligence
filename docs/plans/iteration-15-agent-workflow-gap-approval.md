# Iteration 15 plan — Advisor approval record

**Reviewed artifact:** [`iteration-15-agent-workflow-gap.md`](iteration-15-agent-workflow-gap.md)
**Original reviewed SHA-256:** `7B2CA77CA2FE19084FD2B37B7D5FA2827CB011C962A7CF7CE33374CE72949F0C`
**Baseline commit:** `14093cbfebe5786cb2cc058b9fc67497f9e648f1`
**Review date:** 2026-12-01

## Spot Advisor sign-offs

- **Direction acceptance:** `ACCEPT` the bounded direction—local, reproducible agent execution for one deterministic workflow, without claiming commercial parity. Receipt `resp_0e1237e038eeee6b016b0f3c57839887d097a3c6bbe8aae2d6`; consultation `10ad81efdaf54dc589c11ee982a2b02a`.
- **Final plan QA:** `ACCEPT` the exact reviewed SHA above. The advisor confirmed only the QA status pointer had changed from the previous accepted plan and the substantive plan remained in scope. Receipt `resp_077f7e14794504fe016b0f40b3a32487d09626c57c0e8863ef`; consultation `249321866b19461ba384d822363e3bb5`.

## Amendment 1 — host-constrained receipt delivery

- **Exact amended plan:** SHA-256 `367EE36DEFD6D61FD7E29D54C05AFF130A2967AC2E9E8D38C8469225261684A1`, reviewed tree `c7af22f09d15d5abce1c40f17bcab8c2fda5699a`.
- **Plan sign-off:** `ACCEPT` on the complete status-corrected plan. Spot Advisor confirmed the response-envelope deliverable, host-policy-conditional local persistence, and the exact plan hash/tree. Receipt `resp_0514c768eb23b80a016b0f6666b2a487d08601d4279d05b6ab`; consultation `fece42a97af14956a1f5c878c83602ad`.
- **Substance:** the complete MCP receipt in the agent response is required. Agent file persistence is optional under host policy and must be reported separately. The previous host rejection remains a failed persistence attempt; supervisor output is not agent persistence.
- **Separate final QA:** pending three independent Spot Advisor approvals on the same final candidate revision.

## Conditions that remain open

- **C-02 implementation proof:** Spot Advisor maintained the objection that a plan does not prove MCP removes the human handoff. During `/goal`, run `production-history-backtest` through the implemented MCP path and preserve a trace showing reproducible output without approval or `pending_review`. Critique receipt `resp_00c8c16e43abc56f016b0f3e59fa2887d0889bcea83f041cd0`; follow-up `resp_0aac4e5d74b1f91d016b0f3ec02c2887d08d5557b6e471afc8`.
- **C-01 user-value proof:** this plan does not settle whether target users prefer lawful data coverage work over agent-executable calculations. Complete the target-user blocker check before expanding the direction.
- This approval authorizes the plan only. It does not establish implementation success, user value, vendor parity, cost/time superiority, or a GitHub top-5% rank.

## Final QA record

Three independent Spot Advisor reviews returned **ACCEPT** on the same frozen implementation/evaluation tree `0fa7275719961f93c232af9e1556db4042f7b6e3`. Their full review IDs and scoped conclusions are recorded in [`iteration-15-evaluation.md`](../research/iteration-15-evaluation.md#final-qa-sign-offs). This QA record was appended after those reviews and does not change the reviewed candidate tree. QA remains bounded to one local agent host and synthetic data; C-01 and all real-world value claims remain open.

## Status and evidence refresh — 2026-12-01

- **Updated exact plan:** SHA-256 `70D6AFEE7B4BF5ABC70DE3F02547605DD914724E9E2E7ACE3598AAB6125F74ED`, staged tree `d4c8c5e3dc008d259af6e5e6601ed123e9722031`.
- **Spot Advisor:** `ACCEPT` the factual status refresh and frozen-tree QA reference. Request `resp_056fa8e79db095b9016b0f6f3f67b087d087ddb7877fe936c5`, consultation `1696dbebf0c04ef3bccd2f0f02147c71`.
- The refresh changes only current status, model history and the one-host C-02 outcome. The accepted direction, worked example, experiment gates and stop criteria are unchanged. The updated plan does not claim persistence, user value, vendor parity or top-5% rank; C-01 remains open.

Each approval above applies to the exact plan SHA-256 and/or frozen candidate tree stated with that review. Any further plan edit needs a new exact-revision review.
