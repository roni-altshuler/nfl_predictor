import { upcomingAt } from './audit_schedule.mjs'
import { spawnSync } from 'node:child_process'
import fs from 'node:fs'
import assert from 'node:assert/strict'

const forecast = JSON.parse(fs.readFileSync('backend/data/predictions/game_forecasts.json', 'utf8'))
assert.ok(Array.isArray(forecast.games))
const future = forecast.games.filter(game => upcomingAt(game, Date.parse(forecast.generated_at)))
const suites = ['college', 'season_journey', 'record_browser', 'leader_comparison']
// January can have a single fixture or a gap while the next opponents are
// determined. Only tests that require a game depend on its publication.
if (forecast.games.length) suites.push('week_browser', 'team_matchup', 'player_profiles')
if (future.length) suites.push('forecast_comparison', 'theme_journey', 'prediction_paths', 'forecast_lab', 'lab_identity')
for (const suite of suites) {
  console.log('Running', suite)
  const run = spawnSync(process.execPath, ['scripts/' + suite + '_audit.mjs'], {stdio: 'inherit'})
  if (run.status !== 0) process.exit(run.status ?? 1)
}
