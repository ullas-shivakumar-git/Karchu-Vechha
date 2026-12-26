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