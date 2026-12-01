# Showcase verification — 2026-11-29

Candidate is the local worktree based on `f618b6427729304445cbd48077f3b8af3a52a3f7` with in-progress application changes and the showcase documentation. Scope is the read-only screening and export experience. The research baseline remains manual screening against an exact source snapshot. This check uses the bundled synthetic fixture and measures correctness only.

| Check | Procedure and observed result | Status |
| --- | --- | --- |
| Build and start | Built and started a separate Compose project with fresh database storage. Health endpoint reported application and database OK. | Pass |
| Backend | Ran local virtualenv Python with `-m pytest -q`. All 59 tests passed. | Pass |
| Screening and export | Loaded the bundled fixture via the demo endpoint. Accepted 12 of 12 rows. In Chrome, selected Andrews, opened the source inspector and downloaded CSV. CSV contained exactly `SYN-TX-001` and `SYN-TX-002`, both marked synthetic. | Pass |
| Invalid input | Queried assets with `bbox=bad`. HTTP 422 returned. | Pass |
| Screenshot | Captured the current local app at 1440 px with the Andrews filter and source inspector. County filter and CSV controls remained visible at 390 px. | Pass for checked app controls |
| Human benchmark and AI client integration | See [pilot run sheet](human-pilot-run-sheet.md) and [roadmap](../plans/enverus-open-source-plan.md). Human time savings, cost per successful task and cross-client operation need separate evidence. | Unverified |
| Publication and independent verification | Hosted README rendering, candidate CI, publication metadata and independent replication need review on a frozen release candidate. | Unverified |

## Images

- [Cover](../assets/west-texas-concept.png) was generated with ImageGen for this project. The prompt requested an aerial West Texas onshore well pad at dawn with restrained navy and ochre and no lettering. The fictional site provides editorial context.
- [Screening result](../assets/andrews-screening.png) is a Chrome capture of the local app using the bundled synthetic fixture. Regenerate by running the README example, selecting Synthetic Cedar 2H and capturing the map and source inspector.
