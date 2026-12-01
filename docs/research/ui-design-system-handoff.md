# OpenEnergy Intelligence UI design system handoff

**Status:** implementation exists in `web/src/design-system.css`; eight editable code-to-canvas frames are in the Figma review file, alongside a native `Native Design System` page. The native page contains 31 shared variables and a reusable two-variant Button component with Auto Layout and bound color, spacing and radius tokens. Native chips, cards, navigation, evidence traces, form controls and state patterns remain to be authored. Figma MCP authoring hit the Starter seat limit, so the completed native work was made in the authenticated ChatGPT in-app Figma editor. This document remains the implementation handoff for expanding the component library.

## Design intent

Build an energy intelligence desk for analysts who need to turn a location or record query into a source-aware review and a bounded export. The interface should feel like a calm technical field notebook: mineral paper surfaces, deep evergreen navigation, sage evidence states, and copper for attention. Keep the analyst's evidence trail visible beside the result so a visually plausible point or line is never mistaken for verified ownership or a confirmed relationship.

Use plain language for the first action. Keep advanced data controls available without making them the default entry point. Do not imitate Enverus or peer product visual identities.

## Foundations

| Token | Value | Use |
|---|---|---|
| `ink` | `#1b3029` | Main text and heading color |
| `ink-soft` | `#344a40` | Secondary titles |
| `muted` | `#607167` | Supporting text with readable contrast |
| `line` | `#dce3d9` | Panel and control boundaries |
| `paper` | `#fffefa` | Cards, forms and dialogs |
| `canvas` | `#f2f2eb` | Main application background |
| `green` | `#245341` | Primary actions and links |
| `green-dark` | `#173b30` | Navigation and high emphasis |
| `green-soft` | `#e9f0e8` | Selected and low-risk states |
| `sage` | `#dce8d9` | Supporting evidence surface |
| `copper` | `#b85f43` | Precision warnings and review cues |
| `copper-soft` | `#f7ede6` | Caution callout surface |

Typography follows the implementation: Inter/system sans for controls and analytical content; Georgia for large workspace headings and secondary editorial titles. Use tabular numerals for counts and monospace only for IDs, hashes and raw JSON.

Use an 8px spacing rhythm, with 4px and 6px exceptions for dense metadata. Standard panel radius is 11px; controls are 8px. Analytical inputs and primary buttons should be at least 40px tall on desktop and 42px tall on mobile. Focus is a 3px copper outline with a 3px offset. Respect `prefers-reduced-motion`.

## Figma pages and frames

The following are the intended native Figma pages and frames. The current file has one Figma page containing eight editable code-to-canvas frames listed in **Figma file state**; the foundations and component library have visual specimens but not native reusable instances:

1. **Foundations** — palette variables, type scale, spacing, radii, focus and surface elevation.
2. **Components** — workspace navigation, buttons, filters, status/provenance chips, cards, source trace, map/list switch, table rows, review callouts, JSON disclosure, dialogs and empty/loading/error states.
3. **Field Desk** — `1440 × 900` primary source-backed Saskatchewan corridor state; also `390 × 844` with filter disclosure and map/list toggle.
4. **Workflow Lab** — `1440 × 900` schema-generated scalar inputs, nested JSON disclosure, run state, output digest and human review actions.
5. **Data Registry** — `1440 × 900` record discovery, scenario search, exact-match controls and selected source record.
6. **Evidence Desk** — `1440 × 900` local document intake, evidence library, page text and reviewable annotation.
7. **Prototype and QA** — workspace navigation, filter→record→source inspection→case export, mobile list/detail/export, keyboard focus and accessibility checklist.

Use Auto Layout for every reusable shell, card, form group, row, and callout. Keep maps and source geometry as editable vectors where practical. Use components with default, hover, focus, selected, disabled, empty, loading and error states; use variants for status.

## Native foundations and component delivered

The Figma file has an `OpenEnergy Foundations` variable collection with 31 variables: 12 primitive color values, 6 spacing values, 3 radius values, and 10 semantic color values. The native `Button` component set has `Style=Primary` and `Style=Secondary` variants. Each variant uses horizontal Auto Layout, 16px horizontal padding (`primitive/space/4`), 12px vertical padding (`primitive/space/3`), and the 8px control radius (`primitive/radius/control`). Primary fill uses `semantic/action/primary` and its label uses `primitive/color/paper`; the secondary surface and stroke use paper and primary-action tokens, while its label uses `semantic/text/primary`. The component set was exported from Figma for review at `docs/assets/figma-native-export/Button.png`.

The native component set is a verified starting point, not completion of the full component inventory above. Status/provenance chips, record and evidence cards, source trace, workspace navigation, map/list switch, form controls, and empty/loading/error variants remain open. The eight product frames on `Page 1` continue to be editable raw layers; they have not been converted into an interactive prototype or rebuilt from the native component library.

## Screen anatomy

### Field Desk

- Persistent shell: brand, four workspace buttons, Product map, Local workspace status, Add data and About.
- Short page title and one-sentence task description.
- Summary strip with record count, dataset count, and local-storage/privacy status.
- Filter panel; map and record register as the central work area; source inspector to the right.
- Show source dataset, publisher date, retrieval date, source link, rights label, SHA-256 prefix and geometry precision together in the inspector.
- Case export must encode the exact active filter set and include a source/quality receipt.
- Mobile prioritizes collapsible filters, map/list switching, row selection and the source inspector.

### Workflow Lab

- Capability library, deterministic input editor and recent-run history.
- Render simple JSON Schema string, enum, number, integer and boolean properties as form controls.
- Keep arrays, objects and unsupported schema unions editable in a disclosed full JSON editor.
- Keep version, unit basis, source references, run state, hashes and human review status visible.

### Data Registry and Evidence Desk

- Registry: source-record search and filters, source import metadata, scenario starters, exact-match review and relationship proposal.
- Evidence: local document intake, searchable library, page-anchored verbatim span, source metadata and human review.
- Retain terms, source owner, dates and non-inference language where a user may otherwise overread a match or location.

## Research patterns applied

- Open Energy Platform: topic-oriented energy-data discovery and filtering.
- OpenElectricity: separate geographic facility discovery from region comparison.
- Open Energy Dashboard: plain-language discoverability for less-technical energy users.
- Emoncms: persistent navigation across task-specific modules.

These patterns inform interaction structure only. They are not a ranking benchmark and do not validate user value.

## Acceptance evidence

- Automated axe checks report no critical or serious findings on Field Desk desktop/mobile and on each of the four desktop workspaces.
- Playwright checks 1440 × 900, 768 × 1024 and 390 × 844 for primary overflow; keyboard checks the skip link and record selection.
- A real local Saskatchewan corridor run checks source-backed pipeline and incident records and verifies exact case export bounds and filter receipt.
- Three external target-user sessions remain required before making claims about usability or top-5% peer standing.

## Figma file state

File: [OpenEnergy Intelligence | Editable Product UI](https://www.figma.com/design/FU9g8fbAKyqKyqtrb0YwbD)

On 2026-11-30, code-to-canvas imports completed for Field Desk desktop (`4-2`), Field Desk mobile (`5-2`), Workflow Lab (`6-2`), Data Registry (`7-2`), Evidence Desk (`8-2`), Foundations (`10-2`), Components (`11-2`), and Prototype/QA (`13-2`). The original `Page 1` has eight named editable raw-layer frames. The desktop/mobile Field Desk frames and Prototype/QA storyboard were visually inspected in the Figma browser canvas; observed sizes are `1280 × 1744`, `390 × 844`, and `1280 × 1219`. The Prototype/QA frame contains the desktop and mobile flow, bounded Saskatchewan case receipt, keyboard/accessibility checklist, and automated QA results; it is a static storyboard, not a clickable prototype. The `Native Design System` page has the 31-variable collection and two-variant native Button component described above. The other five imported frames were not individually inspected on-canvas, and the product frames remain separate from the native component set. The authenticated account is on the Starter plan with a Full seat; Figma's rate-limit documentation lists no MCP calls for Full/Dev seats on Starter, and the read attempt returned the Starter-plan limit error. Native work was therefore authored through the Figma editor in the ChatGPT in-app browser. Do not describe the code-to-canvas captures as native component instances or as proof of usability.
