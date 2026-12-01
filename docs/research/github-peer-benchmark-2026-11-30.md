# GitHub peer cohort — 2026-11-30

## Finding

The initial reproducible cohort contains 22 public repositories with an SPDX software license, at least one push in the prior 18 months, and a meaningful relationship to energy data, assets, or operational workflows. The frozen rows and observed license/activity/adoption metadata are in [`github-peer-benchmark-2026-11-30.csv`](github-peer-benchmark-2026-11-30.csv).

This is a quality-reference cohort, not a list of 22 direct Enverus competitors. It intentionally separates direct data platforms from adjacent monitoring, modelling, market-data, and asset-registry products. It avoids repositories with no software license, `NOASSERTION`, CC0-only content, or no recent activity. Stars/forks are recorded as repository snapshots and are not included in the product score.

## Cohort composition

- **Direct energy-data products:** Open Energy Platform, InfDB, OpenElectricity, PUDL, and Open MaStR.
- **Adjacent application products:** OpenEnergyDashboard, Emoncms, OpenEMS, SOLECTRUS, HumanEnerDIA, and Open EMS.
- **Adjacent source/data workflows:** gridstatus, kardashev-py, MOTEL, OpenEnergyID, oemetadata, OMI, municipal heat-planning PDF processing, and energy technology catalogs.
- **Adjacent analysis platforms:** PyPSA and Calliope.

The GitHub pages support distinct reference dimensions: [Open Energy Platform](https://github.com/OpenEnergyPlatform/oeplatform) is a research-data interface; [InfDB](https://github.com/tum-ens/InfDB) describes geospatial, time-series, and graph support; [OpenElectricity](https://github.com/opennem/opennem) collects and serves public Australian energy-network data; [Open Energy Dashboard](https://github.com/OpenEnergyDashboard/OED) focuses on organization energy display; and [PUDL](https://github.com/catalyst-cooperative/pudl) publishes structured U.S. energy-system data. Adjacent repositories demonstrate that usable monitoring, telemetry, system modelling, and source-adapter workflows are established open-source categories, but they do not all solve the same field-intelligence tasks.

## Snapshot method

On 2026-11-30, public GitHub repository metadata was read for candidate repositories. The cohort is frozen with the source URL, SPDX license, `pushed_at`, stars, and forks so a later review can detect drift. The active window starts on 2025-05-30. An SPDX license is used as an automated screening signal; data, trademarks, and third-party content can have separate rights and must be audited separately.

The initial comparison should be rerun with at most three repositories per owner and with a sensitivity set limited to one repository per owner. The current cohort includes multiple project surfaces from OpenEnergyPlatform and OpenElectricity because their portal/API/UI components are separately deployable products; the owner-concentration sensitivity prevents that choice from biasing a final rank.

## Scoring status

The 100-point scorecard and task protocol are in [`iteration-14-top-5-percent-roadmap.md`](../plans/iteration-14-top-5-percent-roadmap.md). The project currently has a builder-estimated **78/100 baseline**. The 22 peers have not yet been scored by the same runnable task protocol; therefore no percentile, top-5% rank, peer superiority claim, or completed blind comparison is asserted.

Next evidence needed: two non-builder reviewers, a common pinned release window, the six runnable tasks in the plan, raw result sheets, disagreement resolution, and at least three target-user field sessions. Repositories that cannot run a relevant task stay visible with a reason; they are not silently removed after observing their score.
