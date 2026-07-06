# tools/file_operations.py
import os
import shutil
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class FileSafety:
    root_dir: Path
    allowed_extensions: set = field(default_factory=lambda: {'.md', '.markdown'})
    max_file_size: int = 10 * 1024 * 1024  # 10MB


class AtomicFileWriter:
    """原子化写入：先写临时文件，成功后再替换"""
    def __init__(self, safety: FileSafety):
        self.safety = safety
        self._validate_root()

    def _validate_root(self):
        """防止目录遍历攻击"""
        if not self.safety.root_dir.exists():
            raise ValueError("Root directory does not exist")

    def _safe_path(self, relative_path: str) -> Path:
        """路径安全校验"""
        full_path = (self.safety.root_dir / relative_path).resolve()
        if not str(full_path).startswith(str(self.safety.root_dir.resolve())):
            raise PermissionError(f"Path traversal detected: {relative_path}")
        if full_path.suffix not in self.safety.allowed_extensions:
            raise ValueError(f"Extension not allowed: {full_path.suffix}")
        if full_path.stat().st_size > self.safety.max_file_size:
            raise ValueError(f"File too large: {full_path}")
        return full_path

    def write(self, relative_path: str, content: str) -> bool:
        """原子写入"""
        target = self._safe_path(relative_path)
        temp_path = target.with_suffix(target.suffix + '.tmp')

        try:
            # 写入临时文件
            temp_path.write_text(content, encoding='utf-8')
            # 原子替换 (Windows 下需要特殊处理)
            if os.name == 'nt':
                if target.exists():
                    target.unlink()
                temp_path.rename(target)
            else:
                temp_path.replace(target)
            return True
        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            raise e

    def read(self, relative_path: str) -> str:
        """安全读取"""
        path = self._safe_path(relative_path)
        return path.read_text(encoding='utf-8')

    def create_backup(self, relative_path: str) -> Path:
        """修改前自动备份"""
        path = self._safe_path(relative_path)
        backup_dir = self.safety.root_dir / '.kb_backups'
        backup_dir.mkdir(exist_ok=True)

        backup_path = backup_dir / f"{path.name}.{int(time.time())}.bak"
        shutil.copy2(path, backup_path)
        return backup_path