# Public energy data expansion — iteration 6

**Decision:** Add EIA state/formation production history as supporting evidence for upstream supply screening and user-supplied forecast backtesting. Keep the EIA monthly estimates clearly distinct from RRC well-level production.

**Baseline:** 45 Registry datasets / 289,715 records. The pre-existing EIA tight-oil-by-play extract remains part of this baseline. The held 674-row BCER well-application artifact stays excluded.

## Application questions

1. What public monthly supply context is available for the Permian, Eagle Ford and other shale/tight-oil plays?
2. How can a reviewer compare an explicit user forecast with state-level oil and marketed-gas history without implying well or lease coverage?
3. Can each series retain a stable date/series key, unit, source vintage and revision trail?

## Acquisitions

Three official EIA sources were added under the documented U.S. government-work reuse policy. Raw source responses and derived CSVs/manifests remain under ignored `data/reference/downloads/`.

| Dataset | Rows | Application fit | Boundary |
|---|---:|---|---|
| EIA dry shale-gas production estimates by play, January 2009–October 2026 | 2,568 | Basin/play supply context | EIA estimates are not operator or well records; preserve play and report vintage. |
| EIA Texas crude-oil production, monthly state estimates, January 1981–August 2026 | 548 | Long-run state supply and seasonality context | State aggregate, not a county, field, operator or well series. |
| EIA Texas marketed natural-gas production, monthly state estimates, January 1989–August 2026 | 452 | Long-run marketed-gas supply context | State aggregate and EIA-defined measure, not field-level production or current deliverability. |

The existing tight-oil series contains 1,712 observations across eight play series from January 2009 to October 2026. Permian and Eagle Ford each have 214 monthly rows; Permian spans Texas and New Mexico, and neither series has well/API, operator or county detail.

## Results

- Registry preflight and import moved the dataset count from 45 / 289,715 to 48 / 293,283 with no hash/count mismatch, parser reject, missing key, duplicate key or API reject.
- Generated snapshots carry exact source-vintage, output SHA-256, row counts and stable keys in the manifests. The source/value units are preserved; no well-level inference or data join was added.
- The acquisition commands are `scripts/acquire_eia_shale_gas_play_data.py` and `scripts/acquire_eia_texas_production_data.py`. The pre-existing tight-oil acquisition remains `scripts/acquire_eia_tight_oil_play_data.py`.
- See the current Registry ledger in [`public-data-import-results.csv`](../research/public-data-import-results.csv) and the broader [data opportunities note](../research/open-data-opportunities-2026.md).

## Next step

Use these series as transparent external context for a user-provided frozen forecast. Do not train or claim a forecast model from the aggregate data. Prioritize public generator operations, hourly grid demand, interconnection requests and technology assumptions for power/data-center screening, then add source-specific usability boundaries.
