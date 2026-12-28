import { newEntry } from './entries'

/* One step is one card to check. It is one of these:
   { entry }                    a new spend
   { entry, missing: true }     a fix for something that is not in the list
   { ids, changes }             a fix, for one spend or a choice of spends
   { ids, changes, new_entry }  the same, and it can also be added as a new spend
   { ids, delete: true }        a spend to delete */
export function stepsFrom(data) {
  const fixes = data.fixes.map((fix) => ({
    ...fix,
    ...(fix.entry && { entry: newEntry(fix.entry) }),
    ...(fix.new_entry && { new_entry: newEntry(fix.new_entry) }),
  }))
  return [...fixes, ...data.entries.map((found) => ({ entry: newEntry(found) }))]
}

// What to say aloud: a question about anything, or which of several spends they mean
export function questionIn(data) {
  return data.question ?? data.fixes.find((fix) => fix.question)?.question
}

export function replyTo(steps, answered) {
  const parts = steps.filter((step) => step.question).map((step) => step.question)
  if (steps.length === 1) parts.push('I found 1 thing.')
  if (steps.length > 1) parts.push(`I found ${steps.length} things.`)
  if (answered && steps.length > 0) parts.push('The answer above does not count this yet.')
  return parts.join(' ')
}

// So that "give it in a table" can find out what "it" is
function shown(charts = []) {
  return charts.map((chart) => `You showed a ${chart.table ? 'table' : 'chart'}: ${chart.title}${chart.foods ? ` (${chart.foods.map((food) => food.name).join(', ')})` : ''}. `).join('')
}

// The memory we send: the last 3 changes or answers, and what the person said
export function recentChat(messages) {
  const turns = []
  let said = null
  for (const message of messages) {
    if (message.from === 'you') {
      said = message.text
      continue
    }
    const kind = message.asked ? 'asked' : message.isAnswer ? 'question' : 'change'
    const lines = message.asked ? [{ text: `You asked: ${message.text}`, work: message.work ?? null }] : message.isAnswer
      ? [{ text: `${shown(message.charts)}You answered: ${message.text}`, work: message.work ?? null }]
      : message.results.filter((one) => one.id && !one.undone).map(({ text, id }) => ({ text, id }))
    if (lines.length === 0) continue
    if (said) lines.unshift({ text: `The person said: ${said}` })
    said = null
    turns.push(lines.map((line) => ({ ...line, text: line.text.slice(0, 500), kind })))
  }
  return turns.slice(-3).flat()
}
