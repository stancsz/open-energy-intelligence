# Public energy data expansion — iteration 8

**Decision:** Add national electricity-technology cost/performance assumptions and a Texas produced-water chemistry snapshot to support two specific workflows: power project scenario screening and upstream water/brine research.

**Baseline:** 51 Registry datasets / 312,287 records after iteration 7. One 674-row BCER well-application artifact remains held out because its item restriction conflicts with the open catalogue/licence.

## Research and source choice

### National Renewable Energy Laboratory Annual Technology Baseline

The official 2025 ATB v2 workbook is catalogued by Data.gov/OEDI under CC BY 4.0. The workbook was downloaded from the official OpenEI/NLR release, SHA-256 `c3cece683ecbc943ac7170cbe668e4efdc5367731fe0bce83ee34bb359970b56`. Its seven summary metric tables preserve 2023–2060 annual values and the technology, financial-case, cost-case, detail and capital-recovery dimensions.

| Metric table | Rows | Registry ID | Output SHA-256 |
|---|---:|---|---|
| Capital expenditure | 532 | `7c8bacb7-91ed-430d-8113-5cd6ac33fdd3` | `ea18eca9aa88be18cade25e71c6e2cc4083172ca9305a03008afc88c490caa32` |
| Overnight capital cost | 532 | `b46f12dc-19c1-46fd-bcc1-702971e76a03` | `837c08be32c46b7dc46e57891d70b8204caf0146113ff14ba399bf75c49ce386` |
| Fixed operations and maintenance | 532 | `7f4c5da2-fa73-49e6-b91f-5feb2ce3ef6a` | `090d4be35028526324ebd792f1b6729c51b3ab1821804ef6e2f662286cb63c68` |
| Variable operations and maintenance | 532 | `feb3f05f-cdac-4c7e-9c03-8cbb8a785036` | `564c2679a46ca125d9ffc203034fdd72063fdc81415fd4a83a18f2a68a5582d9` |
| Capacity factor | 426 | `2eaaa4bb-5c2a-4c04-8cd2-64bf5dba6bde` | `1e276c7ce640cc1fafd5ff3d59d108a3a345be8846d8f8ba14200a5dbade0291` |
| Levelized cost of energy | 390 | `37509aaa-669c-4a97-9a43-b09fb1862159` | `38f205293a9c1eaea672ae68418c80599c5d3110d28a984a067a618acf81221b` |
| Fixed charge rate | 36 | `218d6acc-f31a-486b-bfc7-ae19b8c1e43e` | `3691b4b5d0c3546792ee85063a4496a842af59f95ab58f9237e91f8767d881e5` |

ATB figures are national benchmark assumptions, generally in 2023 dollars. The source documentation does not apply national cost variation to every location. They are not local EPC bids, project quotes, realized market prices or a forecast of what a Texas project will pay. The extractor is [`acquire_nlr_atb_scenario_data.py`](../../scripts/acquire_nlr_atb_scenario_data.py); it uses stable scenario-dimension keys shared across metric files. A live Registry comparison found 411 exact CAPEX-to-capacity-factor scenario pairs with zero ambiguous keys.

### USGS National Produced Waters Geochemical Database v3

The official USGS release is marked CC0 1.0 and the ArcGIS service item states public domain/no restrictions while requesting USGS acknowledgment. The original layer contains U.S. samples with geochemistry and location metadata. A Texas-only snapshot was acquired from the official FeatureServer as point GeoJSON in EPSG:4326. It contains 18,844 rows; original field names, source IDs, query pages, metadata and source-response hashes are preserved in the ignored cache and sidecar.

The source compilation includes sampling material through 2022 and heterogeneous studies. A sample is not a produced-water volume, active well/production census, lithium reserve, recovery test, permit or commercial extraction result. The workflow is regional screening of published chemistry only. The acquisition is [`acquire_usgs_pwgd_texas_snapshot.py`](../../scripts/acquire_usgs_pwgd_texas_snapshot.py).

## Results

- Seven ATB tables add 2,980 records; the Texas PWGD subset adds 18,844. Registry moved from 51 / 312,287 to **59 datasets / 334,111 rows** with 59 unique output hashes and zero rejected rows.
- Registry search `Smackover` returns 95 Texas sample records. Individual source sample values remain attached to exact sample IDs and do not imply recoverable resources.
- Data outputs are generated under `data/reference/downloads/` to keep the tracked-data cap unchanged. Import preflight verifies rights metadata, output hashes, row counts, unique keys and file size.

## Additional application-source research

| Source | Use for this project | Current decision |
|---|---|---|
| [USGS Energy Geochemistry Database v2](https://www.usgs.gov/data/energy-geochemistry-database) | 3,619,149 analyses from 111,791 samples; a high-value relational source for basin and source-rock research | USGS marks the release CC0, but bulk retrieval was not completed here and the Samples/Analysis/OrdersComments relationships and dictionary must be validated from the actual files before import. |
| [DOE Geothermal Data Repository](https://gdr.openei.org/) | Geothermal wells, chemistry, temperature, reservoir and project research | The U.S. Department of Energy describes the repository as free public access; each individual dataset still needs its record-level terms, scope and lineage reviewed. |
| [BSEE offshore mapping files](https://www.data.bsee.gov/Main/Mapping.aspx) | Offshore structures, platform and pipeline context | Public federal files may carry source conditions; the reviewed platform/pipeline metadata caution against treating them as official records or using them for navigation/legal decisions. No general CC licence was verified. |
| [PHMSA incident data](https://www.phmsa.dot.gov/data-and-statistics/pipeline/source-data) | Pipeline incident and safety-history screening | Public downloads are available, but an explicit open redistribution grant was not verified. Hold pending terms review. |
| [PHMSA National Pipeline Mapping System](https://www.npms.phmsa.dot.gov/PipelineData.aspx) | Transmission-pipeline GIS | GIS distribution is restricted to eligible agencies/operators; exclude it from an open repository. |

## Next step

Add utility service territories, annual sales/customer context and reliability data for data-center/power-site screening; keep these context signals separate from a facility interconnection approval or deliverability opinion. See [iteration 9](open-data-expansion-iteration-9.md).
