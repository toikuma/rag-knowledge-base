# RAG Knowledge Base

PDF 知识库 RAG 服务：MinerU / MiniCPM-OCR 解析 → LlamaIndex 切块（携带页码+bbox）→ Qdrant + BM25 双路索引 → 可配置融合检索 + Rerank → 带引用的问答 → PDF 原文跳转高亮。

RAG 引擎基于 **LlamaIndex**（非自研），切块/检索/后处理/查询变换均通过 `backend/rag_config.toml` 配置切换，融合了 RAGFlow（加权融合、标题层级）、QAnything（父子块补上下文、分差裁剪）、kotaemon（召回放大、MMR）等开源项目的成熟实践。

## 架构

```
backend/app/rag/   LlamaIndex 引擎层（配置驱动）
  ├─ settings.py        内网 bge-m3 embedding + LLM 接入
  ├─ nodes.py           MinerU block → TextNode（kb_doc/page_idx/bbox/标题层级），页眉频率过滤
  ├─ indexing.py        Qdrant 向量 + docstore 持久化，增删
  ├─ bm25.py            中文 BM25 适配器（jieba + rank_bm25，BaseRetriever）
  ├─ retrievers.py      检索器工厂：QueryFusion(relative_score/RRF) / Vector / BM25 / MMR
  ├─ postprocess.py     rerank + 阈值/相对分差裁剪(QAnything) + 窗口替换 + 长上下文重排
  ├─ query_transform.py none / HyDE / Step-back
  └─ engine.py          统一接口 index_document / retrieve / delete
backend/app/       parsers、storage、s3store、pipeline、chat、mcp_server、main
frontend/          React + PDF.js（bbox高亮 + 文本匹配兜底）
```

## 检索链路（全部可配置）

查询 → [查询变换] → 向量召回 + BM25 召回 → **QueryFusion 融合（relative_score 归一化加权，默认向量 0.3/词项 0.7）** → [MMR] → [rerank] → [阈值+相对分差裁剪] → 父块补上下文 → LLM 生成 [n] 引用 → 前端点击编号跳转 PDF 页并高亮

### rag_config.toml 关键项

- `chunk.split_type`：sentence / hierarchical / semantic / sentence_window
- `retrieval.retriever`：fusion / vector / bm25
- `retrieval.fusion_mode`：**relative_score**（默认，RAGFlow 加权思想）/ reciprocal_rank（RRF）/ dist_based_score / simple
- `retrieval.vector_weight` / `bm25_weight`：融合权重（默认 0.3 / 0.7）
- `retrieval.similarity_top_k`：首轮召回数（默认 20，召回放大）
- `retrieval.enable_mmr` / `enable_query_expansion`：MMR 多样性 / 多查询扩展
- `postprocess.rerank_enabled` / `rerank_type` / `rerank_top_n`：重排开关、类型（`http` / `jev` / `llm`）、保留条数
  - `http`：任意 OpenAI 风格 `/rerank` 服务（bge-reranker / cohere），配 `RERANK_BASE_URL` + `RERANK_API_KEY`（无鉴权可留空）+ `RERANK_MODEL`
  - `jev`：JEV 专用评分服务 `/systemone`，配 `JEV_BASE_URL` / `JEV_API_KEY` / `JEV_MODEL`
  - `llm`：通用 LLM few-shot 选择，复用 `LLM_*` 配置
- `postprocess.score_threshold` / `relative_score_gap`：绝对阈值 / 相对分差裁剪
- `query_transform.type`：none / hyde / stepback

改完配置重启后端生效。索引结构（如切块方式）变更需重建文档索引。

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

## MinIO 对象存储（可选）

配置 `S3_ENDPOINT` 后启用：PDF 原件存 MinIO，启动时自动建 bucket、迁移本地旧文件；前端和 MCP 均通过预签名 URL 直读 MinIO，失败自动降级到本服务文件接口。

```bash
# 方式一：本机二进制（当前环境使用）
brew install minio
MINIO_ROOT_USER=<随机> MINIO_ROOT_PASSWORD=<随机> \
  minio server --address 127.0.0.1:9000 --console-address 127.0.0.1:9001 ~/.local/share/minio-data

# 方式二：Docker（镜像可拉取的环境）
docker compose up -d
```

CORS 说明：MinIO 不支持 S3 PutBucketCors API，默认放行所有源（已实测预检 204、Range 可用）；生产环境用 `MINIO_API_CORS_ALLOW_ORIGIN` 收紧。AWS S3/OSS 则自动通过 PutBucketCors 写入 `CORS_ORIGINS` 规则。

## MCP 服务

同进程挂载于 `http://localhost:8000/mcp`（Streamable HTTP），提供 4 个工具：

| 工具 | 说明 |
|---|---|
| `list_documents` | 文档列表 |
| `search_knowledge` | 混合检索，返回文本 + page_idx + bboxes + pdf_url |
| `get_document_url` | 获取 PDF 预签名地址（expires 可调） |
| `get_citation` | 按 chunk_id 返回完整渲染数据包（pdf_url + 页码 + bbox + 原文） |

外部服务渲染约定：`page_idx` 从 0 起，`bboxes` 为 0~1 归一化坐标，PDF.js 加载 `pdf_url` 后按 `left=x0*页宽, top=y0*页高` 画高亮框即可。列表型返回在 `structuredContent.result`，单对象返回直接 JSON 解析 content 文本。

- stdio 模式：`python -m app.mcp_server`（注意：本地 Qdrant 文件模式为单进程锁，stdio 需先停止 web 服务，或改用 `QDRANT_URL` 服务器模式）
- 可选鉴权：配置 `MCP_API_KEY` 后 HTTP 模式要求 `Authorization: Bearer <key>`
- 未启用 MinIO 时 `pdf_url` 为本服务文件地址（`SERVICE_PUBLIC_URL`），契约不变

## 配置说明

- `PARSER_DEFAULT`：`mineru`（云API）或 `minicpm`（本地 MiniCPM-OCR SDK，需 `pip install minicpm-ocr` 并部署识别服务，配置 `MINICPM_API_URL`=服务地址、`MINICPM_MODEL_NAME`、可选 `MINICPM_LAYOUT_DEVICE`，参考 https://github.com/OpenBMB/MiniCPM-OCR）
- Embedding/LLM 均为 OpenAI 兼容接口（可指向 OpenAI、DeepSeek、硅基流动等）
- `RERANK_BASE_URL` 配置后自动启用重排（如硅基流动 `https://api.siliconflow.cn/v1` + `BAAI/bge-reranker-v2-m3`；内网 bge 服务 `http://192.168.30.2:8197/v1` + `bge-reranker-v2-m3`，无需 Key）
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
