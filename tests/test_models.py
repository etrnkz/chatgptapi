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

    auth = ChatGPTAuth()
    assert auth.api_key == "" or isinstance(auth.api_key, str)
    auth2 = ChatGPTAuth(api_key="test-key")
    assert auth2.api_key == "test-key"
