# service/index_builder.py
import time
from pathlib import Path
from typing import List, Optional
from concurrent.futures import ThreadPoolExecutor
from PyQt5.QtCore import QObject, pyqtSignal

from tools.markdown_parser import MarkdownParser, Note
from tools.sqlite_index import NoteIndex

class IndexBuilder(QObject):
    """索引构建器（支持进度反馈）"""

    progress = pyqtSignal(int, int)  # 当前进度，总数
    finished = pyqtSignal(int)       # 构建完成，返回索引数量
    error = pyqtSignal(str)          # 错误信息
    file_parsed = pyqtSignal(str)    # 文件解析完成

    def __init__(self, root_path: Path, parser: MarkdownParser, index: NoteIndex):
        super().__init__()
        self.root_path = Path(root_path)
        self.parser = parser
        self.index = index

    def build_index(self, force_rebuild: bool = False):
        """构建索引（在主线程中调用）"""
        # 如果强制重建，先清空
        if force_rebuild:
            self.index.clear()

        # 检查是否已有索引
        existing_count = self.index.count()
        if existing_count > 0 and not force_rebuild:
            # 快速检查：比较文件数量
            md_files = self._get_markdown_files()
            if len(md_files) == existing_count:
                self.finished.emit(existing_count)
                return existing_count

        # 重新构建索引
        self._do_build_index()

    def _do_build_index(self):
        """执行索引构建"""
        # 1. 收集所有 Markdown 文件
        md_files = self._get_markdown_files()
        total = len(md_files)

        if total == 0:
            self.finished.emit(0)
            return

        # 2. 解析并索引
        notes = []
        for i, file_path in enumerate(md_files):
            try:
                content = file_path.read_text(encoding='utf-8')
                note = self.parser.parse(content, str(file_path))

                # 记录文件修改时间
                note.file_mtime = file_path.stat().st_mtime

                notes.append(note)
                self.file_parsed.emit(file_path.name)
                self.progress.emit(i + 1, total)

            except Exception as e:
                print(f"解析失败 {file_path}: {e}")

        # 3. 批量写入索引
        if notes:
            count = self.index.batch_add(notes)
            self.finished.emit(count)
        else:
            self.finished.emit(0)

    def _get_markdown_files(self) -> List[Path]:
        """获取所有 Markdown 文件"""
        files = list(self.root_path.glob("**/*.md")) + list(self.root_path.glob("**/*.markdown"))
        # 排除备份目录
        files = [f for f in files if '.kb_backups' not in str(f)]
        return sorted(files)

    def incremental_update(self, file_path: Path):
        """增量更新单篇笔记"""
        try:
            content = file_path.read_text(encoding='utf-8')
            note = self.parser.parse(content, str(file_path))
            note.file_mtime = file_path.stat().st_mtime

            # 检查是否存在
            existing = self.index.get_by_path(str(file_path))
            if existing and existing.get('file_mtime', 0) >= note.file_mtime:
                return  # 文件未变化

            self.index.add_note(note)
            self.file_parsed.emit(file_path.name)

        except Exception as e:
            self.error.emit(f"更新失败 {file_path}: {e}")