import sys
from PyQt5.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, QTextEdit, QFileDialog
import httpx

class ChatWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("代码仓库问答助手")
        self.resize(900, 600)

        central = QWidget()
        layout = QVBoxLayout(central)

        # 顶部：仓库选择
        top = QHBoxLayout()
        self.path_input = QLineEdit()
        btn_select = QPushButton("选择仓库")
        btn_init = QPushButton("初始化索引")
        btn_select.clicked.connect(self.select_folder)
        btn_init.clicked.connect(self.init_repo)
        top.addWidget(self.path_input)
        top.addWidget(btn_select)
        top.addWidget(btn_init)
        layout.addLayout(top)

        # 中部：对话区
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        layout.addWidget(self.chat_display)

        # 底部：输入区
        bottom = QHBoxLayout()
        self.question_input = QLineEdit()
        btn_ask = QPushButton("提问")
        btn_ask.clicked.connect(self.ask_question)
        bottom.addWidget(self.question_input)
        bottom.addWidget(btn_ask)
        layout.addLayout(bottom)

        self.setCentralWidget(central)
        self.client = httpx.Client(timeout=120.0)

    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择代码仓库")
        self.path_input.setText(folder)

    def init_repo(self):
        resp = self.client.post("http://localhost:8000/init", params={"repo_path": self.path_input.text()})
        self.chat_display.append(f"🔧 {resp.json()}")

    def ask_question(self):
        q = self.question_input.text().strip()
        if not q: return
        self.chat_display.append(f"\n👤 {q}")
        self.question_input.clear()

        # 流式接收响应
        self.chat_display.append("🤖 ")
        cursor = self.chat_display.textCursor()
        with self.client.stream("POST", "http://127.0.0.1:8000/chat",
                                json={"question": q, "repo_path": self.path_input.text()}) as r:
            for line in r.iter_lines():
                cursor.insertText(line)
                self.chat_display.ensureCursorVisible()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = ChatWindow()
    win.show()
    sys.exit(app.exec_())