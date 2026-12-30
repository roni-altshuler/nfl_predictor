// node scripts/methods_guide_audit.cjs /path/to/staged/site
// Exercise a project subpath with plain files, real 404s and no application server.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const http = require('node:http')
const path = require('node:path')
const { chromium } = require('playwright')

const site = path.resolve(process.argv[2])
const names = ['.nojekyll', '404.html', 'guide.css', 'index.html', 'mark.png', 'score.js']
assert.deepEqual(fs.readdirSync(site).sort(), names)
for (const name of names) assert(fs.lstatSync(path.join(site, name)).isFile())
const prefix = '/nfl_predictor/'
const requests = []
const server = http.createServer((req, res) => {
  requests.push(req.url)
  const url = new URL(req.url, 'http://127.0.0.1')
  if (url.pathname === prefix.slice(0, -1)) return res.writeHead(301, { Location: prefix }).end()
  const file = url.pathname.slice(prefix.length) || 'index.html'
  const found = url.pathname.startsWith(prefix) && names.includes(file)
  const type = { '.css': 'text/css', '.js': 'application/javascript', '.png': 'image/png' }
  res.writeHead(found ? 200 : 404, { 'Content-Type': type[path.extname(file)] || 'text/html; charset=utf-8' })
  res.end(fs.readFileSync(path.join(site, found ? file : '404.html')))
})

const axe = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8')
async function layout(page) {
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.evaluate(axe)
  const failures = await page.evaluate(async () => {
    const report = await window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    })
    return report.violations.map(v => [v.id, v.nodes.map(node => node.target)])
  })
  assert.deepEqual(failures, [])
}

async function check() {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  const origin = 'http://127.0.0.1:' + server.address().port
  const base = origin + prefix
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_EXECUTABLE_PATH })
  const failures = []
  async function open(width, javaScriptEnabled = true) {
    const page = await browser.newPage({ viewport: { width, height: 900 }, javaScriptEnabled,
      colorScheme: width % 3 === 0 ? 'dark' : 'light', reducedMotion: 'reduce', serviceWorkers: 'block' })
    page.setDefaultTimeout(5000)
    await page.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin === origin && route.request().method() === 'GET' &&
          (url.pathname === prefix.slice(0, -1) || url.pathname.startsWith(prefix)) &&
          !url.pathname.includes('/api/')) return route.continue()
      failures.push(url.pathname)
      return route.abort()
    })
    page.on('pageerror', error => failures.push(error.message))
    page.on('console', m => {
      if (m.type() === 'error' && !m.text().includes('404')) failures.push(m.text())
    })
    return page
  }
  try {
    for (const width of [320, 390, 768, 1440]) {
      const page = await open(width)
      assert.equal((await page.goto(base.slice(0, -1))).status(), 200)
      assert.equal(page.url(), base)
      assert(await page.getByText('Guide only.').isVisible())
      assert(await page.evaluate(() => document.images[0].naturalWidth === 384))
      const form = page.locator('form')
      const inputs = form.locator('input')
      const metrics = page.locator('#metrics')
      const message = page.locator('#summary')
      const submit = form.getByRole('button', { name: 'Calculate score' })
      const values = () => metrics.locator('dd').allTextContents()
      const enter = async (numbers, outcome) => {
        for (const [i, n] of numbers.entries()) await inputs.nth(i).fill(String(n))
        await form.locator('select').selectOption(outcome)
        assert(await metrics.isHidden())
      }
      assert(await metrics.isHidden())
      assert(await form.evaluate(el => el.matches(':invalid')))
      await layout(page)
      if (process.env.GUIDE_SCREENSHOTS) {
        await page.screenshot({ path: path.join(process.env.GUIDE_SCREENSHOTS, width + '.png') })
      }
      await page.keyboard.press('Tab')
      assert(await page.locator('.skip:focus-visible').isVisible())
      await page.keyboard.press('Enter')
      assert(await page.locator('#main:focus').isVisible())
      await page.keyboard.press('Tab')
      assert(await inputs.first().evaluate(el => el.matches(':focus-visible')))
      const before = requests.length
      await enter([60, 20, 20], '0')
      await inputs.first().press('Enter')
      assert.deepEqual(await values(), ['75.00%', '0.06250', '0.28768'])
      assert(await metrics.evaluate(el => el.getBoundingClientRect().bottom <= innerHeight))
      assert.match(await message.innerText(), /Home win · Correct pick/)
      await layout(page)
      await form.locator('select').selectOption('2')
      assert(await metrics.isHidden())
      await submit.click()
      assert.deepEqual(await values(), ['75.00%', '0.56250', '1.38629'])
      assert.match(await message.innerText(), /Missed pick/)
      await enter([33.33, 33.34, 33.33], '1')
      await submit.click()
      assert.match(await message.innerText(), /Tie · Correct pick.*excluded/)
      assert(await metrics.isHidden())
      await enter([50, 0, 50], '0')
      await submit.click()
      assert.match(await message.innerText(), /No unique pick/)
      assert.deepEqual(await values(), ['50.00%', '0.25000', '0.69315'])
      await enter([0, 100, 0], '0')
      await submit.click()
      assert.match(await message.innerText(), /undefined/)
      assert(await metrics.isHidden())
      await enter([0, 0, 100], '0')
      await submit.click()
      assert.deepEqual(await values(), ['0.00%', '1.00000', '34.53878'])
      await enter([10, 10, 79.99], '2')
      await submit.click()
      assert.match(await page.locator('#error').innerText(), /99.99%/)
      assert(await metrics.isHidden())
      for (const invalid of ['', -1, 101, 20.005]) {
        await enter([invalid, 0, 80], '2')
        assert(await form.evaluate(el => el.matches(':invalid')))
      }
      await form.getByRole('button', { name: 'Clear' }).click()
      assert.deepEqual(await inputs.evaluateAll(list => list.map(el => el.value)), ['', '', ''])
      assert.deepEqual(await values(), ['', '', ''])
      assert.equal(await form.locator('select').inputValue(), '')
      assert.equal(requests.length, before)
      assert(await page.evaluate(() => !location.search && !localStorage.length && !sessionStorage.length))
      for (const id of ['score', 'kickoff', 'playoffs', 'method']) {
        await page.locator('nav a[href="#' + id + '"]').click()
        await page.locator('nav [aria-current="location"]').filter({ hasText: new RegExp(id === 'score' ? 'calculator' : id, 'i') }).waitFor()
        assert.equal(page.url(), base + '#' + id)
      }
      await page.goBack()
      assert.equal(page.url(), base + '#playoffs')
      for (const round of ['Wild Card', 'Divisional', 'Conference championships', 'Super Bowl']) {
        const summary = page.locator('summary', { hasText: round })
        await summary.press('Enter')
        assert(await summary.evaluate(el => el.parentElement.open))
      }
      await layout(page)
      assert.equal((await page.goto(base + 'lab/?game=retired')).status(), 404)
      assert(await page.getByRole('heading', { name: 'Page unavailable' }).isVisible())
      await layout(page)
      await page.getByText('Explore the playoff rounds').click()
      assert.equal(page.url(), base + '#playoffs')
      assert(await metrics.isHidden())
      await page.close()
      console.log(width, 'px · keyboard, scoring, privacy, navigation, rounds, 404 recovery and axe passed')
    }
    const page = await open(320, false)
    await page.goto(base + '#method')
    assert(await page.locator('form').isHidden())
    assert(await page.getByText('The calculator needs JavaScript.', { exact: false }).isVisible())
    await page.locator('summary').first().click()
    assert(await page.locator('details[open] p').isVisible())
    assert.deepEqual(failures, [])
    console.log('No-JavaScript instructions and rounds passed. No off-site requests or page errors.')
  } finally {
    await browser.close()
  }
}
check().catch(error => { console.error(error); process.exitCode = 1 }).finally(() => server.close())
