'use client'

import Link from 'next/link'
import { useExplorerQuery } from '@/lib/useExplorerQuery'
import { useState } from 'react'
import { ArrowUpRight, Trophy } from 'lucide-react'
import { TeamLogo } from '@/components/primitives/TeamLogo'
import type { GameForecast, SeasonProjections, TeamProjection } from '@/lib/artifacts'
import { kickoffDay, pct, record } from '@/lib/format'
import type { ArchivedGame } from '@/lib/archive'
import { stage } from '@/lib/results'
import { useWatchlist } from '@/lib/watchlist'

type Schedule = (Pick<GameForecast, 'home' | 'away' | 'week' | 'game_id' | 'p_away' | 'p_home' | 'postseason' | 'round'> & { kickoff: number | null })[]
const chance = (p: number) => p === 0 ? '0%' : p === 1 ? '100%' : p < .001 ? '<0.1%' : p > .999 ? '>99.9%' : pct(p)
const short = (conference: string) => conference.startsWith('A') ? 'AFC' : 'NFC'
const current = (team: TeamProjection) => record(team.current_wins, team.current_losses, team.current_ties)

export function PlayoffExplorer({ data, games, final }: { data: SeasonProjections; games: Schedule; final?: ArchivedGame }) {
  const search = useExplorerQuery()
  const followed = useWatchlist()
  const rank = Number(search?.get('pair'))
  const pairIndex = Number.isInteger(rank) && rank >= 1 && rank <= 5 && data.super_bowl_matchups?.[rank-1] ? rank-1 : 0
  function changePair(index: number) {
    const url = new URL(window.location.href)
    url.hash = ''
    url.searchParams.set('pair', String(index+1))
    window.history.pushState(null, '', url)
  }
  const [expanded, setExpanded] = useState(false)
  const { teams, projected_seeds: fields, simulations, super_bowl_matchups: pairs } = data
  const favorite = teams.reduce((leader, team) => leader.p_championship > team.p_championship ? leader : team)
  const team = teams.find(t => t.abbreviation === search?.get('team')) ??
    teams.find(t => followed.includes(t.abbreviation)) ?? favorite
  const byId = new Map(teams.map(t => [t.team_id, t]))
  const pair = pairs?.[pairIndex]
  const afc = pair && byId.get(pair.afc_id), nfc = pair && byId.get(pair.nfc_id)
  const select = (code: string, scroll = true) => {
    const url = new URL(window.location.href)
    url.searchParams.set('team', code)
    url.hash = 'journey'
    window.history.pushState(null, '', url)
    if (scroll) document.getElementById('journey')?.scrollIntoView({block:'start'})
  }

  return <>
    {final ? <section className="final-hero" aria-label="Super Bowl result">
      <p className="kicker">Super Bowl · Final</p>
      <div className="scoreline">
        <TeamLogo abbreviation={final.away} size={54} />
        <h2>{final.away} {final.away_score} – {final.home_score} {final.home}</h2>
        <TeamLogo abbreviation={final.home} size={54} />
      </div>
      <p className="feature-title">{final.away_score > final.home_score ? final.away : final.home} won the Super Bowl</p>
      <Link className="action-link" href={`/results/${data.season}?game=${final.game_id}`}>Review the final →</Link>
    </section> : afc && nfc && pair && <section className="final-hero" aria-label="Super Bowl matchups">
      <p className="kicker">Super Bowl · {games.some(g => g.round === 'super-bowl') ? 'Confirmed matchup' : pairIndex === 0 ? 'Most frequent matchup' : `Matchup rank #${pairIndex+1}`}</p>
      <div className="final-pair change-view" key={pairIndex}>
        <Finalist team={afc} select={select} />
        <div className="final-frequency">
          <Trophy aria-hidden size={30} />
          <strong className="sports-type">{chance(pair.samples/simulations)}</strong>
          <span>meet in the final</span>
        </div>
        <Finalist team={nfc} select={select} />
      </div>
      <p className="muted" aria-live="polite">{afc.abbreviation} vs {nfc.abbreviation} in {pair.samples.toLocaleString('en-US')} of {simulations.toLocaleString('en-US')} seasons
        {pair.samples >= 200 && <> · {afc.abbreviation} won {pair.afc_wins.toLocaleString('en-US')} · {nfc.abbreviation} won {(pair.samples-pair.afc_wins).toLocaleString('en-US')}</>}</p>
      <div className="pair-options" role="group" aria-label="Most frequent Super Bowl matchups">
        {pairs?.slice(0,5).map((p, i) => <button key={i} type="button" aria-pressed={i === pairIndex} onClick={() => changePair(i)}>
          {byId.get(p.afc_id)?.abbreviation} / {byId.get(p.nfc_id)?.abbreviation} <b>{chance(p.samples/simulations)}</b>
        </button>)}
      </div>
      <p className="muted">Overall title favorite · <strong>{favorite.name} {chance(favorite.p_championship)}</strong> across all matchups</p>
    </section>}

    {fields && <section aria-label="Projected playoff field">
      <div className="hub-heading">
        <h2 className="feature-title">{data.seeds_final ? 'Playoff field' : 'Projected playoff field'}</h2>
        <button type="button" className="action-link" aria-expanded={expanded} onClick={() => setExpanded(v => !v)}>
          {expanded ? 'Show projected seeds only' : 'Show all 32 teams'} {expanded ? '−' : '+'}
        </button>
      </div>
      <div className="race-grid">
        {Object.entries(fields).map(([conference, order]) => {
          const seeded = order.map(id => byId.get(id)).filter((t): t is TeamProjection => !!t)
          const rest = teams.filter(t => t.conference === conference && !order.includes(t.team_id)).sort((a,b) => b.p_playoffs - a.p_playoffs)
          return <div className="card field" key={conference}>
            <div className="field-row"><h3>{short(conference)}</h3><span>Record</span><span>Playoffs</span><span>Title</span></div>
            {[...seeded, ...(expanded ? rest : [])].map((t, i) => <button type="button" className="field-row"
              key={t.team_id} aria-label={`Explore ${t.name} playoff path`} onClick={() => select(t.abbreviation)}>
              <span><small>{i < order.length ? i+1 : '–'}</small><TeamLogo abbreviation={t.abbreviation} size={24} />
                <b>{t.abbreviation}</b><span className="nickname">{t.name.split(' ').at(-1)}</span></span>
              <span>{current(t)}</span><strong>{chance(t.p_playoffs)}</strong><span>{chance(t.p_championship)}</span>
            </button>)}
          </div>
        })}
      </div>
      <p className="muted mt-3">{data.seeds_final ? 'Final seeds from ESPN standings. Completed playoff results are locked in.' : 'Each conference shows a simulated field with the most expected correct seed placements.'} Seeds 1–4 win divisions. The rest are wild cards. Percentages cover all simulations. {!data.seeds_final && 'Deeper tiebreakers are approximate.'}</p>
    </section>}
    <section aria-label="Playoff journey" id="journey" className="card panel">
      <div className="hub-heading">
        <h2 className="feature-title">Your team’s path</h2>
        <select aria-label="Explore a team" value={team.abbreviation} onChange={e => select(e.target.value, false)}>
          {[...teams].sort((a,b) => a.name.localeCompare(b.name)).map(t => <option key={t.team_id} value={t.abbreviation}>{t.name}</option>)}
        </select>
      </div>
      <Journey key={team.team_id} data={data} team={team} games={games.filter(g => [g.home,g.away].includes(team.abbreviation))}/>
    </section>
  </>
}

function Finalist({ team, select }: { team: TeamProjection; select: (code: string) => void }) {
  return <button type="button" className="finalist" onClick={() => select(team.abbreviation)}>
    <TeamLogo abbreviation={team.abbreviation} size={64} />
    <strong className="sports-type">{team.name.slice(0, team.name.lastIndexOf(' '))}<br/>{team.name.split(' ').at(-1)}</strong>
    <span>{chance(team.p_conference_title)} to win {short(team.conference)}</span>
  </button>
}

function Journey({ data, team, games }: { data: SeasonProjections; team: TeamProjection; games: Schedule }) {
  const code = team.abbreviation
  const paths = data.win_paths?.[team.team_id] ?? []
  const common = paths.reduce((best, path) => path.samples > best.samples ? path : best, paths[0])
  const [wins, setWins] = useState(common?.wins)
  const path = paths.find(p => p.wins === wins)
  const seed = data.projected_seeds?.[team.conference]?.indexOf(team.team_id)
  const steps: [string, number][] = [
    ['Make playoffs', team.p_playoffs], ['Reach divisional round', team.p_divisional_round],
    ['Reach conference final', team.p_conference_game], ['Reach Super Bowl', team.p_conference_title],
    ['Win Super Bowl', team.p_championship],
  ]
  return <div className="change-view">
    <div className="path-team">
      <TeamLogo abbreviation={code} size={46} />
      <div><Link className="action-link" href={`/teams/${code}`}>{team.name} <ArrowUpRight size={16}/></Link>
        <p className="muted">{team.division}{seed != null && (seed < 0 ? ' · Outside the field' : ` · ${data.seeds_final ? 'Seed' : 'Projected seed'} #${seed+1}`)} · {current(team)}{!data.seeds_final && <> now · {team.wins.toFixed(1)} projected wins · {chance(team.p_division)} to win division</>}</p>
      </div>
    </div>
    <div className="race-grid">
      <div>
        <p className="kicker mb-3">Round by round</p>
        {steps.map(([label, value]) => <div key={label} className="step-row">
          <div className="split-label"><span>{label}</span><b>{chance(value)}</b></div>
          <div className="prob-track"><div className="bar-grow h-full bg-[var(--viz-model)]" style={{width: pct(value, 4)}}/></div>
        </div>)}
        <p className="muted">{data.seeds_final ? 'Completed rounds show actual results. Remaining rounds show simulated chances.' : 'Each bar shows the chance of reaching that stage. Zero means no such outcomes in this simulation.'}</p>
      </div>
      <div>
        {path && paths.length > 1 && <>
          <p className="kicker">What if they finish with…</p>
          <div className="win-options" role="group" aria-label="Final regular season wins">
            {paths.map(p => <button key={p.wins} aria-pressed={wins === p.wins} type="button" onClick={() => setWins(p.wins)}>{p.wins}</button>)}
          </div>
          <div aria-live="polite" className="mb-5">
            <p className="text-lg font-semibold">{wins} wins · {path.samples >= 200 ? chance(path.playoffs/path.samples)+' made the playoffs' : 'Too few simulations to estimate'}</p>
            <p className="muted">{path.samples.toLocaleString('en-US')} seasons finished with {wins} wins, including any ties. At least 200 samples are needed to show a rate.</p>
          </div>
        </>}
        {games.length > 0 && <p className="kicker">Published schedule · {code} win chance</p>}
        <div className="remaining-list">
          {games.map(g => {
            const home = g.home === code, opponent = home ? g.away : g.home
            return <Link className="remaining" key={g.game_id} href={`/games/${g.game_id}`}>
              <span>{g.postseason ? stage(g) + ' · ' : ''}{kickoffDay(g.kickoff)}</span>
              <TeamLogo abbreviation={opponent} size={22}/><b>{home ? 'vs' : '@'} {opponent}</b>
              <strong>{chance(home ? g.p_home : g.p_away)}</strong><ArrowUpRight size={14}/>
            </Link>
          })}
        </div>
        <div className="flex flex-wrap gap-x-6">
          <Link className="action-link" href={`/results/${data.season}?team=${code}`}>{code} results →</Link>
          {games[0] && <Link className="action-link" href={`/games/${games[0].game_id}`}>Explore saved forecast →</Link>}
        </div>
      </div>
    </div>
  </div>
}
