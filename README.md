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
