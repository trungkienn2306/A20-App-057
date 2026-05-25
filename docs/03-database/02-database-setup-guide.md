# Hướng dẫn Khởi tạo Cơ sở Dữ liệu (PostgreSQL + SQLModel)

Tài liệu này cung cấp chỉ dẫn kỹ thuật giúp nhân sự phát triển (Developer) thiết lập nhanh chóng môi trường cơ sở dữ liệu nội bộ (Local Database Environment) phục vụ cho hệ thống Backend (FastAPI).

## 1. Khởi chạy Database Container (Docker)

Tại thư mục gốc của dự án (nơi chứa file `docker-compose.yml`), mở terminal và chạy lệnh:

```bash
docker-compose up -d postgres redis
```

Lệnh này thực hiện tải các tệp ảnh (Images) và khởi tạo các thực thể container dưới chế độ chạy ngầm (Detached mode):
- **PostgreSQL 15:** Cổng (Port) `5432` (Username: `admin` | Password: `admin_password` | DB: `ai20k_db`)
- **Redis 7:** Cổng (Port) `6379` (Thành phần trung gian cho các tác vụ hậu đài Celery).

Kiểm tra trạng thái bằng lệnh `docker ps`.

## 2. Khai báo Kiến trúc Bảng với SQLModel

Trong lõi ứng dụng `apps/backend/app/models/`, chúng ta sử dụng **SQLModel** (Wrapper kết hợp sức mạnh Pydantic và SQLAlchemy) để vừa Validate HTTP Request vừa Migrate tự động xuống PostgreSQL.

> [!TIP]
> Tận dụng kiểu dữ liệu `JSONB` của PostgreSQL để tối ưu hóa tính năng định tuyến N-Bước (Dynamic Routing), giúp đơn giản hóa cấu trúc bảng chuyên biệt (Complex Table Schema).

### Ví dụ Code Khai báo (Models)

Tạo file `apps/backend/app/models/document.py`:

```python
from typing import Optional, Any
from sqlmodel import Field, SQLModel, Column, JSON
from datetime import datetime
from uuid import UUID, uuid4

class DocumentType(SQLModel, table=True):
    __tablename__ = "document_types"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    sla_hours: int = Field(default=48)
    
    # Sử dụng Column(JSON) nhằm thiết lập ánh xạ JSONB trong PostgreSQL
    workflow_steps: Any = Field(default=[], sa_column=Column(JSON))
    required_fields: Optional[Any] = Field(default={}, sa_column=Column(JSON))

class Document(SQLModel, table=True):
    __tablename__ = "documents"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    student_id: UUID = Field(foreign_key="users.id")
    doc_type_id: int = Field(foreign_key="document_types.id")
    
    # Định tuyến và Tiến độ
    current_step_index: int = Field(default=0)
    current_dept_id: UUID = Field(foreign_key="departments.id")
    status: str = Field(max_length=30)
    
    # Kiểm soát truy cập đồng thời (Concurrency Control Management)
    locked_by_id: Optional[UUID] = Field(default=None, foreign_key="users.id")
    locked_at: Optional[datetime] = Field(default=None)
    
    # Ưu tiên khẩn cấp (SLA Sorting)
    sla_deadline: Optional[datetime] = Field(default=None)
    
    # Data gốc
    file_url: str = Field(max_length=255)
    extracted_data: Optional[Any] = Field(default={}, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.utcnow)
```

## 3. Tạo Engine và Kết nối DB gốc

Tạo file `apps/backend/app/core/db.py`:

```python
from sqlmodel import create_engine, SQLModel, Session

# Dựa theo thông số ở docker-compose.yml
DATABASE_URL = "postgresql+psycopg2://admin:admin_password@localhost:5432/ai20k_db"

engine = create_engine(DATABASE_URL, echo=True)

def create_db_and_tables():
    # Tự động quét các định nghĩa lớp (Class Definitions) và khởi tạo thực thể bảng trong PostgreSQL
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session
```
