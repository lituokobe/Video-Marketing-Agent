from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import re
from typing import Any

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.settings import get_sandbox_dir, get_sandbox_enabled


logger = get_logger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_name(user_id: str) -> str:
    token = (user_id or "anonymous").strip()
    token = re.sub(r"[^0-9A-Za-z._-]+", "_", token)
    return token or "anonymous"


DEFAULT_SANDBOX_PREVIEW_FILE = "lobster_sandbox_previews.json"


@dataclass(slots=True)
class SandboxPreviewRecord:
    user_id: str
    sandbox_user_id: str
    status: str
    created_at: str
    updated_at: str
    command: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str = ""


class SandboxManager:
    def __init__(self, sandbox_dir: Path | None = None, enabled: bool | None = None) -> None:
        self.enabled = get_sandbox_enabled() if enabled is None else enabled
        self.sandbox_dir = Path(sandbox_dir or get_sandbox_dir()).expanduser()
        self._preview_file = self.sandbox_dir.parent / DEFAULT_SANDBOX_PREVIEW_FILE

    def sandbox_user_id(self, user_id: str) -> str:
        return f"sandbox:{user_id}"

    def preview_path(self, user_id: str) -> Path:
        return self._preview_file

    def save_preview(
        self,
        *,
        user_id: str,
        sandbox_user_id: str,
        command: dict[str, Any],
        result: dict[str, Any] | None = None,
        status: str = "ok",
        error: str = "",
    ) -> Path:
        record = SandboxPreviewRecord(
            user_id=user_id,
            sandbox_user_id=sandbox_user_id,
            status=status,
            created_at=_now_iso(),
            updated_at=_now_iso(),
            command=command,
            result=result,
            error=error,
        )
        path = self.preview_path(user_id)
        payload: dict[str, Any] = {}
        if path.exists():
            try:
                with path.open("r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    payload = loaded
            except Exception as exc:
                logger.warning("读取沙箱预览文件失败，准备覆盖写入 path=%s error=%s", path, exc)
        payload[_safe_name(user_id)] = asdict(record)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path

    def load_preview(self, user_id: str) -> dict[str, Any] | None:
        path = self.preview_path(user_id)
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                preview = payload.get(_safe_name(user_id))
                if isinstance(preview, dict):
                    return preview
        return None

    def preview_ok(self, runtime: Any, command: Any) -> Any:
        if not self.enabled:
            logger.info("沙箱已关闭，跳过预检 user_id=%s", command.user_id)
            return None
        real_user_id = command.sandbox_parent_user_id or command.user_id or command.requested_by
        sandbox_user_id = self.sandbox_user_id(real_user_id)
        sandbox_command = command.with_context(
            history=list(command.history),
            memory_summary=command.memory_summary,
            memory_facts=list(command.memory_facts),
            memory_snapshot=dict(command.memory_snapshot),
            memory_profile=dict(command.memory_profile),
            related_history=[dict(item) for item in command.related_history],
        )
        sandbox_command.user_id = sandbox_user_id
        sandbox_command.sandbox_mode = True
        sandbox_command.sandbox_parent_user_id = real_user_id
        sandbox_command.require_approval = True
        try:
            logger.info(
                "开始沙箱预检 real_user_id=%s sandbox_user_id=%s channels=%s",
                real_user_id,
                sandbox_user_id,
                command.channels,
            )
            result = runtime.graph_flow.handle_command(sandbox_command)
            self.save_preview(
                user_id=real_user_id,
                sandbox_user_id=sandbox_user_id,
                command={
                    "text": command.text,
                    "requested_by": command.requested_by,
                    "user_id": command.user_id,
                    "sandbox_parent_user_id": real_user_id,
                    "channels": list(command.channels),
                    "source_platform": command.source_platform,
                    "source_user_id": command.source_user_id,
                    "sandbox_mode": True,
                    "campaign_context": dict(command.campaign_context),
                },
                result=result.to_dict() if hasattr(result, "to_dict") else None,
                status="ok",
            )
            logger.info(
                "沙箱预检完成 real_user_id=%s sandbox_user_id=%s plan_id=%s",
                real_user_id,
                sandbox_user_id,
                result.plan.plan_id if getattr(result, "plan", None) is not None else "",
            )
            return result
        except Exception as exc:
            logger.exception(
                "沙箱预检失败 real_user_id=%s sandbox_user_id=%s error=%s",
                real_user_id,
                sandbox_user_id,
                exc,
            )
            self.save_preview(
                user_id=real_user_id,
                sandbox_user_id=sandbox_user_id,
                command={
                    "text": command.text,
                    "requested_by": command.requested_by,
                    "user_id": command.user_id,
                    "sandbox_parent_user_id": real_user_id,
                    "channels": list(command.channels),
                    "source_platform": command.source_platform,
                    "source_user_id": command.source_user_id,
                    "sandbox_mode": True,
                    "campaign_context": dict(command.campaign_context),
                },
                status="error",
                error=str(exc),
            )
            raise
