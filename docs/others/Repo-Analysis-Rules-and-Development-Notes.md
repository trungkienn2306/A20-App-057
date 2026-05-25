# Phân tích repo, rules và lưu ý phát triển

Tài liệu này tổng hợp từ các file: `AGENTS.md`, `README.md`, `JOURNAL.md`, `WORKLOG.md` và đối chiếu với cấu trúc thư mục thực tế hiện tại.

## 1) Tổng quan nhanh repo hiện tại

### Root hiện có
- `src/`: mã nguồn Python (`agent.py`, `tools.py`, `config.py`)
- `scripts/`: script cài hook và submit log
- `docs/`: tài liệu dự án theo từng nhóm chủ đề
- File quản trị vận hành: `AGENTS.md`, `README.md`, `JOURNAL.md`, `WORKLOG.md`, `requirements.txt`, `.env.example`
- Các thư mục config hook cho AI tools: `.claude`, `.cursor`, `.codex`, `.gemini`, `.github`
- `.ai-log/`: nơi chứa log phiên AI (đã được gitignore theo rule)

### `docs/` hiện có
- `01-requirements`
- `02-design`
- `03-database`
- `04-api`
- `05-infrastructure-devops`
- `06-testing-qa`
- `07-project-logs`
- `09-others`

## 2) Rules bắt buộc khi làm việc trong repo

## Nguồn rule chính: `AGENTS.md`

### A. Logging prompt AI là tự động
- Không cần cập nhật `PROMPT_LOG.md` thủ công.
- Log lưu vào `.ai-log/session.jsonl`.
- Dữ liệu log sẽ được submit tự động khi `git push` (sau khi setup hook).

### B. Bắt buộc setup hook một lần
- Trước khi làm PR, cần chạy:

```bash
bash scripts/setup_hooks.sh
```

### C. Yêu cầu bắt buộc của PR
- PR title: ngắn gọn, mô tả thay đổi.
- PR description phải có đủ:
  - `## Summary`
  - `## Changes` (liệt kê file thay đổi)

### D. Rule riêng cho AI coding agents
- Không được tạo PR khi chưa đảm bảo đã chạy `scripts/setup_hooks.sh`.
- Bắt buộc viết PR description rõ ràng (summary + changed files).
- Không commit `.ai-log/*.jsonl`.
- Không yêu cầu người dùng tự log prompt thủ công.

## 3) Cấu trúc folder được đề cập trong các file chỉ định

## Theo `README.md`
- Cấu trúc chuẩn được nêu:
  - `src/` (main loop, tools, config)
  - `scripts/` (setup hook, log hook, submit log)
  - `requirements.txt`, `.env.example`
  - `AGENTS.md`, `JOURNAL.md`, `WORKLOG.md`
- Luồng setup cơ bản:
  1. Clone repo
  2. Chạy `bash scripts/setup_hooks.sh`
  3. Tạo `.env` từ `.env.example`
  4. Tạo venv, cài dependencies, chạy `python -m src.agent`

## Theo `JOURNAL.md`
- Là nhật ký tuần, cập nhật cuối tuần (ưu tiên trước khi tạo PR).
- Nội dung cần có: đã làm gì, khó khăn, AI tools đã dùng, học được gì, kế hoạch tuần tới.
- Vai trò: học tập + truy vết tiến độ sản phẩm.

## Theo `WORKLOG.md`
- Là log kỹ thuật dùng liên tục khi có quyết định/đổi hướng.
- Gồm các block chính:
  - ADR (quyết định kỹ thuật)
  - Sprint/task assignment
  - Brainstorming
  - Bug quan trọng (triệu chứng, root cause, fix, bài học)

## Theo `AGENTS.md`
- Định nghĩa “compliance layer” cho AI agents: logging, hook setup, PR format, file không được commit.

## 4) Điểm cần lưu ý khi phát triển dự án trong repo này

### Lưu ý bắt buộc (compliance)
1. **Luôn đảm bảo hook đã setup** trước workflow PR (`scripts/setup_hooks.sh`).
2. **Không commit file log AI** trong `.ai-log/`.
3. **Giữ chuẩn PR description** đúng format yêu cầu.

### Lưu ý về quy trình nhóm
1. Cập nhật `JOURNAL.md` theo chu kỳ tuần (phản ánh học tập + tiến độ).
2. Cập nhật `WORKLOG.md` ngay khi có quyết định kỹ thuật/breaking change/bug lớn.
3. Nếu đổi kiến trúc hoặc workflow, ưu tiên ghi ADR trong `WORKLOG.md` để tránh mất ngữ cảnh.

### Lưu ý kỹ thuật vận hành
1. `.env.example` đã có `AI_LOG_*`, nhưng vẫn cần điền `ANTHROPIC_API_KEY` vào `.env`.
2. Repo đang theo Python runtime (khởi chạy bằng `python -m src.agent`), cần giữ nhất quán khi thêm module/tool mới.
3. Trước khi push/PR, nên tự chạy lại test/lint phù hợp để tránh fail CI/hook.

## 5) Checklist ngắn cho thành viên mới

- [ ] Chạy `bash scripts/setup_hooks.sh` (một lần)
- [ ] Tạo `.env` từ `.env.example` và điền API key cần thiết
- [ ] Tạo virtual env, cài `requirements.txt`
- [ ] Chạy thử `python -m src.agent`
- [ ] Nắm rule trong `AGENTS.md`
- [ ] Nắm template cập nhật `JOURNAL.md` và `WORKLOG.md`
- [ ] Trước PR: kiểm tra lại PR title + body đúng format

