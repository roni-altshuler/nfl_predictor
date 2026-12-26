import type { GameForecast } from './artifacts'
import { byKickoff, kickoffTime } from './kickoff'

const formatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit',
})

export function easternGameDay(instant: string | number): string { return formatter.format(new Date(instant)) }

export function publishedWeek(value: string | null, weeks: number[], fallback: number): number {
  if (!value || !/^\d+$/.test(value)) return fallback
  const number = Number(value)
  return weeks.includes(number) ? number : fallback
}

export function weekDays(games: GameForecast[]): Array<[string | null, GameForecast[]]> {
  const groups = new Map<string | null, GameForecast[]>()
  for (const game of [...games].sort(byKickoff)) {
    const time = kickoffTime(game)
    const day = time === null ? null : easternGameDay(time)
    groups.set(day, [...(groups.get(day) ?? []), game])
  }
  return [...groups]
}
