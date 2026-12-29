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
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    for block in normalized.split("\n\n"):
        data_lines = [ln[5:].strip() for ln in block.split("\n") if ln.startswith("data:")]
        if not data_lines:
            continue
        joined = "\n".join(data_lines)
        if joined.strip() == "[DONE]":
            continue
        try:
            payload = json.loads(joined)
        except (ValueError, TypeError):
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

    for d in events:
        if not isinstance(d, dict):
            continue
        if isinstance(d.get("conversation_id"), str):
            conversation_id = d["conversation_id"]

        # 1. buffered assistant message
        v = d.get("v")
        if isinstance(v, dict):
            if isinstance(v.get("conversation_id"), str):
                conversation_id = v["conversation_id"]
            msg = v.get("message")
            if isinstance(msg, dict):
                if isinstance(msg.get("id"), str):
                    message_id = msg["id"]
                author = msg.get("author")
                content = msg.get("content")
                role = author.get("role") if isinstance(author, dict) else None
                parts = content.get("parts") if isinstance(content, dict) else None
                if role == "assistant" and not d.get("o") and not d.get("p"):
                    chunk = _parts_text(parts)
                    if chunk:
                        text_parts.append(chunk)
                        continue

        # 2. streaming append
        if d.get("o") == "append" and d.get("p") == "/message/content/parts/0" and isinstance(v, str):
            text_parts.append(v)

        # 3. patch ops
        if d.get("o") == "patch" and isinstance(v, list):
            for op in v:
                if (
                    isinstance(op, dict)
                    and op.get("p") == "/message/content/parts/0"
                    and op.get("o") == "append"
                    and isinstance(op.get("v"), str)
                ):
                    text_parts.append(op["v"])

        if isinstance(v, str) and v and not d.get("o") and not d.get("type"):
            text_parts.append(v)

    text = "".join(text_parts)
    return (text.strip() if strip else text), conversation_id, message_id
