import json
import logging
from datetime import datetime, timezone
from uuid import UUID


logger = logging.getLogger("foundry.mcp.audit")


def configure_audit_logging() -> None:
    if not logger.handlers:
        handler = logging.StreamHandler()  # stderr; stdout is used by MCP stdio.
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)

    logger.setLevel(logging.INFO)
    logger.propagate = False


def log_tool_event(
    *,
    call_id: UUID,
    tool: str,
    access_mode: str,
    outcome: str,
    duration_ms: float | None = None,
) -> None:
    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "call_id": str(call_id),
        "tool": tool,
        "access_mode": access_mode,
        "outcome": outcome,
    }

    if duration_ms is not None:
        event["duration_ms"] = round(duration_ms, 3)

    logger.info("%s", json.dumps(event, ensure_ascii=True))