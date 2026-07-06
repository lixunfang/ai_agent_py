import os
import chromadb
import httpx
from chromadb.utils import embedding_functions
import tree_sitter_python as tspython
import tree_sitter_java as tsjava
from tree_sitter import Language, Parser

from tools import llm_client

# 初始化代码解析器
PY_LANGUAGE = Language(tspython.language())
# JAVA_LANGUAGE = Language(tsjava.language())
parser = Parser(PY_LANGUAGE)

JAVA_CHUNKER_URL = "http://localhost:8080/parse"  # Java服务地址

class CodeRAGEngine:
    def __init__(self, repo_path: str):
        self.repo_path = repo_path
        # 使用 Ollama 本地 Embedding 模型
        self.embed_fn = embedding_functions.OllamaEmbeddingFunction(
            url=llm_client.OLLAMA_EMBEDDING_URL,
            model_name=llm_client.OLLAMA_EMBEDDING_MODEL_NAME
        )
        self.client = chromadb.PersistentClient(path="./chroma_db")
        self.collection = self.client.get_or_create_collection(
            name="code_repo", embedding_function=self.embed_fn
        )
        self._index_repo()


    def _parse_code_chunks(self, file_path: str) -> list[dict]:
        """按函数/类语义切分代码，保留完整上下文"""
        with open(file_path, 'rb') as f:
            code_bytes = f.read()

        tree = parser.parse(code_bytes)
        chunks = []
        # 简化示例：仅提取顶层函数和类节点
        for node in tree.root_node.children:
            if node.type in ('function_definition', 'class_definition'):
                # 使用字节切片再 decode，防止中文字符导致索引错位
                chunk_text = code_bytes[node.start_byte:node.end_byte].decode('utf-8', errors='ignore')
                chunks.append({
                    'text': chunk_text,
                    'metadata': {
                        'file': file_path,
                        'start_line': node.start_point[0] + 1,
                        'end_line': node.end_point[0] + 1,
                        'type': node.type
                    }
                })
        return chunks


    def _submit_to_chroma(self, docs, metas, ids):
        """分批提交到 ChromaDB，防止大仓库 OOM 或超时"""
        BATCH_SIZE = 100
        for i in range(0, len(docs), BATCH_SIZE):
            self.collection.upsert(
                documents=docs[i:i+BATCH_SIZE],
                metadatas=metas[i:i+BATCH_SIZE],
                ids=ids[i:i+BATCH_SIZE]
            )


    def _index_repo(self):
        """扫描并索引整个仓库"""
        py_docs, py_metas, py_ids = [], [], []
        java_docs, java_metas, java_ids = [], [], []

        for root, _, files in os.walk(self.repo_path):
            for f in files:
                path = os.path.join(root, f)
                # 处理 Python
                if f.endswith('.py'):
                    chunks = self._parse_code_chunks(path)
                    for i, c in enumerate(chunks):
                        py_docs.append(c['text'])
                        py_metas.append(c['metadata'])
                        py_ids.append(f"{path}::{i}")
                # 处理 Java
                elif f.endswith('.java'):
                    try:
                        chunks = self._parse_java_chunks(path)
                        for i, c in enumerate(chunks):
                            java_docs.append(c['text'])
                            java_metas.append({
                                'file': c['file'],
                                'start_line': c['startLine'],
                                'end_line': c['endLine'],
                                'type': c['type']
                            })
                            java_ids.append(f"{path}::{i}")
                    except Exception as e:
                        print(f"❌ 解析 Java 文件失败 {path}: {e}")

        if py_docs:
            self._submit_to_chroma(py_docs, py_metas, py_ids)
            print(f"✅ 已索引 {len(py_docs)} 个 Python 代码块")
        if java_docs:
            self._submit_to_chroma(java_docs, java_metas, java_ids)
            print(f"✅ 已索引 {len(java_docs)} 个 Java 代码块")


    def _parse_java_chunks(self, file_path: str) -> list[dict]:
        """调用Java微服务进行语义分块"""
        with open(file_path, 'r', encoding='utf-8') as f:
            code = f.read()

        resp = httpx.post(JAVA_CHUNKER_URL, json={"code": code, "filePath": file_path}, timeout=30)
        resp.raise_for_status()
        return resp.json()


    def query(self, question: str, top_k: int = 3) -> list[dict]:
        results = self.collection.query(query_texts=[question], n_results=top_k)
        contexts = []
        for doc, meta in zip(results['documents'][0], results['metadatas'][0]):
            contexts.append({
                'content': doc,
                'file': meta['file'],
                'lines': f"L{meta['start_line']}-L{meta['end_line']}"
            })
        return contexts