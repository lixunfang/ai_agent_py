# index/sqlite_index.py
import sqlite3
import json
from queue import Queue
from threading import Lock
from typing import Optional


class SQLiteConnectionPool:
    """简单的 SQLite 连接池"""

    def __init__(self, db_path: str, max_connections: int = 2):
        self.db_path = db_path
        self.max_connections = max_connections
        self._pool = Queue(max_connections)
        self._lock = Lock()
        self._created_count = 0

        # 预创建连接
        for _ in range(min(2, max_connections)):
            self._create_connection()

    def _create_connection(self):
        """创建新连接"""
        with self._lock:
            if self._created_count < self.max_connections:
                conn = sqlite3.connect(self.db_path, check_same_thread=False)
                conn.row_factory = sqlite3.Row
                self._pool.put(conn)
                self._created_count += 1
                return conn
        return None

    def get_connection(self):
        """获取连接（阻塞）"""
        try:
            conn = self._pool.get_nowait()
            # 检查连接是否有效
            try:
                conn.execute('SELECT 1').fetchone()
                return conn
            except sqlite3.Error:
                # 连接无效，重新创建
                return self._create_connection() or sqlite3.connect(self.db_path)
        except:
            return self._create_connection() or sqlite3.connect(self.db_path)

    def return_connection(self, conn):
        """归还连接"""
        if conn:
            try:
                self._pool.put_nowait(conn)
            except:
                conn.close()

    def close_all(self):
        """关闭所有连接"""
        while not self._pool.empty():
            conn = self._pool.get()
            conn.close()


class NoteIndex:
    def __init__(self, db_path='D:/Workspace/my/agent_practice/db/knowledge.db'):
        self.db_path = db_path
        self.pool = SQLiteConnectionPool(db_path)
        self._init_db()

    def _init_db(self):
        conn = self.pool.get_connection()
        try:
            conn.execute('''
                              CREATE TABLE IF NOT EXISTS notes (
                                path TEXT PRIMARY KEY,
                                title TEXT,
                                tags TEXT,  -- JSON array
                                links TEXT, -- JSON array
                                summary TEXT,
                                content_preview TEXT,
                                updated_at TIMESTAMP
                              )
                              ''')
            conn.commit()
        finally:
            self.pool.return_connection(conn)

    def add_note(self, note):
        conn = self.pool.get_connection()
        try:
            conn.execute('''
            INSERT OR REPLACE INTO notes 
            (path, title, tags, links, summary, content_preview, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                note.path,
                note.title,
                json.dumps(note.tags),
                json.dumps(note.links),
                note.summary or '',
                note.content[:200]  # 预览
            ))
            conn.commit()
        finally:
            self.pool.return_connection(conn)

    def search(self, query: str, top_k: int = 5):
        conn = self.pool.get_connection()
        try:
            # 简单关键词搜索 (可升级为向量检索)
            cursor = conn.execute('''
                                       SELECT * FROM notes
                                       WHERE title LIKE ? OR content_preview LIKE ? OR summary LIKE ?
                                           LIMIT ?
                                       ''', (f'%{query}%', f'%{query}%', f'%{query}%', top_k))
            # 返回 Note 对象
            return [self._row_to_note(row) for row in cursor.fetchall()]
        finally:
            self.pool.return_connection(conn)

    def count(self) -> int:
        """获取索引数量"""
        conn = self.pool.get_connection()
        try:
            cursor = conn.execute('SELECT COUNT(*) as count FROM notes')
            row = cursor.fetchone()
            return row['count'] if row else 0
        finally:
            self.pool.return_connection(conn)

    def get_all(self):
        """获取所有笔记"""
        conn = self.pool.get_connection()
        try:
            cursor = conn.execute('SELECT * FROM notes ORDER BY title')
            return [dict(row) for row in cursor.fetchall()]
        finally:
            self.pool.return_connection(conn)

    def get_by_path(self, path: str) -> Optional[dict]:
        """获取单条笔记"""
        conn = self.pool.get_connection()
        try:
            cursor = conn.execute('SELECT * FROM notes WHERE path = ?', path)
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            self.pool.return_connection(conn)

    def clear(self):
        """清空索引"""
        conn = self.pool.get_connection()
        try:
            conn.execute('DELETE FROM notes')
            conn.commit()
        finally:
            self.pool.return_connection(conn)

    def batch_add(self, notes) -> int:
        """批量添加笔记"""
        conn = self.pool.get_connection()
        try:
            cursor = conn.cursor()
            # 使用事务批量插入
            cursor.execute('BEGIN TRANSACTION')

            try:
                for note in notes:
                    cursor.execute('''
                        INSERT OR REPLACE INTO notes 
                        (path, title, tags, links, summary, content_preview, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ''', (
                        note.path,
                        note.title,
                        json.dumps(note.tags, ensure_ascii=False),
                        json.dumps(note.links, ensure_ascii=False),
                        note.summary or '',
                        note.content[:500] if note.content else '',
                    ))

                conn.commit()
            except Exception as e:
                conn.rollback()
                raise e
        finally:
            self.pool.return_connection(conn)


    def _row_to_note(self, row):
        """转换数据库行为 Note 对象"""
        from tools.markdown_parser import Note

        return Note(
            path=row['path'],
            title=row['title'],
            content='',  # 不存储完整内容
            frontmatter={},
            tags=json.loads(row['tags']) if row['tags'] else [],
            links=json.loads(row['links']) if row['links'] else [],
            summary=row['summary'] or '',
            embedding=None
        )