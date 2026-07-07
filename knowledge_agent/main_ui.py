# ui/main_window.py
import threading
import time
from pathlib import Path
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import QTextCursor

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import index_builder


class NoteHandler(FileSystemEventHandler):
    """文件监控事件处理器"""
    def __init__(self, ui_callback, cooldown_seconds=2):
        self.ui_callback = ui_callback  # 回调更新UI
        self.cooldown = cooldown_seconds
        self.last_processed = {}

    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith(('.md', '.markdown')):
            self._handle_file_event(event.src_path, "新增")

    def on_modified(self, event):
        if not event.is_directory and event.src_path.endswith(('.md', '.markdown')):
            self._handle_file_event(event.src_path, "修改")

    def _handle_file_event(self, path, event_type):
        # 防抖：避免短时间内重复触发
        if time.time() - self.last_processed.get(path, 0) < self.cooldown:
            return
        self.last_processed[path] = time.time()

        # 回调UI更新
        self.ui_callback(path, event_type)

class KnowledgeBaseUI(QMainWindow):
    def __init__(self, agent, root_path, parser, index):
        super().__init__()
        self.agent = agent
        self.root_path = Path(root_path)
        self.observer = None
        self.note_cache = {}  # 缓存笔记数据
        self.parser = parser
        self.index = index
        self.index_builder = None
        self.is_indexing = False

        self.init_ui()
        self.init_index()  # 先建立索引
        self.init_watcher()
        self.refresh_notes()

    def init_index(self):
        """初始化索引（扫描现有文件）"""
        self.index_builder = index_builder.IndexBuilder(self.root_path, self.parser, self.index)
        self.index_builder.progress.connect(self.on_index_progress)
        self.index_builder.finished.connect(self.on_index_finished)
        self.index_builder.error.connect(self.on_index_error)
        self.index_builder.file_parsed.connect(self.on_file_parsed)

        # 显示初始化状态
        self.status_label.setText("📚 正在建立索引...")

        # 在新线程中构建索引（避免阻塞UI）
        def build():
            self.index_builder.build_index(force_rebuild=False)

        thread = threading.Thread(target=build, daemon=True)
        thread.start()

    def on_index_progress(self, current, total):
        """索引进度更新"""
        self.status_label.setText(f"📚 索引中: {current}/{total}")
        # 更新进度条
        if hasattr(self, 'progress_bar'):
            self.progress_bar.setValue(int(current / total * 100))

    def on_index_finished(self, count):
        """索引完成"""
        self.is_indexing = False
        self.status_label.setText(f"✅ 索引完成: {count} 篇笔记")
        self.refresh_notes()

        # 隐藏进度条
        if hasattr(self, 'progress_bar'):
            self.progress_bar.setVisible(False)

    def on_index_error(self, error_msg):
        """索引错误"""
        self.is_indexing = False
        self.status_label.setText(f"❌ 索引错误: {error_msg}")

    def on_file_parsed(self, filename):
        """文件解析完成"""
        # 可以忽略，或者显示在状态栏
        pass

    def init_ui(self):
        """初始化UI界面"""
        self.setWindowTitle("个人知识库 Agent")
        self.setGeometry(100, 100, 900, 700)

        # 中心分割器
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：笔记列表
        self.note_list = QListWidget()
        self.note_list.itemClicked.connect(self.show_note)
        self.note_list.setMinimumWidth(250)

        # 右侧：内容预览 + 元数据
        right_widget = QWidget()
        right_layout = QVBoxLayout()

        # 标题标签
        self.title_label = QLabel("选择笔记查看")
        self.title_label.setStyleSheet("font-size: 16px; font-weight: bold;")

        # 元数据显示
        self.meta_widget = QTextEdit()
        self.meta_widget.setReadOnly(True)
        self.meta_widget.setMaximumHeight(100)
        self.meta_widget.setStyleSheet("background-color: #f5f5f5; font-size: 12px;")

        # 内容预览
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setStyleSheet("font-size: 14px; line-height: 1.6;")

        right_layout.addWidget(self.title_label)
        right_layout.addWidget(self.meta_widget)
        right_layout.addWidget(self.preview)
        right_widget.setLayout(right_layout)

        splitter.addWidget(self.note_list)
        splitter.addWidget(right_widget)
        splitter.setSizes([300, 600])

        # 底部：查询区域
        bottom_widget = QWidget()
        bottom_layout = QHBoxLayout()

        self.query_input = QLineEdit()
        self.query_input.setPlaceholderText("输入模糊描述，例如：如何配置Python环境？")
        self.query_input.returnPressed.connect(self.search_and_summarize)

        self.query_btn = QPushButton("🔍 生成综述")
        self.query_btn.clicked.connect(self.search_and_summarize)

        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: #666;")

        # 在底部添加进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setMaximumHeight(15)

        bottom_layout.addWidget(QLabel("查询:"))
        bottom_layout.addWidget(self.query_input, 2)
        bottom_layout.addWidget(self.query_btn)
        bottom_layout.addWidget(self.status_label, 1)
        # 将进度条加入到布局中
        bottom_layout.addWidget(self.progress_bar)
        bottom_widget.setLayout(bottom_layout)

        # 主布局
        main_widget = QWidget()
        layout = QVBoxLayout()
        layout.addWidget(splitter, 8)
        layout.addWidget(bottom_widget, 1)
        main_widget.setLayout(layout)
        self.setCentralWidget(main_widget)

        # 菜单栏
        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")

        refresh_action = QAction("刷新列表", self)
        refresh_action.triggered.connect(self.refresh_notes)
        file_menu.addAction(refresh_action)

        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)


    def init_watcher(self):
        """初始化文件监控"""
        try:
            # 创建事件处理器（绑定UI回调）
            handler = NoteHandler(self.on_file_changed, cooldown_seconds=2)

            # 创建观察者
            self.observer = Observer()
            self.observer.schedule(handler, str(self.root_path), recursive=True)
            self.observer.start()

            self.status_label.setText("✅ 文件监控已启动")
            print(f"📁 监控目录: {self.root_path}")
        except Exception as e:
            self.status_label.setText(f"❌ 监控启动失败: {e}")
            print(f"监控启动失败: {e}")

    def on_file_changed(self, file_path, event_type):
        """文件变化时的回调（在子线程中执行）"""
        # 切换到主线程更新UI
        QMetaObject.invokeMethod(self, "update_ui_after_change",
                                 Qt.ConnectionType.QueuedConnection,
                                 Q_ARG(str, file_path),
                                 Q_ARG(str, event_type))

    @pyqtSlot(str, str)
    def update_ui_after_change(self, file_path, event_type):
        """在主线程中更新UI"""
        path = Path(file_path)
        relative = str(path.relative_to(self.root_path))

        self.status_label.setText(f"📝 {event_type}: {relative}")

        # 刷新列表
        self.refresh_notes()

        # 如果当前查看的就是这个文件，刷新预览
        current_item = self.note_list.currentItem()
        if current_item and current_item.data(Qt.ItemDataRole.UserRole) == str(path):
            self.show_note(current_item)

    def refresh_notes(self):
        """刷新笔记列表"""
        self.note_list.clear()
        self.note_cache.clear()

        # 遍历所有 Markdown 文件
        md_files = list(self.root_path.glob("**/*.md")) + list(self.root_path.glob("**/*.markdown"))

        for file_path in sorted(md_files):
            try:
                # 解析笔记
                content = file_path.read_text(encoding='utf-8')
                note = self.agent.parser.parse(content, str(file_path))

                # 添加到列表
                item = QListWidgetItem(note.title or file_path.stem)
                item.setData(Qt.ItemDataRole.UserRole, str(file_path))
                item.setData(Qt.ItemDataRole.UserRole - 1, note)  # 缓存note对象

                self.note_list.addItem(item)
                self.note_cache[str(file_path)] = note
            except Exception as e:
                print(f"读取失败 {file_path}: {e}")

        self.status_label.setText(f"📚 共 {self.note_list.count()} 篇笔记")

    def show_note(self, item):
        """显示笔记内容和元数据"""
        file_path = item.data(Qt.ItemDataRole.UserRole)
        note = self.note_cache.get(file_path)

        if not note:
            self.preview.setText("无法加载笔记")
            return

        # 标题
        self.title_label.setText(f"📄 {note.title}")

        # 元数据
        meta_text = f"""
**路径**: {note.path}
**标签**: {', '.join(note.tags) if note.tags else '无'}
**链接**: {', '.join(note.links) if note.links else '无'}
**摘要**: {note.summary or '未生成'}
"""
        self.meta_widget.setText(meta_text)

        # 内容
        self.preview.setText(note.content)

        # 滚动到顶部
        self.preview.moveCursor(QTextCursor.MoveOperation.Start)

    def search_and_summarize(self):
        """搜索并生成综述"""
        query = self.query_input.text().strip()
        if not query:
            QMessageBox.warning(self, "提示", "请输入查询内容")
            return

        self.status_label.setText("🤖 正在生成综述...")
        self.query_btn.setEnabled(False)

        def do_search():
            try:
                # 调用 Agent 生成综述
                result = self.agent.fuzzy_search_and_summarize(query)

                # 回到主线程显示结果
                QMetaObject.invokeMethod(self, "show_summary_result",
                                         Qt.ConnectionType.QueuedConnection,
                                         Q_ARG(str, result))
            except Exception as e:
                QMetaObject.invokeMethod(self, "show_summary_result",
                                         Qt.ConnectionType.QueuedConnection,
                                         Q_ARG(str, f"❌ 生成失败: {e}"))

        # 在新线程中执行（避免界面卡顿）
        threading.Thread(target=do_search, daemon=True).start()

    @pyqtSlot(str)
    def show_summary_result(self, result):
        """显示综述结果"""
        self.query_btn.setEnabled(True)
        self.status_label.setText("✅ 综述生成完成")

        # 弹出对话框显示结果
        dialog = QDialog(self)
        dialog.setWindowTitle("📝 综述结果")
        dialog.setGeometry(200, 200, 700, 500)

        layout = QVBoxLayout()

        # 查询标签
        query_label = QLabel(f"查询: {self.query_input.text()}")
        query_label.setStyleSheet("font-weight: bold; padding: 5px;")
        layout.addWidget(query_label)

        # 结果文本
        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText(result)
        text_edit.setStyleSheet("font-size: 14px; line-height: 1.8;")
        layout.addWidget(text_edit)

        # 按钮
        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        btn_box.accepted.connect(dialog.accept)
        layout.addWidget(btn_box)

        dialog.setLayout(layout)
        dialog.exec()

    def closeEvent(self, event):
        """关闭窗口时停止监控"""
        if self.observer:
            self.observer.stop()
            self.observer.join()
        event.accept()