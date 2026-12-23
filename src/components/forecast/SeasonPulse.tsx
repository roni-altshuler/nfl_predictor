import { ChevronRight, Trophy } from 'lucide-react'
import Link from 'next/link'
import { TeamLogo } from '@/components/primitives/TeamLogo'
import { getArchivedSeason, getSeasonsIndex } from '@/lib/archive'
import type { SeasonProjections } from '@/lib/artifacts'
import { pct } from '@/lib/format'
import { stage } from '@/lib/results'

export function SeasonPulse({ data }: { data: SeasonProjections | null }) {
  const season = getSeasonsIndex()?.seasons[0]?.season
  const finals = season && getArchivedSeason(season)?.games.slice(-4).reverse()
  const pair = data?.super_bowl_matchups?.[0]
  const afc = data?.teams.find(t => t.team_id === pair?.afc_id)
  const nfc = data?.teams.find(t => t.team_id === pair?.nfc_id)
  return <div className="pulse">
    {data && pair && afc && nfc && <Link href="/bracket" className="pulse-bowl">
      <Trophy size={19} aria-hidden />
      <span><span className="kicker">Top Super Bowl pairing</span>
        <strong>{afc.abbreviation} vs {nfc.abbreviation} · {pct(pair.samples/data.simulations)}</strong>
      </span>
      <ChevronRight size={16} aria-hidden />
    </Link>}
    {finals && finals.length > 0 && <>
      <Link className="pulse-reviews" href={`/results/${season}`}><span className="kicker">Finals</span>Game reviews →</Link>
      {finals.map(g => <Link key={g.game_id} href={`/results/${season}?game=${g.game_id}`}
        className="pulse-final" aria-label={`Review ${stage(g)}, ${g.away} ${g.away_score} at ${g.home} ${g.home_score}`}>
        <span><TeamLogo abbreviation={g.away} size={18}/>{g.away}<b>{g.away_score}</b></span>
        <span><TeamLogo abbreviation={g.home} size={18}/>{g.home}<b>{g.home_score}</b></span>
      </Link>)}
    </>}
    <Link className="pulse-reviews" href="/seasons"><span className="kicker">Archive</span>All seasons →</Link>
  </div>
}
