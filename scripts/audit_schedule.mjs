import fs from 'node:fs'

// Match postseason round numbers to the schedule URL without aliasing Week 1.
export function scheduleWeek(game, forecast) {
  return game.postseason ? forecast.weeks_in_season + game.week : game.week
}

export function slateLabel(game) {
  const rounds = {'wild-card':'Wild Card', divisional:'Divisional', conference:'Conference championships', 'super-bowl':'Super Bowl'}
  return game.postseason ? rounds[game.round] + ' slate' : 'Week ' + game.week + ' slate'
}

export function archivedEvent(id) {
  const archive = JSON.parse(fs.readFileSync('backend/data/history/seasons.json', 'utf8'))
  for (const {season} of archive.seasons) {
    const event = JSON.parse(fs.readFileSync('backend/data/history/season_' + season + '.json', 'utf8')).games.find(g => g.game_id === id)
    if (event) return {...event, season}
  }
}

export function decidedRegular(first) {
  const history = JSON.parse(fs.readFileSync('backend/data/history/season_' + first.season + '.json', 'utf8'))
  const regular = new Set(history.games.filter(g => !g.postseason && g.home_score !== g.away_score).map(g => g.game_id))
  return first.games.filter(g => regular.has(g.game_id)).length
}
