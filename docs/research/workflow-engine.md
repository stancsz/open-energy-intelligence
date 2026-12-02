# Local workflow engine

**Version:** engine `0.7.0`; each workflow contract `1.1.0`  
**Evidence:** source code, formula fixtures and synthetic examples; not commercial-product parity  
**Data:** user supplied or fabricated synthetic inputs only

## What this is

The workflow lab is an independent, deterministic calculation layer over energy decision tasks. It accepts strict JSON contracts, rejects unknown fields, returns the method and limitations, and stores each run locally. A run records normalized inputs, calculated output, user-entered source reference strings, engine and workflow versions, canonical SHA-256 digests, and review state. Replay creates a new run linked to its parent. Reviews are append-only events.

No LLM, Enverus service, market feed or external API is called. A source reference is an unverified user annotation; the engine does not fetch it or claim that it supports the inputs. Runs start in `pending_review`; a human may approve or reject them. Approval does not validate the underlying source, formula assumptions or decision.

## Implemented capability families

| Workflow | Family | Method and exposed result | Important limit |
|---|---|---|---|
| `production-forecast` | Hydrocarbons / subsurface | Integrated Arps rate-time curve, monthly volumes, operating cash flow and discounting. Supports oil or gas units as entered. | Single deterministic curve; no uncertainty, downtime, water, taxes, fixed cost or calibrated type curves. |
| `production-history-backtest` | Hydrocarbons / subsurface | Compares consecutive user-supplied monthly actual volumes with a frozen central forecast and low/high bounds; reports MAE, RMSE, WAPE, signed bias, MAPE with zero-actual exclusions, and observed low/high interval coverage. | Descriptive evaluation only; it does not fit or calibrate a forecast model, infer probability levels, verify source references or explain shut-ins and revisions. |
| `development-schedule` | Hydrocarbons / field development | Greedy earliest-available rig and completion-crew schedule, capex, EUR and first-production target dates. | No pad interference, service travel, weather, permitting or production ramp. |
| `mineral-cashflow` | Hydrocarbons / minerals | NMA-to-unit ownership fraction × royalty × submitted production net of submitted deductions; monthly discounting. | Does not determine title, lease validity, ownership decimal, tax or actual payor deductions. |
| `land-portfolio-screen` | Hydrocarbons / land | Ranked follow-up score: 45% expiry urgency, 35% title follow-up, 20% nearby activity; emits the score components and source refs. | Triage only; no title opinion, land geometry, lease interpretation or valuation. |
| `midstream-netback` | Hydrocarbons / midstream | Throughput is capped at stated capacity; uptime and shrink are applied before revenue, and user-supplied fees/costs are shown separately. | No pipeline topology, tariff, contract, commodity basis, tax or capital-project model. |
| `ofs-activity-opportunities` | Hydrocarbons / oilfield services | Distance, recency, event class and operator-match rank with evidence refs. | Ranking only; no verified activity feed, sales forecast, supplier network or customer CRM. |
| `power-site-screen` | Power / renewables / data centers | Weighted land, requested grid capacity, substation distance, congestion, hazard, land control and water-access scores plus hard gates. | Pre-screen only; not an engineering, environmental, permitting or interconnection study. |
| `interconnection-queue-screen` | Power / interconnection | Explicit milestone points, age and restudy penalties, and site-control-evidence bonus; source ref and rule flags are returned. | Queue review priority only; not a completion probability or substitute for an ISO/utility source. |
| `power-position-scenarios` | Power / trading and risk | Probability-weighted finite-scenario portfolio P&L and loss-tail expected shortfall. Position and scenario results are visible. | No statistical VaR, market forecast, forward curve, congestion model, hedge or trade recommendation. |
| `capital-asset-valuation` | Capital / investment analytics | User-supplied annual operating cash flow, net revenue interest, discount rate and optional terminal multiple; returns downside/base/upside price cases. | Not a reserve report, deal opinion, public comps service, tax model or investment advice. |
| `invoice-audit` | Hydrocarbons / source-to-pay | Links invoice lines to explicit PO, field-ticket and price-book keys; checks quantity and unit-price tolerances and raises review flags. | Exception checks do not establish fraud, contract interpretation or payment entitlement. |
| `mineral-check-stub-reconciliation` | Hydrocarbons / minerals and owner accounting | Computes expected proceeds as `(gross - pre-interest deductions) × user-supplied net revenue interest`, rounds to cents with decimal half-up arithmetic, and compares the reported line amount using an absolute tolerance. Duplicate statement/line IDs are retained and flagged. | Requires already-normalized user rows; does not parse payor files or verify ownership, title, deductions, lease rules or payment entitlement. |
| `mineral-owner-decimal-reconciliation` | Hydrocarbons / minerals and owner accounting | Compares user-supplied source and payor interests by payee, shows decimal and net-acre variances, checks aggregate totals against a user-specified expected total, and retains each source reference. | Arithmetic only on normalized inputs; does not establish identity, title, ownership, division-order validity or payment rights. |
| `jib-statement-reconciliation` | Hydrocarbons / joint-interest accounting | Computes expected partner share as user-entered gross charge × participating interest, rounds each line to cents half-up, preserves negative credits and source refs, flags line variances and duplicate IDs, and compares reported line and expected-share totals with the statement header. | Requires a user-mapped canonical contract or generic CSV import; does not parse vendor-specific formats, validate operating agreements, check tax or account-code treatment, or authorize payment. Currency is labelled and not converted. |
| `emissions-scenario` | Energy transition / emissions | Submitted activity × user-supplied kg CO2e factor, with explicit per-source reductions and factor basis. | Not an assured GHG inventory, regulatory filing, approved factor library or credit calculation. |

Each workflow has a JSON Schema and a checked-in fabricated example in `backend/app/workflows/contracts.py`; the implementation is in the sibling domain modules. Every catalog definition exposes `output_unit_basis`, and every calculation result repeats it as `unit_basis` alongside its method and limitations. Where the input contract lacks a currency or volume code, the unit basis labels values as user-entered and explicitly says that the basis is unspecified; no implicit conversion is claimed. The exhaustive selected-name to module/gap crosswalk is [`product-implementation-coverage.csv`](product-implementation-coverage.csv).

## Production-history backtest scoring

The `production-history-backtest` contract requires at least three consecutive monthly periods, a source reference for each actual and forecast, nonnegative volumes and ordered user-supplied `low <= central <= high` forecasts. It computes central-forecast error as `central - actual`, `MAE = mean(abs(error))`, `RMSE = sqrt(mean(error²))`, `WAPE = sum(abs(error)) / sum(actual) × 100`, and signed bias as `sum(error) / sum(actual) × 100`. MAPE is the mean of per-period absolute percentage errors only for periods with nonzero actual volume. Low/high coverage is the share of actuals inside the inclusive user-entered bounds. If total actual volume is zero, WAPE and bias are `null`; if all actuals are zero, MAPE is also `null`. Low/high are descriptive bounds, not probability quantiles. Metrics do not verify source refs, adjust for revisions, or distinguish shut-ins from production decline.

## JIB statement reconciliation

`jib-statement-reconciliation` accepts one user-normalized statement header and its line items. For each line, expected partner amount is `gross_charge_amount × participating_interest`, rounded half-up to currency cents. Negative gross amounts and reported amounts are retained for credits and adjustments. The engine reports line variance, duplicate line IDs, reported-line total versus statement header, and reported-line total versus calculated expected shares. It returns review flags only; it does not interpret joint operating agreements, infer file columns, convert currencies, validate taxes, or authorize payment.

The optional `POST /api/v1/workflows/jib-statement-reconciliation/import-csv` adapter converts a user-supplied UTF-8 CSV with an explicit six-column mapping into that canonical input contract. Statement metadata is supplied separately; the response contains normalized inputs, the source-file SHA-256, and row references derived from that digest and CSV line number. The original file is not retained, no proprietary layout is assumed, and the adapter does not create a workflow run. The caller can submit the returned inputs and file-level source reference to `POST /api/v1/workflow-runs` for the normal versioned review trail.

## Run storage and API

- `GET /api/v1/workflows`: workflow IDs, families, descriptions, JSON Schemas, synthetic examples and execution mode.
- `POST /api/v1/workflows/jib-statement-reconciliation/import-csv`: bounded generic CSV-to-JIB normalization using a caller-provided field mapping; returns the original-byte digest and row-level source references without storing the file.
- `POST /api/v1/workflow-runs`: validate and execute up to 1 MB of JSON; stores normalized inputs, output, source refs, version fields and input/output digests; starts in `pending_review`.
- `GET /api/v1/workflow-runs?limit=40`: recent run index.
- `GET /api/v1/workflow-runs/{id}`: full input/output and append-only review history.
- `POST /api/v1/workflow-runs/{id}/replay`: rerun a stored input and source-ref set into a new linked run.
- `POST /api/v1/workflow-runs/{id}/review`: append `approved` or `rejected` with reviewer label and note; current run state reflects the latest event.

`input_sha256` hashes normalized workflow inputs plus the reference strings. `output_sha256` hashes the result together with the version and review-required envelope. The canonical encoding sorts object keys and disallows non-finite JSON numbers. Hashes make accidental changes detectable; they are not signatures, trusted timestamps or proof that a source is authentic.

## Agent MCP execution

The local stdio MCP server exposes three additional tools for one workflow only:

- `list_workflows` discovers `production-history-backtest` and reports the engine version.
- `describe_workflow` returns its strict JSON Schema, synthetic example, version, unit basis, execution mode and limitations.
- `run_workflow` validates and runs the existing `production-history-backtest` contract and engine in-process. It does not call `POST /api/v1/workflow-runs`, open a database connection, fetch source references or wait for human review. It returns normalized inputs, output, preserved source-reference strings, workflow and engine versions, and canonical input/output SHA-256 digests. `source_refs_verified` is always `false`.

The MCP caller may save the complete result envelope as a local JSON replay receipt. That explicit caller-side artifact is the only intended write for this task. The existing HTTP route remains available as the matched API baseline and continues to persist runs as `pending_review`; that API state must not be presented as the status of an MCP run. MCP validation rejects unknown fields and invalid periods/bounds with field-specific recovery detail. The tool supports this workflow only; it does not expose the other 15 registered calculations.

See the [Codex MCP quickstart](../../README.md#quickstart-run-a-production-history-backtest-through-codex-mcp) and the [Iteration 15 matched evaluation](iteration-15-evaluation.md).

## Verification boundary

The backend suite exercises every checked-in workflow example, principal formula cases, invalid shapes and selected exception paths. The production-history backtest and JIB reconciliation use exact Decimal arithmetic and preserve user-entered source-reference strings. The rebuilt Compose API reports the current engine version and workflow count in `implementation-status.md`. Unit basis describes submitted inputs; it does not verify source measurements or supply missing units. Backtest metrics evaluate the supplied frozen forecast; they do not establish statistical calibration, forecast accuracy on an independent holdout, customer value or financial return. The owner-decimal and JIB workflows are arithmetic only, not title or payment decisions.

## Clean-room boundary

This project uses public descriptions of customer tasks to choose independent open-source workflows. It does not inspect private Enverus applications, make authenticated requests to vendor products, extract source code or datasets, copy analysts' reports, train against proprietary outputs, or replicate hidden prompts and business rules. Enverus public pages describe a portfolio across Capital, Hydrocarbons and Power and the workflows those groups support; this mapping is a research interpretation, not a statement about proprietary implementation. ([Enverus portfolio alignment](https://www.enverus.com/newsroom/enverus-expands-with-focus-around-energy-performance-across-capital-hydrocarbons-and-power/), [Hydrocarbons](https://www.enverus.com/hydrocarbons/), [Power](https://www.enverus.com/power/), [Solutions](https://www.enverus.com/solutions/))

