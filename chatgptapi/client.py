"""Async and Synchronous HTTP clients for the ChatGPT anonymous API.

The flow below is a verified port of the working Node.js client
(``etrnkz/chatgpt-unofficial-api``) and requires **no account / no login**:

  1. ``GET  /``                                  -> buildId + ``oai-did`` cookie
  2. ``POST /backend-anon/sentinel/chat-requirements`` -> sentinel token + PoW challenge
  3. ``POST /backend-anon/f/conversation/prepare``      -> conduit token
  4. solve the sentinel proof-of-work (FNV-1a)
  5. ``POST /backend-anon/f/conversation``               -> SSE stream with the answer
"""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
import uuid
from typing import Any, AsyncIterator, Dict, Iterator, Optional

import httpx

from .constants import ANON_BASE_URL, DEFAULT_HEADERS
from .models import ChatResult, StreamDelta
from .pow import PREFIX_VM, build_config, encode_config, solve_pow
from .sse import extract_text, parse_sse_payload


class ChatGPTClient:
    """Asynchronous client for the ChatGPT anonymous (no-login) API."""

    def __init__(
        self,
        access_token: Optional[str] = None,
        base_url: str = ANON_BASE_URL,
        device_id: Optional[str] = None,
        timeout: float = 60.0,
        model: str = "auto",
        cookies: Optional[str] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.access_token = access_token
        self.device_id = device_id or str(uuid.uuid4())
        self.model = model
        self.build_id: Optional[str] = None
        self.sentinel_token: Optional[str] = None
        self.proof_of_work: Dict[str, Any] = {}
        self.turnstile_dx: Optional[str] = None
        self._config: Optional[list[Any]] = None
        self._initialized = False
        self._cookie_jar = cookies or ""

        self._client = httpx.AsyncClient(
            headers={
                **DEFAULT_HEADERS,
                "Origin": self.base_url,
                "Referer": f"{self.base_url}/",
            },
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
            transport=transport,
        )

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------

    async def __aenter__(self) -> ChatGPTClient:
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.close()

    async def close(self) -> None:
        """Close the underlying HTTP session."""
        await self._client.aclose()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _abs(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _prefix(self) -> str:
        return "/backend-api" if self.access_token else "/backend-anon"

    def _cookie_header(self) -> Optional[str]:
        if not self._cookie_jar:
            return None
        return self._cookie_jar

    def _absorb_cookies(self, response: httpx.Response) -> None:
        """Merge Set-Cookie values into the internal cookie jar."""
        jar: Dict[str, str] = {}
        for part in (self._cookie_jar or "").split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                k = k.strip()
                if k:
                    jar[k] = v.strip()
        for raw in response.headers.get_list("set-cookie"):
            first = raw.split(";", 1)[0]
            if "=" in first:
                k, v = first.split("=", 1)
                k = k.strip()
                if k:
                    jar[k] = v.strip()
        self._cookie_jar = "; ".join(f"{k}={v}" for k, v in jar.items())

    def _request_headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers: Dict[str, str] = {
            "accept": "application/json, text/event-stream",
            "accept-language": "en-US,en;q=0.9",
            "oai-device-id": self.device_id,
        }
        if self.build_id:
            headers["oai-client-version"] = self.build_id
        if self.access_token:
            headers["authorization"] = f"Bearer {self.access_token}"
        cookie = self._cookie_header()
        if cookie:
            headers["cookie"] = cookie
        if extra:
            headers.update(extra)
        return headers

    # ------------------------------------------------------------------
    # step 1 — session bootstrap
    # ------------------------------------------------------------------

    async def init(self) -> str:
        """Fetch the landing page to obtain ``buildId`` and the ``oai-did`` cookie."""
        resp = await self._client.get(
            self._abs("/"),
            headers=self._request_headers({"accept": "text/html"}),
        )
        resp.raise_for_status()
        self._absorb_cookies(resp)

        html = resp.text
        m = re.search(r'data-build="([^"]+)"', html)
        if m:
            self.build_id = m.group(1)

        # oai-did must come from the absorbed cookie jar (last Set-Cookie wins):
        # the HTML body also contains the literal "oai-did=" inside inlined JS.
        cm = re.search(r"(?:^|;\s*)oai-did=([^;]+)", self._cookie_jar)
        if cm:
            self.device_id = cm.group(1)

        self._initialized = True
        return self.build_id or ""

    # ------------------------------------------------------------------
    # step 2 — sentinel chat requirements
    # ------------------------------------------------------------------

    async def get_chat_requirements(self) -> Dict[str, Any]:
        """Fetch the sentinel token and proof-of-work challenge."""
        config = build_config(build_id=self.build_id or "", device_id=self.device_id)
        p_value = encode_config(config, PREFIX_VM)

        resp = await self._client.post(
            self._abs(f"{self._prefix()}/sentinel/chat-requirements"),
            content=json.dumps({"p": p_value}).encode("utf-8"),
            headers=self._request_headers({"content-type": "application/json"}),
        )
        resp.raise_for_status()
        self._absorb_cookies(resp)
        try:
            data = resp.json()
        except ValueError as exc:
            raise RuntimeError(
                f"Sentinel returned non-JSON ({resp.headers.get('content-type', 'unknown')})"
            ) from exc
        if not isinstance(data, dict):
            raise RuntimeError(f"Unexpected sentinel response: {type(data).__name__}")

        self.sentinel_token = data.get("token") if isinstance(data.get("token"), str) else None
        pow_obj = data.get("proofofwork")
        self.proof_of_work = pow_obj if isinstance(pow_obj, dict) else {}
        turnstile = data.get("turnstile")
        self.turnstile_dx = turnstile.get("dx") if isinstance(turnstile, dict) else None
        self._config = config
        return data

    # ------------------------------------------------------------------
    # step 3 — conduit token
    # ------------------------------------------------------------------

    async def get_conduit_token(self, conversation_id: Optional[str] = None) -> str:
        """Request a conduit token for the conversation request."""
        body: Dict[str, Any] = {
            "action": "next",
            "fork_from_shared_post": False,
            "parent_message_id": "client-created-root",
            "model": self.model,
            "timezone_offset_min": time.timezone // 60,
            "history_and_training_disabled": True,
            "conversation_mode": {"kind": "primary_assistant"},
            "system_hints": [],
            "supports_buffering": True,
            "supported_encodings": ["v1"],
        }
        if conversation_id:
            body["conversation_id"] = conversation_id

        resp = await self._client.post(
            self._abs(f"{self._prefix()}/f/conversation/prepare"),
            content=json.dumps(body).encode("utf-8"),
            headers=self._request_headers({"content-type": "application/json"}),
        )
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError as exc:
            raise RuntimeError(
                f"Conduit returned non-JSON ({resp.headers.get('content-type', 'unknown')})"
            ) from exc
        conduit_token = data.get("conduit_token") if isinstance(data, dict) else None
        if not isinstance(data, dict) or data.get("status") != "ok" or not isinstance(conduit_token, str) or not conduit_token:
            raise RuntimeError(f"Conduit token failed: {data}")
        return conduit_token

    # ------------------------------------------------------------------
    # step 4/5 — conversation
    # ------------------------------------------------------------------

    def _conversation_body(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        parent_message_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        msg = {
            "id": str(uuid.uuid4()),
            "author": {"role": "user"},
            "create_time": round(time.time()),
            "content": {"content_type": "text", "parts": [message]},
            "metadata": {
                "selected_github_repos": [],
                "selected_all_github_repos": False,
                "serialization_metadata": {"custom_symbol_offsets": []},
            },
        }
        body: Dict[str, Any] = {
            "action": "next",
            "messages": [msg],
            "parent_message_id": parent_message_id or "client-created-root",
            "model": self.model,
            "timezone_offset_min": time.timezone // 60,
            "history_and_training_disabled": True,
            "conversation_mode": {"kind": "primary_assistant"},
            "enable_message_followups": True,
            "system_hints": [],
            "supports_buffering": True,
            "supported_encodings": ["v1"],
            "client_contextual_info": {
                "is_dark_mode": True,
                "time_since_loaded": 3,
                "page_height": 1219,
                "page_width": 3440,
                "pixel_ratio": 1,
                "screen_height": 1440,
                "screen_width": 3440,
            },
        }
        if conversation_id:
            body["conversation_id"] = conversation_id
        return body

    async def stream_ask(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        parent_message_id: Optional[str] = None,
    ) -> AsyncIterator[StreamDelta]:
        """Send a message and stream the reply as SSE deltas."""
        if not isinstance(message, str) or not message.strip():
            raise ValueError("message must be a non-empty string")

        if not self._initialized:
            await self.init()

        await self.get_chat_requirements()
        conduit = await self.get_conduit_token(conversation_id=conversation_id)

        config = list(
            self._config
            if self._config is not None
            else build_config(build_id=self.build_id or "", device_id=self.device_id)
        )
        config[3] = random.random()
        config[9] = round(random.random() * 600) + 1400

        proof: Optional[str] = None
        if self.proof_of_work.get("required") is True:
            seed = self.proof_of_work.get("seed")
            difficulty = self.proof_of_work.get("difficulty")
            if not seed or not difficulty:
                raise RuntimeError("Proof-of-work requirements missing from sentinel response")
            proof = solve_pow(seed, difficulty, config)
            if not proof:
                raise RuntimeError("Proof-of-work solve failed")

        t1 = round(random.random() * 3000) + 6000
        t2 = t1 + round(random.random() * 1200)

        extra_headers = {
            "content-type": "application/json",
            "oai-echo-logs": f"0,{t1},1,{t2}",
            "openai-sentinel-chat-requirements-token": self.sentinel_token or "",
            "x-conduit-token": conduit,
        }
        if proof:
            extra_headers["openai-sentinel-proof-token"] = proof
        headers = self._request_headers(extra_headers)

        body = self._conversation_body(
            message,
            conversation_id=conversation_id,
            parent_message_id=parent_message_id,
        )

        buffer = ""
        pending_cr = False
        async with self._client.stream(
            "POST",
            self._abs(f"{self._prefix()}/f/conversation"),
            content=json.dumps(body).encode("utf-8"),
            headers=headers,
        ) as response:
            response.raise_for_status()
            ctype = response.headers.get("content-type", "")
            if ctype and "text/html" in ctype.lower():
                raise RuntimeError(f"Conversation returned HTML ({ctype}) instead of SSE")
            last_conv_id: Optional[str] = conversation_id
            last_msg_id: Optional[str] = None
            async for chunk in response.aiter_text():
                if pending_cr:
                    chunk = "\r" + chunk
                    pending_cr = False
                if chunk.endswith("\r"):
                    pending_cr = True
                    chunk = chunk[:-1]
                buffer += chunk.replace("\r\n", "\n").replace("\r", "\n")
                while "\n\n" in buffer:
                    block, buffer = buffer.split("\n\n", 1)
                    events = parse_sse_payload(block)
                    if not events:
                        continue
                    text, conv_id, msg_id = extract_text(events, strip=False)
                    if conv_id:
                        last_conv_id = conv_id
                    if msg_id:
                        last_msg_id = msg_id
                    if text:
                        yield StreamDelta(
                            text=text,
                            message_id=last_msg_id,
                            parent_message_id=parent_message_id,
                            conversation_id=last_conv_id,
                        )
            if pending_cr:
                buffer += "\n"
            if buffer.strip():
                events = parse_sse_payload(buffer)
                if events:
                    text, conv_id, msg_id = extract_text(events, strip=False)
                    if conv_id:
                        last_conv_id = conv_id
                    if msg_id:
                        last_msg_id = msg_id
                    if text:
                        yield StreamDelta(
                            text=text,
                            message_id=last_msg_id,
                            parent_message_id=parent_message_id,
                            conversation_id=last_conv_id,
                        )

    async def ask(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        parent_message_id: Optional[str] = None,
    ) -> ChatResult:
        """Send a message and return the full reply."""
        full = ""
        conv_id: Optional[str] = conversation_id
        msg_id: Optional[str] = None

        async for delta in self.stream_ask(
            message,
            conversation_id=conversation_id,
            parent_message_id=parent_message_id,
        ):
            full += delta.text
            if delta.conversation_id:
                conv_id = delta.conversation_id
            if delta.message_id:
                msg_id = delta.message_id

        return ChatResult(
            response_text=full.strip(),
            message_id=msg_id,
            conversation_id=conv_id,
            parent_message_id=parent_message_id,
            model=self.model,
        )


class ChatGPTSyncClient:
    """Synchronous wrapper around :class:`ChatGPTClient` with a persistent event loop."""

    def __init__(self, **kwargs: Any) -> None:
        self._loop = asyncio.new_event_loop()
        self._async = ChatGPTClient(**kwargs)

    def __enter__(self) -> ChatGPTSyncClient:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying session and event loop."""
        if not self._loop.is_closed():
            self._loop.run_until_complete(self._async.close())
            self._loop.close()

    def init(self) -> str:
        return self._loop.run_until_complete(self._async.init())

    def stream_ask(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        parent_message_id: Optional[str] = None,
    ) -> Iterator[StreamDelta]:
        """Send a message and yield streamed SSE deltas synchronously."""
        ait = self._async.stream_ask(
            message,
            conversation_id=conversation_id,
            parent_message_id=parent_message_id,
        ).__aiter__()
        try:
            while True:
                try:
                    yield self._loop.run_until_complete(ait.__anext__())
                except StopAsyncIteration:
                    break
        finally:
            if not self._loop.is_closed():
                self._loop.run_until_complete(ait.aclose())

    def ask(
        self,
        message: str,
        conversation_id: Optional[str] = None,
        parent_message_id: Optional[str] = None,
    ) -> ChatResult:
        """Send a message and return the full reply."""
        return self._loop.run_until_complete(
            self._async.ask(
                message,
                conversation_id=conversation_id,
                parent_message_id=parent_message_id,
            )
        )
