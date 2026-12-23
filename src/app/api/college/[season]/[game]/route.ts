import { collegeSeason } from '@/lib/server/college'
import { collegeStats } from '@/lib/espn'

export async function GET(_request: Request, { params }: { params: Promise<{ season: string; game: string }> }) {
  const { season, game } = await params
  const result = collegeSeason(season)?.games.find(g => g.id === game)
  if (!result?.score || result.source) return new Response(null, { status: 404 })
  const stats = await collegeStats(result)
  return Response.json(stats, { headers: { 'Cache-Control': stats.length
    ? 'public, max-age=3600, s-maxage=86400' : 'no-store' } })
}
