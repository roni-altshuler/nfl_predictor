import { upcomingAt } from './audit_schedule.mjs'
/** Season-wide regression checks that also run between rounds and after the final. */
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'

const require = createRequire(path.join(process.env.BROWSER_TEST_MODULE_ROOT || process.cwd(), 'package.json'))
const { chromium } = require('playwright')
const data = name => require(path.resolve('backend/data', name + '.json'))
const forecast = data('predictions/game_forecasts')
const projection = data('predictions/season_projections')
const { seasons } = data('history/seasons')
const base = process.env.BASE_URL || 'http://127.0.0.1:3012'
const { season, teams, super_bowl_matchups: pairs } = projection
assert.equal(season, forecast.season)
assert.equal(projection.generated_at, forecast.generated_at)
assert.equal(projection.games_remaining, forecast.games.filter(g => !g.postseason).length)
assert.equal(projection.games_played, seasons.find(s => s.season === season).regular_season_games)
assert.equal(pairs.reduce((sum, p) => sum + p.samples, 0), projection.simulations)
assert.equal(new Set(Object.values(projection.projected_seeds).flat()).size, 14)
const context = data('predictions/game_context')
const standings = data('history/season_' + season).standings
assert.equal(context.season, season)
for (const team of teams) {
  const row = standings.find(r => r.abbreviation === team.abbreviation)
  for (const field of ['wins','losses','ties']) {
    assert.equal(context.records[team.abbreviation][field], row[field], team.abbreviation + ' ' + field)
    assert.equal(team['current_' + field], row[field])
  }
}
const archived = seasons.find(s => s.champion && s.season < season)
const bowl = data('history/season_' + archived.season).games.find(g => g.round === 'super-bowl')
const recent = data('history/season_' + season).games.at(-1)
const errors = []
const browser = await chromium.launch({ headless: true,
  ...(process.env.BROWSER_EXECUTABLE_PATH ? { executablePath: process.env.BROWSER_EXECUTABLE_PATH } : {}) })

async function check(page) {
  await page.addScriptTag({path: require.resolve('axe-core/axe.min.js')})
  const problems = await page.evaluate(async () => {
    const audit = await window.axe.run('#main', {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa']}})
    const issues = audit.violations.map(v => [v.id, v.nodes[0].target, v.nodes[0].failureSummary])
    if (document.documentElement.scrollWidth > innerWidth) issues.push('horizontal overflow')
    return issues
  })
  assert.deepEqual(problems, [], page.url() + ' ' + JSON.stringify(problems))
  assert.deepEqual(errors, [])
}

async function visitor(width, options = {}) {
  const page = await browser.newPage({viewport:{width, height:980}, reducedMotion:'reduce', ...options})
  await page.route(url => url.protocol === 'https:' && url.origin !== new URL(base).origin, route => route.abort())
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', msg => { if (msg.type() === 'error' && !/Failed to load resource|net::ERR_/i.test(msg.text())) errors.push(msg.text()) })
  if (process.env.AUDIT_USE_PUBLICATION_TIME === '1') await page.clock.setFixedTime(new Date(forecast.generated_at))
  const open = async url => assert.equal((await page.goto(base + url, {waitUntil:'domcontentloaded'})).status(), 200, url)
  const select = name => page.getByRole('combobox', {name, exact:true})
  const review = async g => {
    await page.locator('.scores-ribbon button[aria-pressed=true][aria-label="Review '+g.away+' '+g.away_score+' at '+g.home+' '+g.home_score+'"]').waitFor()
    assert.equal((await page.locator('.scoreline h2').innerText()).replace(/\s+/g, ' '), g.away+' '+g.away_score+' – '+g.home_score+' '+g.home)
    assert.equal(await page.getByRole('link', {name:'Game details'}).getAttribute('href'), '/games/'+g.game_id)
    assert.equal(await page.getByRole('link', {name:'Players & leaders'}).getAttribute('href'), '/games/'+g.game_id+'#players')
  }
  return { page, open, select, review }
}

try {
  // Exercise missing box scores even after a season rolls into the archive.
  const withoutBoxes = seasons.find(s => s.champion && s.season < season &&
    !existsSync(path.resolve('backend/data/history', String(s.season), 'game_reviews.json')))
  const history = data('history/season_'+withoutBoxes.season)
  const final = history.games.find(g => g.round === 'super-bowl')
  const origin = new URL(base)
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(origin.hostname))
  for (const width of [320, 1440]) {
    const { page, open, select, review } = await visitor(width, {serviceWorkers:'block'})
    // Only prerendered results and their assets may reach Next. In particular,
    // don't let box lookups or speculative game-detail prefetches call a provider.
    const boxes = []
    let boxStatus = 503
    await page.route('**/*', route => {
      const request = route.request()
      const url = new URL(request.url())
      if (url.origin !== origin.origin || request.method() !== 'GET') return route.abort()
      const key = url.pathname
      if (key.startsWith('/api/reviews/')) {
        boxes.push(key)
        return route.fulfill({status:boxStatus, body:''})
      }
      if (key.startsWith('/_next/static/') || key === '/results/'+history.season ||
          key === '/results/'+season) return route.continue()
      return route.fulfill({status:204})
    })
    const unavailableBox = async game => {
      await review(game)
      const stats = page.getByRole('region', {name:'Game statistics'})
      await stats.getByText('A verified team box score is unavailable for this game.', {exact:true}).waitFor()
      assert.equal(await stats.locator('table, .stat').count(), 0)
      assert.deepEqual(boxes.splice(0), ['/api/reviews/'+history.season+'/'+game.game_id])
    }
    // Shared IDs belong to this season. A stale filter must never substitute
    // another final, including during reload or history traversal.
    const playoff = history.games.find(g => g.round === 'wild-card')
    const otherClub = history.standings.find(t => ![playoff.home, playoff.away].includes(t.abbreviation))
    const route = '/results/'+history.season+'?game='+playoff.game_id
    await open(route+'&team='+otherClub.abbreviation+'&stage=Regular%20season')
    await unavailableBox(playoff)
    assert.equal(await select('Team').inputValue(), '')
    assert.equal(await select('Competition').inputValue(), '')
    await page.getByText(/Filters that conflict/).waitFor()
    await page.reload()
    await unavailableBox(playoff)
    await check(page)
    boxStatus = 409 // Synthetic conflicting summary, never substitute another game's statistics.
    await open(route+'&team='+playoff.away+'&stage=Playoffs')
    await unavailableBox(playoff)
    assert.equal(await select('Team').inputValue(), playoff.away)
    assert.equal(await select('Competition').inputValue(), 'Playoffs')
    const missing = page.getByRole('heading',{name:'Game review unavailable'})
    const blocked = async () => {
      await missing.waitFor()
      assert.deepEqual(boxes, [])
      assert.equal(await page.locator('.scores-ribbon, .review-grid, .score-hero, #main a[href^="/games/"], #main a[href^="/bracket"]').count(), 0)
    }
    const invalid = [
      '/results/'+history.season+'?game=',
      route+'&game='+final.game_id,
      route+'&game='+playoff.game_id,
      '/results/'+season+'?game='+final.game_id,
    ]
    if (forecast.games.length) invalid.push('/results/'+season+'?game='+forecast.games[0].game_id)
    for (const url of invalid) {
      await open(url)
      await blocked()
    }
    await check(page)
    const browse = page.getByRole('link', {name:'Browse '+season+' results'})
    await browse.focus()
    await page.keyboard.press('Enter')
    await page.waitForURL(base+'/results/'+season)
    const recovered = async () => {
      if (recent) {
        await review(recent)
        await page.getByRole('region', {name:'Game statistics'}).getByRole('status').waitFor({state:'hidden'})
      }
      for (const key of boxes.splice(0)) assert.equal(key, '/api/reviews/'+season+'/'+recent.game_id)
    }
    await recovered()
    await page.goBack()
    await blocked()
    await page.goForward()
    await recovered()
    assert.deepEqual(errors, [])
    await page.close()
    console.log(width, 'Isolated shared reviews passed', playoff.game_id, 'missing and conflicting boxes,', invalid.length, 'invalid links')
  }

  for (const width of [320, 1440]) {
    const { page, open, select, review } = await visitor(width)
    // A season list can expose hundreds of cold archive pages. Only an
    // intentional selection should request a game, including its RSC payload.
    const archivePath = '/seasons/' + archived.season + '/games'
    const requestedGames = []
    const onGame = request => {
      const url = new URL(request.url())
      if (url.origin === base && /^\/games\/\d+$/.test(url.pathname)) requestedGames.push(url.pathname)
    }
    page.on('request', onGame)
    await open(archivePath)
    const cards = page.locator('#main a[href^="/games/"]')
    await cards.first().waitFor()
    assert.equal(await cards.count(), data('history/season_' + archived.season).games.length)
    await cards.first().hover()
    await page.waitForLoadState('networkidle')
    assert.deepEqual(requestedGames, [], 'Viewing the archive must not prefetch game details')
    const selectedPath = await cards.first().getAttribute('href')
    await cards.first().focus()
    await page.keyboard.press('Enter')
    await page.waitForURL(base + selectedPath)
    await page.locator('#main h1').first().waitFor()
    assert.deepEqual([...new Set(requestedGames)], [selectedPath])
    page.off('request', onGame)
    await page.goBack()
    await page.waitForURL(base + archivePath)
    await cards.first().waitFor()
    console.log(width, 'Archive prefetch and selected game return passed')
    await open('/')
    await page.locator('.pulse-bowl').waitFor()
    if (recent) {
      await page.locator('.pulse-final').first().click()
      await review(recent)
      const box = data('predictions/game_reviews').games[recent.game_id]
      if (box?.home_periods && box.away_periods) await page.getByRole('table',{name:'Scoring by quarter'}).waitFor()
      if (data('predictions/forecast_log').games.some(g => g.game_id === recent.game_id)) {
        await page.getByText('First published prediction', {exact:true}).waitFor()
      }
      await check(page)
      await select('Team').selectOption(recent.home)
      await page.reload()
      await page.waitForFunction(code => document.querySelector('.review-filters label:nth-child(2) select')?.value === code, recent.home)
      await review(recent)
      await select('Team').selectOption('')
    } else await open('/results/' + season)

    await select('Season').selectOption(String(archived.season))
    await page.waitForURL('**/results/' + archived.season)
    await select('Competition').selectOption('Playoffs')
    await review(bowl)
    await select('Week or round').selectOption('Wild Card')
    await page.getByText('Wild Card · Final', {exact:true}).waitFor()
    await page.goBack()
    await review(bowl)
    await select('Competition').selectOption('Preseason')
    await page.getByText(/Preseason exhibition/).waitFor()
    await select('Competition').selectOption('Regular season')
    await select('Week or round').selectOption('Week 1')
    await page.getByText('Week 1 · Final', {exact:true}).waitFor()
    assert.equal((await page.request.get(base+'/api/reviews/'+season+'/0')).status(), 404)
    const oldest = data('history/season_'+seasons.at(-1).season).games[0]
    await open('/games/'+oldest.game_id)
    await page.locator('#main h1').first().waitFor()
    const team = teams.at(-1)
    await open('/bracket?team='+team.abbreviation+'#journey')
    const chosen = code => page.waitForFunction(value => document.querySelector('#journey select')?.value === value, code)
    await chosen(team.abbreviation)
    await page.reload()
    await chosen(team.abbreviation)
    assert.equal(await page.locator('button.field-row').count(), 14)
    await page.getByRole('button',{name:/Show all 32 teams/}).click()
    assert.equal(await page.locator('button.field-row').count(), 32)
    const other = teams[0]
    await page.getByRole('button',{name:'Explore '+other.name+' playoff path'}).click()
    await chosen(other.abbreviation)
    assert.equal(await page.locator('#journey .remaining').count(), forecast.games.filter(g => [g.home,g.away].includes(other.abbreviation)).length)
    const options = page.locator('.win-options button[aria-pressed=false]')
    if (await options.count()) {
      const wins = await options.first().innerText()
      await options.first().click()
      await page.locator('#journey [aria-live=polite]').getByText(new RegExp('^'+wins+' wins')).waitFor()
    }
    await page.goBack()
    await chosen(team.abbreviation)
    if (recent?.round === 'super-bowl') {
      await page.getByRole('region', { name: 'Super Bowl result' }).waitFor()
      assert.equal(await page.getByRole('link', {name: /Review the final/}).getAttribute('href'), '/results/'+season+'?game='+recent.game_id)
    } else if (pairs.length > 1) {
      await page.locator('.pair-options button').nth(1).click()
      await page.locator('.final-hero [aria-live]').getByText(new RegExp('in '+pairs[1].samples.toLocaleString('en-US')+' of')).waitFor()
    }
    await check(page)
    const upcoming = forecast.games.find(g => upcomingAt(g, Date.parse(forecast.generated_at)))
    await open('/lab' + (upcoming ? '?game='+upcoming.game_id : ''))
    await page.locator('#main h1').waitFor()
    if (upcoming) {
      // Assert the first displayed prices. Waiting for a particular game here
      // could hide a different build-time matchup rendered before hydration.
      assert.equal(await page.getByTestId('home-probability').innerText(), (100*upcoming.p_home).toFixed(1)+'%')
      assert.equal(await page.getByTestId('away-probability').innerText(), (100*upcoming.p_away).toFixed(1)+'%')
      assert.equal(await page.locator('article a[href^="/games/"]').getAttribute('href'), '/games/'+upcoming.game_id)
      assert.equal(await page.locator('.lab-fixture[aria-pressed="true"]').count(), 1)
    } else {
      await page.getByText('No upcoming games in this published forecast.').waitFor()
      assert.equal(await page.locator('.lab-fixture, [data-testid="home-probability"], [data-paths-game]').count(),0)
    }
    assert.deepEqual(errors, [])
    console.log(width, 'Season reviews, playoff paths, share links, matchup counts and layout passed')
    await page.close()
  }
} finally { await browser.close() }
