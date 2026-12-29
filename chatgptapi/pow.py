"""Sentinel Proof-of-Work solver (FNV-1a based) for ChatGPT.

The challenge returned by ``/backend-anon/sentinel/chat-requirements`` is::

    {"proofofwork": {"required": true, "seed": "0.3656...", "difficulty": "072467"}}

To solve it, a sentinel "config" array is mutated (nonce + elapsed time), encoded
as base64 JSON, and hashed with FNV-1a. The hash prefix must compare
lexicographically *less than or equal to* the difficulty string.
"""

from __future__ import annotations

import base64
import json
import random
import re
import time
import uuid
from typing import Any, List, Optional

# Prefix used for the "proof of work" payload (as opposed to the "vm" payload).
PREFIX_POW = "gAAAAAB"
# Prefix used for the raw sentinel config payload.
PREFIX_VM = "gAAAAAC"

_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)


def fnv1a(text: str) -> str:
    """FNV-1a 32-bit hash with finalization mix, returned as 8 hex chars."""
    h = 0x811C9DC5
    for ch in text:
        h = (h ^ ord(ch)) & 0xFFFFFFFF
        h = (h * 0x01000193) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return format(h, "08x")


def build_config(
    build_id: str = "",
    device_id: str = "",
    user_agent: str = _UA,
    nonce: Optional[float] = None,
) -> List[Any]:
    """Build the 18-element sentinel config array used by the client."""
    now = time.time()
    lt = time.localtime(now)
    date_str = f"{_DAYS[lt.tm_wday]} {_MONTHS[lt.tm_mon]} {lt.tm_mday:02d} {lt.tm_year}"
    return [
        4880,
        date_str,  # locale-independent JS toDateString()
        4294705152,
        nonce if nonce is not None else random.random(),
        user_agent,
        None,
        build_id or "",
        "en-US",
        "en-US,en",
        random.random(),
        "webkitGetUserMedia",
        "location",
        "window",
        800 + random.random() * 600,
        device_id or str(uuid.uuid4()),
        "",
        20,
        int(now * 1000),
    ]


def encode_config(config: List[Any], prefix: str = PREFIX_VM) -> str:
    """Encode the config array the way the JS client does."""
    raw = json.dumps(config, separators=(",", ":"), ensure_ascii=False)
    return prefix + base64.b64encode(raw.encode("utf-8")).decode("ascii")


def solve_pow(
    seed: str,
    difficulty: str,
    config: List[Any],
    max_attempts: int = 500_000,
) -> Optional[str]:
    """
    Solve the sentinel proof-of-work challenge.

    Returns the proof token (``gAAAAAB<base64>~S``) or ``None`` on failure.
    """
    if not isinstance(seed, str):
        raise ValueError(f"Invalid seed: expected str, got {type(seed).__name__}")
    if not isinstance(difficulty, str) or not re.fullmatch(r"[0-9a-f]{1,8}", difficulty):
        raise ValueError(f"Invalid difficulty: {difficulty!r}")
    if not isinstance(config, (list, tuple)) or len(config) < 10:
        raise ValueError("config must be a list or tuple with at least 10 elements")

    t0 = time.time()
    working = list(config)

    for nonce in range(max_attempts):
        working[3] = nonce
        working[9] = round((time.time() - t0) * 1000)
        encoded = base64.b64encode(
            json.dumps(working, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).decode("ascii")
        digest = fnv1a(seed + encoded)
        if digest[: len(difficulty)] <= difficulty:
            return PREFIX_POW + encoded + "~S"

    return None
