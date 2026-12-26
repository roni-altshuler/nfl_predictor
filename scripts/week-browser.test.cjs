const assert = require('node:assert/strict')
const fs = require('node:fs')
const ts = require('typescript')
const Module = require('node:module')
const path = require('node:path')
function load(name) {
  const file = path.resolve(__dirname, '../src/lib', name + '.ts')
  const m = new Module(file, module)
  m.filename = file
  m.paths = module.paths
  m.require = id => id === './kickoff' ? kickoff : require(id)
  m._compile(ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText, file)
  return m.exports
}
const kickoff = load('kickoff')
const { kickoffTime, isUpcoming } = kickoff
const { publishedWeek, easternGameDay, weekDays } = load('weekBrowser')

assert.equal(publishedWeek('4', [4,5,6], 5), 4)
for (const invalid of ['4evil','3','999','NaN','',null]) assert.equal(publishedWeek(invalid,[4,5,6],5),5)
assert.equal(easternGameDay('2026-10-05T00:20:00Z'), '2026-10-04')
assert.equal(easternGameDay('2026-11-02T01:20:00Z'), '2026-11-01')
const rows = [
  {game_id:'monday',date_utc:'2026-10-06T00:15:00Z'},
  {game_id:'sunday-night',date_utc:'2026-10-05T00:20:00Z'},
  {game_id:'sunday-day',date_utc:'2026-10-04T17:00:00Z'},
].map(row => ({ ...row, season: 2026, week: 4, home: 'NYG', away: 'ARI', kickoff_verified: true }))
assert.deepEqual(weekDays(rows).map(([day,games])=>[day,games.map(game=>game.game_id)]),[
  ['2026-10-04',['sunday-day','sunday-night']],['2026-10-05',['monday']],
])
assert.deepEqual(weekDays([]),[])
assert.equal(rows[0].game_id,'monday','Grouping must not reorder the source artifact')

const legacy = { season: 2026, week: 17, game_id: '401873156', away: 'BAL', home: 'CIN',
  postseason: false, competition_id: 'nfl', date_utc: '2027-01-01T01:15:00+00:00' }
const instant = Date.parse(legacy.date_utc)
assert.equal(kickoffTime(legacy), instant)
assert.equal(kickoffTime({...legacy, date_utc:'2026-12-31T20:15:00-05:00'}), instant)
for (const change of [
  { game_id: '401873157' }, { game_id: 'unknown' }, { away: 'KC' }, { home: 'NYG' },
  { away: 'CIN', home: 'BAL' }, { week: 16 }, { season: 2025 }, { postseason: true },
  { competition_id: 'nfl.playoffs' }, { date_utc: '2027-01-01T01:16:00Z' },
  { date_utc: '2027-01-01T01:15:00.000001Z' }, { kickoff_verified: false },
  { kickoff_verified: null }, { kickoff_verified: 'true' }, { kickoff_verified: 1 },
]) assert.equal(kickoffTime({ ...legacy, ...change }), null, JSON.stringify(change))

const pending = { season: 2026, week: 18, game_id: '401873172', away: 'ATL', home: 'CAR', date_utc: '2027-01-10T05:00:00Z' }
assert.equal(kickoffTime(pending), null)
assert.equal(kickoffTime({...pending,kickoff_verified:true}),null,'a blanket flag cannot verify a known placeholder')
// Synthetic reassignment of the same identity. Its time is not a fixture claim.
const assigned = {...pending,kickoff_verified:true,date_utc:'2027-01-09T21:30:00Z'}
assert.equal(kickoffTime(assigned),Date.parse(assigned.date_utc))
assert.equal(kickoffTime({...assigned,season:2027}),null)
assert.equal(kickoffTime({...assigned,kickoff_verified:undefined}),null)
assert.equal(isUpcoming(pending, instant), false)
assert.equal(isUpcoming({ ...pending, kickoff_verified: false }, instant), false)
assert.deepEqual(weekDays([pending, legacy]), [['2026-12-31', [legacy]], [null, [pending]]])
assert.deepEqual(weekDays([pending]), [[null, [pending]]])

// Synthetic future data exercises the explicit flag independently of week and time of day.
const future = { ...pending, game_id: 'future', season: 2030, kickoff_verified: true, date_utc: '2031-01-10T05:00Z' }
const start = Date.parse(future.date_utc)
assert.equal(kickoffTime(future), start)
assert.equal(isUpcoming(future, start - 1), true)
assert.equal(isUpcoming(future, start), false)
assert.equal(isUpcoming(future, start + 1), false)
assert.equal(isUpcoming(future, NaN), false)
assert.equal(kickoffTime({...future, week: 1, competition_id: 'nfl.playoffs', postseason: true}), start)
assert.equal(kickoffTime({...future, week: 1, competition_id: 'nfl', postseason: true}), null)
for (const date_utc of [null, undefined, '', 'not a date', '2027-01-01', '2027-01-01T01:15:00',
  '2027-01-01T01:15:00-00:00', '2027-01-01T01:15:00+00:60', '2027-01-01T01:15:00.0000001Z',
  '2027-01-01T24:00:00Z', '2027-02-29T01:15:00Z', '0000-01-01T01:15:00Z']) {
  const game = { ...future, date_utc }
  assert.equal(kickoffTime(game), null, String(date_utc))
  assert.equal(isUpcoming(game, instant), false)
  assert.deepEqual(weekDays([game]), [[null, [game]]])
}
console.log('Week browser: week validation, Eastern/DST bucketing, sorted grouping and empty/source preservation passed')
