import fs from 'node:fs'
import path from 'node:path'
import { getPreseason, type ArchivedGame, type ArchivedSeason } from '../archive'
import { TEAM_STATS } from '../espn'
import { checkedPeriods, type BoxScore, type Result } from '../results'
import { loadSeasonRecord } from './record'

interface SavedBox {
  game_id: string
  home: string
  away: string
  home_score: number
  away_score: number
  home_periods?: number[]
  away_periods?: number[]
  home_stats: Record<string, string>
  away_stats: Record<string, string>
}

function publishedBoxes(season: number): Record<string, SavedBox> {
  for (const folder of [`history/${season}`, 'predictions']) {
    try {
      const file = path.join(process.cwd(), 'backend/data', folder, 'game_reviews.json')
      const data = JSON.parse(fs.readFileSync(file, 'utf8'))
      if (data.season === season && data.games) return data.games
    } catch { /* Earlier seasons have on-demand summaries only. */ }
  }
  return {}
}

function savedBox(game: ArchivedGame, box?: SavedBox): BoxScore | undefined {
  if (!box?.home_stats || !box.away_stats || box.game_id !== game.game_id ||
      box.home !== game.home || box.away !== game.away ||
      box.home_score !== game.home_score || box.away_score !== game.away_score) return
  const stats = TEAM_STATS.flatMap(({ key, label }) => {
    const home = box.home_stats[key], away = box.away_stats[key]
    return home || away ? [{ label, home: home ?? '—', away: away ?? '—' }] : []
  })
  return { stats, periods: checkedPeriods(game, box.home_periods, box.away_periods) }
}

export function seasonResults(data: ArchivedSeason): Result[] {
  const boxes = publishedBoxes(data.season)
  const record = loadSeasonRecord({ season: data.season, includePostseason: true })
  const firsts = new Map(record.rows.map(row => [row.gameId, row]))
  return [...(getPreseason(data.season)?.games ?? []), ...data.games].map(game => {
    const row = firsts.get(game.game_id)
    const first = row?.probabilities ? { probabilities: row.probabilities, firstPick: row.firstPick,
      correct: row.correct, publishedAt: row.publishedAt, kickoff: row.kickoff } : undefined
    return { ...game, first, box: savedBox(game, boxes[game.game_id]) }
  }).reverse()
}
