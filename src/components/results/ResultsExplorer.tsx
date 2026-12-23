'use client'

import { ArrowUpRight, ChevronLeft, ChevronRight, CircleCheck, History } from 'lucide-react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useExplorerQuery } from '@/lib/useExplorerQuery'
import { useEffect, useRef, useState } from 'react'
import { TeamLogo } from '@/components/primitives/TeamLogo'
import { forecastStamp, kickoff, pct, stamp } from '@/lib/format'
import { stage, type Result, type BoxScore } from '@/lib/results'

interface Props {
  season: number
  seasons: number[]
  games: Result[]
  teams: { code: string; name: string }[]
}

export function ResultsExplorer({ season, seasons, games, teams }: Props) {
  const router = useRouter()
  const params = useExplorerQuery()
  const team = teams.find(t => t.code === params?.get('team'))?.code ?? ''
  const phaseOf = (g: Result) => g.preseason ? 'Preseason' : g.postseason ? 'Playoffs' : 'Regular season'
  const phases = [...new Set(games.map(phaseOf))].reverse()
  const requested = games.find(g => g.game_id === params?.get('game'))
  const phase = phases.find(p => p === params?.get('stage') && (!requested || phaseOf(requested) === p)) ?? ''
  const available = games.filter(g => (!phase || phaseOf(g) === phase) && (!team || g.away === team || g.home === team))
  const current = available.find(g => g.game_id === params?.get('game')) ?? available[0]
  const stages = [...new Set(available.map(stage))].reverse()
  const selected = current && stage(current)
  const index = stages.indexOf(selected)
  const slate = available.filter(g => stage(g) === selected)
  const ribbon = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const list = ribbon.current
    const active = list?.querySelector<HTMLElement>('[aria-pressed=true]')
    if (list && active) list.scrollLeft = active.offsetLeft - (list.clientWidth - active.clientWidth) / 2
  }, [current])
  function select(game?: Result, code = team, phaseName = phase) {
    const url = new URL(window.location.href)
    if (game) url.searchParams.set('game', game.game_id)
    else url.searchParams.delete('game')
    if (phaseName) url.searchParams.set('stage', phaseName)
    else url.searchParams.delete('stage')
    if (code) url.searchParams.set('team', code)
    else url.searchParams.delete('team')
    window.history.pushState(null, '', url)
  }
  const goTo = (value: string) => select(available.find(g => stage(g) === value))

  return <div className="hub">
    <header className="hub-heading">
      <div><p className="kicker">NFL · {games.length} finals</p><h1>Game reviews</h1></div>
      <Link href={`/seasons/${season}`} className="action-link"><History size={16} /> {season} standings & bracket</Link>
    </header>
    <div className="review-filters">
      <label>Season<select value={season} onChange={e => router.push(`/results/${e.target.value}${team ? '?team=' + team : ''}`)}>
        {seasons.map(year => <option key={year}>{year}</option>)}</select></label>
      <label>Team<select value={team} onChange={e => select(undefined, e.target.value)}>
        <option value="">All teams</option>
        {teams.map(t => <option key={t.code} value={t.code}>{t.name}</option>)}</select></label>
      <label>Competition<select value={phase} onChange={e => select(undefined, team, e.target.value)}>
        <option value="">All stages</option>
        {phases.map(name => <option key={name}>{name}</option>)}</select></label>
      <div><span>Week or round</span>
        <div className="flex items-center gap-1">
          <button type="button" aria-label="Previous round" disabled={index <= 0} onClick={() => goTo(stages[index-1])}><ChevronLeft /></button>
          <select aria-label="Week or round" disabled={!current} value={selected ?? ''} onChange={e => goTo(e.target.value)}>
            {stages.map(label => <option key={label}>{label}</option>)}</select>
          <button type="button" aria-label="Next round" disabled={index < 0 || index === stages.length-1} onClick={() => goTo(stages[index+1])}><ChevronRight /></button>
        </div>
      </div>
    </div>
    {!current ? <p role="status">No finals for this selection. Choose another team or competition.</p> : <>
      <div ref={ribbon} className="scores-ribbon" role="group" aria-label="Final scores">
        {slate.map(g => <button key={g.game_id} type="button" onClick={() => select(g)}
          aria-pressed={current === g} aria-label={`Review ${g.away} ${g.away_score} at ${g.home} ${g.home_score}`}>
          {(['away', 'home'] as const).map(side => <span key={side}>
            <TeamLogo abbreviation={g[side]} size={21} />{g[side]}
            <strong>{g[side === 'home' ? 'home_score' : 'away_score']}</strong></span>)}
        </button>)}
      </div>
      <article className="review-grid" key={current.game_id} aria-label="Game review">
        <div className="space-y-4">
          <section className="score-hero">
            <p className="kicker">{selected} · Final</p>
            <div className="scoreline">
              <TeamLogo abbreviation={current.away} size={54} />
              <h2 aria-live="polite">{current.away} {current.away_score} <span>–</span> {current.home_score} {current.home}</h2>
              <TeamLogo abbreviation={current.home} size={54} />
            </div>
            <p className="muted">{current.kickoff ? kickoff(current.kickoff) : current.first?.kickoff ? kickoff(current.first.kickoff) : stamp(current.date) + ' UTC'}{current.neutral && ' · Neutral field'}</p>
            <div className="flex flex-wrap justify-center gap-x-4">
              <Link className="action-link" href={`/games/${current.game_id}#players`}>Players & leaders <ArrowUpRight size={16}/></Link>
              <Link className="action-link" href={`/games/${current.game_id}`}>Game details <ArrowUpRight size={16}/></Link>
            </div>
          </section>
          {current.preseason ? <p className="card panel muted">Preseason exhibition. These results do not affect regular-season standings or model ratings.</p> : <Call game={current} season={season} />}
          {season === seasons[0] && !current.preseason && <div className="card panel">
            <p className="kicker">Road to the Super Bowl</p>
            <div className="flex flex-wrap justify-between gap-2">
              {[current.away, current.home].map(code => <Link key={code} className="action-link" href={`/bracket?team=${code}#journey`}>
                <TeamLogo abbreviation={code} size={22} /> {code} playoff path →
              </Link>)}
            </div>
          </div>}
        </div>
        <TeamTotals season={season} game={current} />
      </article>
    </>}
  </div>
}

function Call({ game, season }: { game: Result; season: number }) {
  const { first, p_home, home, away } = game
  const pick = first?.firstPick === 'tie' ? 'Tie' : first?.firstPick === 'home_win' ? home : first?.firstPick === 'away_win' ? away : null
  return <section className="card panel" aria-label="Pregame comparison">
    <p className="kicker">{first ? 'First published prediction' : 'Historical model'}</p>
    {first?.probabilities ? <>
      <h3 className="feature-title">{pick ? `Model pick · ${pick}` : 'No unique pick'}</h3>
      <div className="split-label"><b>{away} {pct(first.probabilities.away)}</b><span>Tie {pct(first.probabilities.tie)}</span><b>{home} {pct(first.probabilities.home)}</b></div>
      <div className="comparison-track"><i style={{width: pct(first.probabilities.away, 4)}}/><i style={{width: pct(first.probabilities.home, 4)}}/></div>
      <p className="mt-3 flex items-center gap-2">{first.correct && <CircleCheck size={16}/>}
        {first.correct === null ? 'No pick graded' : first.correct ? 'Correct pick' : 'Missed pick'} · {game.home_score === game.away_score ? 'Tied game' :
          `${game.home_score > game.away_score ? home : away} won by ${Math.abs(game.home_score-game.away_score)}`}</p>
      <p className="muted mt-2">Published {forecastStamp(first.publishedAt)}</p>
    </> : p_home != null ? <>
      <h3 className="feature-title">Backtest · {home} {pct(p_home)}</h3>
      <p className="muted">Home win chance in a decided game. Reconstructed from earlier weeks. No verified pregame publication is shown here.</p>
    </> : <p className="mt-3 text-sm">No verified pregame prediction or historical estimate for this game.</p>}
    <Link className="action-link mt-2" href={`/accuracy?season=${season}`}>Explore the model record →</Link>
  </section>
}

function TeamTotals({ season, game }: { season: number; game: Result }) {
  const [box, setBox] = useState<BoxScore | null | undefined>(game.box)
  useEffect(() => {
    if (game.box) return
    const controller = new AbortController()
    fetch(`/api/reviews/${season}/${game.game_id}`, {signal: controller.signal})
      .then(response => response.ok ? response.json() : null)
      .then(data => { if (!controller.signal.aborted) setBox(data) })
      .catch(() => { if (!controller.signal.aborted) setBox(null) })
    return () => controller.abort()
  }, [season, game])

  return <section className="card panel" aria-label="Game statistics">
    <p className="kicker">ESPN · Final box score</p>
    {box === undefined ? <p role="status" className="mt-4">Loading game statistics…</p> : <>
      {box?.periods && <div className="overflow-x-auto">
        <table className="periods"><caption>Scoring by quarter</caption>
          <thead><tr><th>Team</th>{box.periods.home.map((_, i) => <th key={i}>{i < 4 ? 'Q'+(i+1) : i === 4 ? 'OT' : (i-3)+'OT'}</th>)}<th>Final</th></tr></thead>
          <tbody>{(['away','home'] as const).map(side => <tr key={side}>
            <th scope="row">{game[side]}</th>
            {box.periods![side].map((p, i) => <td key={i}>{p}</td>)}
            <td><strong>{side === 'home' ? game.home_score : game.away_score}</strong></td>
          </tr>)}</tbody>
        </table>
      </div>}
      <h3 className="feature-title">Team comparison</h3>
      {box?.stats.length ? <>
        <div className="split-label"><b>{game.away} · Away</b><b>{game.home} · Home</b></div>
        {box.stats.map(({ label, home, away }) => {
          const total = Number(home) + Number(away)
          const chart = ['First downs','Total yards','Passing yards','Rushing yards','Yards per play'].includes(label)
            && total > 0 && Math.min(Number(home), Number(away)) >= 0
          return <div className="stat" key={label}>
            <div className="split-label"><b>{away}</b><span>{label}</span><b>{home}</b></div>
            {chart && <div className="comparison-track"><i style={{ flex: Number(away) }}/><i style={{ flex: Number(home) }}/></div>}
          </div>
        })}
      </> : <p className="muted">A verified team box score is unavailable for this game.</p>}
    </>}
  </section>
}
