import { redirect } from 'next/navigation'
import { getSeasonsIndex } from '@/lib/archive'

export default function Results() {
  const latest = getSeasonsIndex()?.seasons[0]
  redirect(latest ? `/results/${latest.season}` : '/seasons')
}
