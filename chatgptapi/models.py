"""Data models for ChatGPT Android API."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional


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
        return cls(
            slug=str(data.get("slug") or ""),
            intelligence_presets=[str(p) for p in (data.get("intelligence_presets") or [])],
        )


@dataclass
class ModelCatalogResponse:
    """Catalog of available models."""

    default_model_slug: Optional[str] = None
    models: List[ModelVersion] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelCatalogResponse:
        models_data = data.get("models") or []
        return cls(
            default_model_slug=str(data.get("default_model_slug") or ""),
            models=[ModelVersion.from_dict(m) for m in models_data if isinstance(m, dict)],
        )


@dataclass
class MessagePart:
    """A content part in a message."""

    content_type: str = "text"
    parts: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MessagePart:
        return cls(
            content_type=str(data.get("content_type") or "text"),
            parts=list(data.get("parts") or []),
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
        parts_data = data.get("content", {}) or {}
        parts_list = parts_data.get("parts") or []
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
                    msg_data = node_data.get("message") or {}
                    if msg_data:
                        messages.append(Message.from_dict(msg_data))

        return cls(
            id=str(data.get("id") or ""),
            title=str(data.get("title") or ""),
            create_time=str(data.get("create_time") or ""),
            update_time=str(data.get("update_time") or ""),
            current_node=str(data.get("current_node") or ""),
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
        items_data = data.get("items") or []
        raw_limit = data.get("limit")
        raw_total = data.get("total")
        return cls(
            items=[Conversation.from_dict(item) for item in items_data if isinstance(item, dict)],
            offset=int(data.get("offset") or 0),
            limit=28 if raw_limit is None else int(raw_limit),
            total=int(raw_total) if raw_total is not None else None,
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

        try:
            import json
            parsed = json.loads("\n".join(data_lines))
            data = parsed if isinstance(parsed, dict) else {"value": parsed}
        except (ValueError, TypeError):
            data = {"raw": "\n".join(data_lines)}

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
        data = event.data

        if event.event == "message":
            msg = data.get("message") or {}
            content = msg.get("content") or {}
            parts = content.get("parts") or []

            text = ""
            if parts:
                if isinstance(parts[0], str):
                    text = parts[0]
                elif isinstance(parts[0], dict):
                    text = str(parts[0].get("text") or "")

            if not text:
                content_obj = data.get("content") if isinstance(data.get("content"), dict) else {}
                text = str(data.get("delta") or content_obj.get("text") or "")

            if text:
                return cls(
                    text=text,
                    message_id=str(msg.get("id") or ""),
                    parent_message_id=str(msg.get("parent_message_id") or ""),
                    conversation_id=str(data.get("conversation_id") or ""),
                    is_final=False,
                )

        elif event.event == "done":
            return cls(
                text="",
                conversation_id=str(data.get("conversation_id") or ""),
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
