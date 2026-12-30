'use strict'

const form = document.getElementById('entry')
const fields = Array.from(form.querySelectorAll('input'))
const result = form.querySelector('select')
const error = document.getElementById('error')
const summary = document.getElementById('summary')
const promptText = summary.textContent
const card = document.querySelector('.card')
const metrics = document.getElementById('metrics')
const cells = Array.from(metrics.querySelectorAll('dd'))
const names = ['Home win', 'Tie', 'Away win']

function resetScore() {
  summary.textContent = promptText
  metrics.hidden = true
  for (const cell of cells) cell.textContent = ''
  error.textContent = ''
}

form.addEventListener('input', resetScore)
form.addEventListener('change', resetScore)
form.addEventListener('reset', resetScore)
form.addEventListener('submit', event => {
  event.preventDefault()
  resetScore()
  if (!form.reportValidity()) return
  // Sum integer hundredths of a percentage point. Never fill a missing value.
  const values = fields.map(input => Math.round(input.valueAsNumber * 100))
  const total = values.reduce((sum, value) => sum + value, 0)
  if (total !== 10000) {
    error.textContent = 'These add up to ' + total / 100 + '%. Enter a total of 100%.'
    return
  }
  const outcome = Number(result.value)
  const best = Math.max(...values)
  const index = values.indexOf(best)
  const pick = index === values.lastIndexOf(best)
    ? names[index] + (index === outcome ? ' · Correct pick.' : ' · Missed pick.')
    : 'No unique pick.'
  const wins = values[0] + values[2]
  if (outcome === 1 || wins === 0) {
    summary.textContent = pick + (outcome === 1
      ? ' A final tie is excluded from binary scores.'
      : ' Binary scores are undefined when both win probabilities are zero.')
    card.scrollIntoView({ block: 'nearest' })
    return
  }
  const q = values[0] / wins
  const clipped = Math.min(1 - 1e-15, Math.max(1e-15, q))
  const brier = (q - (outcome === 0 ? 1 : 0)) ** 2
  const loss = -Math.log(outcome === 0 ? clipped : 1 - clipped)
  const display = n => n > 0 && n < 0.00001 ? '< 0.00001' : n.toFixed(5)
  summary.textContent = pick + ' These scores condition on a decided game.'
  cells[0].textContent = (q * 100).toFixed(2) + '%'
  cells[1].textContent = display(brier)
  cells[2].textContent = display(loss)
  metrics.hidden = false
  card.scrollIntoView({ block: 'nearest' })
})
document.getElementById('unavailable').hidden = true
form.hidden = false

function markSection() {
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === location.hash) link.setAttribute('aria-current', 'location')
    else link.removeAttribute('aria-current')
  }
}
markSection()
window.addEventListener('hashchange', markSection)
