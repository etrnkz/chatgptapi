# chatgptapi

Reverse-engineered, typed Python client for the **ChatGPT API** — works with **no account and no login**.

Ported from the verified Node.js client ([`etrnkz/chatgpt-unofficial-api`](https://github.com/etrnkz/chatgpt-unofficial-api)) and the official `com.openai.chatgpt` Android APK.

---

## Features

- **No login required** — anonymous ("noauth") persona, zero credentials
- **Full sentinel handling** — automatic proof-of-work solving (FNV-1a based)
- **Conduit token flow** — matches the current `/backend-anon/f/conversation/prepare` handshake
- **Async & Sync clients** — `ChatGPTClient` and `ChatGPTSyncClient`
- **SSE parsing** — handles buffered, streaming-append, and patch encodings
- **Typed models** — `ChatResult`, `StreamDelta`

---

## Installation

```bash
pip install ./chatgptapi
```

---

## Quickstart

### Async

```python
import asyncio
from chatgptapi import ChatGPTClient

async def main():
    async with ChatGPTClient() as client:
        result = await client.ask("What is the capital of France?")
        print(result.response_text)
        print("conversation:", result.conversation_id)

asyncio.run(main())
```

### Sync

```python
from chatgptapi import ChatGPTSyncClient

with ChatGPTSyncClient() as client:
    print(client.ask("Reply with exactly: OK").response_text)
```

### Streaming deltas

```python
async with ChatGPTClient() as client:
    async for delta in client.stream_ask("Write a haiku about proxies"):
        print(delta.text, end="", flush=True)
```

---

## How it works (protocol)

| Step | Request | Purpose |
|---|---|---|
| 1 | `GET /` | Obtain `buildId` + `oai-did` cookie |
| 2 | `POST /backend-anon/sentinel/chat-requirements` | Get sentinel token + PoW challenge (`seed`, `difficulty`) |
| 3 | `POST /backend-anon/f/conversation/prepare` | Get `conduit_token` |
| 4 | *(local)* | Solve PoW: mutate config → base64 → FNV-1a → prefix ≤ difficulty |
| 5 | `POST /backend-anon/f/conversation` | Send message, receive SSE reply |

Headers used on the conversation call:

```
oai-echo-logs: 0,<t1>,1,<t2>
openai-sentinel-chat-requirements-token: <token>
openai-sentinel-proof-token: <proof>
x-conduit-token: <conduit>
oai-device-id: <uuid>
oai-client-version: <buildId>
```

---

## Notes

- The `turnstile.dx` bytecode is returned by the sentinel endpoint but is **not required** for the anonymous flow — it is only needed for some hardened/region-locked personas.
- If you have a ChatGPT account, pass `access_token=` to use the authenticated endpoints (`/backend-api/...`) instead of the anonymous ones.

---

## License

MIT License.
