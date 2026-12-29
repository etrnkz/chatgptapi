# API Reference

[← Back to README](../README.md)

## Clients

### `ChatGPTClient(...)` (async)

| Param | Default | Description |
|---|---|---|
| `access_token` | `None` | Bearer token; switches requests from `/backend-anon` to `/backend-api` |
| `base_url` | `https://chatgpt.com` | Target host |
| `device_id` | random UUID | Sent as `oai-device-id` (overridden by `oai-did` cookie from `init()`) |
| `timeout` | `60.0` | Request timeout in seconds |
| `model` | `"auto"` | Model slug |
| `cookies` | `None` | Raw `Cookie` header string |
| `transport` | `None` | Optional `httpx.AsyncBaseTransport` (useful for testing/proxies) |

Methods:
- `await init() -> str` — fetch `buildId` and `oai-did` cookie
- `await get_chat_requirements() -> dict` — fetch sentinel token and PoW challenge
- `await get_conduit_token(conversation_id=None) -> str` — prepare conversation handshake
- `async for delta in stream_ask(message, conversation_id=None, parent_message_id=None)` — yield `StreamDelta` chunks
- `await ask(message, conversation_id=None, parent_message_id=None) -> ChatResult` — collect full reply
- `await close()` — close underlying `httpx.AsyncClient`

### `ChatGPTSyncClient(**kwargs)` (sync)

Persistent event-loop wrapper over `ChatGPTClient`:
- `init() -> str`
- `stream_ask(message, conversation_id=None, parent_message_id=None) -> Iterator[StreamDelta]`
- `ask(message, conversation_id=None, parent_message_id=None) -> ChatResult`
- `close()`

## Models

- `ChatResult(response_text, message_id, conversation_id, parent_message_id, model, create_time)`
- `StreamDelta(text, message_id, parent_message_id, conversation_id, is_final)`

## Low-Level Helpers

- `fnv1a(text) -> str`
- `build_config(build_id, device_id, user_agent, nonce) -> list`
- `encode_config(config, prefix="gAAAAAC") -> str`
- `solve_pow(seed, difficulty, config, max_attempts=500_000) -> Optional[str]`
- `parse_sse_payload(raw) -> list[dict]`
- `extract_text(events, strip=True) -> tuple[str, Optional[str], Optional[str]]`
