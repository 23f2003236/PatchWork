import assert from 'node:assert/strict'
import { chromium } from '@playwright/test'

const browser = await chromium.launch({ channel: 'chrome' })
try {
  for (const width of [1440, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 940 }, offline: true })
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto(new URL('../../dist/scorecard.html', import.meta.url).href)
    const rows = page.locator('details')
    assert.equal(await rows.count(), 30)
    assert.equal(await page.locator('.stripe i').count(), 60)
    await page.screenshot({ path: 'dist/scorecard-' + width + '.png' })
    await page.getByLabel('Outcome').selectOption({ label: 'Loop only' })
    assert.equal(await rows.count(), 11)
    await page.getByLabel('Category').selectOption('import')
    assert.equal(await rows.count(), 3)
    await page.getByLabel('Search cases').fill('decode')
    assert.equal(await rows.count(), 1)
    await rows.locator('summary').click()
    assert.match(await rows.innerText(), /NEW_IMPORT_OR_CALL/)
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width)
    assert.deepEqual(errors, [])
    await page.close()
    console.log('Verified offline scorecard at width', width)
  }
} finally {
  await browser.close()
}
