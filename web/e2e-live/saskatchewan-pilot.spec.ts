import { expect, test } from '@playwright/test'

test('real Saskatchewan corridor review exports the exact source-backed incident case on desktop and mobile', async ({ page }) => {
  test.setTimeout(90_000)
  const pageErrors: string[] = []
  const consoleErrors: string[] = []
  const httpErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('console', (message) => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('response', (response) => { if (response.status() >= 400) httpErrors.push(`${response.status()} ${response.url()}`) })

  const initialAssetsResponse = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/v1/assets' && url.searchParams.get('bbox') === '-108.5,52,-107.5,53' && !url.searchParams.has('record_type')
  })
  await page.goto('/?demo=saskatchewan-corridor')
  const initialResponse = await initialAssetsResponse
  expect(initialResponse.ok()).toBe(true)
  const initialPayload = await initialResponse.json()
  expect(initialPayload.items).toHaveLength(97)
  await expect(page.getByRole('heading', { name: 'Area screening' })).toBeVisible()
  await expect(page.getByRole('table')).toContainText('02.0305.300 MAYFAIR NPS 2 LATERAL', { timeout: 20_000 })
  await expect(page.getByRole('table').locator('tbody tr')).toHaveCount(7)

  await page.getByRole('row', { name: /02\.0305\.300 MAYFAIR NPS 2 LATERAL/ }).click()
  const inspector = page.locator('.inspector')
  await expect(inspector).toContainText('Saskatchewan pipelines (pilot AOI)')
  await expect(inspector).toContainText('Licensed pipeline line; publisher describes geometry as best-fit and subject to updates.')
  await expect(inspector).toContainText('SHA-256')

  const incidentFilterResponse = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === '/api/v1/assets' && url.searchParams.get('record_type') === 'reported_incident'
  })
  await page.getByLabel('Record class').selectOption('reported_incident')
  const incidentResponse = await incidentFilterResponse
  expect(incidentResponse.ok()).toBe(true)
  const incidentPayload = await incidentResponse.json()
  expect(incidentPayload.items).toHaveLength(53)
  expect(incidentPayload.items.every((item: { record_type: string }) => item.record_type === 'reported_incident')).toBe(true)
  await expect(page.getByRole('table')).toContainText('11883|Legacy2025', { timeout: 20_000 })
  await expect(page.getByRole('table')).toContainText('Approximate point')
  await expect(page.getByRole('table').locator('tbody tr')).toHaveCount(7)
  await page.getByRole('table').locator('tbody tr').first().click()
  await expect(inspector).toContainText('Saskatchewan reported incidents (pilot AOI)')
  await expect(inspector).toContainText('Reported incident point; pre-IRIS legacy records may use a legal-subdivision centroid.')
  await expect(inspector).toContainText('SOURCE-KEY LINK CANDIDATES')

  const responsePromise = page.waitForResponse((response) => response.url().includes('/api/v1/cases/export'))
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: /Case/ }).click()
  const [response, download] = await Promise.all([responsePromise, downloadPromise])
  expect(response.ok()).toBe(true)
  expect(download.suggestedFilename()).toBe('openenergy-case-bundle.geojson')
  const responseUrl = new URL(response.url())
  expect(responseUrl.searchParams.get('record_type')).toBe('reported_incident')
  expect(responseUrl.searchParams.get('bbox')).toBe('-108.5,52,-107.5,53')
  const bundleResponse = await page.request.get(response.url())
  expect(bundleResponse.ok()).toBe(true)
  const bundle = await bundleResponse.json()
  expect(bundle.openenergy_case.selection.matched_record_count).toBe(53)
  expect(bundle.openenergy_case.selection.filters.record_type).toBe('reported_incident')
  expect(bundle.openenergy_case.selection.filters.bbox_wgs84).toEqual([-108.5, 52, -107.5, 53])
  expect(bundle.openenergy_case.sources).toEqual(expect.arrayContaining([
    expect.objectContaining({ dataset_name: 'Saskatchewan reported incidents (pilot AOI)', record_count: 53, rights_state: 'documented' }),
  ]))
  expect(bundle.openenergy_case.quality_report.location_notes).toContain('Reported incident point; pre-IRIS legacy records may use a legal-subdivision centroid.')
  expect(bundle.features).toHaveLength(53)
  expect(bundle.features.every((feature: { properties: { record_type: string } }) => feature.properties.record_type === 'reported_incident')).toBe(true)
  await page.evaluate(() => {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
    document.documentElement.style.scrollBehavior = 'auto'
    document.body.style.scrollBehavior = 'auto'
    window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
  })
  await page.screenshot({ path: '../.ui-test-results/saskatchewan-field-desk-desktop.png' })

  await page.setViewportSize({ width: 390, height: 844 })
  await page.evaluate(() => window.scrollTo({ top: 0, left: 0, behavior: 'instant' }))
  await page.screenshot({ path: '../.ui-test-results/saskatchewan-field-desk-mobile-overview.png' })
  await page.getByRole('button', { name: /Records/ }).click()
  await page.getByRole('table').locator('tbody tr').first().click()
  await expect(inspector).toContainText('Saskatchewan reported incidents (pilot AOI)')
  await expect(page.getByRole('button', { name: /Case/ })).toBeVisible()
  const mobileResponsePromise = page.waitForResponse((item) => item.url().includes('/api/v1/cases/export'))
  const mobileDownloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: /Case/ }).click()
  const [mobileResponse, mobileDownload] = await Promise.all([mobileResponsePromise, mobileDownloadPromise])
  expect(mobileResponse.ok()).toBe(true)
  expect(mobileDownload.suggestedFilename()).toBe('openenergy-case-bundle.geojson')
  expect(pageErrors).toEqual([])
  expect(consoleErrors).toEqual([])
  expect(httpErrors).toEqual([])

  await page.locator('.inspector').scrollIntoViewIfNeeded()
  await page.screenshot({ path: '../.ui-test-results/saskatchewan-field-desk-mobile.png' })
})
