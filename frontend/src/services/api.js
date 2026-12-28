// Send only what is needed to find and add up spends, without empty fields
function shortSpend({ id, item, brand, quantity, unit, amount, date_posted, description, category }) {
    const fields = Object.entries({ id, item, brand, quantity, unit, amount, date_posted, description, category })
    return Object.fromEntries(fields.filter(([, value]) => value))
}

const CARDS = 'karchu-vechha-cards'

// Reads the reply line by line, while the server is still working
async function eachLine(response, onLine) {
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let rest = ''
    while (true) {
        const { done, value } = await reader.read()
        rest += decoder.decode(value, { stream: !done })
        const lines = rest.split('\n')
        rest = done ? '' : lines.pop() // the last line can be half
        for (const line of lines) if (line) onLine(JSON.parse(line))
        if (done) return
    }
}

// said is { audio }, or { text, language } when the words were already heard.
// onHeard gets the words as soon as they are there, and onStep gets each thing that the app does.
export async function sendWords(said, spends, recent, { onHeard, onStep }) {
    const formData = new FormData()
    if (said.audio) formData.append('file', said.audio)
    else {
        formData.append('text', said.text)
        formData.append('language', said.language)
    }
    formData.append('spends', JSON.stringify(spends.map(shortSpend)))
    formData.append('chat', JSON.stringify(recent))
    // The phone keeps the cards that say what each thing is
    formData.append('cards', localStorage.getItem(CARDS) ?? '{}')
    formData.append('live', 'true')
    const response = await fetch('/listen',{method:'POST',body:formData})
    if (!response.ok) {
        const problem = await response.json().catch(() => ({}))
        throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Something went wrong')
    }
    let data = null
    await eachLine(response, (line) => {
        if (line.heard) onHeard({ text: line.heard, language: line.language })
        if (line.step) onStep({ step: line.step, detail: line.detail })
        if (line.failed) throw new Error(line.failed)
        if (line.done) data = line.done
    })
    if (!data) throw new Error('The connection was cut. Please try again.')
    if (data.cards) localStorage.setItem(CARDS, JSON.stringify(data.cards))
    return data
  }

export async function getNutrition(spends, language){
    const response = await fetch('/nutrition',{
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({spends,language})
        }
    )
    if (!response.ok){
        const problem = await response.json().catch(() => ({}))
        throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Something went wrong')
    }

    return response.json()
}

export async function getSummary(spend, language = 'English') {
    const response = await fetch('/summary', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({spend, language})
    })
    if (!response.ok) {
        const problem = await response.json().catch(() => ({}))
        throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Something went wrong')
    }
    return response.json()
}

export async function getSpeech(text, language) {
    const response = await fetch('/speak', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text, language})
    })
    if (!response.ok) throw new Error('Could not say it aloud')
    return response.blob()
}
