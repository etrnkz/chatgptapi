"""SSE parsing for the ChatGPT conversation stream."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple


def _parts_text(parts: Any) -> str:
    if not isinstance(parts, list):
        return ""
    return "".join(p for p in parts if isinstance(p, str))


def parse_sse_payload(raw: str) -> List[Dict[str, Any]]:
    """Parse a raw SSE buffer into a list of decoded data payloads."""
    events: List[Dict[str, Any]] = []
    for block in raw.split("\n\n"):
        data_lines = [ln[5:].strip() for ln in block.split("\n") if ln.startswith("data:")]
        if not data_lines:
            continue
        joined = "\n".join(data_lines)
        if joined.strip() == "[DONE]":
            continue
        try:
            payload = json.loads(joined)
        except Exception:
            continue
        if isinstance(payload, dict):
            events.append(payload)
    return events


def extract_text(
    events: List[Dict[str, Any]],
    strip: bool = True,
) -> Tuple[str, Optional[str], Optional[str]]:
    """
    Extract the assistant reply text plus conversation/message ids from SSE events.

    Handles three encodings seen in the wild:
      1. buffered  - ``{"v": {"message": {"author": {"role": "assistant"},
                       "content": {"parts": ["text"]}}}}``
      2. streaming - ``{"o": "append", "p": "/message/content/parts/0", "v": "chunk"}``
      3. patch     - ``{"o": "patch", "v": [{...ops...}]}``
    """
    text_parts: List[str] = []
    conversation_id: Optional[str] = None
    message_id: Optional[str] = None
    done = False

    for d in events:
        if isinstance(d.get("conversation_id"), str):
            conversation_id = d["conversation_id"]

        if d.get("type") == "resume_conversation_token" and isinstance(d.get("conversation_id"), str):
            conversation_id = d["conversation_id"]

        # 1. buffered assistant message
        v = d.get("v")
        if isinstance(v, dict):
            if isinstance(v.get("conversation_id"), str):
                conversation_id = v["conversation_id"]
            msg = v.get("message")
            if isinstance(msg, dict):
                if msg.get("id"):
                    message_id = msg["id"]
                if (msg.get("author") or {}).get("role") == "assistant" and not d.get("o") and not d.get("p"):
                    chunk = _parts_text((msg.get("content") or {}).get("parts"))
                    if chunk:
                        text_parts.append(chunk)
                        done = True
                        continue

        # 2. streaming append
        if d.get("o") == "append" and d.get("p") == "/message/content/parts/0" and isinstance(d.get("v"), str):
            text_parts.append(d["v"])

        # 3. patch ops
        if d.get("o") == "patch" and isinstance(d.get("v"), list):
            for op in d["v"]:
                if not isinstance(op, dict):
                    continue
                if op.get("p") == "/message/content/parts/0" and op.get("o") == "append" and isinstance(op.get("v"), str):
                    text_parts.append(op["v"])
                elif op.get("p") == "/message/status" and op.get("v") == "finished_successfully":
                    done = True

        # status replace
        if d.get("o") == "replace" and d.get("p") == "/message/status" and d.get("v") == "finished_successfully":
            done = True

        if isinstance(d.get("v"), str) and d["v"] and not d.get("o") and not d.get("type"):
            text_parts.append(d["v"])

    text = "".join(text_parts)
    return (text.strip() if strip else text), conversation_id, message_id
