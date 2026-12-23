'use client'

import Image from 'next/image'
import { useRouter } from 'next/navigation'
import { useEffect, useState, useRef } from 'react'
import { ArrowUpRight, Trophy } from 'lucide-react'
import { collegeTable, roundName, type CollegeGame, type CollegeSeason } from '@/lib/college'
import { forecastStamp, kickoff, longshot, pct, signed } from '@/lib/format'
import { useExplorerQuery } from '@/lib/useExplorerQuery'
import { BoxPanel } from '@/components/results/BoxPanel'
import type { TeamStat } from '@/lib/espn'
import './college.css'

const views = { games: 'College football', results: 'Game reviews', playoff: 'National title', ratings: 'Power ratings', model: 'Model record' }

function change(filters: Record<string, string>, top = false) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value)
  window.history.pushState(null, '', '?' + params.toString())
  if (top) window.scrollTo(0, 0)
}

function Badge({ id, size = 28 }: { id: string; size?: number }) {
  const [failed, setFailed] = useState(false)
  if (failed) return null
  return <Image className="school-badge" alt="" width={size} height={size} unoptimized
    loading={size >= 60 ? 'eager' : 'lazy'} src={'https://a.espncdn.com/i/teamlogos/ncaa/500/' + id + '.png'} onError={() => setFailed(true)} />
}

type Props = { data: CollegeSeason }
type Match = Props & { game: CollegeGame }

export function CollegeExplorer({ data, years }: Props & { years: number[] }) {
  const params = useExplorerQuery()
  const router = useRouter()
  const requested = params?.get('view') || ''
  const view = Object.hasOwn(views, requested) ? requested as keyof typeof views : 'games'
  const n = data.games.filter(g => g.score).length
  return <div className="hub college">
    <header className="hub-heading">
      <div><p className="kicker">FBS · {data.season} season · {n} finals</p>
        <h1>{views[view]}</h1></div>
      <label>Season<select value={data.season} onChange={e => {
        const team = params?.get('team')
        router.push('/college/' + e.target.value + '?view=' + view + (team ? '&team=' + encodeURIComponent(team) : ''))
      }}>{years.map(year => <option key={year}>{year}</option>)}</select></label>
    </header>
    <div key={view} className="hub change-view">
      {view === 'playoff' ? <Playoff data={data}/> : view === 'ratings' ? <Ratings data={data}/> :
        view === 'model' ? <ModelRecord data={data}/> : <>
          {view === 'games' && <RaceLink data={data}/>}
          <Schedule data={data} results={view === 'results'}/>
        </>}
    </div>
    <p className="muted">ESPN · FBS schedule and results · Updated {forecastStamp(data.generated_at)}. Scores refresh daily during the season.</p>
  </div>
}

function RaceLink({ data: { teams, bracket, games } }: Props) {
  const title = games.find(g => g.stage === 'National title')
  const ids = bracket?.pair ?? (title ? [title.away, title.home] : [])
  if (!ids.length) return null
  return <button className="college-promo" onClick={() => change({view:'playoff'}, true)}>
    <span><Trophy size={20}/> {bracket ? 'Projected final' : 'National title'}</span>
    <span><Badge id={ids[0]}/>{teams[ids[0]].name} <small>vs</small> <Badge id={ids[1]}/>{teams[ids[1]].name}</span>
    <span>{bracket ? pct(bracket.chance) + ' matchup chance' : 'Review postseason'} <ArrowUpRight size={18}/></span>
  </button>
}

function Schedule({ data, results }: Props & { results: boolean }) {
  const params = useExplorerQuery()
  const { teams, games } = data
  const schools = Object.keys(teams).sort((a, b) => teams[a].name.localeCompare(teams[b].name))
  const team = schools.find(id => params?.get('team') === id) ?? ''
  const available = games.filter(g => (!results || g.score) && (!team || team === g.away || team === g.home))
  const stages = [...new Set(available.map(g => g.stage))]
  const stage = stages.find(s => s === params?.get('stage')) ?? ''
  const filtered = available.filter(g => !stage || g.stage === stage)
  const current = filtered.find(g => g.id === params?.get('game')) ?? filtered.find(g => !g.score && g.prediction)
    ?? filtered.find(g => !g.score) ?? filtered.at(-1)
  const round = current ? roundName(current) : ''
  const rounds = [...new Set(filtered.map(roundName))]
  const slate = filtered.filter(g => roundName(g) === round)
  const choose = (game = '', school = team, phase = stage) =>
    change({ view: results ? 'results' : 'games', team: school, stage: phase, game })
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = list.current
    const selected = el?.querySelector<HTMLElement>('[aria-pressed=true]')
    if (el && selected) el.scrollTo(selected.offsetLeft - (el.clientWidth - selected.clientWidth) / 2, selected.offsetTop - (el.clientHeight - selected.clientHeight) / 2)
  }, [current, stage, team])
  return <>
    <div className="college-filters">
      <label>School<select value={team} onChange={e => choose('', e.target.value, '')}>
        <option value="">All schools</option>
        {schools.map(id => <option key={id} value={id}>{teams[id].name}</option>)}
      </select></label>
      <label>Competition<select value={stage} onChange={e => choose('', team, e.target.value)}>
        <option value="">All stages</option>
        {stages.map(s => <option key={s}>{s}</option>)}
      </select></label>
      <label>Week or round<select disabled={!current} value={round} onChange={e => choose(filtered.find(g => roundName(g) === e.target.value)?.id)}>
        {rounds.map(s => <option key={s}>{s}</option>)}
      </select></label>
    </div>
    {current ? <div className="college-board">
      <div className="college-list" ref={list} role="group" aria-label={round + ' games'}>
        {slate.map(g => <button key={g.id} onClick={() => choose(g.id)} aria-pressed={g === current}>
          <span className="muted">{g.score ? 'Final' : g.prediction ? 'Forecast' : 'Awaiting final'} · {kickoff(g.date).split(' · ')[0]}</span>
          {[g.away, g.home].map((id, i) => <span key={id}>
            <Badge id={id} size={24}/>{teams[id].code}
            <b>{g.score?.[i] ?? (g.prediction ? pct(i ? g.prediction.p : 1 - g.prediction.p, 0) : '—')}</b>
          </span>)}
        </button>)}
      </div>
      <div className="hub change-view" key={current.id}>
        <GameHero data={data} game={current}/>
        {current.score ? <FinalBox game={current} data={data}/> : <Pregame data={data} game={current}/>}
      </div>
    </div> : <p role="status">No games for this selection yet.</p>}
  </>
}

function GameHero({ game: g, data: {teams} }: Match) {
  const call = g.score ? g.first ?? g.prediction : g.prediction ?? g.first
  const favorite = call && call.p !== .5 ? teams[call.p > .5 ? g.home : g.away] : null
  const winner = g.score && teams[g.score[1] > g.score[0] ? g.home : g.away]
  return <article className="final-hero" aria-label="Matchup">
    <p className="kicker">{g.name || roundName(g)} · {g.score ? 'Final' : g.prediction ? 'Pregame' : 'Awaiting final'}</p>
    <div className="college-match" aria-live="polite">
      {[g.away, g.home].map((id, index) => <button key={id} onClick={() => change({view:'games', team:id, game:g.id}, true)}>
        <Badge id={id} size={60}/><h2 className="sports-type">{teams[id].name}</h2>
        <b>{g.score?.[index] ?? (call ? pct(index ? call.p : 1 - call.p) : '—')}</b>
      </button>)}
    </div>
    <p className="muted">{kickoff(g.date)} · {g.neutral ? 'Neutral site' : teams[g.home].name + ' at home'}</p>
    {call ? <div className="college-call">
      <p className="kicker">{g.score ? g.first ? 'First pregame forecast' : 'Historical backtest' : 'Win probability'}</p>
      <h3>{favorite ? favorite.name + ' by ' + Math.abs(call.margin).toFixed(1) : 'Even matchup'}
        {winner && favorite && (favorite === winner ? ' · Correct pick' : ' · Missed pick')}</h3>
      <div className="split-label"><b>{teams[g.away].code} {pct(1 - call.p)}</b><b>{teams[g.home].code} {pct(call.p)}</b></div>
      <div className="comparison-track"><i style={{width:pct(1 - call.p)}}/><i style={{width:pct(call.p)}}/></div>
      {g.score && <p className="muted mt-2">{g.first ? 'Saved ' + forecastStamp(g.first.at) :
        'Reconstructed from earlier results. Excluded from the pregame record.'}</p>}
    </div> : <p className="muted mt-3">No pregame estimate available.</p>}
    <button className="action-link mt-2" onClick={() => change({view:'model'}, true)}>How the model performed →</button>
  </article>
}

function Pregame({ data, game }: Match) {
  const records = collegeTable(data, game.date)
  return <section className="card panel">
    <p className="kicker">Season to date</p><h2 className="feature-title">How they compare</h2>
    <div className="grid grid-cols-2 gap-3">
      {[game.away, game.home].map(id => {
        const t = records.get(id)!
        const count = t.wins + t.losses
        return <div key={id}>
          <b>{t.name}</b><p className="muted">{t.conference} · {t.wins}–{t.losses}</p>
          <div className="college-form">{t.form.slice(-5).map((r, i) => <span key={i} data-result={r}>{r}</span>)}</div>
          {count > 0 && <p className="muted">{(t.scored/count).toFixed(1)} scored<br/>{(t.allowed/count).toFixed(1)} allowed per game</p>}
          <button className="action-link" onClick={() => change({view:'games', team:id}, true)}>{t.code} schedule →</button>
        </div>
      })}
    </div>
  </section>
}

function FinalBox({ game, data }: Match) {
  const [stats, setStats] = useState<TeamStat[]>()
  useEffect(() => {
    if (game.source) return
    const controller = new AbortController()
    fetch('/api/college/' + data.season + '/' + game.id, { signal: controller.signal })
      .then(r => r.ok ? r.json() : []).then(rows => { if (!controller.signal.aborted) setStats(rows) })
      .catch(() => { if (!controller.signal.aborted) setStats([]) })
    return () => controller.abort()
  }, [game.id, game.source, data.season])
  if (game.source) return <p className="muted">Final score from <a className="action-link" href="https://hawaiiathletics.com/sports/football/schedule/2006">{game.source}</a>. Team statistics unavailable.</p>
  const [away_score, home_score] = game.score!
  return <BoxPanel game={{away:data.teams[game.away].code, home:data.teams[game.home].code, away_score, home_score}}
    loading={stats === undefined} box={{stats: stats ?? [], periods: game.quarters ? {away:game.quarters[0], home:game.quarters[1]} : null}}/>
}

function Playoff({ data }: Props) {
  const { teams, bracket, games } = data
  const params = useExplorerQuery()
  const field = bracket?.field ?? []
  const focus = field.find(t => t.team === params?.get('team')) ?? field[0]
  const rounds = ['Round of 16', 'Quarterfinal', 'Semifinal', 'Final', 'Champion'].slice(field.length === 24 ? 0 : 1)
  const playoff = games.filter(g => g.stage === 'Playoff' || g.stage === 'National title')
  const select = (team: string) => change({view:'playoff', team})
  const title = playoff.find(g => g.stage === 'National title')
  return <>
    {bracket && focus ? <>
      <section className="final-hero">
        <p className="kicker">{bracket.provisional ? 'Provisional field · Projected final' : 'Most likely championship game'}</p>
        <div className="final-pair">
          {bracket.pair.map((id, index) => <div key={id} className="contents">
            {index === 1 && <div className="final-frequency"><strong className="sports-type">{pct(bracket.chance)}</strong>matchup chance</div>}
            <button className="finalist" aria-pressed={focus.team === id} onClick={() => select(id)}>
              <Badge id={id} size={70}/><strong className="sports-type">{teams[id].name}</strong>
              <span>{longshot(field.find(t => t.team === id)?.path.at(-1))} to win it all</span>
            </button>
          </div>)}
        </div>
        <p className="muted">{bracket.provisional ? 'The model uses power ratings and conference leaders to estimate the field before selection.' :
          'Seeded field · Completed playoff wins are locked in. Future matchups use current team strength.'}</p>
      </section>
      <div className="review-grid">
        <section className="card panel">
          <p className="kicker">Chance to advance</p>
          <h2 className="feature-title">{teams[focus.team].name} · No. {focus.seed}</h2>
          <label>Follow a playoff team<select value={focus.team} onChange={e => select(e.target.value)}>
            {field.map(t => <option key={t.team} value={t.team}>{teams[t.team].name}</option>)}
          </select></label>
          {focus.path.map((chance, i) => <div key={i} className="mt-4">
            <div className="split-label"><b>{rounds[i]}</b><b>{chance === 0 ? 'Out' : longshot(chance)}</b></div>
            <div className="comparison-track"><i style={{width:pct(chance, 4)}}/></div>
          </div>)}
          <button className="action-link mt-4" onClick={() => change({view:'games', team:focus.team}, true)}>
            {teams[focus.team].code} season and results →
          </button>
        </section>
        <section className="card panel">
          <p className="kicker">{field.length} teams · {bracket.provisional ? 'Projected seeds' : 'Playoff seeds'}</p>
          <h2 className="feature-title">Title chances</h2>
          {field.map(t => <button key={t.team} className="college-rank" aria-pressed={t.team === focus.team}
            onClick={() => select(t.team)}>
            <small>{t.seed}</small><Badge id={t.team}/><span>{teams[t.team].name}</span>
            <b>{t.path.at(-1) ? longshot(t.path.at(-1)) : 'Out'}</b>
          </button>)}
        </section>
      </div>
    </> : title?.score ? <GameHero data={data} game={title}/> :
      <p className="muted">Title projections will appear once the playoff field can be verified.</p>}
    {!!playoff.length && <section>
      <p className="kicker">{data.season} postseason</p>
      <h2 className="feature-title">{data.season < 2014 ? 'BCS title game' : 'Playoff games'}</h2>
      <div className="college-games">
        {playoff.map(g => <button key={g.id} className="card panel" onClick={() => change({view:g.score?'results':'games', game:g.id}, true)}>
          <span className="kicker">{roundName(g)} · {g.score ? 'Final' : kickoff(g.date).split(' · ')[0]}</span>
          {[g.away,g.home].map((id,i) => <span key={id} className="college-rank">
            <Badge id={id}/><span>{teams[id].name}</span>
            <b>{g.score?.[i] ?? (g.prediction ? pct(i ? g.prediction.p : 1-g.prediction.p) : '—')}</b>
          </span>)}
        </button>)}
      </div>
    </section>}
  </>
}

function Ratings({ data }: Props) {
  const params = useExplorerQuery()
  const table = [...collegeTable(data).values()].filter(t => t.conference).sort((a,b) => b.rating - a.rating)
  const conferences = [...new Set(table.map(t => t.conference!))].sort()
  const conf = conferences.find(c => c === params?.get('conference')) || ''
  return <>
    <div className="hub-heading">
      <p className="muted">National Elo rank · Season record · Point differential · Rating<br/>Choose a school to explore its schedule.</p>
      <label>Conference<select value={conf} onChange={e => change({view:'ratings', conference:e.target.value})}>
        <option value="">All conferences</option>{conferences.map(c => <option key={c}>{c}</option>)}
      </select></label>
    </div>
    <div className="card panel">
      {table.map((t, i) => (!conf || t.conference === conf) && <button key={t.id} className="college-rank school-row"
        onClick={() => change({view:'games', team:t.id}, true)}>
        <small>{i+1}</small><Badge id={t.id} size={32}/>
        <span>{t.name}<small className="muted block">{t.conference}</small></span>
        <span>{t.wins}–{t.losses}</span><span className="muted">{signed(t.scored-t.allowed, 0)}</span><b>{t.rating}</b>
      </button>)}
    </div>
  </>
}

function ModelRecord({data}: Props) {
  const finals = data.games.filter(g => g.score)
  return <>
    <div className="review-grid">
      {(['first', 'prediction'] as const).map(source => {
        const sample = finals.filter(g => g[source] && g[source].p !== .5 && (source === 'first' || !g.first))
        const actual = (g: CollegeGame) => Number(g.score![1] > g.score![0])
        const wins = sample.filter(g => Number(g[source]!.p > .5) === actual(g)).length
        const brier = sample.reduce((sum, g) => sum + (g[source]!.p - actual(g)) ** 2, 0) / sample.length
        return <section key={source} className="card panel">
          <p className="kicker">{source === 'first' ? 'Saved before kickoff' : 'Historical backtest'}</p>
          {sample.length ? <>
            <h2 className="feature-title">{wins} of {sample.length} correct · {pct(wins/sample.length)}</h2>
            <p className="muted">Brier score {brier.toFixed(3)} · Lower is better</p>
            <h3 className="mt-4 mb-2 font-bold">Win rate by favorite probability</h3>
            {[50,60,70,80,90].map(lower => {
              const band = sample.filter(g => {
                const p = g[source]!.p
                const confidence = Math.round(100000 * Math.max(p, 1-p)) / 1000
                return confidence >= lower && confidence < lower+10
              })
              if (!band.length) return null
              const rate = band.filter(g => Number(g[source]!.p > .5) === actual(g)).length / band.length
              return <div className="stat" key={lower}>
                <div className="split-label"><span>{lower}–{lower+10}% · {band.length} games</span><b>{pct(rate)}</b></div>
                <div className="comparison-track"><i style={{width:pct(rate)}}/></div>
              </div>
            })}
          </> : <p className="mt-3">No graded predictions in this group yet.</p>}
        </section>
      })}
    </div>
    <section className="card panel space-y-3">
      <h2 className="feature-title">How FBS forecasts work</h2>
      <p>Each school starts with an Elo rating. Wins against strong opponents move it more, and large margins have a capped effect. Ratings move a third of the way back toward average each offseason.</p>
      <p>The model learns from prior seasons how rating gaps, recent scoring margins and home field relate to the final margin. Historical errors turn the projected margin into a win chance. The 2002 season supplies the first training games.</p>
      <p>Each game counts once. A saved prediction is the first call captured before kickoff. Backtests replay earlier results for games without a saved call. Even predictions are ungraded.</p>
      <p className="muted">Playoff projections combine probabilities across every possible path through a fixed bracket. Before selection, projected teams come from the rating leaders with conference spots reserved. Results lock in as games finish.</p>
      <a className="action-link" href="https://collegefootballplayoff.com/sports/2026/11/9/24-team-format">CFP format from 2027 <ArrowUpRight size={16}/></a>
    </section>
  </>
}
