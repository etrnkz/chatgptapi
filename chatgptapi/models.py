"""Data models for ChatGPT Android API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional


def _safe_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


@dataclass
class ChatRequirement:
    """Challenge requirements returned by /backend-api/sentinel/chat-requirements."""

    token: str
    turnstile_required: bool = False
    proof_of_work_required: bool = False
    proof_of_work_seed: Optional[str] = None
    proof_of_work_difficulty: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChatRequirement:
        pow_obj = data.get("proofofwork") if isinstance(data.get("proofofwork"), dict) else {}
        turnstile = data.get("turnstile") if isinstance(data.get("turnstile"), dict) else {}
        return cls(
            token=str(data.get("token") or ""),
            turnstile_required=bool(turnstile.get("required", False)),
            proof_of_work_required=bool(pow_obj.get("required", False)),
            proof_of_work_seed=pow_obj.get("seed") if isinstance(pow_obj.get("seed"), str) else None,
            proof_of_work_difficulty=pow_obj.get("difficulty") if isinstance(pow_obj.get("difficulty"), str) else None,
        )


@dataclass
class ModelVersion:
    """Model version intelligence preset."""

    slug: str
    intelligence_presets: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelVersion:
        raw_presets = data.get("intelligence_presets")
        return cls(
            slug=str(data.get("slug") or ""),
            intelligence_presets=[str(p) for p in raw_presets] if isinstance(raw_presets, list) else [],
        )


@dataclass
class ModelCatalogResponse:
    """Catalog of available models."""

    default_model_slug: Optional[str] = None
    models: List[ModelVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelCatalogResponse:
        models_data = data.get("models")
        raw_default = data.get("default_model_slug")
        return cls(
            default_model_slug=str(raw_default) if raw_default is not None else None,
            models=[ModelVersion.from_dict(m) for m in models_data if isinstance(m, dict)]
            if isinstance(models_data, list)
            else [],
        )


@dataclass
class MessagePart:
    """A content part in a message."""

    content_type: str = "text"
    parts: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MessagePart:
        raw_parts = data.get("parts")
        return cls(
            content_type=str(data.get("content_type") or "text"),
            parts=list(raw_parts) if isinstance(raw_parts, list) else [],
        )

    def text_content(self) -> str:
        return "\n".join(p for p in self.parts if isinstance(p, str))


@dataclass
class Message:
    """A chat message."""

    id: Optional[str] = None
    role: str = "user"
    content: List[MessagePart] = field(default_factory=list)
    create_time: Optional[str] = None
    parent_message_id: Optional[str] = None
    author_role: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        raw_content = data.get("content")
        parts_data = raw_content if isinstance(raw_content, dict) else {}
        raw_parts = parts_data.get("parts")
        parts_list = raw_parts if isinstance(raw_parts, list) else []
        parts = [MessagePart(content_type=str(parts_data.get("content_type") or "text"), parts=parts_list)]

        author_raw = data.get("author")
        author_role = (
            author_raw.get("role")
            if isinstance(author_raw, dict)
            else (author_raw if isinstance(author_raw, str) else data.get("role"))
        )

        return cls(
            id=str(data["id"]) if data.get("id") is not None else None,
            role=str(data.get("role") or "user"),
            content=parts,
            create_time=str(data["create_time"]) if data.get("create_time") is not None else None,
            parent_message_id=str(data["parent_message_id"]) if data.get("parent_message_id") is not None else None,
            author_role=str(author_role) if author_role is not None else None,
        )

    def text_content(self) -> str:
        return "\n".join(part.text_content() for part in self.content)


@dataclass
class Conversation:
    """A chat conversation."""

    id: Optional[str] = None
    title: str = ""
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    current_node: Optional[str] = None
    messages: List[Message] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Conversation:
        mapping = data.get("mapping") or {}
        messages: List[Message] = []

        if isinstance(mapping, dict):
            for node_id, node_data in mapping.items():
                if isinstance(node_data, dict):
                    msg_data = node_data.get("message")
                    if isinstance(msg_data, dict) and msg_data:
                        messages.append(Message.from_dict(msg_data))

        return cls(
            id=str(data["id"]) if data.get("id") is not None else None,
            title=str(data.get("title") or ""),
            create_time=str(data["create_time"]) if data.get("create_time") is not None else None,
            update_time=str(data["update_time"]) if data.get("update_time") is not None else None,
            current_node=str(data["current_node"]) if data.get("current_node") is not None else None,
            messages=messages,
        )


@dataclass
class ConversationsListResponse:
    """Paginated list of conversations."""

    items: List[Conversation] = field(default_factory=list)
    offset: int = 0
    limit: int = 28
    total: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ConversationsListResponse:
        items_data = data.get("items")
        return cls(
            items=[Conversation.from_dict(item) for item in items_data if isinstance(item, dict)]
            if isinstance(items_data, list)
            else [],
            offset=_safe_int(data.get("offset"), 0) or 0,
            limit=_safe_int(data.get("limit"), 28) if data.get("limit") is not None else 28,
            total=_safe_int(data.get("total"), None),
        )


@dataclass
class StreamEvent:
    """A server-sent event from the conversation stream."""

    event: str
    data: dict[str, Any]

    @classmethod
    def from_raw(cls, raw: str) -> Optional[StreamEvent]:
        event_line = ""
        data_lines: List[str] = []

        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("event:"):
                event_line = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:"):].strip())

        if not data_lines:
            return None

        joined = "\n".join(data_lines)
        if joined.strip() == "[DONE]":
            return None

        try:
            import json
            parsed = json.loads(joined)
            data = parsed if isinstance(parsed, dict) else {"value": parsed}
        except (ValueError, TypeError):
            data = {"raw": joined}

        return cls(event=event_line, data=data)


@dataclass
class StreamDelta:
    """A text delta chunk from the streaming conversation."""

    text: str
    message_id: Optional[str] = None
    parent_message_id: Optional[str] = None
    conversation_id: Optional[str] = None
    is_final: bool = False

    @classmethod
    def from_event(cls, event: StreamEvent) -> Optional[StreamDelta]:
        data = event.data if isinstance(event.data, dict) else {}

        if event.event == "message":
            raw_msg = data.get("message")
            msg = raw_msg if isinstance(raw_msg, dict) else {}
            raw_content = msg.get("content")
            content = raw_content if isinstance(raw_content, dict) else {}
            raw_parts = content.get("parts")
            parts = raw_parts if isinstance(raw_parts, list) else []

            text = ""
            if parts:
                if isinstance(parts[0], str):
                    text = parts[0]
                elif isinstance(parts[0], dict) and isinstance(parts[0].get("text"), str):
                    text = parts[0]["text"]

            if not text:
                delta_val = data.get("delta")
                content_obj = data.get("content") if isinstance(data.get("content"), dict) else {}
                content_text = content_obj.get("text")
                if isinstance(delta_val, str):
                    text = delta_val
                elif isinstance(content_text, str):
                    text = content_text

            if text:
                return cls(
                    text=text,
                    message_id=str(msg["id"]) if msg.get("id") is not None else None,
                    parent_message_id=str(msg["parent_message_id"]) if msg.get("parent_message_id") is not None else None,
                    conversation_id=str(data["conversation_id"]) if data.get("conversation_id") is not None else None,
                    is_final=False,
                )

        elif event.event == "done":
            return cls(
                text="",
                conversation_id=str(data["conversation_id"]) if data.get("conversation_id") is not None else None,
                is_final=True,
            )

        return None


@dataclass
class ChatResult:
    """Result of a chat message send."""

    response_text: str
    message_id: Optional[str] = None
    conversation_id: Optional[str] = None
    parent_message_id: Optional[str] = None
    model: Optional[str] = None
    create_time: Optional[str] = None
