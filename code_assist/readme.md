# 核心技术方案
## 1. 架构设计
   - 采用 “UI ↔ FastAPI ↔ RAG Engine ↔ Ollama” 四层架构：
   - UI 层：PyQt5 桌面客户端，提供文件夹选择、对话输入、代码高亮显示。
   - API 层：FastAPI 作为中间服务，解耦 UI 与 AI 逻辑，支持流式响应。
   - RAG 引擎层：核心业务逻辑，包含代码解析、分块、向量化、检索、Prompt 组装。
   - 模型层：Ollama 本地运行 qwen2.5-coder:7b（代码理解首选）和 nomic-embed-text（向量化）。
## 2. 关键技术点
   - 代码分块策略：不能用固定字符数切分代码，必须按语义块（函数/类）切分。使用 tree-sitter 解析 AST，保证每个 chunk 是完整的代码单元。
   - 混合检索：向量检索（语义相似）+ BM25（关键词精确匹配），避免纯向量检索漏掉精确的变量名/函数名。
   - 上下文注入：将检索到的代码块以 <code_context> 标签注入 Prompt，并附带文件路径和行号，方便 Agent 引用溯源。
   - 流式输出：Ollama 支持 SSE 流式返回，FastAPI 转发给 PyQt5，实现打字机效果，提升体验。

# 环境准备
```bash
# 1. 安装 Ollama 并拉取模型
ollama pull qwen3.5:4b
ollama pull nomic-embed-text-v2-moe

# 2. 创建 Python 虚拟环境并安装依赖
pip install fastapi uvicorn ollama chromadb tree-sitter tree-sitter-python pyqt5 httpx tree-sitter-java
```

