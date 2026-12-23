import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { CollegeSeason } from '@/lib/college'

const directory = join(process.cwd(), 'backend/data/college')
export const collegeYears: number[] = JSON.parse(readFileSync(join(directory, 'index.json'), 'utf8'))

export function collegeSeason(year: string): CollegeSeason | null {
  if (!/^\d{4}$/.test(year) || !collegeYears.includes(Number(year))) return null
  return JSON.parse(readFileSync(join(directory, year + '.json'), 'utf8'))
}
