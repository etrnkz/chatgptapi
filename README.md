<div align="center">
<pre>
 ███  █   █  ███  █████  ███  ████  █████     ███  ████  ███
█     █   █ █   █   █   █     █   █   █      █   █ █   █  █
█     █████ █████   █   █  ██ ████    █      █████ ████   █
█     █   █ █   █   █   █   █ █       █      █   █ █      █
 ███  █   █ █   █   █    ███  █       █      █   █ █     ███
                  « p y t h o n   v 0 . 2 »
</pre>
</div>

<p align="center">
  <img src="https://img.shields.io/badge/python-%3E%3D3.8-3776AB?logo=python&logoColor=white" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/http-httpx-blue" alt="httpx">
  <img src="https://img.shields.io/badge/typed-dataclasses-lightgrey" alt="Typed">
  <img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT">
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> •
  <a href="docs/api.md">API Reference</a> •
  <a href="docs/guide.md">Guide</a> •
  <a href="https://github.com/etrnkz/chatgpt-unofficial-api">Node.js</a>
</p>

---

Typed Python client for the ChatGPT web API — works anonymously with **no account and no login**, ported from [`etrnkz/chatgpt-unofficial-api`](https://github.com/etrnkz/chatgpt-unofficial-api).

## Features

- **No login required** — anonymous (`/backend-anon`) persona, zero credentials
- **Authenticated mode** — pass `access_token=` to route through `/backend-api`
- **Sentinel PoW** — automatic FNV-1a proof-of-work solving
- **Conduit flow** — handles `/f/conversation/prepare` handshake
- **Async & Sync clients** — `ChatGPTClient` and `ChatGPTSyncClient` with streaming
- **SSE parsing** — buffered, streaming-append, and patch encodings

## Quick Start

```bash
pip install git+https://github.com/etrnkz/chatgptapi.git
```

```python
import asyncio
from chatgptapi import ChatGPTClient

async def main():
    async with ChatGPTClient() as client:
        result = await client.ask("Explain quantum computing in one sentence.")
        print(result.response_text)

asyncio.run(main())
```
