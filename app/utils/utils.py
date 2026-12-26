from fastapi import HTTPException

def check_ai_response(response):
    if response.status_code == 402:
        raise HTTPException(503, f"Sarvam API credits have run out")
    
    if response.status_code != 200:
        print(f"Error response from Sarvam API: {response.text}")
        raise HTTPException(502, f"Sarvam API returned an error")