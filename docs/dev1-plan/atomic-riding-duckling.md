# Plan: Fix `FILE_UPLOAD` in Dynamic E-Form

## Context

E-form submissions với field type `FILE_UPLOAD` đang lỗi `422` vì:
- Frontend lưu `File` object vào form state
- `submitEForm()` hiện gửi JSON thuần
- Backend validator map `FILE_UPLOAD -> string`, nên reject `File` object

Root cause không nằm ở validator. Vấn đề là contract giữa frontend và backend đang sai: field `FILE_UPLOAD` cần được submit qua `multipart/form-data`, sau đó backend upload file và chuẩn hóa `form_data[field_id]` thành URL string trước khi validate/persist.

---

## Recommended Approach: Single-request multipart e-form submit

Không dùng flow `pre-upload` riêng rồi mới submit JSON.

Lý do:
- Tránh orphan file trên storage khi upload thành công nhưng submit form thất bại
- Giữ upload + validate + persist trong cùng một request boundary
- Backend có thể cleanup file nếu DB commit fail
- Không phải tạo thêm lifecycle riêng cho file tạm

Luồng mới:
1. User submit form
2. Frontend duyệt schema:
   - field thường -> đưa vào `form_data`
   - field `FILE_UPLOAD` có giá trị `File` -> append file vào multipart payload
3. Frontend gửi `multipart/form-data` lên `POST /api/v1/documents/e-form`
4. Backend:
   - parse `form_data` JSON
   - map file upload vào đúng field id
   - upload file lên storage
   - replace `form_data[field_id] = "https://..."`
   - validate `form_data` bằng validator hiện có
   - persist `Document`
5. Nếu upload/persist fail sau khi đã có file_url -> backend cleanup file

---

## API Contract

### Request

`POST /api/v1/documents/e-form`

Content-Type: `multipart/form-data`

Multipart fields:
- `doc_type_id`: string UUID
- `form_data`: JSON string chứa các field không phải file
- `file__<field_id>`: binary file cho từng field `FILE_UPLOAD`

Ví dụ:
- `file__student_letter`
- `file__proof_of_absence`

Quy ước prefix `file__` giúp backend map file vào schema field ổn định, không phụ thuộc thứ tự field.

### Backend normalization

Sau khi nhận request:
- backend parse `form_data`
- với mỗi field `FILE_UPLOAD` trong schema:
  - nếu có file tương ứng `file__<field_id>` -> upload storage, ghi URL string vào `form_data[field_id]`
  - nếu không có file:
    - field required -> để validator báo lỗi required
    - field optional -> giữ `null` hoặc bỏ qua

Sau bước này, `validate_form_data()` giữ nguyên vì `FILE_UPLOAD -> string` là đúng contract.

---

## Files to Modify

### Backend

**1. `apps/backend/app/api/v1/documents.py`**
- Đổi `POST /api/v1/documents/e-form` từ JSON body sang multipart-compatible handler
- Nhận:
  - `doc_type_id: uuid.UUID = Form(...)`
  - `form_data: str = Form(...)`
  - `request: Request` hoặc `files` từ multipart để lấy dynamic file fields
- Thêm helper:
  - parse JSON `form_data`
  - extract schema fields type `FILE_UPLOAD`
  - map uploaded files theo pattern `file__<field_id>`
  - upload từng file bằng `StorageService.upload_file()`
  - cleanup uploaded files nếu downstream fail
- Chỉ validate `form_data` sau khi đã replace file bằng URL string

**2. `apps/backend/app/schemas/document.py`**
- Bỏ phụ thuộc `EFormSubmitRequest` cho route multipart này nếu không còn phù hợp
- Có thể giữ `EFormSubmitResponse` nguyên trạng

**3. `apps/backend/app/services/form_validator_service.py`**
- Không cần đổi logic type mapping
- Chỉ cần chắc rằng required check tiếp tục hoạt động cho `FILE_UPLOAD`

### Frontend

**4. `apps/frontend/src/services/documents.ts`**
- Đổi `submitEForm()` để hỗ trợ multipart cho e-form có file
- Tạo `FormData`:
  - append `doc_type_id`
  - append `form_data` đã loại `File`
  - append từng file theo key `file__<field_id>`
- Không gọi JSON POST cho route này nữa

**5. `apps/frontend/src/app/student/e-forms/[docTypeId]/page.tsx`**
- Trước khi submit:
  - tách dữ liệu text và file từ `react-hook-form`
  - gọi `submitEForm()` với raw values + schema fields
- Hiển thị loading message phù hợp hơn khi có upload file

**6. `apps/frontend/src/components/student/DocumentUploadForm.tsx`**
- Đây cũng đang gọi `submitEForm()` cho dynamic form trong màn `/student/upload`
- Phải dùng cùng flow multipart mới, không chỉ sửa page e-form riêng

**7. `apps/frontend/src/lib/form-schema.ts`**
- Sửa validation cho `FILE_UPLOAD`
  - required -> phải có `File` hoặc giá trị hợp lệ
  - optional -> cho phép `undefined`
- Không để `z.any()` vì hiện tại làm mất client-side required validation

**8. `apps/frontend/src/components/forms/FieldRenderer.tsx`**
- Có thể giữ render hiện tại
- Nên bổ sung hiển thị tên file đã chọn để UX rõ hơn

---

## Backend Implementation Detail

### 1. Parse multipart safely

Trong `submit_e_form()`:
- parse `form_data` từ JSON string
- reject nếu không phải object
- load `doc_type` và `form_schema`

### 2. Resolve file fields from schema

Từ `form_schema.fields`, lấy danh sách field có `type == "FILE_UPLOAD"`.

Với mỗi field:
- key multipart tương ứng là `file__{field_id}`
- nếu request có file:
  - đọc file bằng `_read_with_size_limit()`
  - upload qua `StorageService`
  - gán URL vào `form_data[field_id]`

### 3. Cleanup on failure

Theo dõi `uploaded_file_urls: list[str]`.

Nếu bất kỳ bước nào sau upload fail:
- rollback session
- cleanup toàn bộ `uploaded_file_urls`

Điểm này là lý do phương án mới tốt hơn `pre-upload`.

---

## Frontend Implementation Detail

### 1. Serialize form values by field type

Helper đề xuất:
- input: `values`, `fields`
- output:
  - `jsonPayload: Record<string, unknown>`
  - `fileEntries: Array<{ fieldId: string; file: File }>`

Rule:
- field thường -> copy nguyên value vào `jsonPayload`
- `FILE_UPLOAD`:
  - nếu value là `File` -> đưa vào `fileEntries`, không nhét vào JSON
  - nếu empty -> bỏ qua để backend validator xử lý required

### 2. Single service path

Không tách logic submit ở từng page/component.

`submitEForm()` nên là nơi chuẩn hóa multipart request, để:
- `/student/e-forms/[docTypeId]`
- `/student/upload`

đều dùng chung một contract.

---

## Edge Cases

1. Nhiều field `FILE_UPLOAD`
- Phải support nhiều file trong cùng một e-form

2. Required file field bỏ trống
- Client báo lỗi sớm
- Backend vẫn validate lại

3. Upload file thành công nhưng DB commit fail
- Backend phải cleanup file đã upload

4. File type/size không hợp lệ
- Reuse rule hiện có của `StorageService`
- Trả lỗi rõ ràng ra UI

5. Schema có `FILE_UPLOAD` nhưng frontend không gửi file key đúng format
- Backend coi như thiếu file
- Validator báo required nếu field bắt buộc

---

## Tests to Add

### Backend

**1. `tests/test_documents_endpoint.py` hoặc file test riêng cho e-form**
- Submit multipart e-form với 1 file field -> `201`
- `form_data[field_id]` được lưu thành URL string
- Required file field thiếu file -> `422`
- Upload fail -> trả lỗi phù hợp
- DB fail sau upload -> xác nhận `StorageService.delete_file()` được gọi cleanup

### Frontend unit

**2. `apps/frontend/src/services/__tests__/documents.test.ts`**
- `submitEForm()` gửi `FormData`, không gửi JSON thuần
- `form_data` được stringify mà không chứa `File`
- file field được append với key `file__<field_id>`

### Frontend integration / e2e

**3. E2E cho màn `/student/e-forms/[docTypeId]`**
- Chọn file + submit thành công
- Thiếu file ở field required -> thấy validation error

**4. E2E cho màn `/student/upload`**
- Chọn doc type có dynamic form + file field
- Submit thành công qua cùng flow multipart

---

## Implementation Steps

1. Đổi backend `POST /documents/e-form` sang multipart flow và thêm cleanup logic
2. Cập nhật frontend service `submitEForm()` để build `FormData`
3. Dùng chung flow mới ở:
   - `student/e-forms/[docTypeId]/page.tsx`
   - `components/student/DocumentUploadForm.tsx`
4. Siết lại Zod validation cho `FILE_UPLOAD`
5. Thêm backend tests + frontend service tests + ít nhất 1 e2e regression

---

## Verification

1. Chọn loại đơn có field `FILE_UPLOAD`
2. Submit từ màn `/student/e-forms/[docTypeId]`
3. Submit từ màn `/student/upload`
4. Kiểm tra response `201`
5. Kiểm tra DB: `documents.form_data[field_id]` là URL string
6. Kiểm tra storage có file đúng user upload
7. Test thiếu file ở field required -> client báo lỗi, backend vẫn chặn nếu bypass client
8. Giả lập lỗi sau upload -> xác nhận file được cleanup

---

## Decision

Chọn phương án:
- **Single-request multipart e-form submit**

Không chọn:
- pre-upload file riêng rồi submit JSON sau

Vì phương án mới giữ được tính nhất quán dữ liệu tốt hơn, ít endpoint hơn, và dễ kiểm soát rollback/cleanup hơn.
