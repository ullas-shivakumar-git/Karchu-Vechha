// Send only what is needed to find and add up spends, without empty fields
function shortSpend({ id, item, brand, quantity, unit, amount, date_posted, description, category }) {
    const fields = Object.entries({ id, item, brand, quantity, unit, amount, date_posted, description, category })
    return Object.fromEntries(fields.filter(([, value]) => value))
}

// said is { audio }, or { text, language } when the words were already heard
export async function sendWords(said, spends, recent) {
    const formData = new FormData()
    if (said.audio) formData.append('file', said.audio)
    else {
        formData.append('text', said.text)
        formData.append('language', said.language)
    }
    formData.append('spends', JSON.stringify(spends.map(shortSpend)))
    formData.append('chat', JSON.stringify(recent))
    const response = await fetch('/listen',{method:'POST',body:formData})
    if (!response.ok) {
        const problem = await response.json().catch(() => ({}))
        throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Something went wrong')
    }
    return response.json()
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
