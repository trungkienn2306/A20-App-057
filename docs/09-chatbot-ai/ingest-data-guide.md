# Hướng dẫn ingest dữ liệu UET vào Neo4j

Tài liệu này mô tả cách ingest các file markdown trong `apps/ai-worker/data/UET_DOC/` vào canonical knowledge graph và Neo4j.

## 1. Luồng ingest hiện tại

Pipeline nằm ở `apps/ai-worker/scripts/ingest_uet_docs.py`:

1. Load markdown từ `apps/ai-worker/data/UET_DOC/`.
2. Validate file:
   - chỉ nhận `.md`
   - path phải nằm dưới `data/UET_DOC`
   - giới hạn kích thước bởi `MAX_INGEST_FILE_BYTES`
   - đọc UTF-8 strict
3. Chunk markdown theo cấu trúc tài liệu:
   - chương
   - điều
   - khoản/điểm nếu có
   - giữ nguyên markdown table thành chunk riêng
4. Build `CanonicalKG` gồm `Document`, `Chunk`, `Entity`, `Relation`.
5. Nếu bật `--with-llm`:
   - enrich document/chunk metadata
   - extract entity/relation
   - track input/output tokens, latency, estimated cost
6. Ghi vào Neo4j:
   - `(:Document)-[:HAS_CHUNK]->(:Chunk)`
   - `(:Chunk)-[:MENTIONS]->(:Entity)`
   - semantic relations như `AMENDS`, `APPLIES_TO`, `REQUIRES`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, ...

## 2. Cấu hình cần có

Cấu hình nằm trong `apps/ai-worker/.env`.

Các biến chính:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=neo4j_password
LIGHTRAG_WORKING_DIR=data/lightrag

INGEST_BASE_URL=http://localhost:8317/v1
INGEST_API_KEY=proxypal-local
INGEST_MODEL=gpt-5.4-mini
INGEST_INPUT_COST_PER_1M_TOKENS=0.75
INGEST_OUTPUT_COST_PER_1M_TOKENS=4.50

EMBEDDING_BASE_URL=https://api.openai.com/v1
EMBEDDING_API_KEY=change_me_embedding_api_key
EMBEDDING_MODEL=text-embedding-3-large
EMBEDDING_DIMENSION=3072
EMBEDDING_BATCH_SIZE=16
MAX_ARTICLE_TOKENS=1000
MAX_CLAUSE_TOKENS=900
CHUNK_OVERLAP=100
MAX_INGEST_FILE_BYTES=10000000
```

Không commit secret thật trong `.env`.

## 3. Chuẩn bị môi trường

Cài dependencies ai-worker nếu chưa có:

```bash
"apps/ai-worker/.venv/Scripts/python.exe" -m pip install -r "apps/ai-worker/requirements.txt"
```

Khởi động hạ tầng local nếu cần:

```bash
docker-compose up -d
```

Tạo constraints/indexes trong Neo4j:

```bash
"apps/ai-worker/.venv/Scripts/python.exe" "apps/ai-worker/scripts/ingest_uet_docs.py" --setup-indexes
```

## 4. Dry-run trước khi ghi Neo4j

Dry-run chỉ build report, không ghi external store:

```bash
"apps/ai-worker/.venv/Scripts/python.exe" "apps/ai-worker/scripts/ingest_uet_docs.py" \
  --file "data/UET_DOC/Dieu chinh quy dinh khen thuong 2025.pdf.md" \
  --dry-run
```

Kết quả sẽ có dạng:

```json
{
  "reports": [
    {
      "document": "Dieu chinh quy dinh khen thuong 2025.pdf.md",
      "chunks": 4,
      "tables": 0,
      "text_chunks": 4,
      "entities": 0,
      "relations": 0,
      "latency_ms": {
        "load_markdown": 0.32,
        "chunking": 3.57
      },
      "llm_usage": {
        "input_tokens": 0,
        "output_tokens": 0,
        "estimated_cost_usd": 0.0
      }
    }
  ]
}
```

## 5. Ingest 1 file với LLM

Luôn ingest thử 1 file trước khi ingest toàn bộ.

```bash
"apps/ai-worker/.venv/Scripts/python.exe" "apps/ai-worker/scripts/ingest_uet_docs.py" \
  --file "data/UET_DOC/Dieu chinh quy dinh khen thuong 2025.pdf.md" \
  --with-llm
```

Report sẽ gồm:

| Field | Ý nghĩa |
|---|---|
| `chunks` | số chunk tạo được |
| `tables` | số table chunk |
| `entities` | số entity do LLM extract |
| `relations` | số relation do LLM extract |
| `latency_ms.load_markdown` | thời gian đọc file |
| `latency_ms.chunking` | thời gian chunking |
| `latency_ms.metadata_enrichment` | thời gian LLM enrich metadata |
| `latency_ms.kg_extraction` | thời gian LLM extract graph |
| `latency_ms.neo4j_write` | thời gian ghi Neo4j |
| `llm_usage.input_tokens` | input tokens |
| `llm_usage.output_tokens` | output tokens |
| `llm_usage.estimated_cost_usd` | chi phí ước tính |

## 6. Validate sau khi ingest

Validate base counts không chạy lại LLM:

```bash
"apps/ai-worker/.venv/Scripts/python.exe" "apps/ai-worker/scripts/ingest_uet_docs.py" \
  --file "data/UET_DOC/Dieu chinh quy dinh khen thuong 2025.pdf.md" \
  --validate-only
```

Nếu ingest đã thành công, report nên có:

```json
{
  "neo4j": {
    "documents": 1,
    "chunks": 4,
    "tables": 0,
    "entities": 8,
    "relations": 6
  },
  "validated": true,
  "graph_enriched": true
}
```

Không nên dùng `--validate-only --with-llm` để so exact count với lần ingest trước, vì lệnh đó gọi LLM lại và output có thể không deterministic.

## 7. Kiểm tra metadata trong Neo4j

Sau khi ingest, các node/relationship có metadata mới:

### Document

- `doc_id`
- `document_name`
- `source_path`
- `content_hash`
- `document_type`
- `issuer`
- `issued_date`
- `effective_date`
- `metadata_json`
- `indexed_at`

### Chunk

- `doc_id`
- `chunk_id`
- `content`
- `legal_path`
- `page_start`
- `page_end`
- `chunk_hash`
- `level`
- `is_table`
- `embedding_text`
- `embedding`
- `text_part`
- `clause_no`
- `point_label`
- `keywords`
- `document_name`
- `source_path`
- `decision_no`
- `issued_date`
- `chapter`
- `article`
- `chunking_strategy`
- `table_id`
- `table_kind`
- `merged_from_fragments`
- `n_cols`
- `pages`
- `chunk_type`
- `audience`
- `topics`
- `summary`
- `evidence_text`
- `confidence`
- `metadata_json`
- `indexed_at`

### Entity

- `entity_id`
- `name`
- `normalized_name`
- `entity_type`
- `aliases`
- `description`
- `confidence`
- `source_chunk_ids`
- `metadata_json`
- `indexed_at`
- `last_indexed_at`

### Semantic relations

- `doc_id`
- `relation_key`
- `relation_type`
- `target_entity_id`
- `description`
- `source_chunk_ids`
- `keywords`
- `weight`
- `evidence_text`
- `confidence`
- `metadata_json`
- `indexed_at`

Query nhanh:

```cypher
MATCH (d:Document)-[:HAS_CHUNK]->(c:Chunk)
RETURN d.document_name,
       d.document_type,
       d.indexed_at,
       c.legal_path,
       c.chunk_type,
       c.audience,
       c.topics,
       c.summary,
       c.indexed_at
LIMIT 5;
```

Kiểm tra relation types:

```cypher
MATCH ()-[r]->()
RETURN type(r) AS type, count(*) AS count
ORDER BY type;
```

## 8. Xóa data Neo4j để index lại từ đầu

Lệnh này xóa toàn bộ nodes/relationships hiện tại nhưng giữ constraints/indexes.

```bash
"apps/ai-worker/.venv/Scripts/python.exe" - <<'PY'
from pathlib import Path
import sys

ai_worker_dir = Path("apps/ai-worker").resolve()
sys.path.insert(0, str(ai_worker_dir))

from neo4j import GraphDatabase
from src.rag.config import RagSettings

settings = RagSettings()
with GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)) as driver:
    with driver.session() as session:
        before = session.run(
            "MATCH (n) OPTIONAL MATCH ()-[r]->() "
            "RETURN count(DISTINCT n) AS nodes, count(DISTINCT r) AS relationships"
        ).single()
        session.run("MATCH (n) DETACH DELETE n").consume()
        after = session.run(
            "MATCH (n) OPTIONAL MATCH ()-[r]->() "
            "RETURN count(DISTINCT n) AS nodes, count(DISTINCT r) AS relationships"
        ).single()

print({
    "before": {"nodes": before["nodes"], "relationships": before["relationships"]},
    "after": {"nodes": after["nodes"], "relationships": after["relationships"]},
})
PY
```

## 9. Ingest toàn bộ file đã cấu hình

Sau khi 1 file đã ingest và validate OK, ingest toàn bộ danh sách trong script:

```bash
"apps/ai-worker/.venv/Scripts/python.exe" "apps/ai-worker/scripts/ingest_uet_docs.py" \
  --all \
  --with-llm
```

Nếu muốn bỏ qua file đầu tiên đã validate:

```bash
"apps/ai-worker/.venv/Scripts/python.exe" "apps/ai-worker/scripts/ingest_uet_docs.py" \
  --all \
  --skip-validated-first \
  --with-llm
```

## 10. Troubleshooting

| Vấn đề | Cách xử lý |
|---|---|
| `File not found` | Kiểm tra file nằm trong `apps/ai-worker/data/UET_DOC/` và path truyền tương đối từ `apps/ai-worker` như `data/UET_DOC/file.md` |
| `Only markdown files can be ingested` | Chỉ dùng file `.md` |
| `Markdown file is too large` | Tăng `MAX_INGEST_FILE_BYTES` nếu file hợp lệ và đủ tài nguyên |
| Neo4j connection failed | Kiểm tra `docker-compose up -d`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` |
| LLM call failed | Kiểm tra `INGEST_BASE_URL`, `INGEST_API_KEY`, `INGEST_MODEL` |
| Embedding request failed | Kiểm tra `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL`; endpoint local chat có thể không hỗ trợ `/embeddings` |
| `validated=false` khi dùng `--validate-only --with-llm` | Không dùng `--with-llm` khi validate exact count; LLM output có thể khác lần ingest |
