import fs from 'node:fs'

// Match postseason round numbers to the schedule URL without aliasing Week 1.
export function scheduleWeek(game, forecast) {
  return game.postseason ? forecast.weeks_in_season + game.week : game.week
}

export function slateLabel(game) {
  const rounds = {'wild-card':'Wild Card', divisional:'Divisional', conference:'Conference championships', 'super-bowl':'Super Bowl'}
  return game.postseason ? rounds[game.round] + ' slate' : 'Week ' + game.week + ' slate'
}

export function archivedEvent(id) {
  const archive = JSON.parse(fs.readFileSync('backend/data/history/seasons.json', 'utf8'))
  for (const {season} of archive.seasons) {
    const event = JSON.parse(fs.readFileSync('backend/data/history/season_' + season + '.json', 'utf8')).games.find(g => g.game_id === id)
    if (event) return {...event, season}
  }
}

export function decidedRegular(first) {
  const history = JSON.parse(fs.readFileSync('backend/data/history/season_' + first.season + '.json', 'utf8'))
  const regular = new Set(history.games.filter(g => !g.postseason && g.home_score !== g.away_score).map(g => g.game_id))
  return first.games.filter(g => regular.has(g.game_id)).length
}

// Independent fixture expectations from the Dec 25 schedule check. No date
// heuristic. A later assignment or a playoff game needs explicit confirmation.
const reviewed = new Set([
  '401873140 16 HOU PHI 2026-12-25T01:15:00+00:00',
  '401873141 16 GB CHI 2026-12-25T18:00:00+00:00',
  '401873142 16 BUF DEN 2026-12-25T21:30:00+00:00',
  '401873143 16 LAR SEA 2026-12-26T01:15:00+00:00',
  '401873145 16 CIN IND 2026-12-26T21:30:00+00:00',
  '401873147 16 WSH MIN 2026-12-27T01:00:00+00:00',
  '401873144 16 CAR PIT 2026-12-27T18:00:00+00:00',
  '401873146 16 TB ATL 2026-12-27T18:00:00+00:00',
  '401873148 16 ARI NO 2026-12-27T18:00:00+00:00',
  '401873149 16 CLE BAL 2026-12-27T18:00:00+00:00',
  '401873150 16 LAC MIA 2026-12-27T18:00:00+00:00',
  '401873151 16 NE NYJ 2026-12-27T18:00:00+00:00',
  '401873152 16 TEN LV 2026-12-27T21:05:00+00:00',
  '401873153 16 SF KC 2026-12-27T21:25:00+00:00',
  '401873154 16 JAX DAL 2026-12-28T01:20:00+00:00',
  '401873155 16 NYG DET 2026-12-29T01:15:00+00:00',
  '401873156 17 BAL CIN 2027-01-01T01:15:00+00:00',
  '401873160 17 WSH JAX 2027-01-02T21:30:00+00:00',
  '401873158 17 KC LAC 2027-01-03T01:00:00+00:00',
  '401873159 17 LAR TB 2027-01-03T18:00:00+00:00',
  '401873161 17 BUF MIA 2027-01-03T18:00:00+00:00',
  '401873162 17 IND CLE 2027-01-03T18:00:00+00:00',
  '401873163 17 MIN NYJ 2027-01-03T18:00:00+00:00',
  '401873164 17 NO ATL 2027-01-03T18:00:00+00:00',
  '401873165 17 NYG DAL 2027-01-03T18:00:00+00:00',
  '401873166 17 PIT TEN 2027-01-03T18:00:00+00:00',
  '401873167 17 SEA CAR 2027-01-03T18:00:00+00:00',
  '401873168 17 LV ARI 2027-01-03T21:05:00+00:00',
  '401873169 17 DET CHI 2027-01-03T21:25:00+00:00',
  '401873170 17 PHI SF 2027-01-03T21:25:00+00:00',
  '401873157 17 DEN NE 2027-01-04T01:20:00+00:00',
  '401873171 17 HOU GB 2027-01-05T01:15:00+00:00',
])

export function confirmed(g) {
  if (g.season === 2026 && g.week === 18 && !g.postseason && Date.parse(g.date_utc) === Date.parse('2027-01-10T00:00:00-05:00')) return false
  if (g.kickoff_verified !== undefined) return g.kickoff_verified === true && Number.isFinite(Date.parse(g.date_utc))
  return g.season === 2026 && !g.postseason && !g.round && g.competition_id === 'nfl' &&
    reviewed.has([g.game_id,g.week,g.away,g.home,g.date_utc].join(' '))
}

export function upcomingAt(g, now) {
  return confirmed(g) && Date.parse(g.date_utc) > now
}
