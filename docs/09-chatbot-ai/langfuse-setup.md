# Langfuse Self-Hosted Setup

Langfuse cung cấp LLM observability (traces, prompts, evaluations) cho `ai-worker`. Phần này hướng dẫn chạy Langfuse self-hosted bằng Docker.

## 1. Khởi động Langfuse

Từ thư mục root của repo:

```bash
docker-compose up -d langfuse-db langfuse
```

Hai service được start:

| Service        | Port  | Mô tả                                |
|----------------|-------|--------------------------------------|
| `langfuse-db`  | 5432* | PostgreSQL riêng cho Langfuse        |
| `langfuse`     | 3001  | Langfuse web UI + ingestion API      |

`*` Postgres của Langfuse chỉ expose nội bộ trong docker network, không trùng port với `postgres` chính của app.

## 2. Tạo project và lấy API keys

1. Mở http://localhost:3001
2. Đăng ký account (lần đầu sẽ tạo organization + admin user)
3. Tạo **Project** mới (vd: `ai20k-chatbot`)
4. Vào **Settings → API Keys → Create new API keys**
5. Sao chép `Public Key` (`pk-lf-...`) và `Secret Key` (`sk-lf-...`)

## 3. Cấu hình ai-worker

Mở `apps/ai-worker/.env` (copy từ `.env.example` nếu chưa có) và điền:

```env
LANGFUSE_PUBLIC_KEY=pk-lf-xxxxxxxxxxxxxxxx
LANGFUSE_SECRET_KEY=sk-lf-xxxxxxxxxxxxxxxx
LANGFUSE_HOST=http://localhost:3001
```

Restart `ai-worker`:

```bash
docker-compose restart ai-worker
```

## 4. Verify

- Gọi một request bất kỳ vào chatbot endpoint
- Mở Langfuse UI → **Tracing** — trace của LLM call sẽ xuất hiện trong vài giây

## 5. Production notes

Trước khi deploy production:

- Đổi `NEXTAUTH_SECRET` và `SALT` trong `docker-compose.yml` thành giá trị random ≥ 32 bytes
- Đổi mật khẩu `langfuse-db` (POSTGRES_PASSWORD)
- Cấu hình HTTPS cho `NEXTAUTH_URL`
- Dùng managed Postgres thay cho container `langfuse-db`
- Hoặc cân nhắc dùng Langfuse Cloud (`https://cloud.langfuse.com`)
