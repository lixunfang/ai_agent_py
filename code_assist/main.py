from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import ollama
from rag_engine import CodeRAGEngine

app = FastAPI()
engine = None

class QueryRequest(BaseModel):
    question: str
    repo_path: str

@app.post("/init")
async def init_repo(repo_path: str):
    global engine
    engine = CodeRAGEngine(repo_path)
    return {"status": "ok"}

@app.post("/chat")
async def chat(req: QueryRequest):
    if not engine:
        return {"error": "请先初始化仓库"}

    # 1. 检索相关代码
    contexts = engine.query(req.question)
    context_str = "\n\n".join([
        f"[{c['file']} {c['lines']}]\n{c['content']}" for c in contexts
    ])

    # 2. 组装 Prompt
    messages = [
        {"role": "system", "content": "你是代码仓库问答助手。仅根据提供的<code_context>回答问题，不要编造代码。回答时引用文件路径和行号。"},
        {"role": "user", "content": f"<code_context>\n{context_str}\n</code_context>\n\n问题：{req.question}"}
    ]

    # 3. 流式调用 Ollama
    def stream():
        response = ollama.chat(model="qwen3.5:4b", messages=messages, stream=True)
        for chunk in response:
            yield chunk['message']['content']

    return StreamingResponse(stream(), media_type="text/plain")

if __name__ == '__main__':
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)