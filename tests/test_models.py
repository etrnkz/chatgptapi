"""Unit tests for chatgptapi: PoW solver, config encoding and SSE parsing."""

import base64
import json

from chatgptapi import (
    build_config,
    encode_config,
    extract_text,
    fnv1a,
    parse_sse_payload,
    solve_pow,
)
from chatgptapi.pow import PREFIX_POW, PREFIX_VM


def test_fnv1a_known_vector():
    # FNV-1a 32-bit + finalization mix -> stable 8 hex chars.
    assert len(fnv1a("a")) == 8
    assert fnv1a("a") == fnv1a("a")
    # Empty string still goes through the finalization mix.
    assert fnv1a("") == "ab3e7c0b"
    # Different inputs must produce different digests.
    assert fnv1a("abc") != fnv1a("abd")


def test_build_config_shape():
    config = build_config(build_id="prod-123", device_id="dev-abc")
    assert len(config) == 18
    assert config[0] == 4880
    assert config[6] == "prod-123"
    assert config[14] == "dev-abc"
    assert config[5] is None
    assert config[15] == ""


def test_encode_config_prefix_and_roundtrip():
    config = build_config(build_id="b", device_id="d")
    encoded = encode_config(config, PREFIX_VM)
    assert encoded.startswith(PREFIX_VM)
    decoded = json.loads(base64.b64decode(encoded[len(PREFIX_VM):]).decode("utf-8"))
    assert decoded[0] == 4880
    assert decoded[6] == "b"


def test_solve_pow_produces_valid_proof():
    config = build_config(build_id="b", device_id="d")
    seed = "0.4242424242"
    difficulty = "0000"  # trivial difficulty -> always solvable
    proof = solve_pow(seed, difficulty, config)
    assert proof is not None
    assert proof.startswith(PREFIX_POW)
    assert proof.endswith("~S")

    # The proof payload must itself re-hash under the difficulty bound.
    payload = proof[len(PREFIX_POW):-2]
    assert fnv1a(seed + payload)[: len(difficulty)] <= difficulty


def test_parse_sse_payload_skips_done_and_non_json():
    raw = 'event: delta\ndata: {"a":1}\n\nevent: x\ndata: [DONE]\n\ndata: not-json\n\n'
    events = parse_sse_payload(raw)
    assert len(events) == 1
    assert events[0]["a"] == 1


def test_extract_text_buffered_assistant_message():
    raw = (
        'event: delta\ndata: {"o":"add","v":{"message":{"author":{"role":"user"},'
        '"content":{"content_type":"text","parts":["question"]}},"conversation_id":"c1"}}\n\n'
        'event: delta\ndata: {"v":{"message":{"id":"m1","author":{"role":"assistant"},'
        '"content":{"content_type":"text","parts":["HELLO"]},"status":"in_progress"},'
        '"conversation_id":"c1"}}\n\n'
    )
    events = parse_sse_payload(raw)
    text, conv_id, msg_id = extract_text(events)
    assert text == "HELLO"
    assert conv_id == "c1"
    assert msg_id == "m1"


def test_extract_text_streaming_append_ops():
    raw = (
        'event: delta\ndata: {"o":"append","p":"/message/content/parts/0","v":"Hel"}\n\n'
        'event: delta\ndata: {"o":"append","p":"/message/content/parts/0","v":"lo"}\n\n'
        'event: delta\ndata: {"o":"replace","p":"/message/status","v":"finished_successfully"}\n\n'
    )
    events = parse_sse_payload(raw)
    text, _, _ = extract_text(events)
    assert text == "Hello"


def test_extract_text_patch_ops():
    raw = (
        'event: delta\ndata: {"o":"patch","v":[{"p":"/message/content/parts/0",'
        '"o":"append","v":"patched"}]}\n\n'
    )
    events = parse_sse_payload(raw)
    text, _, _ = extract_text(events)
    assert text == "patched"


def test_extract_text_preserves_whitespace_when_unstripped():
    raw = 'event: delta\ndata: {"o":"append","p":"/message/content/parts/0","v":" world"}\n\n'
    events = parse_sse_payload(raw)
    text, _, _ = extract_text(events, strip=False)
    assert text == " world"


def test_client_prefix_routes_by_access_token():
    from chatgptapi import ChatGPTClient

    anon = ChatGPTClient()
    assert anon._prefix() == "/backend-anon"
    authed = ChatGPTClient(access_token="tok")
    assert authed._prefix() == "/backend-api"


def test_sync_client_reusable_loop():
    from chatgptapi import ChatGPTSyncClient

    with ChatGPTSyncClient() as client:
        assert not client._loop.is_closed()
    assert client._loop.is_closed()


def test_stream_ask_rejects_empty_message():
    import asyncio
    import pytest
    from chatgptapi import ChatGPTClient

    async def _run():
        async with ChatGPTClient() as client:
            async for _ in client.stream_ask("   "):
                pass

    with pytest.raises(ValueError, match="non-empty"):
        asyncio.run(_run())


def test_auth_reads_key_from_env(monkeypatch):
    from chatgptapi.auth import ChatGPTAuth

    monkeypatch.setenv("CHATGPT_FIREBASE_API_KEY", "runtime-env-key")
    auth = ChatGPTAuth()
    assert auth.api_key == "runtime-env-key"
    auth2 = ChatGPTAuth(api_key="explicit-key")
    assert auth2.api_key == "explicit-key"


def test_parse_sse_payload_handles_crlf():
    raw = 'event: delta\r\ndata: {"a": 1}\r\n\r\n'
    events = parse_sse_payload(raw)
    assert events == [{"a": 1}]


def test_extract_text_handles_non_dict_author_and_content():
    events = [{"v": {"message": {"id": 123, "author": "bad", "content": "bad"}}}]
    text, conv_id, msg_id = extract_text(events)
    assert text == ""
    assert conv_id is None
    assert msg_id is None


def test_solve_pow_rejects_short_config():
    import pytest

    with pytest.raises(ValueError, match="at least 10"):
        solve_pow("seed", "0", [1, 2, 3])


def test_absorb_cookies_without_spaces():
    import httpx
    from chatgptapi import ChatGPTClient

    client = ChatGPTClient(cookies="a=1;b=2")
    resp = httpx.Response(200, headers=[("set-cookie", "a=9; Path=/"), ("set-cookie", "c=3")])
    client._absorb_cookies(resp)
    assert "a=9" in client._cookie_jar
    assert "b=2" in client._cookie_jar
    assert "c=3" in client._cookie_jar


def test_stream_ask_flushes_trailing_block_and_crlf():
    import asyncio
    import httpx
    from chatgptapi import ChatGPTClient

    captured_body = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(
                200,
                text='<html data-build="b1"></html>',
                headers=[("set-cookie", "oai-did=dev-1; Path=/")],
            )
        if request.url.path.endswith("/sentinel/chat-requirements"):
            return httpx.Response(
                200,
                json={"token": "tok", "proofofwork": {"required": True, "seed": "0.1", "difficulty": "f"}},
            )
        if request.url.path.endswith("/conversation/prepare"):
            return httpx.Response(200, json={"status": "ok", "conduit_token": "cond"})
        if request.url.path.endswith("/f/conversation"):
            captured_body.update(json.loads(request.content.decode("utf-8")))
            sse = (
                'event: delta\r\ndata: {"o":"append","p":"/message/content/parts/0","v":"Hel"}\r\n\r\n'
                'event: delta\r\ndata: {"o":"append","p":"/message/content/parts/0","v":"lo"}'
            )
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        return httpx.Response(404)

    async def _run():
        async with ChatGPTClient() as client:
            await client.close()
            client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            return await client.ask("hi", conversation_id="conv-9", parent_message_id="msg-8")

    result = asyncio.run(_run())
    assert result.response_text == "Hello"
    assert result.conversation_id == "conv-9"
    assert result.parent_message_id == "msg-8"
    assert captured_body["conversation_id"] == "conv-9"
    assert captured_body["parent_message_id"] == "msg-8"


def test_models_handle_null_and_non_dict_fields():
    from chatgptapi.models import (
        ChatRequirement,
        ConversationsListResponse,
        Message,
        MessagePart,
        StreamDelta,
        StreamEvent,
    )

    req = ChatRequirement.from_dict({"token": "t", "turnstile": None, "proofofwork": None})
    assert req.turnstile_required is False
    assert req.proof_of_work_seed is None

    ev = StreamEvent.from_raw("event: message\ndata: [1, 2, 3]")
    assert ev is not None and isinstance(ev.data, dict)
    assert StreamDelta.from_event(ev) is None

    part = MessagePart.from_dict({"parts": ["hi", {"type": "image"}, 42]})
    assert part.text_content() == "hi"

    msg = Message.from_dict({"author": {"role": "assistant"}, "content": {"parts": ["yo"]}})
    assert msg.author_role == "assistant"
    assert msg.id is None

    lst = ConversationsListResponse.from_dict({"items": [], "limit": 0, "total": 5})
    assert lst.limit == 0
    assert lst.total == 5

    # Round 2 regressions
    assert ConversationsListResponse.from_dict({"limit": "bad", "total": "bad"}).limit == 28
    assert Message.from_dict({"content": "plain string"}).text_content() == ""
    assert Message.from_dict({"content": {"parts": "oops"}}).content[0].parts == []
    assert StreamDelta.from_event(StreamEvent("message", {"message": {"content": {"parts": 123}}})) is None
    assert StreamDelta.from_event(StreamEvent("message", {"message": {"content": {"parts": "abc"}}})) is None


def test_sse_ignores_bare_status_and_accepts_add_buffered():
    assert extract_text([{"v": "finished_successfully"}])[0] == ""
    text, conv_id, msg_id = extract_text([
        {
            "o": "add",
            "v": {
                "conversation_id": "c2",
                "message": {"id": "m2", "author": {"role": "assistant"}, "content": {"parts": ["OK"]}},
            },
        }
    ])
    assert (text, conv_id, msg_id) == ("OK", "c2", "m2")


def test_solve_pow_rejects_bad_difficulty():
    import pytest

    cfg = build_config()
    for bad in ("", "zzz", "0F", "123456789"):
        with pytest.raises(ValueError, match="difficulty"):
            solve_pow("0.1", bad, cfg)


def test_client_optional_pow_and_single_init():
    import asyncio
    import httpx
    from chatgptapi import ChatGPTClient

    init_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal init_calls
        if request.url.path == "/":
            init_calls += 1
            return httpx.Response(200, text="<html></html>")
        if request.url.path.endswith("/sentinel/chat-requirements"):
            return httpx.Response(200, json={"token": "tok", "proofofwork": {"required": False}})
        if request.url.path.endswith("/conversation/prepare"):
            return httpx.Response(200, json={"status": "ok", "conduit_token": "cond"})
        if request.url.path.endswith("/f/conversation"):
            return httpx.Response(
                200,
                text='data: {"o":"append","p":"/message/content/parts/0","v":"hi"}',
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(404)

    async def _run():
        async with ChatGPTClient(transport=httpx.MockTransport(handler)) as client:
            r1 = await client.ask("one")
            r2 = await client.ask("two")
            return r1.response_text, r2.response_text

    assert asyncio.run(_run()) == ("hi", "hi")
    assert init_calls == 1


def test_absorb_cookies_drops_empty_keys():
    import httpx
    from chatgptapi import ChatGPTClient

    c = ChatGPTClient(cookies="a=1;;=;b=2")
    c._absorb_cookies(httpx.Response(200, headers=[("set-cookie", "c=3; Path=/")]))
    assert c._cookie_jar == "a=1; b=2; c=3"


def test_round3_guards():
    import asyncio
    import httpx
    import pytest
    from chatgptapi import ChatGPTClient
    from chatgptapi.auth import ChatGPTAuth
    from chatgptapi.models import StreamDelta, StreamEvent

    with pytest.raises(ValueError, match="seed"):
        solve_pow(123, "f", build_config())

    auth = ChatGPTAuth(api_key="k", cache_file="nonexistent_token_cache.json")
    assert auth.get_cached_token() is None

    delta = StreamDelta.from_event(StreamEvent("message", {"message": {"content": {"parts": ["hi"]}}}))
    assert delta is not None and delta.message_id is None and delta.conversation_id is None

    def bad_conduit_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/":
            return httpx.Response(200, text="<html></html>", headers=[("set-cookie", "fake_oai-did=BAD")])
        if req.url.path.endswith("/conversation/prepare"):
            return httpx.Response(200, json=["not-a-dict"])
        return httpx.Response(404)

    async def _run():
        async with ChatGPTClient(device_id="orig", transport=httpx.MockTransport(bad_conduit_handler)) as c:
            await c.init()
            assert c.device_id == "orig"
            with pytest.raises(RuntimeError, match="Conduit token failed"):
                await c.get_conduit_token()

    asyncio.run(_run())


def test_round4_guards():
    import asyncio
    import httpx
    import pytest
    from chatgptapi import ChatGPTClient
    from chatgptapi.auth import ChatGPTAuth
    from chatgptapi.models import Conversation, StreamDelta, StreamEvent

    # Conversation skips non-dict message values
    conv = Conversation.from_dict({"mapping": {"a": {"message": "boom"}, "b": {"message": {"id": "m1"}}}})
    assert len(conv.messages) == 1 and conv.messages[0].id == "m1"

    # StreamEvent skips [DONE]; StreamDelta handles None data and non-str delta
    assert StreamEvent.from_raw("event: done\ndata: [DONE]") is None
    assert StreamDelta.from_event(StreamEvent("message", None)) is None
    assert StreamDelta.from_event(StreamEvent("message", {"delta": {"bad": 1}})) is None

    # extract_text ignores user message id
    text, conv_id, msg_id = extract_text([
        {"conversation_id": "c1", "v": {"message": {"id": "user-1", "author": {"role": "user"}, "content": {"parts": ["hi"]}}}},
        {"o": "append", "p": "/message/content/parts/0", "v": "Hello"},
    ])
    assert (text, conv_id, msg_id) == ("Hello", "c1", None)

    # solve_pow rejects non-list config
    for bad_cfg in (None, "0123456789"):
        with pytest.raises(ValueError, match="list or tuple"):
            solve_pow("0.1", "f", bad_cfg)

    # auth fails fast when api key is empty
    with pytest.raises(RuntimeError, match="CHATGPT_FIREBASE_API_KEY"):
        ChatGPTAuth(api_key="", cache_file="missing_round4_cache.json").ensure_token()

    # Client guards: HTML 200 on sentinel/conduit/conversation + non-str conduit_token + duplicate oai-did
    def html_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/":
            return httpx.Response(
                200,
                text='<html data-build="b1"></html>',
                headers=[("set-cookie", "oai-did=FIRST; Path=/"), ("set-cookie", "oai-did=SECOND; Path=/")],
            )
        if req.url.path.endswith("/sentinel/chat-requirements"):
            return httpx.Response(200, text="<html>challenge</html>", headers={"content-type": "text/html"})
        if req.url.path.endswith("/conversation/prepare"):
            return httpx.Response(200, json={"status": "ok", "conduit_token": 12345})
        return httpx.Response(200, text="<html>blocked</html>", headers={"content-type": "text/html"})

    async def _run():
        async with ChatGPTClient(base_url="https://proxy.example.com", transport=httpx.MockTransport(html_handler)) as c:
            assert c._client.headers["origin"] == "https://proxy.example.com"
            await c.init()
            assert c.device_id == "SECOND"
            with pytest.raises(RuntimeError, match="non-JSON"):
                await c.get_chat_requirements()
            with pytest.raises(RuntimeError, match="Conduit token failed"):
                await c.get_conduit_token()

    asyncio.run(_run())

    # Metadata-only SSE block preserves conversation_id and assistant message_id
    def meta_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/":
            return httpx.Response(200, text='<html data-build="b1"></html>')
        if req.url.path.endswith("/sentinel/chat-requirements"):
            return httpx.Response(200, json={"token": "t", "proofofwork": {"required": False}})
        if req.url.path.endswith("/conversation/prepare"):
            return httpx.Response(200, json={"status": "ok", "conduit_token": "tok"})
        sse = (
            'data: {"v":{"conversation_id":"c9","message":{"id":"a9","author":{"role":"assistant"},"content":{"parts":[]}}}}\n\n'
            'data: {"o":"append","p":"/message/content/parts/0","v":"Yo"}\n\n'
        )
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    async def _run_meta():
        async with ChatGPTClient(transport=httpx.MockTransport(meta_handler)) as c:
            return await c.ask("hi")

    res = asyncio.run(_run_meta())
    assert (res.response_text, res.conversation_id, res.message_id) == ("Yo", "c9", "a9")
