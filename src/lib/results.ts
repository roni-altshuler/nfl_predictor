import type { ArchivedGame } from './archive'
import type { RecordRow } from './record'
import type { TeamStat } from './espn'

export interface BoxScore {
  stats: TeamStat[]
  periods: { home: number[]; away: number[] } | null
}

export type Result = ArchivedGame & {
  first?: Pick<RecordRow, 'probabilities' | 'publishedAt' | 'correct' | 'firstPick' | 'kickoff'>
  box?: BoxScore
}

const rounds: Record<string, string> = {
  'wild-card': 'Wild Card', divisional: 'Divisional', conference: 'Conference championships', 'super-bowl': 'Super Bowl',
}

export function stage(game: { week: number; preseason?: boolean; postseason?: boolean; round?: string | null }) {
  if (game.preseason) return `Preseason · Week ${game.week}`
  return game.postseason ? rounds[game.round ?? ''] ?? 'Postseason' : `Week ${game.week}`
}

export function checkedPeriods(game: ArchivedGame, home?: number[], away?: number[]): BoxScore['periods'] {
  const matches = (values: number[], final: number) => values.every(n => Number.isInteger(n) && n >= 0)
    && values.reduce((sum, n) => sum + n, 0) === final
  if (!home || !away || home.length < 4 || home.length !== away.length ||
    !matches(home, game.home_score) || !matches(away, game.away_score)) return null
  return { home, away }
}
