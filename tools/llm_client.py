import ollama

OLLAMA_MODEL = "qwen3.5:4b"

"""ollama向量分解地址"""
OLLAMA_EMBEDDING_URL = "http://localhost:11434/api/embeddings"

OLLAMA_EMBEDDING_MODEL_NAME = "nomic-embed-text-v2-moe:latest"


def chat(messages):
    """调用本地ollama模型"""
    return ollama.chat(model=OLLAMA_MODEL, messages=messages, stream=True)

