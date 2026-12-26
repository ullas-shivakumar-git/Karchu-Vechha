export async function sendRecording(audioBlob) {
    const formData = new FormData()
    formData.append('file', audioBlob)
    const response = await fetch('/listen',{method:'POST',body:formData})
    if (!response.ok) {
        const problem = await response.json().catch(() => ({}))
        throw new Error(problem.detail ?? 'Something went wrong')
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
