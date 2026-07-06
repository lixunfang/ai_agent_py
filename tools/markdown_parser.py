# parser/markdown_parser.py
import re
from pathlib import Path

import frontmatter  # pip install python-frontmatter
from typing import Dict, List, Optional
from dataclasses import dataclass, field

@dataclass
class Note:
    path: str
    title: str
    content: str
    frontmatter: Dict
    tags: List[str] = field(default_factory=list)
    links: List[str] = field(default_factory=list)  # [[link]] 或 [text](link)
    summary: Optional[str] = None
    embedding: Optional[List[float]] = None  # 后续可用 sentence-transformers

class MarkdownParser:
    """解析 Markdown，提取元数据、标签、链接"""

    TAG_PATTERN = re.compile(r'#([\w\-/]+)')
    WIKI_LINK_PATTERN = re.compile(r'\[\[([^\]]+)\]\]')
    MD_LINK_PATTERN = re.compile(r'\[([^\]]+)\]\(([^)]+\.md)\)')

    def parse(self, content: str, path: str) -> Note:
        # 解析 frontmatter
        parsed = frontmatter.loads(content)

        note = Note(
            path=path,
            title=self._extract_title(parsed.content, path),
            content=parsed.content,
            frontmatter=parsed.metadata
        )

        # 提取标签 (frontmatter 优先)
        if 'tags' in note.frontmatter:
            note.tags = note.frontmatter['tags']
            if isinstance(note.tags, str):
                note.tags = [t.strip() for t in note.tags.split(',')]
        else:
            note.tags = self.TAG_PATTERN.findall(parsed.content)

        # 提取双向链接
        note.links = self.WIKI_LINK_PATTERN.findall(parsed.content)
        note.links += [m.group(2) for m in self.MD_LINK_PATTERN.finditer(parsed.content)]

        return note

    def _extract_title(self, content: str, path: str) -> str:
        # 优先取第一个 # 标题
        match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
        if match:
            return match.group(1).strip()
        # 降级为文件名
        return Path(path).stem