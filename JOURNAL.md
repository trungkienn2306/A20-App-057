# Weekly Journal

Ghi lại hành trình xây dựng sản phẩm mỗi tuần — những gì đã làm, học được gì, AI giúp như thế nào.

> **Cập nhật mỗi cuối tuần** (trước khi tạo PR). Không cần dài, chỉ cần thật.


## Tuần 1 — 02/04/2026 → 05/04/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- Brainstorm chủ đề dự án: khảo sát 10+ ý tưởng trong lĩnh vực EdTech, HealthTech, GovTech
- Dùng AI (ChatGPT, Perplexity, Gemini) để phân tích thị trường, đánh giá độ khả thi, tính mới
- Chốt hướng đi: **Xử lý đơn từ tự động tại trường đại học** (AI20K-013)
- Xác định techstack: FastAPI + PostgreSQL + Redis (backend), Next.js + Tailwind (frontend), LangChain + GPT-4o + Tesseract (AI)
- Phác thảo sơ bộ các tính năng cốt lõi (OCR, phân loại đơn, định tuyến, cổng sinh viên)

### Khó nhất tuần này

- Chọn chủ đề mất nhiều thời gian vì cả nhóm có nhiều hướng khác nhau — phải dùng AI để so sánh tiêu chí khách quan (độ khó kỹ thuật, tính ứng dụng thực tế, phù hợp 3 tuần build)
- Khó đánh giá liệu OCR tiếng Việt có đủ chính xác để làm sản phẩm demo được không

### AI tool đã dùng


| Tool            | Dùng để làm gì                                                             | Kết quả                                                              |
| --------------- | -------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| ChatGPT, Gemini | Brainstorm ý tưởng, phân tích pros/cons từng chủ đề                        | Tổng hợp nhanh 10+ hướng, có phân tích rõ ràng                       |
| Perplexity      | Khảo sát thực trạng xử lý đơn từ tại trường đại học VN                     | Tìm được pain point cụ thể                                           |


### Học được

- AI giúp brainstorm và khảo sát rất hiệu quả nhưng vẫn cần cả nhóm đồng thuận về hướng đi cuối cùng
- Perplexity tốt hơn Google Search khi cần tổng hợp dữ liệu thực tế từ nhiều nguồn
- Nên chốt techstack sớm dựa trên kinh nghiệm thực tế của team, không chỉ theo lý thuyết

### Nếu làm lại, sẽ làm khác

- Đặt tiêu chí chọn chủ đề rõ ràng từ đầu (score matrix) thay vì thảo luận mở
- Dành 1 ngày riêng để mỗi người tự nghiên cứu rồi mới họp chung

### Kế hoạch tuần tới

- Viết Research Brief và PRD chi tiết
- Thiết kế database schema, API spec
- Phân công nhiệm vụ cụ thể cho từng thành viên
- Hoàn thiện toàn bộ docs trước khi bắt tay code

---

## Tuần 2 — 06/04/2026 → 12/04/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- Viết Research Brief (AI20K-013) — phân tích bối cảnh, pain point, đối thủ, cơ hội
- Hoàn thiện PRD với 7 tính năng Must-have (F01–F09) và 9 tính năng Nice-to-have
- Thiết kế database schema PostgreSQL: 5 bảng chính (`users`, `departments`, `document_types`, `documents`, `approvals`) với JSONB cho dữ liệu động
- Viết API Spec theo chuẩn OpenAPI 3.0 / RFC 7807 cho các domain: `/auth`, `/documents`, `/departments`, `/integrations`
- Phân công nhiệm vụ theo mô hình module-based (cắt dọc tính năng): Dev1 — Student Portal & Auth, Dev2 — Staff Dashboard & Routing, Dev3 — AI Pipeline

### Khó nhất tuần này

- Chốt scope build những gì, quyết định tính năng AI nào cần build
- Xác định ranh giới trách nhiệm giữa Dev2 (Routing Engine) và Dev3 (AI Output) để tránh conflict khi tích hợp

### AI tool đã dùng


| Tool        | Dùng để làm gì                                                         | Kết quả                                                   |
| ----------- | ---------------------------------------------------------------------- | --------------------------------------------------------- |
| Claude Code | Thiết kế database schema, viết API spec, phân tích trade-off kiến trúc, Phân tích mô hình phân công: cắt dọc vs cắt ngang | Rút ngắn thời gian viết docs từ ~3 ngày xuống còn ~1 ngày |
| ChatGPT     | Kiểm tra lại PRD, đề xuất thêm tính năng bị bỏ sót                     | Bổ sung thêm SLA Watchdog và E-Signature vào roadmap      |


### Học được

- Module-based assignment (cắt dọc) phù hợp hơn cắt ngang Frontend/Backend cho team nhỏ: mỗi người tự chủ end-to-end, ít chờ nhau hơn
- Viết API Spec trước khi code giúp cả team làm song song với mock data — không cần chờ module khác xong
- JSONB trong PostgreSQL rất hữu ích cho dữ liệu có cấu trúc thay đổi theo loại đơn, nhưng cần index cẩn thận

### Nếu làm lại, sẽ làm khác

- Làm ERD diagram song song với database schema text — nhìn trực quan hơn khi review
- Thêm sequence diagram cho AI pipeline ngay trong giai đoạn docs để Dev3 có blueprint rõ ràng hơn

### Kế hoạch tuần tới

- Bắt đầu Phase 0: Setup Docker Compose, PostgreSQL, CI/CD (Dev1 + Dev2 phối hợp)
- Dev1: Implement Auth (JWT, RBAC) + API upload document
- Dev2: Setup DB schema + Mock API Gateway
- Dev3: Dựng Celery Worker + thử nghiệm OCR pipeline đầu tiên

---

## Tuần 3 — 13/04/2026 → 19/04/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- **Phase 0 & 1 (Infrastructure & Auth):** Setup thành công Docker stack (MinIO, Redis, PostgreSQL). Hoàn thiện Auth service với RBAC, brute-force protection và JWT.
- **Phase 2 (Document Management):** Xây dựng Storage Service tích hợp MinIO. Implement Document API với ownership guard và lifecycle management (FSM).
- **Phase 3 & 4 (Frontend Student & Staff):** Hoàn thiện Student Portal với luồng upload và theo dõi đơn. Xây dựng Staff Dashboard, Admin User Management và Form Builder.
- **Dynamic E-Form Renderer:** Phát triển component Renderer tự động sinh form từ metadata, hỗ trợ validation Zod động.
- **Integration:** Gộp thành công code của 3 thành viên vào một codebase thống nhất, chuyển đổi toàn bộ Primary Keys sang UUID.
- **AI Prompt Logging:** Cập nhật công cụ `log_hook.py` hỗ trợ đa nền tảng và fix lỗi font tiếng Việt (UTF-8).

### Khó nhất tuần này

- Việc gộp code (Merge) giữa Dev1 và Dev2 gặp nhiều xung đột do thay đổi schema (UUID). Phải mất gần 1 ngày để đồng bộ hóa dữ liệu và sửa lỗi serialization.
- Xử lý lỗi encoding khi log dữ liệu AI trên môi trường Windows (PowerShell/CMD).

### AI tool đã dùng

| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | TDD (Red/Green phase) cho Auth & Document service, Fix lỗi encoding log hook | Hoàn thành bộ test coverage 80% cho backend |
| Gemini Antigravity | Refactor giao diện Admin theo phong cách "Digital Chancellor", viết middleware bảo mật | Giao diện chuyên nghiệp và nhất quán hơn |

### Học được

- TDD giúp phát hiện lỗi logic sớm, đặc biệt là các phần quan trọng như Auth và RBAC.
- Việc thống nhất dùng UUID ngay từ đầu sẽ tốt hơn là chuyển đổi giữa chừng.
- AI Agent (như Antigravity) rất mạnh trong việc áp dụng "vibe" thiết kế lên toàn bộ project.

### Nếu làm lại, sẽ làm khác

- Thống nhất cơ chế Migration (Alembic) và Schema (UUID) ngay từ ngày đầu tiên của Sprint 2.
- Setup CI/CD để bắt lỗi conflict sớm hơn thay vì đợi đến lúc merge lớn.

### Kế hoạch tuần tới

- Triển khai hệ thống thông báo thời gian thực (Real-time Notification).
- Tinh chỉnh AI Pipeline với kỹ thuật Unicode Normalization để chống tấn công steganography.
- Deploy hệ thống lên môi trường staging (Render/Cloud).
- Thực hiện Security Audit cuối kỳ.

---

## Tuần 4 — 20/04/2026 → 26/04/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- Hoàn thiện nền tảng chatbot role-based: admin/staff/approver chat router + student chat router (HTTP + WebSocket).
- Tăng cường bảo mật và độ ổn định: guardrails SQL, rate limiting, token validation, hardening production config.
- Tích hợp luồng mẫu biểu và scan: admin upload sample, student upload scan theo document type.
- Chuẩn hóa observability và tracing (Langfuse), đồng bộ logging/rules cho môi trường local.
- Bổ sung incident docs + checklist triage để xử lý nhanh lỗi chatbot đa role.

### Khó nhất tuần này

- Tích hợp đồng thời frontend websocket + backend pipeline gây nhiều lỗi khó tái hiện (connection drop, state race, retry behavior).
- Đồng bộ luồng form/chat/AI giữa nhiều nhánh feature khiến conflict tăng mạnh ở cuối sprint.

### AI tool đã dùng

| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Refactor router/memory chatbot, viết test regression, triage incident | Giảm thời gian debug các lỗi đa role và chốt được checklist vận hành |
| Cursor + subagents | Review follow-up risk, kiểm tra timeout/lock/race | Xác định đúng bug thật cần sửa, tránh fix nhầm false positive |

### Học được

- Với hệ thống chat realtime, cần test riêng cho timeout/cancel path thay vì chỉ test happy-path.
- Checklist incident giúp thống nhất cách triage giữa frontend/backend nhanh hơn hẳn.

### Nếu làm lại, sẽ làm khác

- Thiết kế contract message type WS (`stream`, `done`, `error`) chặt ngay từ đầu và khóa bằng test contract.
- Thiết lập smoke test role-based tự động sớm hơn để bắt mismatch endpoint trước khi review PR.

### Kế hoạch tuần tới

- Chốt toàn bộ follow-up của review PR #28 và tách commit theo risk domain.
- Cập nhật tài liệu tuần + worklog theo thay đổi thực tế để chuẩn bị merge batch.

---

## Tuần 5 — 27/04/2026 → 03/05/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- Đẩy mạnh cải tiến chatbot và AI worker:
  - fix chain 401/404/503 liên quan JWT, endpoint role-based, runtime dependency.
  - sửa lỗi student chat widget bị kẹt trạng thái "đang trả lời".
- Ổn định pipeline non-student và bổ sung xử lý lỗi rõ ràng cho admin widget (HTTP + WS).
- Theo review PR #28:
  - tách timeout acquire/invoke cho admin pipeline.
  - thêm deterministic cancellation để không còn ambiguity orphan task.
  - harden memory lock sang `FOR UPDATE NOWAIT` + giữ retry/backoff.
- Tăng coverage test regression cho busy/invoke-timeout và lock path.

### Khó nhất tuần này

- Chuỗi lỗi liên hoàn qua nhiều lớp (frontend state, websocket contract, backend pipeline, DB lock) làm thời gian khoanh vùng kéo dài.
- Cân bằng giữa "fix nhanh để chạy" và "fix đúng để không bị block review tiếp".

### AI tool đã dùng

| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Triển khai fix theo plan, viết test hồi quy, chạy verification | Đóng các risk chính của review PR #28 với thay đổi nhỏ nhưng rõ |
| Code review subagents | Phân biệt bug thật vs false positive (race condition claim) | Tránh thay đổi thừa ở frontend, tập trung đúng điểm nghẽn backend |

### Học được

- Timeout ở async pipeline nên tách riêng queue timeout và invoke timeout để vận hành rõ ràng.
- `NOWAIT + retry` thực tế phù hợp hơn lock wait dài cho background persistence.

### Nếu làm lại, sẽ làm khác

- Định nghĩa chuẩn "error contract" cho cả REST/WS ngay từ PR đầu tiên.
- Thiết kế matrix test theo role từ đầu sprint thay vì bổ sung dần theo incident.

### Kế hoạch tuần tới

- Gộp PR theo nhóm thay đổi ổn định (router timeout/cancel, memory lock hardening, docs).
- Chạy smoke e2e đa role trước khi merge vào `dev`.

---

## Tuần 6 — 04/05/2026 → 10/05/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- Xây dựng mạnh phần RAG cho student agent:
  - bổ sung pipeline ingest dữ liệu UET vào Neo4j.
  - thêm batching cho knowledge graph extraction, chunking có metadata theo trang và span văn bản.
  - tích hợp vector retrieval, Jina rerank, graph evidence và RRF scoring để cải thiện chất lượng truy hồi.
- Mở rộng observability cho pipeline AI:
  - thêm telemetry chi phí model, ingest observability và metadata cho answer generation.
  - chuẩn hóa dữ liệu student Q&A và thêm bộ CSV để phục vụ evaluation.
- Cập nhật docs kỹ thuật cho project và dữ liệu RAG để team có thể chạy/kiểm tra pipeline thống nhất hơn.

### Khó nhất tuần này

- Khó nhất là cân bằng giữa độ chính xác truy hồi và độ phức tạp hệ thống: mỗi lần thêm graph evidence, rerank hay batching lại kéo theo việc phải kiểm tra chất lượng đầu ra và chi phí chạy.
- Dữ liệu học vụ nguồn thật không đồng nhất định dạng, nên khâu convert PDF/markdown và làm sạch dữ liệu mất nhiều thời gian hơn dự đoán.

### AI tool đã dùng

| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Thiết kế lại pipeline RAG, chỉnh truy vấn Neo4j, bổ sung telemetry và review luồng ingest | Hoàn thiện một pipeline truy hồi có thể quan sát được và dễ tối ưu hơn |
| AI search / docs tools | Tra cứu cách tổ chức retrieval, rerank, graph evidence | Chọn được hướng triển khai phù hợp thay vì phải thử sai quá nhiều |

### Học được

- RAG không chỉ là vector search; khi dữ liệu nghiệp vụ có quan hệ rõ, graph evidence giúp câu trả lời đáng tin hơn hẳn.
- Muốn tối ưu AI pipeline thì observability gần như bắt buộc, nếu không rất khó biết chi phí tăng ở đâu và bước nào đang làm chất lượng giảm.

### Nếu làm lại, sẽ làm khác

- Chuẩn hóa bộ dữ liệu và format ingest sớm hơn trước khi tối ưu retrieval strategy.
- Chuẩn bị sẵn một bộ câu hỏi đánh giá cố định từ đầu để đo chất lượng RAG sau mỗi thay đổi.

### Kế hoạch tuần tới

- Tích hợp RAG/chatbot sâu hơn vào các luồng thực tế của admin và student.
- Hardening production cho frontend/backend/ai-worker và chuẩn bị topology deploy hoàn chỉnh.

---

## Tuần 7 — 11/05/2026 → 17/05/2026

**Thành viên:** Nguyễn Huy Tú, Nông Trung Kiên, Trần Ngọc Huy

### Đã làm

- Hoàn thiện và harden chatbot đa vai trò:
  - cải thiện admin agent với streaming response, progress message, session management và grounding bằng tool.
  - siết guardrails cho cả admin và student để chặn off-topic, prompt injection và truy vấn không đúng phạm vi.
  - sửa nhiều lỗi auth/SQL/schema/tracing liên quan đến admin chat và student chat.
- Đẩy mạnh readiness cho production:
  - harden Docker image cho frontend, backend, ai-worker.
  - bổ sung production compose topology, cấu hình môi trường production, Cloudflare integration và MinIO bootstrap.
  - thêm backup dry-run profile và cập nhật tài liệu topology/deployment/local run.
- Mở rộng AI workflow thực tế:
  - nối end-to-end sample-file verification, chuyển verify pipeline sang direct file comparison.
  - thêm `ai-worker-celery` cho document verification, tăng quản lý tài nguyên pipeline, retry OCR và selective chat retry.
- Cải thiện UX và quan sát hệ thống:
  - thêm pending/progress indicator, bảng danh sách document cho student, hiển thị rate-limit retry window.
  - cập nhật Langfuse trace emission và tool telemetry để debug ổn định hơn.

### Khó nhất tuần này

- Chatbot đa vai trò chạm đồng thời vào frontend, backend, AI worker và prompt/tool contract nên chỉ cần lệch một điểm nhỏ là phát sinh lỗi dây chuyền.
- Việc chuyển từ local/dev sang production topology làm lộ ra nhiều vấn đề về auth, tracing, service wiring và timeout mà trước đó chưa thấy rõ.

### AI tool đã dùng

| Tool | Dùng để làm gì | Kết quả |
|---|---|---|
| Claude Code | Fix nhanh theo từng incident, viết/refine docs deploy, harden guardrails và retry flow | Rút ngắn vòng lặp debug-production và chốt được nhiều lỗi quan trọng trong một tuần |
| Subagents / review agents | Soát rủi ro SQL, auth, tracing và consistency của luồng chat | Giảm nguy cơ fix lệch chỗ khi hệ thống thay đổi trên nhiều lớp |

### Học được

- Với chatbot production, guardrails phải được thực thi ở runtime chứ không chỉ nằm trong prompt hoặc UI.
- Deployment docs và topology diagram có giá trị rất lớn: khi stack nhiều service, tài liệu tốt giúp debug và handoff nhanh hơn hẳn.

### Nếu làm lại, sẽ làm khác

- Khóa contract cho chat/tool/streaming bằng test tự động sớm hơn thay vì để lỗi lộ ra khi tích hợp production.
- Thiết kế checklist deploy + smoke test theo role ngay từ đầu để mỗi lần release không phải rà thủ công quá nhiều.


