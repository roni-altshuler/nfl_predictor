import { getArchivedSeason, getPreseason } from '@/lib/archive'
import { getGameDetail } from '@/lib/espn'
import { checkedPeriods } from '@/lib/results'

export async function GET(_request: Request, { params }: { params: Promise<{ season: string; game: string }> }) {
  const { season, game } = await params
  const result = /^\d{4}$/.test(season) && /^\d+$/.test(game) &&
    (getArchivedSeason(Number(season))?.games.find(item => item.game_id === game) ??
      getPreseason(Number(season))?.games.find(item => item.game_id === game))
  if (!result) return new Response(null, { status: 404 })
  const detail = await getGameDetail(game, result.home, result.away)
  const home = detail.linescores.find(line => line.team === result.home)
  const away = detail.linescores.find(line => line.team === result.away)
  if (!detail.completed || home?.total !== result.home_score || away?.total !== result.away_score) {
    return new Response(null, { status: 503 })
  }
  return Response.json({ stats: detail.teamStats, periods: checkedPeriods(result, home.periods, away.periods) },
    { headers: { 'Cache-Control': 'public, max-age=3600, s-maxage=86400' } })
}
