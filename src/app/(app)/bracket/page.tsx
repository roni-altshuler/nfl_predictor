import Link from 'next/link'
import { Suspense } from 'react'
import { PlayoffExplorer } from '@/components/playoffs/PlayoffExplorer'

import { ProjectedBracket } from '@/components/playoffs/ProjectedBracket'
import { TeamLabel } from '@/components/primitives/TeamLogo'
import { getGameForecasts, getSeasonProjections } from '@/lib/artifacts'
import { longshot, record, stamp } from '@/lib/format'
import { kickoffTime } from '@/lib/kickoff'
import { getArchivedSeason, getSeasonsIndex } from '@/lib/archive'

export const dynamic = 'force-static'

export const metadata = { title: 'Road to the Super Bowl' }

/**
 * The projected postseason.
 *
 * The board is the headline; the table underneath is the same distribution
 * written out, because a bracket can only show one occupant per cell and the
 * interesting fact about most of these cells is how close the second name is.
 */
export default function BracketPage() {
  const projections = getSeasonProjections()
  const archive = getSeasonsIndex()

  if (!projections) {
    return (
      <p className="font-mono text-sm text-[var(--text-tertiary)]">
        No projection published.
      </p>
    )
  }

  const final = getArchivedSeason(projections.season)?.games.find(g => g.round === 'super-bowl')
  const forecasts = getGameForecasts()
  const schedule = forecasts?.generated_at === projections.generated_at && forecasts.season === projections.season
    ? forecasts.games.map(game => {
        const { home, away, week, game_id, p_home, p_away, postseason, round } = game
        return { home, away, week, game_id, p_home, p_away, postseason, round, kickoff: kickoffTime(game) }
      }) : []
  const byes = projections.season >= 2020 ? 1 : 2
  const conferences = [...new Set(projections.teams.map((t) => t.conference))].sort()

  return (
    <div className="hub">
      <header className="hub-heading">
        <div>
          <p className="kicker">{projections.season} · {projections.simulations.toLocaleString('en-US')} simulated seasons</p>
          <h1>Road to the Super Bowl</h1>
        </div>
        <p className="muted">Published {stamp(projections.generated_at)}</p>
      </header>
      <Suspense fallback={<p role="status">Loading playoff paths…</p>}>
        <PlayoffExplorer data={projections} games={schedule} final={final} />
      </Suspense>

      <details className="card panel">
        <summary className="action-link cursor-pointer">Full bracket & round probabilities</summary>
        <ProjectedBracket
          projectedSeeds={projections.projected_seeds}
          teams={projections.teams}
          seedsPerConference={projections.seeds_per_conference}
          byesPerConference={byes}
        />

      {conferences.map((conference) => {
        const teams = [...projections.teams]
          .filter((t) => t.conference === conference)
          .sort((a, b) => b.p_conference_title - a.p_conference_title)

        return (
          <section key={conference}>
            <h2 className="mb-2 font-mono text-[11px] uppercase tracking-[0.2em] text-[var(--text-tertiary)]">
              {conference} · round by round
            </h2>
            <div className="overflow-x-auto rounded-[var(--radius)] border border-[var(--border-color)] bg-[var(--card-bg)]">
              <table className="w-full min-w-[620px] border-collapse">
                <thead>
                  <tr className="border-b border-[var(--border-color)] text-left">
                    {['team', 'proj', 'make it', 'bye', 'divisional', 'conf game', 'conf title', 'super bowl'].map(
                      (label) => (
                        <th
                          key={label}
                          className="px-3 py-2 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-tertiary)]"
                        >
                          {label}
                        </th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {teams.map((team) => (
                    <tr
                      key={team.team_id}
                      className="border-b border-[var(--border-color)] last:border-0"
                    >
                      <td className="px-3 py-2.5">
                        <TeamLabel
                          abbreviation={team.abbreviation}
                          name={team.name}
                          size={20}
                          className="text-sm"
                        />
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--text-primary)]">
                        {record(team.wins, team.losses, team.ties, 1)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--text-primary)]">
                        {longshot(team.p_playoffs)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--text-tertiary)]">
                        {longshot(team.p_bye)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--text-secondary)]">
                        {longshot(team.p_divisional_round)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--text-secondary)]">
                        {longshot(team.p_conference_game)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--text-secondary)]">
                        {longshot(team.p_conference_title)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-[var(--accent-primary)]">
                        {longshot(team.p_championship)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 font-mono text-[10px] leading-relaxed text-[var(--text-tertiary)]">
              Marginal probabilities over{' '}
              {projections.simulations.toLocaleString()} simulated seasons —
              never multiply them down a row.
            </p>
          </section>
        )
      })}

      </details>

      {archive?.seasons?.length ? (
        <section>
          <h2 className="mb-2 font-mono text-[11px] uppercase tracking-[0.2em] text-[var(--text-tertiary)]">
            Brackets that were played
          </h2>
          <div className="flex flex-wrap gap-2">
            {archive.seasons.filter(s => s.champion).slice(0, 12).map((season) => (
              <Link
                key={season.season}
                href={`/seasons/${season.season}`}
                className="rounded-sm border border-[var(--border-color)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text-tertiary)] transition-colors hover:border-[var(--border-hover)] hover:text-[var(--text-secondary)]"
              >
                {season.season}
                {season.champion ? (
                  <span className="ml-2 text-[var(--accent-primary)]">
                    {season.champion}
                  </span>
                ) : null}
              </Link>
            ))}
            <Link
              href="/seasons"
              className="rounded-sm border border-[var(--border-color)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--accent-info)] transition-colors hover:border-[var(--border-hover)]"
            >
              all {archive.seasons.length} seasons →
            </Link>
          </div>
        </section>
      ) : null}
    </div>
  )
}
