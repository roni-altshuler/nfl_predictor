import { notFound } from 'next/navigation'
import { Suspense } from 'react'
import { getSeasonsIndex, getArchivedSeason } from '@/lib/archive'
import { seasonResults } from '@/lib/server/results'
import { ResultsExplorer } from '@/components/results/ResultsExplorer'

export const metadata = { title: 'Scores & game reviews' }
export const dynamic = 'force-static'

export function generateStaticParams() {
  return (getSeasonsIndex()?.seasons ?? []).map(s => ({ season: String(s.season) }))
}

export default async function ResultsPage({ params }: { params: Promise<{ season: string }> }) {
  const { season } = await params
  const data = getArchivedSeason(Number(season))
  if (!data) notFound()
  const seasons = getSeasonsIndex()?.seasons.map(s => s.season) ?? [data.season]
  return <Suspense fallback={<p role="status">Loading season results…</p>}>
    <ResultsExplorer season={data.season} seasons={seasons} games={seasonResults(data)}
      teams={data.standings.map(t => ({ code: t.abbreviation, name: t.name })).sort((a, b) => a.name.localeCompare(b.name))} />
  </Suspense>
}
