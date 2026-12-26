/** Only these legacy rows were verified against the NFL/ESPN schedule on
 * 2026-12-25. Never infer a time from the week, a midnight timestamp or a
 * matching event ID alone. Remove this fallback when the old slate retires.
 * https://www.nfl.com/schedules/2026/by-week/week-17
 * https://site.web.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates=2026&seasontype=2&week=16&limit=100
 */
const legacy2026 = new Map<string, [week: number, away: string, home: string, utc: string]>([
  ['401873140', [16, 'HOU', 'PHI', '2026-12-25T01:15:00Z']],
  ['401873141', [16, 'GB', 'CHI', '2026-12-25T18:00:00Z']],
  ['401873142', [16, 'BUF', 'DEN', '2026-12-25T21:30:00Z']],
  ['401873143', [16, 'LAR', 'SEA', '2026-12-26T01:15:00Z']],
  ['401873145', [16, 'CIN', 'IND', '2026-12-26T21:30:00Z']],
  ['401873147', [16, 'WSH', 'MIN', '2026-12-27T01:00:00Z']],
  ['401873144', [16, 'CAR', 'PIT', '2026-12-27T18:00:00Z']],
  ['401873146', [16, 'TB', 'ATL', '2026-12-27T18:00:00Z']],
  ['401873148', [16, 'ARI', 'NO', '2026-12-27T18:00:00Z']],
  ['401873149', [16, 'CLE', 'BAL', '2026-12-27T18:00:00Z']],
  ['401873150', [16, 'LAC', 'MIA', '2026-12-27T18:00:00Z']],
  ['401873151', [16, 'NE', 'NYJ', '2026-12-27T18:00:00Z']],
  ['401873152', [16, 'TEN', 'LV', '2026-12-27T21:05:00Z']],
  ['401873153', [16, 'SF', 'KC', '2026-12-27T21:25:00Z']],
  ['401873154', [16, 'JAX', 'DAL', '2026-12-28T01:20:00Z']],
  ['401873155', [16, 'NYG', 'DET', '2026-12-29T01:15:00Z']],
  ['401873156', [17, 'BAL', 'CIN', '2027-01-01T01:15:00Z']],
  ['401873160', [17, 'WSH', 'JAX', '2027-01-02T21:30:00Z']],
  ['401873158', [17, 'KC', 'LAC', '2027-01-03T01:00:00Z']],
  ['401873159', [17, 'LAR', 'TB', '2027-01-03T18:00:00Z']],
  ['401873161', [17, 'BUF', 'MIA', '2027-01-03T18:00:00Z']],
  ['401873162', [17, 'IND', 'CLE', '2027-01-03T18:00:00Z']],
  ['401873163', [17, 'MIN', 'NYJ', '2027-01-03T18:00:00Z']],
  ['401873164', [17, 'NO', 'ATL', '2027-01-03T18:00:00Z']],
  ['401873165', [17, 'NYG', 'DAL', '2027-01-03T18:00:00Z']],
  ['401873166', [17, 'PIT', 'TEN', '2027-01-03T18:00:00Z']],
  ['401873167', [17, 'SEA', 'CAR', '2027-01-03T18:00:00Z']],
  ['401873168', [17, 'LV', 'ARI', '2027-01-03T21:05:00Z']],
  ['401873169', [17, 'DET', 'CHI', '2027-01-03T21:25:00Z']],
  ['401873170', [17, 'PHI', 'SF', '2027-01-03T21:25:00Z']],
  ['401873157', [17, 'DEN', 'NE', '2027-01-04T01:20:00Z']],
  ['401873171', [17, 'HOU', 'GB', '2027-01-05T01:15:00Z']],
])

type Fixture = {
  game_id?: unknown
  season?: unknown
  week?: unknown
  home?: unknown
  away?: unknown
  date_utc?: unknown
  kickoff_verified?: unknown
  postseason?: unknown
  competition_id?: unknown
  round?: unknown
}

/** UTC milliseconds for a verified NFL kickoff. Unknown dates stay unknown. */
export function kickoffTime(game: Fixture): number | null {
  const { date_utc: value, game_id: id, home, away, week, season, postseason, competition_id } = game
  // An offset of -00:00 denotes an unknown offset, not a verified time.
  if (typeof value !== 'string' || value.endsWith('-00:00') ||
      !/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d{1,6})?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(value)) return null
  const date = value.slice(0, 10)
  const time = Date.parse(value)
  // JS accepts e.g. February 30 by rolling it into March.
  if (!Number.isFinite(time) || date.startsWith('0000') || new Date(time).getUTCFullYear() < 1 ||
      new Date(time).getUTCFullYear() > 9999 ||
      new Date(date).toISOString().slice(0, 10) !== date) return null

  if (typeof id !== 'string' || !id.trim() || typeof home !== 'string' || !home.trim() ||
      typeof away !== 'string' || !away.trim() || home === away ||
      typeof week !== 'number' || !Number.isInteger(week) || week < 1 ||
      typeof season !== 'number' || !Number.isInteger(season) || season < 1 ||
      (postseason !== undefined && typeof postseason !== 'boolean') ||
      (competition_id !== undefined && competition_id !== (postseason ? 'nfl.playoffs' : 'nfl'))) return null

  const start = Date.UTC(season, 7, 1)
  const end = Date.UTC(season + 1, 2, 1)
  if (!(time >= start && time < end)) return null
  const known = legacy2026.get(id)
  if (known && (season !== 2026 || postseason || game.round != null ||
      week !== known[0] || away !== known[1] || home !== known[2])) return null
  // This exact instant was supplied for every unassigned 2026 Week 18 row.
  // It cannot be approved by copying a boolean onto the placeholder.
  if (season === 2026 && week === 18 && !postseason && time === Date.UTC(2027, 0, 10, 5)) return null
  if (game.kickoff_verified !== undefined) return game.kickoff_verified === true ? time : null
  // Date.parse drops sub-millisecond digits. Legacy values are whole seconds.
  return known && time === Date.parse(known[3]) && !/\.\d*[1-9]/.test(value) ? time : null
}

export function isUpcoming(game: Fixture, now: number): boolean {
  const time = kickoffTime(game)
  return time !== null && Number.isFinite(now) && time > now
}

/** Keep unverified fixtures in publication order after the timed games. */
export function byKickoff(a: Fixture, b: Fixture): number {
  const left = kickoffTime(a), right = kickoffTime(b)
  if (left === null) return right === null ? 0 : 1
  return right === null ? -1 : left - right
}
