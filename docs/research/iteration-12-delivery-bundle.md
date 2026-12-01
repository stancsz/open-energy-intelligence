# Iteration 12 — revision-bound delivery evidence bundle

**Candidate plan artifact:** `docs/plans/open-data-expansion-iteration-12.md` — SHA-256 `5e480ae4d6aa8adca951b92451db34e3593712b00d66a74a03a4a7fcec549e58`  
**Purpose:** independent check log and artifact index for the scoped USGS EGDB delivery review. The referenced `iteration12-artifact-manifest.json` records hashes and byte sizes for the plan, source evidence, imported outputs, build and live checks.

CC0/Registry match; source 116,776/3,771,996; Texas 6,164 samples / 114,320 analyses, zero misses; two API passes/table; browser loaded built JS SHA `04e4a5b0520a70e49fecec4c0360d7ca99365acd437feff4cdd9bdd452b90671` and UI counts match; history limits/open gates explicit; log and plan are separate.
Build/UI: browser loaded the built `index-BDvXStJp.js` (SHA-256 `04e4a5b0520a70e49fecec4c0360d7ca99365acd437feff4cdd9bdd452b90671`); searches returned 6,164 / 114,320 rows.
Digest separation: this bundle is the check log; `docs/plans/open-data-expansion-iteration-12.md` is the checked artifact. The manifest records their distinct paths, hashes and sizes.

## Official source and extract

- Release: [Energy Geochemistry Database (ver. 2.0, September 2026)](https://www.usgs.gov/data/energy-geochemistry-database-ver-20-september-2026), DOI [`10.5066/P1WNUHWO`](https://doi.org/10.5066/P1WNUHWO), release page records `CC0 1.0 Universal`; data cutoff `2023-12-31`.
- The landing page reports 111,791 samples / 3,619,149 analyses. The downloaded CSV files contain 116,776 populated, unique Samples rows and 3,771,996 Analysis rows; the one empty logical Samples record and the version/count discrepancy are preserved in the source inspection.
- Source archive SHA-256: `cf07eeede8d8fed82088950bb762ff236f27a83cfd7659492a6e5c5e8d4aeb29`; seven-table dictionary archive SHA-256: `2e069ee0b43f2a24f6fe9fdb8426ada1ea18b48b412702e1b4dc57636f84753f`. Both CRC checks passed. Source URLs, MD5 values, member names and the empty-row logical/physical line numbers are in `iteration-12-source-inspection.json`.
- Filter: `Samples.STATE/Province.strip().casefold() == "texas"`; exact composite key: `(OrderID, SampleNumber)`. It selects 6,164 samples; 6,129 have analyses and 35 do not. It selects 114,320 analyses with `0` join failures. The 1,122 unmatched national analysis keys remain unassignable.
- The rows are historic laboratory context, not current production, reserves, asset ownership or a validated join to current wells/leases/permits. Methods, qualifiers and result codes vary; coordinate limitations are documented in the plan and readback evidence.

## Registry metadata and two-pass readback

| Registry dataset | Dataset ID | Import ID | Rows | Rights / terms | Data as of | Output SHA-256 |
|---|---|---|---:|---|---|---|
| USGS Energy Geochemistry Database v2.0 (Texas samples) | `56bdfd33-d5ba-4f31-b3a8-e6cd9357eb39` | `9bece071-98e5-46f0-b476-94ce3d231fb2` | 6,164 | `documented`, `CC0 1.0 Universal; source: U.S. Geological Survey` | 2023-12-31 | `4a7bab899995ff83d41544f555db4061cacfaab574b78b1b8a6944b2eddca537` |
| USGS Energy Geochemistry Database v2.0 (Texas analyses) | `613e3156-b321-4e1c-ad1e-66edd6ac451f` | `2095c053-47f9-4b6c-b8ff-e19a8decd173` | 114,320 | `documented`, `CC0 1.0 Universal; source: U.S. Geological Survey` | 2023-12-31 | `07ec2f76ad6600772c033532062a43fdd311ad09b594149bdd040bcd77e7997e` |

- API import records: both datasets have zero rejected rows; source URL is the official USGS release URL. The API returned `rights_state=documented`, the CC0 label and the exact source/output hashes shown above. The independent machine report is `data/reference/downloads/usgs_egdb_v2_registry_readback.json` with SHA-256 `7c60f40eaecc1362006a651453ad7d10c9ca4583edb22ac3a891edb5535be8b7`.
- Readback status: `two complete row-hash API readbacks per dataset passed`. Samples: 2 complete passes, 7 pages each, 6,164 rows; identical ordered-key/hash digest `d238871b962a755f2c5bec23552733c2f131770662eff90d9f8eb63a1f5a8e65`. Analyses: 2 complete passes, 115 pages each, 114,320 rows; identical ordered-key/hash digest `e35103daa2060bd568fd67f5f6a525be05ec39c6a4d1c1b7ca72237151d34403`. Every local source key, full attribute hash and registered metadata matched.

## Build, live API, and browser evidence

- Frontend source: `web/src/RegistryDesk.tsx` SHA-256 `721fea9ac399bb7d1a4d5e64425b1aebdb5432c64f485d98bf068bb8b9bcd095`; `web/src/App.tsx` SHA-256 `94f41fef7539e59b820f0c17407c646066c306a061f9cf54bf5482f9f78512a1`. `npm run build` succeeded with TypeScript and Vite 8.4.0 (1,572 modules); raw output is `data/reference/downloads/iteration12-web-build.log` SHA-256 `65e1242eb0bc2ec4ab1fb2827119b5e9404bbbcd9ff38f460ab32c1c45b37f48`.
- Built JavaScript `web/dist/assets/index-BDvXStJp.js` SHA-256 `04e4a5b0520a70e49fecec4c0360d7ca99365acd437feff4cdd9bdd452b90671`; CSS SHA-256 `d3d9c5d2d1ab6f457f2f7d34493db193fbbc601aa74db37412a9c85ffbc57149`. The visible page loaded `/assets/index-BDvXStJp.js`. Docker web image SHA-256 `sha256:9d7f4f32c53f9d22b7b7fa8372db342cc42303b29292676f982f6e4be8d9755d`; the captured Compose state shows API and DB healthy and web running. Health JSON SHA-256 `0fd7058d7dd95f6444bb0b20862cf34d57284bf25a484861162a44f86f811d6c`; Compose JSONL SHA-256 `6a9b291b1a798c2e7a025f9575ed5f2ae9e6b3685fef6e1dc31f84646f408d2c`.
- Live browser record is `data/reference/downloads/iteration12-ui-check.log` SHA-256 `f91769b7ff34e9fbdff58be4819a223c3f5a29c69ad662876cf4ff6bc613d5ce`. It records the app URL, loaded asset, 18 scenario starters, exact sample search `STATE/Province=Texas` → 6,164 rows, and opened detail `USGS-EGDB-v2-SAMPLE:["04040","04040001"]` with logical row 4,020 / ordinal 4,019 / physical line 4,063. It also records analysis search `joined_sample_state=Texas` → 114,320 rows and opened source key `USGS-EGDB-v2-ANALYSIS:EnergyGeoChemDB-CSV Files/Analysis_OrderIDs 00003-99043.csv:10925`, sample key `USGS-EGDB-v2-SAMPLE:["01003","01003001"]`, and logical/physical line 10,925.

## Open gates and next source

- Still open: RRC redistribution/transformation rights; a real Texas well-to-permit join; the 12+4 human pilot; hosted CI for the current revision; broader title/accounting/market/grid/global product coverage. No RRC fixed-width data were acquired. These gates are not marked complete by this increment.
- The post-acquisition application-fit scan is `docs/research/iteration-12-application-fit-scan.md` SHA-256 `ba030ec318622f531f7d28f628bc060486790562b2bd277708f0d84f4b723d8b`. It records already-imported EIA pipeline-project/LNG data (no duplicates) and identifies USGS Permian Woodford/Barnett assessment data, DOI `10.5066/P13P5ZGT`, as the next unrepresented CC0 subsurface candidate; third-party-rights-gated series remain excluded.

The separate machine manifest includes the SHA-256 and byte size of each referenced document, source archive, generated extract, verifier/script, browser log, build log and compiled frontend asset. The bundle file itself is separately hashed in that manifest; it is not used as its own embedded digest.
