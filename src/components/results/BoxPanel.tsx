import type { BoxScore, Result } from '@/lib/results'

export function BoxPanel({ box, game, loading }: {
  box?: BoxScore | null
  game: Pick<Result, 'home' | 'away' | 'home_score' | 'away_score'>
  loading: boolean
}) {
  return <section className="card panel" aria-label="Game statistics">
    <p className="kicker">ESPN · Final box score</p>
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
    {loading ? <p role="status">Loading game statistics…</p> : box?.stats.length ? <>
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
  </section>
}
