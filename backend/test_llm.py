import asyncio
import sys
import os

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

from services.llm_service import get_llm_service
from config import settings

async def test_chat():
    print(f"Testing LLM Service with model: {settings.fast_model}")
    llm = get_llm_service()
    
    try:
        print("Sending 'Hello' to LLM...")
        response = await llm.chat(
            messages=[{"role": "user", "content": "Hello, are you working?"}],
            use_fast_model=True
        )
        print(f"Response: {response}")
    except Exception as e:
        print(f"Error during chat: {e}")

    try:
        print("\nTesting Stream...")
        async for chunk in llm.chat_stream(
            messages=[{"role": "user", "content": "Count to 3"}],
            use_fast_model=True
        ):
            print(chunk, end="", flush=True)
        print("\nStream finished.")
    except Exception as e:
        print(f"Error during stream: {e}")

if __name__ == "__main__":
    asyncio.run(test_chat())
