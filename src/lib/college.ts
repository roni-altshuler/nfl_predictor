export interface School {
  name: string
  code: string
  conference: string | null
  rating: number
}

interface Call { p: number; margin: number }

export interface CollegeGame {
  id: string
  date: string
  stage: 'Regular season' | 'Conference title' | 'Bowls' | 'Playoff' | 'National title'
  week: number
  source?: string
  name?: string
  neutral: boolean
  away: string
  home: string
  score?: [number, number]
  quarters?: [number[], number[]]
  prediction?: Call
  first?: Call & { at: string }
}

export interface CollegeSeason {
  season: number
  generated_at: string
  teams: Record<string, School>
  games: CollegeGame[]
  bracket: {
    provisional: boolean
    pair: [string, string]
    chance: number
    field: { team: string; seed: number; path: number[] }[]
  } | null
}

export function collegeTable({ teams, games }: CollegeSeason, before?: string) {
  const rows = Object.entries(teams).map(([id, team]) => ({
    ...team, id, wins: 0, losses: 0, scored: 0, allowed: 0, form: [] as string[],
  }))
  const byId = new Map(rows.map(row => [row.id, row]))
  for (const { score, date, away, home } of games) {
    if (!score || (before && date >= before)) continue
    for (const [i, id] of [away, home].entries()) {
      const row = byId.get(id)!
      const won = score[i] > score[1-i]
      row[won ? 'wins' : 'losses']++
      row.scored += score[i]
      row.allowed += score[1-i]
      row.form.push(won ? 'W' : 'L')
    }
  }
  return byId
}

export function roundName(game: CollegeGame) {
  if (game.stage === 'Regular season') return 'Week ' + game.week
  if (game.stage !== 'Playoff') return game.stage
  if (/semi/i.test(game.name ?? '')) return 'Semifinals'
  if (/quarter/i.test(game.name ?? '')) return 'Quarterfinals'
  if (/second/i.test(game.name ?? '')) return 'Second round'
  return 'First round'
}
