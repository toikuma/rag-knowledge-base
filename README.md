# RAG Knowledge Base

PDF 知识库 RAG 服务：MinerU / MiniCPM-OCR 解析 → 父子块切分（继承页码+bbox）→ Embedding + BM25 双路索引 → RRF 混合检索 + Rerank → 带引用的问答 → PDF 原文跳转高亮。

## 架构

```
backend/   FastAPI + Qdrant(本地文件模式) + BM25
frontend/  React + PDF.js（bbox高亮 + 文本匹配兜底）
```

## 后端启动

```bash
cd backend
conda activate nanobot
pip install -r requirements.txt
cp .env.example .env   # 填入 MINERU_API_TOKEN、EMBEDDING_*、LLM_*（可选 RERANK_*）
uvicorn app.main:app --reload --port 8000
```

## 前端启动

开发模式（前后端分离，vite 代理 /api 到 8000）：

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173
```

生产模式（单端口）：`npm run build` 生成 `frontend/dist` 后，后端会自动托管前端页面，只需访问 http://localhost:8000 。

## 无密钥体验（演示模式）

- 未配置 `EMBEDDING_API_KEY`（或仍为占位符）时，使用内置确定性演示向量，可完整体验切块、双路检索、引用高亮流程，但检索语义质量不代表真实效果
- 未配置 `LLM_API_KEY` 时退化为纯检索模式，返回检索片段与引用，不生成自然语言回答
- 配置有效的 `MINERU_API_TOKEN` 后才能上传解析真实 PDF

## 配置说明

- `PARSER_DEFAULT`：`mineru`（云API）或 `minicpm`（本地 MiniCPM-OCR SDK，需 `pip install minicpm-ocr` 并部署识别服务，配置 `MINICPM_API_URL`=服务地址、`MINICPM_MODEL_NAME`、可选 `MINICPM_LAYOUT_DEVICE`，参考 https://github.com/OpenBMB/MiniCPM-OCR）
- Embedding/LLM 均为 OpenAI 兼容接口（可指向 OpenAI、DeepSeek、硅基流动等）
- `RERANK_BASE_URL` 配置后自动启用重排（如硅基流动 `https://api.siliconflow.cn/v1` + `BAAI/bge-reranker-v2-m3`）
- 未配置 `LLM_API_KEY` 时退化为纯检索模式，仍可验证引用高亮链路
- 数据默认存于 `backend/data/`（PDF原件、解析结果、chunk元数据、Qdrant、BM25索引）

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/documents | 上传PDF（异步解析索引） |
| GET | /api/documents | 文档列表 |
| DELETE | /api/documents/{id} | 删除文档及索引 |
| GET | /api/documents/{id}/file | PDF原件 |
| POST | /api/chat | 问答，返回答案+引用（页码、归一化bbox、原文） |

## 检索链路

查询 → 向量召回(top20) + BM25召回(top20) → RRF融合(0.7/0.3) → 可选Cross-Encoder重排+阈值裁剪 → top8 → 同父块去重、父块补上下文 → LLM生成带[n]引用 → 前端点击编号跳转PDF页并高亮（bbox优先，文本匹配兜底）
