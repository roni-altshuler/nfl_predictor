import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import path from 'node:path'

const require = createRequire(path.join(process.env.BROWSER_TEST_MODULE_ROOT || process.cwd(), 'package.json'))
const { chromium } = require('playwright')
const base = process.env.BASE_URL || 'http://127.0.0.1:3012'
const years = require(path.resolve('backend/data/college/index.json'))
const data = require(path.resolve('backend/data/college/' + years[0] + '.json'))
const browser = await chromium.launch({ headless: true,
  ...(process.env.BROWSER_EXECUTABLE_PATH ? { executablePath: process.env.BROWSER_EXECUTABLE_PATH } : {}) })
try {
  for (const width of [320, 1440]) {
    const page = await browser.newPage({ viewport: { width, height: 930 }, reducedMotion:'reduce' })
    const errors = []
    page.on('pageerror', e => errors.push(e.message))
    page.on('console', msg => { if (msg.type() === 'error' && !/Failed to load resource|net::ERR_/i.test(msg.text())) errors.push(msg.text()) })
    page.setDefaultTimeout(15000)
    const select = name => page.getByRole('combobox', { name, exact:true })
    async function check(screen) {
      await page.evaluate(() => document.fonts.ready)
      if (process.env.SCREENSHOTS) await page.screenshot({ path:process.env.SCREENSHOTS + '/' + screen + width + '.png' })
      await page.addScriptTag({path: require.resolve('axe-core/axe.min.js')})
      const issues = await page.evaluate(async () => {
        const audit = await window.axe.run('#main', {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})
        const results = audit.violations.map(v => [v.id, v.nodes[0].target, v.nodes[0].failureSummary])
        if (document.documentElement.scrollWidth > innerWidth) results.push('horizontal overflow')
        return results
      })
      assert.deepEqual(issues, [], page.url() + ' ' + JSON.stringify(issues))
      assert.deepEqual(errors, [])
      console.log(screen, width, page.url())
    }
    const nav = async view => page.locator('a[href="?view=' + view + '"]:visible').click()
    await page.goto(base + '/', { waitUntil:'domcontentloaded' })
    await page.locator('a[href="/college"]:visible').click()
    await page.locator('.college-match').waitFor()
    assert.equal(await select('Season').inputValue(), String(years[0]))
    await check('schedule')
    await nav('playoff')
    if (data.bracket) {
      const school = data.bracket.field[1].team
      await select('Follow a playoff team').selectOption(school)
      await page.waitForURL('**/*team=' + school)
      await page.getByRole('heading', { name: data.teams[school].name + ' · No. ' + data.bracket.field[1].seed }).waitFor()
      await check('field')
      await page.goBack()
      assert.equal(await select('Follow a playoff team').inputValue(), data.bracket.field[0].team)
    }
    await nav('ratings')
    await select('Conference').selectOption('SEC')
    await page.waitForURL('**/*conference=SEC')
    assert.equal(await page.locator('.school-row').count(), Object.values(data.teams).filter(t => t.conference === 'SEC').length)
    await check('ratings')
    await page.locator('.school-row').first().click()
    await page.locator('.college-match').waitFor()
    assert.ok(await select('School').inputValue())
    await nav('model')
    await page.getByRole('heading', { name:'How FBS forecasts work' }).waitFor()
    await check('performance')
    await nav('results')
    await select('Season').selectOption('2025')
    await page.waitForURL('**/college/2025?view=results')
    await select('Competition').selectOption('Playoff')
    await select('Week or round').selectOption('First round')
    await page.locator('.periods').waitFor()
    await check('review')
    await select('Season').selectOption('2002')
    await page.waitForURL('**/college/2002?view=results')
    await page.locator('.college-match').waitFor()
    assert.equal(await select('Week or round').inputValue(), 'National title')
    await page.close()
  }
} finally {
  await browser.close()
}
