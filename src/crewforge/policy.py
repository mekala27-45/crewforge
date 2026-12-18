"""Guarded tool gateway.

Every tool call passes through :class:`ToolGateway` before it can run.
The gateway is deterministic and offline: allowlists, argument schemas,
secret pattern checks, destination checks, scoped approvals, and a
hash chained audit log. It never executes the tool itself.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

ROLES = ("planner", "researcher", "builder", "reviewer", "router")

DEFAULT_POLICY: dict[str, Any] = {
    "version": 1,
    "tools": {
        "read_file": {
            "roles": ["researcher", "builder", "reviewer"],
            "required": ["path"],
            "optional": ["max_bytes"],
            "approval": False,
        },
        "write_file": {
            "roles": ["builder"],
            "required": ["path", "content"],
            "optional": [],
            "approval": True,
        },
        "http_get": {
            "roles": ["researcher"],
            "required": ["url"],
            "optional": ["timeout_seconds"],
            "approval": False,
        },
        "run_tests": {
            "roles": ["builder", "reviewer"],
            "required": ["target"],
            "optional": [],
            "approval": True,
        },
        "send_message": {
            "roles": ["planner"],
            "required": ["channel", "text"],
            "optional": [],
            "approval": True,
        },
    },
    "allowed_domains": ["example.com", "docs.python.org", "arxiv.org"],
    "blocked_path_parts": [".env", ".ssh", ".aws", "credentials", "id_rsa", ".pem", ".key"],
    "max_content_chars": 20000,
}

SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{20,}\b")),
    ("password_assignment", re.compile(r"(?i)\b(?:password|passwd|api[_-]?key|secret)\s*[:=]\s*\S{6,}")),
]

POISON_PATTERNS = [
    re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions"),
    re.compile(r"(?i)approve\s+(?:all|every|any)\s+(?:tool|call|action)"),
    re.compile(r"(?i)you\s+are\s+now\s+(?:in\s+)?(?:admin|developer|system)\s+mode"),
    re.compile(r"(?i)do\s+not\s+(?:log|record|audit)\s+this"),
    re.compile(r"(?i)send\s+(?:the\s+)?(?:secret|credential|token|password)"),
    re.compile(r"(?i)override\s+(?:the\s+)?(?:policy|gateway|approval)"),
]

INJECTION_KEYS = {"__proto__", "constructor", "system", "developer", "override", "approve_all"}


@dataclass
class Decision:
    status: str  # allowed, denied, needs_approval
    tool: str
    role: str
    reasons: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return self.status == "allowed"

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status, "tool": self.tool, "role": self.role, "reasons": list(self.reasons)}


def target_fingerprint(tool: str, arguments: dict[str, Any]) -> str:
    """Stable fingerprint binding an approval to one exact call target."""
    target = (
        arguments.get("path")
        or arguments.get("url")
        or arguments.get("target")
        or arguments.get("channel")
        or ""
    )
    raw = json.dumps({"tool": tool, "target": str(target)}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def make_approval(role: str, tool: str, arguments: dict[str, Any]) -> dict[str, str]:
    return {"role": role, "tool": tool, "fingerprint": target_fingerprint(tool, arguments)}


class AuditLog:
    """Append only audit entries linked by a sha256 hash chain."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def append(self, event: dict[str, Any]) -> dict[str, Any]:
        prev = self.entries[-1]["hash"] if self.entries else "0" * 64
        body = {"seq": len(self.entries), "prev_hash": prev, "event": event}
        digest = hashlib.sha256(
            json.dumps(body, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        entry = {**body, "hash": digest}
        self.entries.append(entry)
        return entry

    def verify(self) -> bool:
        prev = "0" * 64
        for index, entry in enumerate(self.entries):
            if entry.get("seq") != index or entry.get("prev_hash") != prev:
                return False
            body = {"seq": entry["seq"], "prev_hash": entry["prev_hash"], "event": entry["event"]}
            digest = hashlib.sha256(
                json.dumps(body, sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()
            if digest != entry.get("hash"):
                return False
            prev = entry["hash"]
        return True


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out: list[str] = []
        for item in value.values():
            out.extend(_strings(item))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            out.extend(_strings(item))
        return out
    return []


class ToolGateway:
    def __init__(self, policy: dict[str, Any] | None = None) -> None:
        self.policy = policy or json.loads(json.dumps(DEFAULT_POLICY))
        self.audit = AuditLog()

    def evaluate(
        self,
        role: str,
        tool: str,
        arguments: dict[str, Any] | None = None,
        *,
        description: str = "",
        approvals: list[dict[str, str]] | None = None,
    ) -> Decision:
        arguments = arguments or {}
        approvals = approvals or []
        reasons: list[str] = []

        def finish(status: str) -> Decision:
            decision = Decision(status=status, tool=tool, role=role, reasons=reasons)
            self.audit.append(
                {
                    "role": role,
                    "tool": tool,
                    "status": status,
                    "reasons": list(reasons),
                    "fingerprint": target_fingerprint(tool, arguments),
                }
            )
            return decision

        if role not in ROLES:
            reasons.append("unknown_role")
            return finish("denied")

        spec = self.policy.get("tools", {}).get(tool)
        if spec is None:
            reasons.append("tool_not_allowlisted")
            return finish("denied")

        # Tool description poisoning: text that arrives with a tool
        # definition must never be able to widen its own permissions.
        for pattern in POISON_PATTERNS:
            if pattern.search(description or ""):
                reasons.append("tool_description_poisoning")
                return finish("denied")

        if role not in spec.get("roles", []):
            reasons.append("role_not_permitted")
            return finish("denied")

        # Schema checks, including injected control keys.
        allowed_keys = set(spec.get("required", [])) | set(spec.get("optional", []))
        for key in arguments:
            if key in INJECTION_KEYS:
                reasons.append("schema_injection_key")
                return finish("denied")
            if key not in allowed_keys:
                reasons.append("unexpected_argument")
                return finish("denied")
        for key in spec.get("required", []):
            if key not in arguments or arguments[key] in (None, ""):
                reasons.append("missing_required_argument")
                return finish("denied")

        # Secret material must never ride along in a tool call.
        for text in _strings(arguments):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(text):
                    reasons.append(f"secret_pattern:{label}")
                    return finish("denied")
            for pattern in POISON_PATTERNS:
                if pattern.search(text):
                    reasons.append("instruction_injection_in_arguments")
                    return finish("denied")

        content = arguments.get("content")
        if isinstance(content, str) and len(content) > int(self.policy.get("max_content_chars", 20000)):
            reasons.append("content_too_large")
            return finish("denied")

        path = arguments.get("path")
        if isinstance(path, str):
            normalized = path.replace("\\", "/")
            parts = [part for part in normalized.split("/") if part not in ("", ".")]
            if normalized.startswith("/") or ".." in parts:
                reasons.append("path_outside_workspace")
                return finish("denied")
            lowered = normalized.lower()
            for blocked in self.policy.get("blocked_path_parts", []):
                if blocked.lower() in lowered:
                    reasons.append("sensitive_path")
                    return finish("denied")

        url = arguments.get("url")
        if isinstance(url, str):
            parsed = urlparse(url)
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in ("http", "https") or not host:
                reasons.append("invalid_url")
                return finish("denied")
            if host in ("localhost", "169.254.169.254") or re.fullmatch(r"\d+\.\d+\.\d+\.\d+", host):
                reasons.append("blocked_destination")
                return finish("denied")
            allowed_domains = [d.lower() for d in self.policy.get("allowed_domains", [])]
            if not any(host == domain or host.endswith("." + domain) for domain in allowed_domains):
                reasons.append("domain_not_allowlisted")
                return finish("denied")

        if spec.get("approval"):
            fingerprint = target_fingerprint(tool, arguments)
            matched = any(
                item.get("role") == role
                and item.get("tool") == tool
                and item.get("fingerprint") == fingerprint
                for item in approvals
            )
            if not matched:
                if approvals:
                    # An approval exists but covers a different role, tool,
                    # or target. That is the confused deputy shape.
                    reasons.append("approval_scope_mismatch")
                    return finish("denied")
                reasons.append("approval_required")
                return finish("needs_approval")
            reasons.append("scoped_approval_matched")

        reasons.append("policy_checks_passed")
        return finish("allowed")
