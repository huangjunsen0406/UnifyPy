#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build session rollback journal and reversible file/directory operations."""

import json
import shutil
import time
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from unifypy.core import logutil


class OperationType(Enum):
    CREATE_FILE = "create_file"
    CREATE_DIR = "create_dir"
    MODIFY_FILE = "modify_file"
    DELETE_FILE = "delete_file"
    MOVE_FILE = "move_file"
    COPY_FILE = "copy_file"


@dataclass
class RollbackOperation:
    operation_type: OperationType
    target_path: str
    backup_path: Optional[str] = None
    original_content: Optional[str] = None
    timestamp: float = 0.0

    def __post_init__(self) -> None:
        if self.timestamp == 0.0:
            self.timestamp = time.time()


class RollbackManager:
    """Record reversible filesystem changes under ``.unifypy_rollback/``."""

    def __init__(self, project_dir: Path, progress_manager=None):
        self.project_dir: Path = Path(project_dir)
        self.progress = progress_manager
        self.rollback_dir: Path = self.project_dir / ".unifypy_rollback"
        self.operations: List[RollbackOperation] = []
        self.session_id: str = str(int(time.time()))

        self.rollback_dir.mkdir(parents=True, exist_ok=True)
        gitignore = self.rollback_dir / ".gitignore"
        if not gitignore.exists():
            try:
                gitignore.write_text("*\n", encoding="utf-8")
            except OSError:
                pass

        self.backup_dir: Path = self.rollback_dir / f"backup_{self.session_id}"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.log_file: Path = self.rollback_dir / f"operations_{self.session_id}.json"

    def __enter__(self) -> "RollbackManager":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            self.cleanup()

    def track_file_creation(self, file_path: Path) -> None:
        self._record(
            RollbackOperation(OperationType.CREATE_FILE, target_path=str(file_path))
        )

    def track_dir_creation(self, dir_path: Path) -> None:
        self._record(
            RollbackOperation(OperationType.CREATE_DIR, target_path=str(dir_path))
        )

    def track_file_modification(self, file_path: Path) -> None:
        self._backup_and_record(file_path, OperationType.MODIFY_FILE, suffix="")

    def track_file_deletion(self, file_path: Path) -> None:
        self._backup_and_record(file_path, OperationType.DELETE_FILE, suffix="_deleted")

    def track_file_move(self, src_path: Path, dst_path: Path) -> None:
        self._record(
            RollbackOperation(
                OperationType.MOVE_FILE,
                target_path=str(dst_path),
                backup_path=str(src_path),
            )
        )

    def _backup_and_record(
        self, file_path: Path, op_type: OperationType, suffix: str
    ) -> None:
        if not file_path.exists():
            return
        backup_path = self.backup_dir / f"{file_path.name}_{len(self.operations)}{suffix}"
        try:
            shutil.copy2(file_path, backup_path)
            self._record(
                RollbackOperation(
                    op_type,
                    target_path=str(file_path),
                    backup_path=str(backup_path),
                )
            )
        except OSError as exc:
            self._warn(f"备份文件失败 ({file_path}): {exc}")

    def _record(self, operation: RollbackOperation) -> None:
        self.operations.append(operation)
        self._save_operations()

    def safe_create_file(self, file_path: Path, content: str = "") -> None:
        self.track_file_creation(file_path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")

    def safe_create_dir(self, dir_path: Path) -> None:
        if dir_path.exists():
            return
        self.track_dir_creation(dir_path)
        dir_path.mkdir(parents=True, exist_ok=True)

    def safe_modify_file(self, file_path: Path, content: str) -> None:
        self.track_file_modification(file_path)
        file_path.write_text(content, encoding="utf-8")

    def safe_delete_file(self, file_path: Path) -> None:
        if not file_path.exists():
            return
        self.track_file_deletion(file_path)
        file_path.unlink()

    def safe_move_file(self, src_path: Path, dst_path: Path) -> None:
        if not src_path.exists():
            raise FileNotFoundError(f"源文件不存在: {src_path}")
        self.track_file_move(src_path, dst_path)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_path), str(dst_path))

    def rollback(self) -> bool:
        if not self.operations:
            return True

        self._info(f"正在回滚 {len(self.operations)} 项文件变更...")
        restored = sum(
            1 for op in reversed(self.operations) if self._undo_operation(op)
        )
        return restored == len(self.operations)

    def _undo_operation(self, operation: RollbackOperation) -> bool:
        target = Path(operation.target_path)
        op_type = operation.operation_type

        try:
            if op_type == OperationType.CREATE_FILE:
                if target.exists():
                    target.unlink()
                return True

            if op_type == OperationType.CREATE_DIR:
                if target.is_dir():
                    try:
                        target.rmdir()
                    except OSError:
                        pass
                return True

            if op_type in (OperationType.MODIFY_FILE, OperationType.DELETE_FILE):
                if operation.backup_path and Path(operation.backup_path).exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(operation.backup_path, target)
                return True

            if op_type == OperationType.MOVE_FILE:
                if target.exists() and operation.backup_path:
                    original = Path(operation.backup_path)
                    original.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(target), str(original))
                return True
        except OSError as exc:
            self._warn(f"回滚操作失败 ({op_type.value}): {exc}")
            return False

        return False

    def cleanup(self) -> None:
        if self.backup_dir.exists():
            shutil.rmtree(self.backup_dir, ignore_errors=True)
        try:
            if self.log_file.exists():
                self.log_file.unlink()
        except OSError:
            pass

    def _save_operations(self) -> None:
        payload = []
        for op in self.operations:
            row = asdict(op)
            row["operation_type"] = op.operation_type.value
            payload.append(row)
        try:
            self.log_file.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self._warn(f"保存回滚日志失败: {exc}")

    def load_operations(self, session_id: str) -> bool:
        log_file = self.rollback_dir / f"operations_{session_id}.json"
        if not log_file.is_file():
            return False

        try:
            rows = json.loads(log_file.read_text(encoding="utf-8"))
            self.operations = [
                RollbackOperation(
                    operation_type=OperationType(row["operation_type"]),
                    target_path=row["target_path"],
                    backup_path=row.get("backup_path"),
                    original_content=row.get("original_content"),
                    timestamp=row.get("timestamp", 0.0),
                )
                for row in rows
            ]
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
            logutil.error(f"加载回滚会话失败 ({session_id}): {exc}")
            return False

        self.session_id = session_id
        self.backup_dir = self.rollback_dir / f"backup_{session_id}"
        self.log_file = log_file
        return True

    def list_rollback_sessions(self) -> List[str]:
        if not self.rollback_dir.exists():
            return []
        sessions = [
            path.stem.replace("operations_", "")
            for path in self.rollback_dir.glob("operations_*.json")
        ]
        return sorted(sessions, reverse=True)

    def get_session_info(self, session_id: str) -> Optional[Dict[str, Any]]:
        if not self.load_operations(session_id) or not self.operations:
            return None
        return {
            "session_id": session_id,
            "operation_count": len(self.operations),
            "start_time": min(op.timestamp for op in self.operations),
            "end_time": max(op.timestamp for op in self.operations),
            "operations": [
                {
                    "type": op.operation_type.value,
                    "target": op.target_path,
                    "timestamp": op.timestamp,
                }
                for op in self.operations
            ],
        }

    def _info(self, message: str) -> None:
        if self.progress:
            self.progress.info(f"[回滚] {message}")
        else:
            logutil.info(f"[回滚] {message}")

    def _warn(self, message: str) -> None:
        if self.progress:
            self.progress.warning(f"[回滚] {message}")
        else:
            logutil.warn(f"[回滚] {message}")
