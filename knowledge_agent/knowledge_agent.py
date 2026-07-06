# agent/knowledge_agent.py
import json
from typing import List, Dict, Optional

import frontmatter
from openai import OpenAI  # 或其他兼容 API

import tools.llm_client


class KnowledgeAgent:
    """知识库 Agent：摘要、标签、链接、检索"""

    def __init__(self, llm_client, file_tool, parser, index):
        self.llm = llm_client
        self.file_tool = file_tool
        self.parser = parser
        self.index = index  # 内存索引或 SQLite

    def generate_summary_and_tags(self, content: str) -> Dict:
        """为新增笔记生成摘要和标签 (写入操作)"""
        prompt = f"""
        分析以下 Markdown 笔记，输出 JSON 格式：
        {{
            "summary": "一句话摘要 (不超过30字)",
            "tags": ["标签1", "标签2", "标签3"],
            "suggested_links": ["相关笔记文件名 (不含路径)"]
        }}
        笔记内容：
        {content[:3000]}
        """

        response = self.llm.chat.completions.create(
            model=tools.llm_client.OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3
        )

        result = json.loads(response.choices[0].message.content)

        # 强约束：验证输出格式
        required_keys = {'summary', 'tags', 'suggested_links'}
        if not required_keys.issubset(result.keys()):
            raise ValueError("LLM 输出格式不符合要求")

        return result

    def process_new_note(self, relative_path: str):
        """处理新增笔记的完整流程"""
        # 1. 安全读取
        content = self.file_tool.read(relative_path)

        # 2. 解析
        note = self.parser.parse(content, relative_path)

        # 3. AI 生成摘要和标签
        ai_result = self.generate_summary_and_tags(note.content)

        # 4. 更新 frontmatter (备份 + 原子写入)
        self.file_tool.create_backup(relative_path)
        note.frontmatter['summary'] = ai_result['summary']
        note.frontmatter['tags'] = list(set(note.tags + ai_result['tags']))
        note.frontmatter['auto_linked'] = ai_result['suggested_links']

        # 重新组装并写入
        new_content = frontmatter.dumps(note.content, **note.frontmatter)
        self.file_tool.write(relative_path, new_content)

        # 5. 更新索引
        self.index.add_note(note)

        return ai_result

    def fuzzy_search_and_summarize(self, query: str) -> str:
        """根据模糊描述检索并生成综述 (只读)"""
        # 1. 向量检索或关键词检索
        relevant_notes = self.index.search(query, top_k=5)

        if not relevant_notes:
            return "未找到相关笔记"

        # 2. 构建上下文
        context = "\n---\n".join([
            f"# {n.title}\n{n.content[:500]}..."
            for n in relevant_notes
        ])

        # 3. 生成综述
        prompt = f"""
        用户查询: {query}
        
        相关笔记:
        {context}
        
        请基于以上笔记生成一篇结构化综述，包含：
        1. 核心要点总结
        2. 知识点之间的关联
        3. 可能的补充方向
        """

        response = self.llm.chat.completions.create(
            model=tools.llm_client.OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5
        )

        return response.choices[0].message.content