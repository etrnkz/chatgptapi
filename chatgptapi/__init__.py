"""chatgptapi — Reverse-engineered Python client for the ChatGPT API (no login required).

Ported from the verified Node.js client (`etrnkz/chatgpt-unofficial-api`) and the
official `com.openai.chatgpt` Android APK.

Quick start (anonymous, no account):
    import asyncio
    from chatgptapi import ChatGPTClient

    async def main():
        async with ChatGPTClient() as client:
            result = await client.ask("What is the capital of France?")
            print(result.response_text)

    asyncio.run(main())
"""

from .client import ChatGPTSyncClient, ChatGPTClient
from .constants import ANDROID_BASE_URL, ANON_BASE_URL, UA_POOL
from .models import ChatResult, StreamDelta
from .pow import build_config, encode_config, fnv1a, solve_pow
from .sse import extract_text, parse_sse_payload

__version__ = "0.2.0"
__all__ = [
    "ChatGPTClient",
    "ChatGPTSyncClient",
    "ChatResult",
    "StreamDelta",
    "ANON_BASE_URL",
    "ANDROID_BASE_URL",
    "UA_POOL",
    "fnv1a",
    "build_config",
    "encode_config",
    "solve_pow",
    "parse_sse_payload",
    "extract_text",
]
