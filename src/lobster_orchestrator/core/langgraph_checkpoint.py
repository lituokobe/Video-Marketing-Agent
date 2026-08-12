from __future__ import annotations

import base64
import json
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from pathlib import Path
from threading import RLock
from types import TracebackType
from typing import Any, AsyncIterator, Iterator, Sequence

from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    RunnableConfig,
    WRITES_IDX_MAP,
    get_checkpoint_id,
    get_checkpoint_metadata,
)

from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.settings import get_checkpoint_path


logger = get_logger(__name__)


class JsonFileCheckpointSaver(BaseCheckpointSaver[str], AbstractContextManager, AbstractAsyncContextManager):
    """A tiny persistent LangGraph checkpoint saver backed by a JSON file."""

    def __init__(self, *, path: str | Path | None = None, serde: Any | None = None) -> None:
        super().__init__(serde=serde)
        self.path = Path(path or get_checkpoint_path()).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._state = self._load_state()

    def __enter__(self) -> "JsonFileCheckpointSaver":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        return None

    async def __aenter__(self) -> "JsonFileCheckpointSaver":
        return self

    async def __aexit__(
        self,
        __exc_type: type[BaseException] | None,
        __exc_value: BaseException | None,
        __traceback: TracebackType | None,
    ) -> bool | None:
        return None

    def _empty_state(self) -> dict[str, Any]:
        return {"storage": {}, "writes": {}}

    def _load_state(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty_state()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except Exception as exc:
            logger.warning("读取 LangGraph checkpoint 失败，使用空状态 path=%s error=%s", self.path, exc)
            return self._empty_state()
        if not isinstance(payload, dict):
            return self._empty_state()
        payload.setdefault("storage", {})
        payload.setdefault("writes", {})
        return payload

    def _flush_locked(self) -> None:
        payload = {
            "storage": self._state.get("storage", {}),
            "writes": self._state.get("writes", {}),
        }
        temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        temp_path.replace(self.path)

    def _encode_typed(self, value: Any) -> dict[str, str]:
        type_name, data = self.serde.dumps_typed(value)
        return {"type": type_name, "data": base64.b64encode(data).decode("ascii")}

    def _decode_typed(self, payload: dict[str, Any]) -> Any:
        raw_type = str(payload.get("type", ""))
        raw_data = base64.b64decode(str(payload.get("data", "")))
        return self.serde.loads_typed((raw_type, raw_data))

    def _storage_bucket(self, thread_id: str, checkpoint_ns: str) -> dict[str, Any]:
        storage = self._state.setdefault("storage", {})
        thread_bucket = storage.setdefault(thread_id, {})
        return thread_bucket.setdefault(checkpoint_ns, {})

    def _writes_bucket(self, thread_id: str, checkpoint_ns: str, checkpoint_id: str) -> dict[str, Any]:
        writes = self._state.setdefault("writes", {})
        thread_bucket = writes.setdefault(thread_id, {})
        ns_bucket = thread_bucket.setdefault(checkpoint_ns, {})
        return ns_bucket.setdefault(checkpoint_id, {})

    def _load_writes(self, thread_id: str, checkpoint_ns: str, checkpoint_id: str) -> list[tuple[str, str, Any]]:
        writes_bucket = (
            self._state.get("writes", {})
            .get(thread_id, {})
            .get(checkpoint_ns, {})
            .get(checkpoint_id, {})
        )
        pending: list[tuple[str, str, Any]] = []
        for item in sorted(writes_bucket.values(), key=lambda row: (row.get("task_id", ""), row.get("index", 0))):
            pending.append((str(item.get("task_id", "")), str(item.get("channel", "")), self._decode_typed(item["value"])))
        return pending

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id: str = config["configurable"]["thread_id"]
        checkpoint_ns: str = config["configurable"].get("checkpoint_ns", "")
        storage_bucket = self._state.get("storage", {}).get(thread_id, {}).get(checkpoint_ns, {})
        if not storage_bucket:
            return None

        checkpoint_id = get_checkpoint_id(config)
        if checkpoint_id is None:
            checkpoint_id = max(storage_bucket.keys())
        saved = storage_bucket.get(checkpoint_id)
        if saved is None:
            return None

        checkpoint = self._decode_typed(saved["checkpoint"])
        metadata = self._decode_typed(saved["metadata"])
        parent_checkpoint_id = saved.get("parent_checkpoint_id")
        pending_writes = self._load_writes(thread_id, checkpoint_ns, checkpoint_id)
        return CheckpointTuple(
            config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": checkpoint_id,
                }
            },
            checkpoint=checkpoint,
            metadata=metadata,
            pending_writes=pending_writes,
            parent_config=(
                {
                    "configurable": {
                        "thread_id": thread_id,
                        "checkpoint_ns": checkpoint_ns,
                        "checkpoint_id": parent_checkpoint_id,
                    }
                }
                if parent_checkpoint_id
                else None
            ),
        )

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        thread_ids = (config["configurable"]["thread_id"],) if config else self._state.get("storage", {}).keys()
        config_checkpoint_ns = config["configurable"].get("checkpoint_ns") if config else None
        config_checkpoint_id = get_checkpoint_id(config) if config else None
        before_checkpoint_id = get_checkpoint_id(before) if before else None

        for thread_id in thread_ids:
            thread_storage = self._state.get("storage", {}).get(thread_id, {})
            for checkpoint_ns, namespace_storage in thread_storage.items():
                if config_checkpoint_ns is not None and checkpoint_ns != config_checkpoint_ns:
                    continue
                for checkpoint_id, saved in sorted(namespace_storage.items(), key=lambda item: item[0], reverse=True):
                    if config_checkpoint_id and checkpoint_id != config_checkpoint_id:
                        continue
                    if before_checkpoint_id and checkpoint_id >= before_checkpoint_id:
                        continue
                    metadata = self._decode_typed(saved["metadata"])
                    if filter and not all(query_value == metadata.get(query_key) for query_key, query_value in filter.items()):
                        continue
                    if limit is not None and limit <= 0:
                        return
                    if limit is not None:
                        limit -= 1
                    pending_writes = self._load_writes(str(thread_id), checkpoint_ns, checkpoint_id)
                    checkpoint = self._decode_typed(saved["checkpoint"])
                    yield CheckpointTuple(
                        config={
                            "configurable": {
                                "thread_id": thread_id,
                                "checkpoint_ns": checkpoint_ns,
                                "checkpoint_id": checkpoint_id,
                            }
                        },
                        checkpoint=checkpoint,
                        metadata=metadata,
                        parent_config=(
                            {
                                "configurable": {
                                    "thread_id": thread_id,
                                    "checkpoint_ns": checkpoint_ns,
                                    "checkpoint_id": saved.get("parent_checkpoint_id"),
                                }
                            }
                            if saved.get("parent_checkpoint_id")
                            else None
                        ),
                        pending_writes=pending_writes,
                    )

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: Any,
    ) -> RunnableConfig:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = checkpoint["id"]
        saved_checkpoint = self._encode_typed(checkpoint)
        saved_metadata = self._encode_typed(get_checkpoint_metadata(config, metadata))
        parent_checkpoint_id = config["configurable"].get("checkpoint_id")
        with self._lock:
            bucket = self._storage_bucket(thread_id, checkpoint_ns)
            bucket[checkpoint_id] = {
                "checkpoint": saved_checkpoint,
                "metadata": saved_metadata,
                "parent_checkpoint_id": parent_checkpoint_id,
            }
            self._flush_locked()
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint_id,
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        thread_id = config["configurable"]["thread_id"]
        checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"]["checkpoint_id"]
        with self._lock:
            bucket = self._writes_bucket(thread_id, checkpoint_ns, checkpoint_id)
            for idx, (channel, value) in enumerate(writes):
                write_index = WRITES_IDX_MAP.get(channel, idx)
                inner_key = f"{task_id}::{write_index}"
                if write_index >= 0 and inner_key in bucket:
                    continue
                bucket[inner_key] = {
                    "task_id": task_id,
                    "channel": channel,
                    "index": write_index,
                    "task_path": task_path,
                    "value": self._encode_typed(value),
                }
            self._flush_locked()

    def delete_thread(self, thread_id: str) -> None:
        with self._lock:
            self._state.get("storage", {}).pop(thread_id, None)
            self._state.get("writes", {}).pop(thread_id, None)
            self._flush_locked()

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return self.get_tuple(config)

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        for item in self.list(config, filter=filter, before=before, limit=limit):
            yield item

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: Any,
    ) -> RunnableConfig:
        return self.put(config, checkpoint, metadata, new_versions)

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        return self.put_writes(config, writes, task_id, task_path)

    async def adelete_thread(self, thread_id: str) -> None:
        return self.delete_thread(thread_id)
