# Guide

[← Back to README](../README.md)

## Sync Usage

```python
from chatgptapi import ChatGPTSyncClient

with ChatGPTSyncClient() as client:
    client.init()
    print(client.ask("Reply with exactly: OK").response_text)
```

## Streaming

```python
async with ChatGPTClient() as client:
    async for delta in client.stream_ask("Write a haiku about proxies"):
        print(delta.text, end="", flush=True)
```

## Authenticated Mode

```python
async with ChatGPTClient(access_token="...") as client:
    result = await client.ask("Hello")
```

For Firebase auth helpers, set `CHATGPT_FIREBASE_API_KEY` in your environment.

## Protocol Flow

| Step | Request | Purpose |
|---|---|---|
| 1 | `GET /` | Obtain `buildId` + `oai-did` cookie |
| 2 | `POST /backend-anon/sentinel/chat-requirements` | Sentinel token + PoW challenge (`seed`, `difficulty`) |
| 3 | `POST /backend-anon/f/conversation/prepare` | `conduit_token` |
| 4 | *(local)* | Solve PoW: mutate config → base64 → FNV-1a → prefix ≤ difficulty |
| 5 | `POST /backend-anon/f/conversation` | Send message, stream SSE reply |

Notes:
- `turnstile.dx` bytecode is returned by sentinel but not required for the anonymous web flow.
- With `access_token=`, steps 2, 3, and 5 switch to `/backend-api/...`.
