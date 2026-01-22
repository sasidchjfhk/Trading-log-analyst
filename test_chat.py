import requests
import json

# Test the chat endpoint
url = "http://127.0.0.1:8001/chat"

questions = [
    "What symbols have cancelled orders?",
    "Show me APOLLO-EQ orders",
    "What is the lifecycle of order 26012000000880?",
]

for q in questions:
    print(f"\n{'='*60}")
    print(f"Question: {q}")
    print('='*60)
    
    try:
        response = requests.post(
            url,
            json={"question": q, "messages": []},
            timeout=60
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"Route: {data.get('route')}")
            print(f"Symbol: {data.get('symbol')}")
            print(f"Answer: {data.get('answer')[:500]}...")
        else:
            print(f"Error {response.status_code}: {response.text[:200]}")
    except Exception as e:
        print(f"Request failed: {e}")
