# MCP client smoke — 2026-11-29

## Fixed task

Using only the three read-only OpenEnergy MCP tools:

1. Find the exact synthetic asset `SYN-TX-001`.
2. Inspect the record and its dataset provenance.
3. Export a one-row CSV shortlist filtered to that key.

Expected facts were fixed before the runs: one matching result; record key `SYN-TX-001`; `rights_state=synthetic`; one exported row; the export contains that key; and its SHA-256 matches the returned bytes. No live Enverus or RRC records were used.

## Observed clients

| Client path | Result | Time | Interpretation |
|---|---|---:|---|
| Claude Code 2.1.251, using an isolated temporary MCP config and strict tool allowlist | Found one record; key `SYN-TX-001`; type `well`; `rights_state=synthetic`; SHA-256 present; exported one CSV row containing the key with digest `7ff39c446ca09cd32750e4b819cc071fa28034a128ba97e976d74d7cfac7aeb3`. `source_url` was empty. | 23.210 s end to end; CLI reported 21.598 s API duration | Successful one-host AI smoke. The command's requested `haiku` alias was rejected and the CLI used its `default` model. It reported $0.328910 estimated cost with `costBasis=unknown`; actual billing was not independently verified. |
| Codex agent session using the official Python MCP SDK over stdio, after the provenance fix below | Found one record; same key/type/rights; repository fixture URL present; source dataset digest `3a5d9df8227c7b3c781b7528a190c5c71655a6eda944a60a26455aae789f77d6`; exported one CSV row containing the key with digest `5b3f72df61f67b0ce748810c6e1064cf92766c272cea7ce977c95796b72bb860`. | 7.257 s for local tool interaction | Second AI client completed the same fixed task using a temporary SDK bridge. This did not add a persistent Codex MCP configuration. |

The first Claude run exposed a missing source locator on the bundled synthetic dataset. The demo loader now records the repository URL of the exact GeoJSON fixture, and the local synthetic dataset row was updated only after its name, `synthetic` rights label and fixture SHA-256 matched exactly. The API was rebuilt and the live API/MCP read confirmed the locator. The Claude task was not repeated after this metadata-only change, so its export digest is a pre-fix digest.

## Acceptance boundary

- Two distinct AI clients, Claude Code and the Codex session, completed the same one-record synthetic task through the MCP server.
- Claude Code inspected the record before the fixture locator fix; Codex inspected the same fixture content after it. Both disclosed the synthetic rights state and verified a one-row export, while the source URL and export digest changed as expected when provenance metadata was repaired.
- This establishes client interoperability for one fixed task only. No manual analyst baseline, end-to-end human elapsed-time comparison, independent reviewer score, or four-task human holdout result is claimed.
- Results across the two runs are not compared for speed or output digest: the fixture metadata changed between them, and the paths include different client/model overhead.
- No source-rights conclusion, actual well-to-permit join, or Enverus feature-parity claim follows from this smoke.
