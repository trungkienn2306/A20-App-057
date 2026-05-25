# N+1 Query Audit — Backend

**Date:** 2026-04-18  
**Scope:** `apps/backend/app/`  
**Total Issues:** 6 (1 HIGH, 4 MEDIUM, 1 LOW)

---

## Issue #1 🔴 HIGH — get_document_detail() chạy 5-6 query riêng lẻ

**File:** `services/document_service.py` — lines 126-173

| Query | Mô tả |
|-------|--------|
| 1 | `SELECT Document WHERE id = ?` |
| 2 | `SELECT DocumentType WHERE id = ?` |
| 3 | `SELECT Department WHERE id = ?` |
| 4 | `SELECT Approval WHERE document_id = ?` |
| 5 | `SELECT User WHERE id IN (actor_ids)` |
| 6 | `SELECT Department WHERE id IN (dept_ids)` |

**Fix:** Dùng LEFT OUTER JOIN gom thành 1 query duy nhất.

---

## Issue #2 🟠 MEDIUM — list_documents_for_staff() batch load doc type

**File:** `services/document_service.py` — lines 50-72

```python
doc_type_ids = list({d.doc_type_id for d in documents})
dt_result = await session.execute(
    select(DocumentType).where(DocumentType.id.in_(doc_type_ids))
)
```

**Fix:** JOIN DocumentType trực tiếp trong query chính.

---

## Issue #3 🟠 MEDIUM (Risk) — _to_list_item() locked_by lazy load

**File:** `services/document_service.py` — line 235

```python
locked_by=LockedByInfo(id=doc.locked_by_id, display_name="")
```

Hiện tại `display_name` hardcode `""` nên an toàn. Nhưng nếu đổi thành `doc.locked_by.full_name` sẽ trigger lazy-load cho mỗi document → N+1.

**Fix:** Pre-fetch locked_by users hoặc dùng `joinedload`.

---

## Issue #4 🟡 LOW — list_document_types() count bằng len(all())

**File:** `services/document_type_service.py` — lines 67-69

```python
count_result = await session.execute(select(DocumentType))
total = len(count_result.scalars().all())  # Load ALL rows vào memory!
```

**Fix:**
```python
count_result = await session.execute(
    select(func.count()).select_from(DocumentType)
)
total = count_result.scalar_one()
```

---

## Issue #5 🟡 LOW — list_departments() count bằng len(all())

**File:** `services/department_service.py` — lines 49-58

Tương tự Issue #4 — load toàn bộ department rồi đếm bằng Python.

**Fix:** Dùng `func.count()` như Issue #4.

---

## Issue #6 🟠 MEDIUM — list_my_documents() 3 query/call

**File:** `api/v1/documents.py` — lines 395-441

| Query | Mô tả |
|-------|--------|
| 1 | COUNT documents |
| 2 | SELECT documents LIMIT/OFFSET |
| 3 | SELECT DocumentType WHERE id IN (...) |

**Fix:** JOIN DocumentType trong query #2, giảm còn 2 query.

---

## Nguyên nhân gốc

1. **Thiếu Relationship definitions** — Document, User, Approval model không khai báo relationship → không dùng được `selectinload()` / `joinedload()`
2. **Batch loading thay vì JOIN** — Code dùng `WHERE id IN (...)` riêng thay vì JOIN trong 1 query
3. **Count bằng Python** — `len(all())` thay vì `func.count()`

## Thứ tự ưu tiên fix

| Priority | Issue | Impact |
|----------|-------|--------|
| 1 | #1 get_document_detail | 80% query waste, endpoint quan trọng |
| 2 | #6 list_my_documents | High traffic (student) |
| 3 | #2 list_documents_for_staff | Staff dashboard |
| 4 | #4, #5 Count inefficiency | Memory waste |
| 5 | #3 locked_by regression risk | Phòng ngừa |
