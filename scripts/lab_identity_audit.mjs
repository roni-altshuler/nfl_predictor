import { confirmed, upcomingAt } from './audit_schedule.mjs'
/** Run against the static build. Always use the publication clock, even midweek. */
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import path from 'node:path'

const require = createRequire(path.join(process.env.BROWSER_TEST_MODULE_ROOT || process.cwd(), 'package.json'))
const { chromium } = require('playwright')
const base = new URL(process.env.BASE_URL || 'http://127.0.0.1:3012')
const browser = await chromium.launch({
  ...(process.env.BROWSER_EXECUTABLE_PATH ? { executablePath: process.env.BROWSER_EXECUTABLE_PATH } : {}),
})
const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
const errors = []
page.on('pageerror', error => errors.push(error.message))
await page.route(url => url.origin !== base.origin, route => route.abort())
const open = async (tab, query) => {
  const res = await tab.goto(new URL('/lab' + query, base).href, { waitUntil: 'domcontentloaded' })
  assert.equal(res.status(), 200)
}
const probability = page.getByTestId('home-probability')
const missing = page.getByText(/The shared game has kicked off/)
const refresh = () => page.getByRole('button', { name: 'Refresh forecasts' }).click()
async function expectGame(game) {
  await page.locator('article a[href="/games/' + game.game_id + '"]').waitFor()
  assert.equal(await probability.innerText(), (game.p_home * 100).toFixed(1) + '%')
  assert.equal(await page.getByTestId('away-probability').innerText(), (game.p_away * 100).toFixed(1) + '%')
  assert.equal(await page.locator('.lab-fixture[aria-pressed="true"]').count(), 1)
}
async function expectUnavailable(notice) {
  await notice.waitFor()
  assert.equal(await probability.count(), 0)
  assert.equal(await page.locator('#paths, .lab-fixture, [data-testid="away-probability"]').count(), 0)
  assert.equal(await page.getByRole('button', { name: 'Share game' }).count(), 0)
}

try {
  const response = await page.request.get(new URL('/api/forecast-lab', base).href)
  assert.equal(response.status(), 200)
  const published = await response.json()
  const { forecast } = published
  const asOf = new Date(forecast.generated_at)
  await page.clock.setFixedTime(asOf)
  const [first, second] = forecast.games.filter(g => upcomingAt(g, +asOf))
  assert.ok(first, 'Fixture requires at least one confirmed upcoming game at publication')
  const pending = forecast.games.find(g => !confirmed(g))
  if (pending) {
    await open(page,'?game='+pending.game_id)
    await expectUnavailable(page.getByText('The shared game has no confirmed kickoff yet.'))
    const verified = forecast.games.filter(g => upcomingAt(g,+asOf))
    await page.getByRole('region',{name:'Lab forecast source'}).getByText(
      new RegExp(verified.length+' of '+forecast.games.length+' saved forecasts')
    ).waitFor()
  }
  const target = second ?? first
  const shared = '?game=' + target.game_id + '&marginBand=7#paths'

  // Deterministic first paint. A fast machine must not hide a wrong default
  // game by completing hydration before a test can read the page.
  const staticPage = await browser.newPage({ javaScriptEnabled: false })
  await staticPage.route(url => url.origin !== base.origin, route => route.abort())
  for (const query of ['?game=' + first.game_id, shared, '?game=missing']) {
    await open(staticPage, query)
    assert.equal(await staticPage.locator('[data-testid="home-probability"], .lab-fixture, #paths').count(), 0)
    assert.match(await staticPage.locator('#main').innerText(), /Loading matchups/)
  }
  await staticPage.close()

  await open(page, shared)
  await expectGame(target)
  const source = page.getByRole('region', { name: 'Lab forecast source' })
  const stamps = await source.locator('dd').allInnerTexts()
  const stamp = value => value
    ? new Date(value).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC' }) + ' UTC'
    : 'Unavailable'
  assert.deepEqual(stamps, [stamp(forecast.generated_at), stamp(forecast.trained_through)])
  assert.match(await source.innerText(), /upcoming games with confirmed kickoffs/)
  await page.locator('[data-paths-game="' + target.game_id + '"]').waitFor()
  assert.equal(await page.getByLabel('Narrow winning margin').inputValue(), '7')
  if (second) {
    await page.locator('.lab-fixture').first().click()
    await expectGame(first)
    await page.getByRole('searchbox').fill('no such club')
    await page.goBack()
    await expectGame(second)
    assert.equal(await page.getByRole('searchbox').inputValue(), '')
    await page.goForward()
    await expectGame(first)
    await page.goBack()
    await expectGame(second)
  }

  // The selected game can disappear or lose its verified kickoff between snapshots.
  const without = structuredClone(published)
  without.forecast.games = without.forecast.games.filter(g => g.game_id !== target.game_id)
  const undated = structuredClone(published)
  undated.forecast.games.find(g => g.game_id === target.game_id).date_utc = null
  const uncertain = structuredClone(published)
  uncertain.forecast.games.find(g => g.game_id === target.game_id).kickoff_verified = false
  const snapshots = [without, undated, uncertain, published]
  await page.route('**/api/forecast-lab', route => route.fulfill({ json: snapshots.shift() }))
  await refresh()
  await expectUnavailable(missing)
  await refresh()
  await expectUnavailable(missing)
  await refresh()
  await expectUnavailable(page.getByText('The shared game has no confirmed kickoff yet.'))
  await refresh()
  await expectGame(target)
  assert.equal(new URL(page.url()).searchParams.get('game'), target.game_id)
  await page.unroute('**/api/forecast-lab')

  for (const query of ['?game=', '?game=' + first.game_id + '&game=' + target.game_id]) {
    await open(page, query)
    await expectUnavailable(page.getByText('This link needs a single game ID.'))
  }
  await open(page, '?game=missing')
  await expectUnavailable(missing)
  await page.getByRole('button', { name: 'Browse upcoming games' }).click()
  await expectGame(first)
  assert.equal(new URL(page.url()).searchParams.has('game'), false)
  await page.goBack()
  await expectUnavailable(missing)

  await page.clock.setFixedTime(new Date(first.date_utc))
  await open(page, '?game=' + first.game_id)
  await expectUnavailable(missing)

  // Keep a previously valid link open across kickoff without triggering a
  // refresh, a route transition or a focus event.
  const cutoff = await browser.newPage()
  cutoff.on('pageerror', error => errors.push(error.message))
  await cutoff.route(url => url.origin !== base.origin, route => route.abort())
  const kickoff = Date.parse(first.date_utc)
  await cutoff.clock.install({ time: new Date(kickoff - 60_000) })
  await cutoff.clock.pauseAt(new Date(kickoff - 1000))
  await open(cutoff, '?game=' + first.game_id)
  await cutoff.locator('[data-paths-game="' + first.game_id + '"]').waitFor()
  await cutoff.clock.runFor(999)
  assert.equal(await cutoff.getByTestId('home-probability').count(), 1)
  await cutoff.clock.runFor(1)
  await cutoff.getByText(/The shared game has kicked off/).waitFor()
  assert.equal(await cutoff.getByTestId('home-probability').count(), 0)
  await cutoff.close()
  assert.deepEqual(errors, [])
  console.log('Forecast Lab identity passed for static HTML, hydration, history, refresh and unavailable links')
} finally {
  await browser.close()
}
