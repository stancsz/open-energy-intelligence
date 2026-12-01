# UI professionalization plan

**Status:** React implementation and automated gates delivered. The Figma file contains eight editable code-to-canvas frames plus a Native Design System page with 31 variables and a two-variant, Auto Layout Button component bound to color, spacing and radius tokens. External user sessions and the remaining native component patterns are still open gates.  
**Scope:** React workspaces and an editable Figma design system; no API or data changes.

## Question and decision

Can an independent energy analyst move from an area query to a source-aware, reviewable export with less visual scanning, while still understanding rights, precision, and uncertainty?

**Primary task:** open the Saskatchewan corridor view, inspect a pipeline or reported-incident record and its provenance/precision, then export the bounded case. Keep the existing data, filter semantics, API contract, and local-only behavior fixed. Continue through Workflow Lab, Data Registry, and Evidence Desk to make their shared shell and controls feel like one product.

Adopt the redesign when the first action is visually obvious, the four workspaces have consistent navigation and readable controls, the primary task remains functional at desktop and core mobile widths, the production build passes, and automated accessibility checks report no critical or serious issues. Do not interpret visual improvement as proof of top-5% rank, vendor parity, or user value; those remain governed by the independent benchmark and user-pilot gates in the iteration-14 roadmap.

## Baseline, evidence, and budget

- Baseline revision: `f618b6427729304445cbd48077f3b8af3a52a3f7`; the worktree already contains extensive uncommitted project work (111 changed paths) which must remain intact.
- Baseline build: `cd web; npm run build` passed before this iteration (TypeScript and Vite, 1,573 modules). Baseline `git diff --check` found only existing LF/CRLF notices.
- Existing interface evidence: the current Field Desk uses a large editorial header and summary-card row above a dense three-column map/register/detail workspace. Most form and metadata text is below 12px; controls are about 29–34px high. Workspace switching is in the page-action row rather than persistent navigation. The registry screen has substantial unused canvas at wide viewports.
- Budget: one focused UI iteration, with up to three targeted visual refinements after live desktop/mobile inspection. Reuse the current React/Vite stack. Add only browser-test and accessibility packages needed for repeatable checks.

## Implementation and validation

1. Create an editable Figma file with foundations, shared shell, Field Desk, Workflow Lab, Data Registry, Evidence Desk, and Prototype/QA frames. Define semantic colors, type, spacing, and reusable components. Use the live web capture only as a comparison aid; remove it from the deliverable after creating the editable composition.
2. Establish shared app navigation and action hierarchy. Replace the workbench's marketing-style hero with concise task context. Keep global Add data and Product map access, local-workspace status, and the independent-project/about note.
3. Refine Field Desk around area search, filters, map, result register, and record/source inspector. Keep rights, source links, hashes, and geometry precision visible. Provide deliberate empty, loading, error, and recovery states. Apply the shared shell/type/control system to Workflow Lab, Registry, and Evidence without changing their behavior.
4. Support 1440×900 analytical desktop layouts and 390×844 core mobile flows (search/filter, map/list switching, source inspection, and case review/export). Preserve desktop-first complex editing.
5. Add Playwright end-to-end coverage for the four workspace entry points and the area → provenance → exact-filter → case-export flow; add axe-core accessibility checks. Test 1440×900, 768×1024, and 390×844. Require build success, no clipped/overlapping primary controls, keyboard access and visible focus, WCAG 2.2 AA contrast/labels, and zero critical/serious automated findings.
6. Run the existing backend/API suite as a regression gate because the UI consumes its current contracts. Inspect browser console errors and execute the primary Saskatchewan corridor task against the existing local API/data. Do not mutate datasets or Compose volumes.

## Assumptions and limits

- English remains the initial UI language; spacing/layout should allow future localization.
- Preserve the current forest-green, mineral-paper, sage, and copper identity with stronger contrast and less decorative empty space.
- Use source-backed local records for live UI review. Label synthetic examples as synthetic and never imply that approximate geometry establishes a confirmed relationship.
- Three external target-user sessions are not available in this implementation run; record that gate as unverified rather than claiming usability evidence.
- No new backend/API contract, remote telemetry, remote data upload, external map tiles, deployment, commit, or push is included.

## Peer-pattern review (2026-11-30)

The review used product pages and first-party project documentation, not visual imitation:

- [Open Energy Platform database](https://openenergyplatform.org/database/) groups public energy data by topic and exposes search/filter controls. This informed keeping catalog discovery and source metadata close to the record list.
- [OpenElectricity facility guidance](https://docs.openelectricity.org.au/guides/facilities/) documents a map plus a searchable facility list with location, region, technology and capacity. Its [product introduction](https://docs.openelectricity.org.au/introduction/) separates facility discovery from region comparison. This informed the Field Desk map/register split and distinct workspace entry points.
- The [Open Energy Dashboard project page](https://oss-slu.github.io/projects/open_energy_dashboard/about) describes energy managers and sustainability professionals as target users and calls out ease of use for non-technical users. This informed readable labels, plain-language first actions and visible help text.
- The [Emoncms repository](https://github.com/emoncms/emoncms) documents a modular Inputs, Feeds, Graph, Dashboard and App product structure. This informed persistent task navigation and clearer module boundaries.

These are interface-pattern references only. They do not establish product rankings or user-value evidence, and this project does not reuse their branding.

## Delivery record

- Shared product shell, persistent navigation, task-focused Field Desk, global import/product actions, mobile map/list flow, focus treatment, readable controls and reduced-motion support are implemented in the React app.
- Workflow Lab renders scalar controls from the published workflow schema and keeps nested/list inputs available in an advanced JSON editor. The execution and review API contracts are unchanged.
- Data Registry and Evidence Desk use the shared surface, typography, spacing and control hierarchy. Their primary labels and supporting copy were revised after axe reported serious contrast failures; the evidence-type filter now has an accessible name.
- A live mobile review found the legacy fixed-height top bar overlapped the second navigation row and clipped the page title. The shared design system now allows the wrapped mobile header to grow; the 390 × 844 capture shows the title below both rows.
- Desktop screenshots showed the secondary workspaces repeated large promotional banners below their task headings. Those banners are removed to put the working panels higher in the viewport; Workflow Lab retains its workflow and engine versions beside the selected workflow title.
- A live filter review surfaced a stale-response race: an earlier, slower asset request could overwrite the newly selected record class. The Field Desk now ignores asset responses older than the latest filter request, and the live test asserts the filtered response payload as well as the rendered rows.
- Playwright coverage now includes the synthetic UI contract flows, shared-shell/layout checks for all four workspaces at desktop/tablet/mobile widths, and a separate local-live test against the source-backed Saskatchewan corridor dataset. The live test asserts the exact incident filter/bounds and the 53-record provenance/precision receipt on desktop and mobile.
- Three external target-user sessions remain unavailable and are unverified. Automated WCAG checks are a gate, not a usability study or complete conformance audit.
- Figma file: [OpenEnergy Intelligence | Editable Product UI](https://www.figma.com/design/FU9g8fbAKyqKyqtrb0YwbD). The file contains eight editable code-to-canvas frames on the original page: Field Desk desktop (`4-2`), Field Desk mobile (`5-2`), Workflow Lab (`6-2`), Data Registry (`7-2`), Evidence Desk (`8-2`), Foundations (`10-2`), Components (`11-2`), and Prototype/QA (`13-2`). A separate `Native Design System` page now contains the `OpenEnergy Foundations` collection (31 variables: 12 color, 6 spacing, 3 radius primitives and 10 semantic colors) and a reusable `Button` component set with `Primary` and `Secondary` variants. Both variants use horizontal/vertical Auto Layout, 16/12px tokenized padding, the shared 8px radius token, and bound semantic color tokens. The component export is saved at `docs/assets/figma-native-export/Button.png`. The two Field Desk frames and Prototype/QA storyboard were visually checked in the Figma browser canvas; the original captures remain editable raw layers rather than native workspace components. The selected desktop layer is `1280 × 1744`, not the planned `1440 × 900`; the `1280 × 1219` Prototype/QA storyboard is static, not an interactive prototype. The other five imported frames were not individually inspected on-canvas. Figma MCP authoring was unavailable under the connected Starter seat, so native editing was completed directly in the authenticated ChatGPT in-app Figma editor. The source specification in `docs/research/ui-design-system-handoff.md` records the implemented tokens and component, plus remaining native patterns.
- The Figma file is a review artifact; the coded React implementation is the source of truth. Native design-system authoring, canvas-level visual review, and three external target-user sessions remain open gates.

Final command results, live-data values, inspected desktop/mobile captures, and remaining validation limits are recorded in `docs/research/ui-professionalization-verification.md`.
