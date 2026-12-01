import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page, type Route } from '@playwright/test'

type Asset = {
  id: string
  dataset_id: string
  source_key: string
  record_type: string
  name: string
  operator: string | null
  county: string | null
  status: string | null
  latitude: number | null
  longitude: number | null
  geometry_type: string
  geometry: { type: 'LineString'; coordinates: number[][] } | { type: 'Point'; coordinates: number[] }
  location_datum: string
  location_reliability: string | null
  location_granularity: string
  attributes: Record<string, unknown>
  dataset_name: string
  source_url: string
  data_as_of: string
  rights_state: string
  terms_label: string
  sha256: string
  dataset_retrieved_at: string
}

const assets: Asset[] = [
  {
    id: 'ui-pipeline-1', dataset_id: 'ui-pipeline', source_key: 'TEST-PIPE-01', record_type: 'pipeline',
    name: 'Synthetic corridor segment', operator: null, county: 'Kindersley', status: 'Illustrative',
    latitude: null, longitude: null, geometry_type: 'LineString',
    geometry: { type: 'LineString', coordinates: [[-108.4, 52.2], [-108.0, 52.6], [-107.7, 52.8]] },
    location_datum: 'WGS84', location_reliability: null, location_granularity: 'best-fit line (synthetic fixture)',
    attributes: { fixture: true, source_key: 'TEST-PIPE-01' }, dataset_name: 'Saskatchewan pipelines (pilot AOI)',
    source_url: 'https://example.invalid/pipeline-fixture', data_as_of: '2026-11-30', rights_state: 'synthetic',
    terms_label: 'Synthetic fixture. No external source rights apply.', sha256: 'a'.repeat(64), dataset_retrieved_at: '2026-11-30T00:00:00Z',
  },
  {
    id: 'ui-incident-1', dataset_id: 'ui-incident', source_key: 'TEST-INCIDENT-01', record_type: 'reported_incident',
    name: 'Synthetic reported incident', operator: null, county: 'Kindersley', status: 'Reported',
    latitude: 52.48, longitude: -108.15, geometry_type: 'Point',
    geometry: { type: 'Point', coordinates: [-108.15, 52.48] },
    location_datum: 'WGS84', location_reliability: null, location_granularity: 'approximate centroid (synthetic fixture)',
    attributes: { fixture: true, source_key: 'TEST-INCIDENT-01' }, dataset_name: 'Saskatchewan reported incidents (pilot AOI)',
    source_url: 'https://example.invalid/incident-fixture', data_as_of: '2026-11-30', rights_state: 'synthetic',
    terms_label: 'Synthetic fixture. No external source rights apply.', sha256: 'b'.repeat(64), dataset_retrieved_at: '2026-11-30T00:00:00Z',
  },
]

async function json(route: Route, value: unknown) {
  await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(value) })
}

async function installApiFixture(page: Page, exportUrls: string[] = []) {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname

    if (path === '/api/v1/assets') {
      const type = url.searchParams.get('record_type')
      const query = (url.searchParams.get('q') || '').toLowerCase()
      const items = assets.filter((asset) => (!type || asset.record_type === type) && (!query || `${asset.name} ${asset.source_key}`.toLowerCase().includes(query)))
      return json(route, { items })
    }
    if (path === '/api/v1/summary') return json(route, { asset_count: assets.length, dataset_count: 2, well_count: 0, permit_count: 0 })
    if (path === '/api/v1/imports') return json(route, { items: [] })
    if (path === '/api/v1/counties') return json(route, { items: ['Kindersley'] })
    if (path === '/api/v1/datasets') return json(route, { items: [
      { dataset_id: 'ui-pipeline', name: 'Saskatchewan pipelines (pilot AOI)', asset_count: 1, rights_state: 'synthetic' },
      { dataset_id: 'ui-incident', name: 'Saskatchewan reported incidents (pilot AOI)', asset_count: 1, rights_state: 'synthetic' },
    ] })
    if (path === '/api/v1/registry/entities') return json(route, { items: [], count: 0 })
    if (path === '/api/v1/registry/datasets') return json(route, { items: [] })
    if (path === '/api/v1/products') return json(route, { items: [], count: 134 })
    if (path === '/api/v1/workflows') return json(route, { items: [{
      workflow_id: 'ui-fixture-workflow', family: 'Synthetic fixtures', title: 'UI fixture workflow',
      description: 'Used to verify schema-backed workflow controls.', version: '1.0.0', execution: 'Deterministic fixture calculation',
      input_schema: { type: 'object', properties: {
        project_name: { type: 'string', title: 'Project name' },
        target_rate: { type: 'number', title: 'Target rate', minimum: 0 },
        locations: { type: 'array', title: 'Locations', items: { type: 'object' } },
      }, required: ['project_name', 'target_rate', 'locations'] },
      example: { project_name: 'Synthetic area', target_rate: 18.5, locations: [{ name: 'North pad', acres: 80 }] },
    }], engine_version: 'fixture' })
    if (path === '/api/v1/workflow-runs') return json(route, { items: [] })
    if (path === '/api/v1/evidence-documents') return json(route, { items: [] })
    if (path === '/api/v1/cases/export') {
      exportUrls.push(url.toString())
      return json(route, { type: 'FeatureCollection', features: [], openenergy_case: { fixture: true } })
    }
    return json(route, { items: [] })
  })
}

async function criticalAccessibilityViolations(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze()
  return results.violations
    .filter((violation) => violation.impact === 'critical' || violation.impact === 'serious')
    .map((violation) => ({ id: violation.id, impact: violation.impact, nodes: violation.nodes.map((node) => node.target) }))
}

test('area screening preserves provenance and exports the exact filtered case', async ({ page }) => {
  const exportUrls: string[] = []
  await installApiFixture(page, exportUrls)
  await page.goto('/?demo=saskatchewan-corridor')

  await expect(page.getByRole('heading', { name: 'Area screening' })).toBeVisible()
  await expect(page.getByRole('table')).toContainText('Synthetic corridor segment')
  await page.getByRole('row', { name: /Synthetic corridor segment/ }).click()
  await expect(page.getByText('best-fit line (synthetic fixture)', { exact: true })).toBeVisible()
  await expect(page.getByText('Saskatchewan pipelines (pilot AOI)', { exact: true })).toBeVisible()
  await expect(page.getByText('Synthetic fixture. No external source rights apply.')).toBeVisible()

  await page.getByLabel('Record class').selectOption('reported_incident')
  await expect(page.getByRole('table')).toContainText('Synthetic reported incident')
  await expect(page.getByRole('table')).not.toContainText('Synthetic corridor segment')
  await page.getByRole('button', { name: /Case/ }).click()
  await expect.poll(() => exportUrls.length).toBe(1)
  const exported = new URL(exportUrls[0])
  expect(exported.searchParams.get('record_type')).toBe('reported_incident')
  expect(exported.searchParams.get('bbox')).toBe('-108.5,52,-107.5,53')
})

test('shared navigation opens each workspace and global actions', async ({ page }) => {
  await installApiFixture(page)
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'Field desk', exact: true })).toHaveAttribute('aria-pressed', 'true')

  await page.getByRole('button', { name: 'Workflow lab', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Workflow lab', level: 1 })).toBeVisible()
  expect(await criticalAccessibilityViolations(page)).toEqual([])
  await page.getByRole('button', { name: 'Data registry', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Data registry', level: 1 })).toBeVisible()
  expect(await criticalAccessibilityViolations(page)).toEqual([])
  await page.getByRole('button', { name: 'Evidence desk', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Evidence desk', level: 1 })).toBeVisible()
  expect(await criticalAccessibilityViolations(page)).toEqual([])

  await page.getByRole('button', { name: 'Products 134' }).click()
  await expect(page.getByRole('dialog', { name: /product/i })).toBeVisible()
  await page.getByRole('button', { name: 'Close product map' }).click()
  await page.getByRole('button', { name: 'Add data' }).click()
  await expect(page.getByRole('dialog', { name: 'Add a local dataset' })).toBeVisible()
})

test('secondary workspaces preserve the shared shell across desktop, tablet, and mobile widths', async ({ page }) => {
  await installApiFixture(page)
  await page.goto('/')

  const workspaces = [
    { button: 'Workflow lab', heading: 'Workflow lab', screenshot: 'workflow-lab' },
    { button: 'Data registry', heading: 'Data registry', screenshot: 'data-registry' },
    { button: 'Evidence desk', heading: 'Evidence desk', screenshot: 'evidence-desk' },
  ]
  const widths = [1440, 768, 390]

  for (const workspace of workspaces) {
    await page.getByRole('button', { name: workspace.button, exact: true }).click()
    await expect(page.getByRole('heading', { name: workspace.heading, level: 1 })).toBeVisible()
    expect(await criticalAccessibilityViolations(page)).toEqual([])
    await page.screenshot({ path: `../.ui-test-results/${workspace.screenshot}-desktop.png` })

    for (const width of widths) {
      await page.setViewportSize({ width, height: width === 768 ? 1024 : width === 390 ? 844 : 900 })
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1)
      expect(overflow, `${workspace.heading} overflows at ${width}px`).toBe(false)
    }
    await page.setViewportSize({ width: 1440, height: 900 })
  }
})

test('desktop and mobile layouts pass critical WCAG checks without page overflow', async ({ page }) => {
  await installApiFixture(page)
  await page.goto('/')

  await expect(page.getByRole('heading', { name: 'Area screening' })).toBeVisible()
  expect(await criticalAccessibilityViolations(page)).toEqual([])
  const desktopOverflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1)
  expect(desktopOverflow).toBe(false)

  await page.setViewportSize({ width: 768, height: 1024 })
  const tabletOverflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1)
  expect(tabletOverflow).toBe(false)

  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByRole('button', { name: 'Show filters' })).toBeVisible()
  await page.getByRole('button', { name: 'Show filters' }).click()
  await expect(page.getByLabel('Find a record')).toBeVisible()
  await page.getByRole('button', { name: 'Hide filters' }).click()
  await page.getByRole('button', { name: /Records/ }).click()
  await expect(page.locator('.records-card')).toBeVisible()
  const mobileOverflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1)
  expect(mobileOverflow).toBe(false)
  expect(await criticalAccessibilityViolations(page)).toEqual([])
})

test('workflow inputs follow the published schema and preserve nested JSON', async ({ page }) => {
  await installApiFixture(page)
  await page.goto('/')
  await page.getByRole('button', { name: 'Workflow lab', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'UI fixture workflow' })).toBeVisible()

  await page.getByLabel(/Project name/).fill('Reviewed area')
  await page.getByLabel(/Target rate/).fill('24.75')
  await page.getByText('Advanced JSON · nested records and lists').click()
  const jsonInput = page.getByLabel('UI fixture workflow input JSON')
  await expect(jsonInput).toHaveValue(/Reviewed area/)
  await expect(jsonInput).toHaveValue(/"target_rate": 24\.75/)
  await expect(jsonInput).toHaveValue(/"locations": \[/)
})

test('keyboard users can skip the shell and open a source-backed record', async ({ page }) => {
  await installApiFixture(page)
  await page.goto('/?demo=saskatchewan-corridor')
  const skipLink = page.getByRole('link', { name: 'Skip to workspace' })

  await page.keyboard.press('Tab')
  await expect(skipLink).toBeFocused()
  const focusOutline = await skipLink.evaluate((element) => Number.parseFloat(getComputedStyle(element).outlineWidth))
  expect(focusOutline).toBeGreaterThanOrEqual(3)
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#workspace-content$/)
  expect(await page.evaluate(() => document.activeElement?.id)).toBe('workspace-content')

  const pipelineRow = page.getByRole('row', { name: /Synthetic corridor segment/ })
  await pipelineRow.focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('.inspector')).toContainText('Saskatchewan pipelines (pilot AOI)')
})
