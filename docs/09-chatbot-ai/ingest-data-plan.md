# Plan triển khai ingest UET Markdown vào Neo4j + LightRAG Custom KG

## 1. Tóm tắt yêu cầu


| Hạng mục                        | Quyết định                                                                                        |
| ------------------------------- | ------------------------------------------------------------------------------------------------- |
| Hướng ingest                    | Option B: custom chunking → canonical Neo4j graph → LightRAG `insert_custom_kg()`                 |
| Không dùng                      | Không đưa raw `.md` vào `rag.ainsert()` vì LightRAG sẽ tự re-chunk                                |
| Graph DB                        | Neo4j chạy bằng Docker trong `docker-compose.yml`                                                 |
| Neo4j image đề xuất             | `neo4j:2026.04.0` Community                                                                       |
| LLM                             | `gpt-5.4-mini`, temperature `0`                                                                   |
| Embedding                       | `text-embedding-3-large`, dimension `3072`                                                        |
| Chunking                        | Giữ table nguyên 1 chunk; text chunk theo `Chương → Điều → Khoản → Điểm`; fallback sentence split |
| Metadata enrichment             | Có, chạy trước entity/relation extraction                                                         |
| File ingest trước               | `apps/ai-worker/data/UET_DOC/datalab-output-Quy dinh khen thuong tai Truong DHCN 2023.pdf.md`     |
| File ingest sau khi kiểm tra OK | 3 file UET_DOC còn lại được liệt kê ở mục 10                                                       |


## 2. Căn cứ chọn Neo4j Docker


| Tiêu chí         | Kết luận                                                                                                          |
| ---------------- | ----------------------------------------------------------------------------------------------------------------- |
| Image chính thức | Dùng image Docker Hub chính thức `neo4j`                                                                          |
| Version          | Pin version cụ thể `neo4j:2026.04.0`, tránh dùng `latest` để reproducible                                         |
| Edition          | Chọn Community trước vì local ingestion/dev chưa cần Enterprise                                                   |
| Enterprise       | Chỉ dùng `neo4j:2026.04.0-enterprise` nếu cần tính năng Enterprise; phải set `NEO4J_ACCEPT_LICENSE_AGREEMENT=yes` |
| Auth             | Set `NEO4J_AUTH=neo4j/${NEO4J_PASSWORD:-neo4j_password}` ngay từ lần init đầu                                     |
| Persistence      | Mount volume vào `/data` để dữ liệu không mất khi restart container                                               |
| Ports            | Browser `7474`, Bolt `7687`                                                                                       |
| Compose          | Thêm service `neo4j` vào `docker-compose.yml` hiện có                                                             |


## 3. Kiến trúc dữ liệu mục tiêu

```mermaid
flowchart TD
    A[Markdown UET_DOC] --> B[Normalize + page marker parser]
    B --> C[Table protector + merger]
    C --> D[Hybrid legal chunker]
    D --> E[Metadata enrichment]
    E --> F[Entity extraction]
    F --> G[Relation extraction]
    G --> H[Canonical KG]
    H --> I[Neo4j writer]
    H --> J[LightRAG insert_custom_kg]
    I --> K[Hybrid retrieval: vector + keyword + graph]
    J --> K
```


## 4. Bố trí code trong `apps/ai-worker`

```text
apps/
  ai-worker/
    src/
      rag/
        config.py
        ingestion/
          markdown_normalizer.py
          table_parser.py
          hierarchy_parser.py
          chunker.py
          metadata.py
        kg/
          schema.py
          ids.py
          metadata_enricher.py
          extractor.py
          normalizer.py
          neo4j_constraints.py
          neo4j_writer.py
          neo4j_queries.py
          lightrag_client.py
          lightrag_mapper.py
          lightrag_writer.py
        retrieval/
          hybrid_search.py
          graph_expansion.py
          reranker.py
        llm/
          prompts.py
          client.py
    scripts/
      ingest_uet_docs.py
```

| Nhóm | Vai trò |
| ---- | ------- |
| `rag/ingestion` | Parse markdown, bảo vệ table, chunk theo cấu trúc văn bản pháp quy |
| `rag/kg` | Canonical schema, ID strategy, metadata enrichment, extraction, Neo4j và LightRAG adapters |
| `rag/retrieval` | Hybrid search, graph expansion, rerank và smoke validation retrieval |
| `rag/llm` | Prompt, LLM client, JSON parsing/validation dùng chung cho enrichment và extraction |
| `scripts/` | CLI orchestration để dry-run, ingest, validate từng file hoặc batch |


## 5. Neo4j schema đề xuất

### 4.1 Node labels


| Label        | Vai trò                  | Key properties                                                                                                       |
| ------------ | ------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| `Document`   | Tài liệu gốc             | `doc_id`, `document_name`, `source_path`, `content_hash`, `document_type`, `issuer`, `issued_date`, `effective_date` |
| `Chapter`    | Chương                   | `chapter_id`, `title`, `order`                                                                                       |
| `Article`    | Điều                     | `article_id`, `title`, `article_no`, `order`                                                                         |
| `Chunk`      | Base label cho mọi chunk | `chunk_id`, `content`, `embedding_text`, `chunk_hash`, `level`, `is_table`, `page_start`, `page_end`, `confidence`   |
| `TextChunk`  | Text chunk               | `clause_no`, `point_label`, `text_part`, `chunk_type`, `legal_path`                                                  |
| `TableChunk` | Table chunk              | `table_id`, `table_title`, `columns`, `row_count`, `merged_from_fragments`, `table_summary`                          |
| `Entity`     | Thực thể tri thức        | `entity_id`, `name`, `normalized_name`, `entity_type`, `aliases`, `description`, `confidence`                        |


### 4.2 Relationships


| Relationship                                                                                                                   | Ý nghĩa                              |
| ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------ |
| `(Document)-[:HAS_CHAPTER]->(Chapter)`                                                                                         | Tài liệu chứa chương                 |
| `(Chapter)-[:HAS_ARTICLE]->(Article)`                                                                                          | Chương chứa điều                     |
| `(Article)-[:HAS_CHUNK]->(Chunk)`                                                                                              | Điều chứa chunk                      |
| `(Chunk)-[:NEXT]->(Chunk)`                                                                                                     | Thứ tự tuyến tính để mở rộng context |
| `(Chunk)-[:MENTIONS]->(Entity)`                                                                                                | Chunk nhắc tới entity                |
| `(Entity)-[:RELATES_TO {relation_type, description, keywords, weight, evidence_text, source_chunk_ids, confidence}]->(Entity)` | Quan hệ tri thức                     |


### 4.3 Index/constraint


| Loại                                                                       | Mục đích                                     |
| -------------------------------------------------------------------------- | -------------------------------------------- |
| Unique `Document.doc_id`                                                   | Idempotent document ingest                   |
| Unique `Chunk.chunk_id`                                                    | Chống duplicate chunk                        |
| Unique `Entity.entity_id`                                                  | Merge entity ổn định                         |
| Full-text index trên `Chunk.content`, `Chunk.legal_path`, `Chunk.keywords` | Keyword/BM25 search                          |
| Full-text index trên `Entity.name`, `Entity.aliases`, `Entity.description` | Entity lookup                                |
| Vector index trên `Chunk.embedding` dimension `3072`                       | Semantic search với `text-embedding-3-large` |


## 6. Metadata enrichment

### 5.1 Document metadata


| Field            | Ví dụ                                                  | Cách lấy                                    |
| ---------------- | ------------------------------------------------------ | ------------------------------------------- |
| `document_type`  | `quy_dinh`, `quy_che`, `dieu_chinh`                    | Rule-based từ filename/title + LLM validate |
| `issuer`         | `Trường Đại học Công nghệ`, `ĐHQGHN`                   | Header/title/body evidence                  |
| `scope`          | `khen_thuong`, `cong_tac_sinh_vien`, `dao_tao_dai_hoc` | Rule-based + LLM                            |
| `decision_no`    | `32/QĐ-ĐHQGHN`, `3626/QĐ-ĐHQGHN`                       | Regex                                       |
| `issued_date`    | `2017-01-05`                                           | Regex + normalize date                      |
| `effective_date` | nếu có                                                 | Regex + LLM evidence                        |
| `source_type`    | `pdf_md_export`                                        | Static từ pipeline                          |


### 5.2 Chunk metadata


| Field            | Mục đích                                                                                    |
| ---------------- | ------------------------------------------------------------------------------------------- |
| `legal_path`     | Citation dạng `Chương I > Điều 2 > Khoản 1 > Điểm a`                                        |
| `chunk_type`     | Rerank theo intent: `definition`, `procedure`, `requirement`, `penalty`, `table`, `general` |
| `audience`       | Filter theo vai trò: `student`, `staff`, `admin`, `department`                              |
| `topics`         | Graph/hybrid search: `khen thưởng`, `kỷ luật`, `điểm rèn luyện`, `xét tốt nghiệp`           |
| `keywords`       | Full-text search                                                                            |
| `aliases`        | Mapping thuật ngữ viết tắt như `SV`, `ĐHQGHN`, `ĐHCN`                                       |
| `summary`        | 1-2 câu dùng cho rerank/context                                                             |
| `embedding_text` | `title + legal_path + summary + content/table_summary`                                      |
| `evidence_text`  | Đoạn gốc chứng minh metadata LLM sinh ra                                                    |
| `confidence`     | Lọc metadata không chắc chắn                                                                |


### 5.3 Table metadata


| Field                     | Mục đích                                  |
| ------------------------- | ----------------------------------------- |
| `table_title`             | Tăng chất lượng retrieval                 |
| `table_subject`           | Link topic/entity                         |
| `columns`                 | Query theo cột                            |
| `row_count`               | Kiểm tra chất lượng parse                 |
| `table_summary`           | Embed table lớn mà vẫn giữ full table gốc |
| `contains_penalty_matrix` | Nhận diện bảng hình thức xử lý/kỷ luật    |
| `key_entities`            | Link với graph                            |
| `merged_from_fragments`   | Debug chunking                            |


## 7. Phase triển khai

### Phase 1 — Hạ tầng Neo4j Docker + cấu hình


| Step | File/Area                                     | Việc cần làm                                                                                                                                                                                                                                          | Acceptance criteria                         |
| ---- | --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 1.1  | `docker-compose.yml`                          | Thêm service `neo4j` dùng `neo4j:2026.04.0` Community                                                                                                                                                                                                 | `docker-compose up -d neo4j` chạy được      |
| 1.2  | `docker-compose.yml`                          | Expose `7474`, `7687`, mount `neo4j_data:/data`, thêm healthcheck                                                                                                                                                                                     | Container healthy                           |
| 1.3  | `.env.example`, `apps/ai-worker/.env.example` | Thêm `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `LIGHTRAG_WORKING_DIR`, `INGEST_MODEL=gpt-5.4-mini`, INGEST_BASE_URL= [http://localhost:8317/v1](http://localhost:8317/v1),INGEST_API_KEY=proxypal-local`EMBEDDING_MODEL=text-embedding-3-large` | Không commit secret thật                    |
| 1.4  | `apps/ai-worker/requirements.txt`             | Thêm `neo4j`, `lightrag`, dependency embedding/tokenizer nếu cần                                                                                                                                                                                      | `pip install -r requirements.txt` OK        |
| 1.5  | `apps/ai-worker/src/rag/config.py`           | Thêm settings cho Neo4j/LightRAG/model/chunking                                                                                                                                                                                                       | Config fail-fast nếu thiếu secret cần thiết |


### Phase 2 — Canonical schema và ID strategy


| Step | File/Area                         | Việc cần làm                                                                                                  | Acceptance criteria         |
| ---- | --------------------------------- | ------------------------------------------------------------------------------------------------------------- | --------------------------- |
| 2.1  | `apps/ai-worker/src/rag/kg/schema.py` | Tạo Pydantic/dataclass models: `SourceDocument`, `Chunk`, `Entity`, `Relation`, `CanonicalKG`, `EvidenceSpan` | Type rõ, immutable-friendly |
| 2.2  | `apps/ai-worker/src/rag/kg/ids.py`    | Tạo deterministic IDs từ path normalized + hierarchy + page + content hash                                    | Re-ingest không đổi ID      |
| 2.3  | Tests                             | Unit test ID/schema/confidence/evidence                                                                       | Test pass                   |


### Phase 3 — Port chunking từ notebook thành module production


| Step | File/Area                                             | Việc cần làm                                                                | Acceptance criteria                 |
| ---- | ----------------------------------------------------- | --------------------------------------------------------------------------- | ----------------------------------- |
| 3.1  | `apps/ai-worker/src/rag/ingestion/markdown_normalizer.py` | Normalize newline, HTML escape, page marker, heading                        | Không phá markdown table            |
| 3.2  | `apps/ai-worker/src/rag/ingestion/table_parser.py`        | Detect table, merge table fragments qua page marker, giữ table nguyên chunk | Table không bị split                |
| 3.3  | `apps/ai-worker/src/rag/ingestion/hierarchy_parser.py`    | Parse `Chương`, `Điều`, `Khoản`, `Điểm`                                     | Metadata hierarchy đúng             |
| 3.4  | `apps/ai-worker/src/rag/ingestion/chunker.py`             | Sinh `TextChunk`/`TableChunk`, fallback sentence split cho text dài         | Output chunk ổn định                |
| 3.5  | Tests                                                 | Golden tests trên file khen thưởng 2023                                     | Chunk count/table count có snapshot |


### Phase 4 — Metadata enrichment


| Step | File/Area                                    | Việc cần làm                                                                                        | Acceptance criteria                             |
| ---- | -------------------------------------------- | --------------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| 4.1  | `apps/ai-worker/src/rag/ingestion/metadata.py`   | Enrich deterministic metadata: file name, hash, page, legal path, article/clause/point              | 100% chunk có metadata bắt buộc                 |
| 4.2  | `apps/ai-worker/src/rag/kg/metadata_enricher.py` | Dùng `gpt-5.4-mini` enrich `document_type`, `scope`, `audience`, `topics`, `summary`, table summary | Mọi field LLM có `evidence_text` + `confidence` |
| 4.3  | Tests                                        | Validate metadata required fields và confidence range                                               | Test pass                                       |


### Phase 5 — Entity/relation extraction


| Step | File/Area                             | Việc cần làm                                                                                                                               | Acceptance criteria             |
| ---- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------- |
| 5.1  | `apps/ai-worker/src/rag/llm/prompts.py`    | Prompt strict JSON schema tiếng Việt cho academic/legal docs                                                                               | Output parse được               |
| 5.2  | `apps/ai-worker/src/rag/kg/extractor.py`  | Extract entities/relations từ enriched chunks bằng `gpt-5.4-mini`                                                                          | Có retry + validation           |
| 5.3  | `apps/ai-worker/src/rag/kg/normalizer.py` | Normalize không dấu, dedupe entity, merge aliases/evidence bất biến                                                                        | Không duplicate entity phổ biến |
| 5.4  | Relation taxonomy                     | Ưu tiên `PART_OF`, `APPLIES_TO`, `REQUIRES`, `PROHIBITS`, `VIOLATION_LEADS_TO`, `DEFINED_BY`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, `AMENDS` | Relation có type chuẩn          |
| 5.5  | Tests                                 | Unit test normalizer + schema validation                                                                                                   | Test pass                       |


### Phase 6 — Ghi canonical graph vào Neo4j


| Step | File/Area                                    | Việc cần làm                                                                        | Acceptance criteria    |
| ---- | -------------------------------------------- | ----------------------------------------------------------------------------------- | ---------------------- |
| 6.1  | `apps/ai-worker/src/rag/kg/neo4j_constraints.py` | Tạo constraints/indexes/full-text/vector index                                      | Script chạy idempotent |
| 6.2  | `apps/ai-worker/src/rag/kg/neo4j_writer.py`      | Ghi `Document`, `Chapter`, `Article`, `Chunk`, `Entity`, relationships bằng `MERGE` | Re-run không duplicate |
| 6.3  | `apps/ai-worker/src/rag/kg/neo4j_queries.py`     | Query validate counts, chunk by doc, entity by doc, top relations                   | Có report kiểm tra     |
| 6.4  | Integration tests                            | Test với Neo4j Docker                                                               | Pass trên local Docker |


### Phase 7 — Đồng bộ LightRAG bằng `insert_custom_kg()`


| Step | File/Area                                  | Việc cần làm                                                                     | Acceptance criteria          |
| ---- | ------------------------------------------ | -------------------------------------------------------------------------------- | ---------------------------- |
| 7.1  | `apps/ai-worker/src/rag/kg/lightrag_client.py` | Init LightRAG với `gpt-5.4-mini`, `text-embedding-3-large`, embedding dim `3072` | Init storage OK              |
| 7.2  | `apps/ai-worker/src/rag/kg/lightrag_mapper.py` | Map canonical KG sang `{chunks, entities, relationships}`                        | Payload đúng schema LightRAG |
| 7.3  | `apps/ai-worker/src/rag/kg/lightrag_writer.py` | Gọi `insert_custom_kg()`                                                         | Không dùng `ainsert()`       |
| 7.4  | Tests                                      | Unit test mapper đảm bảo `source_id`, `file_path`, `keywords`, `weight` đầy đủ   | Test pass                    |


### Phase 8 — CLI ingest theo thứ tự kiểm soát


| Step | File/Area                                   | Việc cần làm                                                                              | Acceptance criteria             |
| ---- | ------------------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------- |
| 8.1  | `apps/ai-worker/scripts/ingest_uet_docs.py` | CLI flags: `--file`, `--all`, `--dry-run`, `--validate-only`, `--setup-indexes`, `--skip-validated-first` | Có thể chạy từng file và setup index riêng |
| 8.2  | `apps/ai-worker/src/rag/ingestion/report.py` | Xuất JSON report: chunks, tables, entities, relations, failed chunks, token/cost estimate | Report dễ audit |
| 8.3  | Setup Neo4j indexes                         | Chạy constraints/full-text/vector indexes trước khi ingest dữ liệu                         | Index script idempotent, chạy lại không lỗi |
| 8.4  | First-file dry-run                          | Dry-run file khen thưởng 2023 trước                                                        | Report chunk/table/entity/relation hợp lý |
| 8.5  | First-file ingest + validate                | Ingest và validate file khen thưởng 2023                                                   | Validate OK trước khi chạy tiếp |
| 8.6  | Batch ingest remaining                      | Chỉ sau khi first-file validate OK, ingest 3 file còn lại bằng `--all --skip-validated-first` | Có report từng file, không re-ingest file đầu nếu đã pass |


### Phase 9 — Retrieval validation


| Step | Việc cần làm               | Acceptance criteria                                                                         |
| ---- | -------------------------- | ------------------------------------------------------------------------------------------- |
| 9.1  | Vector search validation   | Query semantic tìm đúng chunk liên quan                                                     |
| 9.2  | Full-text validation       | Query keyword/số quyết định/Điều/Khoản tìm đúng citation                                    |
| 9.3  | Graph expansion validation | Query entity như `khen thưởng`, `kỷ luật`, `điểm rèn luyện` mở rộng được relation liên quan |
| 9.4  | Answer validation          | Response có `document_name`, `legal_path`, `page_start/page_end`, evidence                  |


## 8. Lệnh validation dự kiến


| Mục đích            | Command                                                                                                                                                        |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Start Neo4j         | `docker-compose up -d neo4j`                                                                                                                                   |
| Kiểm tra container  | `docker ps --filter name=ai20k_neo4j`                                                                                                                          |
| Cài dependencies    | `cd apps/ai-worker && source .venv/Scripts/activate && pip install -r requirements.txt`                                                                        |
| Unit tests          | `cd apps/ai-worker && pytest tests/unit/ -q`                                                                                                                   |
| Integration tests   | `cd apps/ai-worker && pytest tests/integration/ -q`                                                                                                            |
| Coverage            | `cd apps/ai-worker && pytest --cov=src --cov-report=term-missing`                                                                                              |
| Setup indexes       | `cd apps/ai-worker && python scripts/ingest_uet_docs.py --setup-indexes`                                                                                       |
| Dry-run first file  | `cd apps/ai-worker && python scripts/ingest_uet_docs.py --file "data/UET_DOC/datalab-output-Quy dinh khen thuong tai Truong DHCN 2023.pdf.md" --dry-run`       |
| Ingest first file   | `cd apps/ai-worker && python scripts/ingest_uet_docs.py --file "data/UET_DOC/datalab-output-Quy dinh khen thuong tai Truong DHCN 2023.pdf.md"`                 |
| Validate first file | `cd apps/ai-worker && python scripts/ingest_uet_docs.py --file "data/UET_DOC/datalab-output-Quy dinh khen thuong tai Truong DHCN 2023.pdf.md" --validate-only` |
| Ingest remaining    | `cd apps/ai-worker && python scripts/ingest_uet_docs.py --all --skip-validated-first`                                                                          |


## 9. Test plan


| Test group                     | Nội dung                                                                   |
| ------------------------------ | -------------------------------------------------------------------------- |
| Unit: markdown normalizer      | Page marker, heading normalization, không phá table                        |
| Unit: table parser             | Detect table, merge continuation table, giữ full table chunk               |
| Unit: hierarchy parser         | Parse đúng `Chương`, `Điều`, `Khoản`, `Điểm`                               |
| Unit: chunker                  | Text/table chunk IDs ổn định, fallback split đúng                          |
| Unit: metadata                 | Required metadata, confidence, evidence                                    |
| Unit: extractor                | JSON schema validation, retry, reject hallucinated metadata thiếu evidence |
| Unit: LightRAG mapper          | Payload có `chunks`, `entities`, `relationships`, `source_id`, `file_path` |
| Integration: Neo4j writer      | Constraints/indexes, idempotent MERGE, no duplicate on re-run              |
| Integration: first-file ingest | End-to-end ingest file khen thưởng 2023                                    |
| Retrieval smoke test           | Query mẫu trả về đúng chunk/citation                                       |


## 10. Thứ tự ingest dữ liệu

### 9.1 Ingest trước


| Order | File                                                                                          |
| ----- | --------------------------------------------------------------------------------------------- |
| 1     | `apps/ai-worker/data/UET_DOC/datalab-output-Quy dinh khen thuong tai Truong DHCN 2023.pdf.md` |


### 9.2 Sau khi kiểm tra thành công


| Order | File                                                                                                                                 |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------ |
| 2     | `apps/ai-worker/data/UET_DOC/datalab-output-Quy-che-32-ngay-05-1-2017-Quy-che-Cong-tac-sinh-vien-tai-Dai-hoc-Quoc-gia-Ha-Noi.pdf.md` |
| 3     | `apps/ai-worker/data/UET_DOC/datalab-output-Quy-chế-ĐTĐH-3626.pdf.md`                                                                |
| 4     | `apps/ai-worker/data/UET_DOC/datalab-output-Signed.Dieu chinh quy dinh khen thuong 2025.pdf.md`                                      |


## 11. Acceptance criteria tổng


| Điều kiện                                                                                           | Trạng thái |
| --------------------------------------------------------------------------------------------------- | ---------- |
| Neo4j chạy bằng Docker Compose, có persistent volume và healthcheck                                 | [ ]        |
| Pipeline port logic chunking từ notebook sang module production                                     | [ ]        |
| Table markdown luôn là 1 canonical chunk, kể cả table split qua page marker                         | [ ]        |
| Mỗi chunk có `document_name`, `source_path`, `legal_path`, `page_start`, `page_end`, `content_hash` | [ ]        |
| Metadata LLM sinh ra có `evidence_text` và `confidence`                                             | [ ]        |
| Entity/relation có source chunk/page để citation                                                    | [ ]        |
| Neo4j write idempotent, re-ingest không duplicate                                                   | [ ]        |
| LightRAG ingest dùng `insert_custom_kg()`, không dùng `ainsert()` cho raw document                  | [ ]        |
| Neo4j constraints/full-text/vector indexes được setup trước khi ingest dữ liệu                       | [ ]        |
| File khen thưởng 2023 dry-run, ingest và validate thành công trước khi chạy 3 file còn lại          | [ ]        |
| Unit/integration tests pass, coverage phần module mới đạt tối thiểu 80%                             | [ ]        |
| Không commit secrets hoặc `.ai-log/*.jsonl`                                                         | [ ]        |


## 12. Rủi ro và cách giảm thiểu


| Rủi ro                                                  | Mức    | Giảm thiểu                                                                                      |
| ------------------------------------------------------- | ------ | ----------------------------------------------------------------------------------------------- |
| LightRAG API `insert_custom_kg()` thay đổi theo version | High   | Pin version, kiểm tra docs/source trước khi implement, cô lập mapper trong `lightrag_mapper.py` |
| Neo4j version mới không tương thích driver/LightRAG     | Medium | Pin image; nếu lỗi compatibility thì fallback sang Neo4j 5 LTS/community sau khi test           |
| LLM hallucinate metadata pháp lý                        | High   | Yêu cầu evidence, confidence; reject field thiếu evidence; ưu tiên deterministic parser         |
| Table lớn làm embedding/context tốn chi phí             | Medium | Giữ `content` full table, dùng `embedding_text = title + summary + columns + key terms`         |
| Markdown export lỗi heading/table                       | Medium | Golden tests trên 4 file thật; report failed chunks                                             |
| Duplicate entity/relation khi ingest nhiều file         | Medium | Deterministic normalized name + entity type + source evidence merge                             |
| Chi phí LLM khi re-run                                  | Medium | Cache extraction theo `chunk_hash`                                                              |
| Secret bị commit                                        | High   | Chỉ dùng `.env`, update `.env.example` không chứa secret thật                                   |


## 13. Gợi ý query kiểm tra sau ingest


| Query                                                                                | Kỳ vọng                                                                |
| ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------- |
| `Quy định khen thưởng sinh viên ở Trường Đại học Công nghệ gồm những hình thức nào?` | Trả về chunk từ file khen thưởng 2023                                  |
| `Điều kiện để sinh viên được khen thưởng là gì?`                                     | Có citation theo Điều/Khoản nếu có                                     |
| `Sinh viên bị cảnh cáo thì liên quan gì tới điểm rèn luyện?`                         | Graph mở rộng qua entity `cảnh cáo`, `điểm rèn luyện`                  |
| `Quy chế đào tạo đại học 3626 quy định gì về học phần?`                              | Sau batch ingest, trỏ đúng file 3626                                   |
| `Quy định khen thưởng 2025 điều chỉnh nội dung nào?`                                 | Sau batch ingest, nhận diện relation `AMENDS` hoặc nội dung điều chỉnh |


## 14. Điểm cần chốt trước khi implement


| Câu hỏi                                         | Đề xuất mặc định                                                                    |
| ----------------------------------------------- | ----------------------------------------------------------------------------------- |
| Có dùng Neo4j Community trước không?            | Có, dùng `neo4j:2026.04.0`                                                          |
| Có cần reset DB khi dev ingest sai không?       | Có CLI flag riêng `--reset-neo4j-dev`, chỉ chạy khi explicit                        |
| Có lưu full embedding vector trong Neo4j không? | Có, để hỗ trợ vector search trực tiếp trong Neo4j                                   |
| Có cache LLM extraction không?                  | Có, cache theo `chunk_hash` trong working dir LightRAG hoặc local JSONL/cache store |
| Có sinh table row nodes không?                  | Chưa làm mặc định; chỉ bổ sung nếu retrieval trên table full chunk chưa đủ tốt      |


