# main.py
import sys
from pathlib import Path

from PyQt5.QtWidgets import QApplication
from openai import OpenAI

import knowledge_agent
import file_watcher
import main_ui
from tools import file_operations
from tools import markdown_parser
from tools import sqlite_index


def main():
    # 初始化配置
    root = Path("D:/run/mynotes")  # 你的笔记目录
    safety = file_operations.FileSafety(root_dir=root)
    file_tool = file_operations.AtomicFileWriter(safety)
    parser = markdown_parser.MarkdownParser()
    index = sqlite_index.NoteIndex()

    # 初始化 LLM (使用 OpenAI 兼容接口)
    client = OpenAI(
        base_url="http://localhost:11434/v1",  # 本地 Ollama
        api_key="not-needed"
    )

    # 初始化 Agent
    agent = knowledge_agent.KnowledgeAgent(client, file_tool, parser, index)

    # 启动 UI
    app = QApplication(sys.argv)
    window = main_ui.KnowledgeBaseUI(agent, root_path=root, parser=parser, index=index)
    window.show()

    # 启动文件监控
    watcher = file_watcher.start_watcher(root, agent)

    try:
        sys.exit(app.exec())
    finally:
        print("文件变化监控停止")
        watcher.stop()
        watcher.join()

if __name__ == "__main__":
    main()