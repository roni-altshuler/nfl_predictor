import { notFound } from 'next/navigation'
import { Suspense } from 'react'
import { collegeSeason, collegeYears } from '@/lib/server/college'
import { CollegeExplorer } from '@/components/college/CollegeExplorer'

export const metadata = { title: 'College football · FBS forecasts and results' }
export const dynamic = 'force-static'
export const dynamicParams = false
export function generateStaticParams() {
  return collegeYears.map(year => ({ season: String(year) }))
}

export default async function CollegePage({ params }: { params: Promise<{ season: string }> }) {
  const data = collegeSeason((await params).season)
  if (!data) notFound()
  return <Suspense fallback={<p role="status">Loading college games…</p>}>
    <CollegeExplorer data={data} years={collegeYears} />
  </Suspense>
}
