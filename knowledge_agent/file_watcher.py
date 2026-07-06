# watcher/file_watcher.py
import threading
import time
from pathlib import Path

from watchdog.observers import Observer  # pip install watchdog
from watchdog.events import FileSystemEventHandler

class NoteHandler(FileSystemEventHandler):
    def __init__(self, agent, cooldown_seconds=2):
        self.agent = agent
        self.cooldown = cooldown_seconds
        self.last_processed = {}

    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith('.md'):
            self._handle_new_file(event.src_path)

    def on_modified(self, event):
        if not event.is_directory and event.src_path.endswith('.md'):
            self._handle_modified_file(event.src_path)

    def _handle_new_file(self, path):
        relative = str(Path(path).relative_to(self.agent.file_tool.safety.root_dir))
        # 防抖
        if time.time() - self.last_processed.get(relative, 0) < self.cooldown:
            return
        self.last_processed[relative] = time.time()

        # 异步处理 (避免阻塞)
        threading.Thread(target=self.agent.process_new_note, args=(relative,)).start()

    def _handle_modified_file(self, path):
        # 可选择性处理
        pass

def start_watcher(root_path, agent):
    observer = Observer()
    handler = NoteHandler(agent)
    observer.schedule(handler, root_path, recursive=True)
    observer.start()
    return observer