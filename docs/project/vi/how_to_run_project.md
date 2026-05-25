# Hướng dẫn chạy project

Tài liệu này hướng dẫn chạy A20-App-057 trên máy local để kiểm tra frontend, backend, AI worker và các dịch vụ hạ tầng chính.

| Mục | Giá trị |
|---|---|
| Production URL | https://a20-app-057.io.vn/ |
| Frontend local | http://localhost:3000 |
| Backend API docs | http://localhost:8000/api/docs |
| AI worker health | http://localhost:8001/healthz |

## 1. Yêu cầu môi trường

- Python 3.12 cho `apps/backend` và `apps/ai-worker`.
- Node.js 20+ cho `apps/frontend`.
- Docker Desktop / Docker Compose cho PostgreSQL, Redis, MinIO và Neo4j.
- Git Bash hoặc PowerShell.

## 2. Chuẩn bị biến môi trường

Tạo các file môi trường local từ file mẫu:

```powershell
Copy-Item apps/backend/.env.example apps/backend/.env
Copy-Item apps/ai-worker/.env.example apps/ai-worker/.env
Copy-Item apps/frontend/.env.local.example apps/frontend/.env.local
```

Nếu dùng Bash:

```bash
cp apps/backend/.env.example apps/backend/.env
cp apps/ai-worker/.env.example apps/ai-worker/.env
cp apps/frontend/.env.local.example apps/frontend/.env.local
```

Các giá trị cần kiểm tra:

| File | Giá trị quan trọng |
|---|---|
| `apps/backend/.env` | `DATABASE_URL=postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db`, `REDIS_URL=redis://localhost:6379/0`, `JWT_SECRET_KEY`, `BACKEND_API_KEY`, `CORS_ORIGINS` |
| `apps/ai-worker/.env` | `DATABASE_URL=postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db` để chạy nhanh local hoặc URL `chatbot_reader` đã được cấp quyền, `REDIS_URL`, `BACKEND_INTERNAL_API_URL`, `BACKEND_INTERNAL_API_TOKEN`, `JWT_SECRET_KEY`, `OPENAI_API_KEY` hoặc API key LLM đang dùng, `NEO4J_PASSWORD` |
| `apps/frontend/.env.local` | `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` |

Lưu ý:

- `JWT_SECRET_KEY` của backend và AI worker phải khớp nhau để AI worker đọc được Bearer token do backend phát hành.
- Token/callback key nội bộ giữa backend và AI worker phải được cấu hình thống nhất theo file `.env.example` tương ứng.
- Không commit các file `.env`, `.env.local`, `.env.prod` hoặc secret thật.

## 3. Chạy toàn bộ bằng Docker Compose

Đây là cách nhanh nhất để chạy frontend, backend, AI worker và hạ tầng local.

PowerShell:

```powershell
$env:JWT_SECRET_KEY="development-jwt-secret-key-min-32-chars"
$env:BACKEND_API_KEY="development-internal-callback-key-min-32-chars"
$env:NEO4J_PASSWORD="development_graph_password"
docker-compose up -d --build postgres redis minio neo4j backend ai-worker frontend
```

Bash:

```bash
export JWT_SECRET_KEY=development-jwt-secret-key-min-32-chars
export BACKEND_API_KEY=development-internal-callback-key-min-32-chars
export NEO4J_PASSWORD=development_graph_password
docker-compose up -d --build postgres redis minio neo4j backend ai-worker frontend
```

Kiểm tra trạng thái container:

```bash
docker-compose ps
```

Các URL local thường dùng:

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API docs | http://localhost:8000/api/docs |
| AI worker health | http://localhost:8001/healthz |
| MinIO console | http://localhost:9001 |
| Neo4j browser | http://localhost:7474 |
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |

## 4. Chạy thủ công từng service khi cần hot reload

Dùng cách này khi muốn chạy backend, frontend hoặc AI worker trực tiếp trên máy để debug/hot reload, còn hạ tầng vẫn chạy bằng Docker.

Chạy hạ tầng trước:

```powershell
$env:NEO4J_PASSWORD="development_graph_password"
docker-compose up -d postgres redis minio neo4j
```

## 5. Chạy backend

Mở terminal thứ nhất:

```powershell
cd apps/backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Kiểm tra:

- API docs: http://localhost:8000/api/docs
- Health: http://localhost:8000/api/health

## 6. Chạy frontend

Mở terminal thứ hai:

```powershell
cd apps/frontend
npm install
npm run dev
```

Mở http://localhost:3000 để sử dụng giao diện.

## 7. Chạy AI worker API

Mở terminal thứ ba:

```powershell
cd apps/ai-worker
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn src.main:app --reload --host 0.0.0.0 --port 8001
```

Kiểm tra:

- Health: http://localhost:8001/healthz
- Readiness: http://localhost:8001/readyz

## 8. Chạy Celery worker khi test AI verify tài liệu

Chỉ cần terminal thứ tư khi kiểm tra luồng upload file mẫu, xử lý scan hoặc AI verification bất đồng bộ.

```powershell
cd apps/ai-worker
.venv\Scripts\Activate.ps1
celery -A src.worker worker --loglevel=info -P solo
```

## 9. Kiểm tra nhanh sau khi chạy

| Thành phần | Cách kiểm tra |
|---|---|
| Frontend | Truy cập http://localhost:3000 |
| Backend | Truy cập http://localhost:8000/api/docs |
| AI worker | Truy cập http://localhost:8001/healthz |
| PostgreSQL/Redis/MinIO/Neo4j | `docker-compose ps` |

## 10. Các lệnh test thường dùng

Backend:

```powershell
cd apps/backend
.venv\Scripts\Activate.ps1
pytest
```

Frontend:

```powershell
cd apps/frontend
npm run lint
npm run type-check
npm test
```

AI worker:

```powershell
cd apps/ai-worker
.venv\Scripts\Activate.ps1
pytest
```

## 11. Luồng sử dụng sản phẩm

| Vai trò | Đường dẫn chính | Chức năng chính |
|---|---|---|
| Student | `/student/documents`, `/student/upload`, `/student/e-forms/[docTypeId]`, `/student/chatbot` | Nộp hồ sơ, điền e-form, theo dõi trạng thái, hỏi chatbot về quy trình. |
| Staff | `/staff/dashboard`, `/staff/documents/[id]`, `/staff/review` | Xem queue, claim hồ sơ, xét duyệt, trả hồ sơ, xem lịch sử xử lý. |
| Approver | Các trang review của staff theo scope | Phê duyệt theo bước workflow và phòng/khoa được phân quyền. |
| Admin | `/admin/dashboard`, `/admin/users`, `/admin/departments`, `/admin/document-types` | Quản lý user, phòng ban, loại hồ sơ, workflow, form schema và thống kê. |

## 12. Xử lý lỗi thường gặp

### Hồ sơ bị kẹt ở trạng thái "Đang xử lý AI"

Kiểm tra theo thứ tự:

1. Backend có đang chạy ở `localhost:8000` không.
2. AI worker API có đang chạy ở `localhost:8001` không.
3. Celery worker có đang chạy không.
4. `JWT_SECRET_KEY` có khớp giữa backend và AI worker không.
5. Token/callback key nội bộ giữa backend và AI worker có khớp không.
6. `OPENAI_API_KEY` hoặc API key LLM tương ứng có tồn tại trong `apps/ai-worker/.env` không.
7. Redis, MinIO và Neo4j có healthy trong `docker-compose ps` không.

### Frontend không gọi được API

1. Kiểm tra `apps/frontend/.env.local` có `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` không.
2. Khởi động lại `npm run dev` sau khi đổi `.env.local`.
3. Kiểm tra `CORS_ORIGINS` trong `apps/backend/.env` có chứa `http://localhost:3000` không.

### Backend không migrate được database

1. Kiểm tra PostgreSQL đang chạy bằng `docker-compose ps postgres`.
2. Kiểm tra `DATABASE_URL` trong `apps/backend/.env` trỏ đúng user, password, host, port và database.
3. Chạy lại `alembic upgrade head` trong virtual environment của backend.
