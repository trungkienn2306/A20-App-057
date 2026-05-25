# Plan: Split-Screen Form Builder (Config + Live Preview)

## Context

Màn hình Form Builder hiện tại (`/admin/document-types/[id]/form-builder/page.tsx`) chỉ có 1 cột — admin thêm/sửa trường rồi phải bấm "Xem trước" để mở trang sinh viên riêng. Yêu cầu: chuyển thành layout 2 cột — **trái** là config trường, **phải** là preview trực tiếp cập nhật realtime khi admin chỉnh sửa.

---

## Mục tiêu

| Vùng | Nội dung |
|------|---------|
| Trái (~55%) | Danh sách `FieldConfigPanel`, nút "Thêm trường", nút "Lưu biểu mẫu" |
| Phải (~45%) | Preview live — render toàn bộ trường theo đúng kiểu như form sinh viên |

Preview tự cập nhật ngay khi admin thay đổi label, type, options, required… mà không cần reload.

---

## Phân tích file hiện tại

- **`F:\A20-App-057\apps\frontend\src\app\admin\document-types\[id]\form-builder\page.tsx`**  
  File chính cần refactor: layout đổi từ `max-w-3xl mx-auto` sang 2 cột, thêm preview panel.

- **`F:\A20-App-057\apps\frontend\src\app\student\e-forms\[docTypeId]\page.tsx`**  
  Đã có `FieldRenderer` hoàn chỉnh render đủ 10 loại trường. Cần **tách ra component dùng chung** để preview panel dùng lại thay vì viết mới.

---

## Kế hoạch triển khai

### Bước 1 — Tách `FieldRenderer` thành component dùng chung

**Tạo file mới:**  
`F:\A20-App-057\apps\frontend\src\components\forms\FieldRenderer.tsx`

- Cut toàn bộ function `FieldRenderer` + import cần thiết từ `student/e-forms/[docTypeId]/page.tsx`
- Export named: `export function FieldRenderer({ field }: { field: FormField }) {...}`
- Update `student/e-forms/[docTypeId]/page.tsx`: import `FieldRenderer` từ `@/components/forms/FieldRenderer` thay vì định nghĩa inline

### Bước 2 — Tạo `FormPreviewPanel` component

**Tạo file mới:**  
`F:\A20-App-057\apps\frontend\src\components\forms\FormPreviewPanel.tsx`

Props:
```typescript
interface FormPreviewPanelProps {
  fields: FieldFormValues[]  // watchedFields từ form-builder
  docTypeName: string
}
```

Logic:
- Convert `FieldFormValues[]` → `FormField[]` (split options by newline, parse numbers)  
- Dùng `useForm` + `FormProvider` nội bộ (không kết nối với form config bên trái — chỉ để preview render được)  
- Render header giống student form: tên loại giấy tờ  
- Map qua fields, render `<FieldRenderer field={f} />`  
- Trường hợp `fields.length === 0`: hiện empty state "Chưa có trường nào để xem trước"

### Bước 3 — Refactor layout `form-builder/page.tsx`

**Thay đổi:**

1. **Xóa `max-w-3xl mx-auto`** — layout mới full-width
2. **Thêm layout 2 cột:**
   ```tsx
   <div className="flex gap-6 h-[calc(100vh-120px)]">
     {/* LEFT — Config panel */}
     <div className="flex-[55] overflow-y-auto pr-2 space-y-3">
       {/* Header + FieldConfigPanel list + Add button + Save button */}
     </div>

     {/* RIGHT — Preview panel (sticky) */}
     <div className="flex-[45] sticky top-0 overflow-y-auto">
       <FormPreviewPanel fields={watchedFields} docTypeName={docType.name} />
     </div>
   </div>
   ```
3. **Xóa nút "Xem trước"** (Eye icon) vì không còn cần thiết — preview hiển thị trực tiếp
4. **Giữ nút "Lưu biểu mẫu"** ở header left panel
5. **Responsive**: dưới `lg` breakpoint (mobile/tablet), ẩn preview hoặc chuyển về tab — dùng `hidden lg:block` cho preview panel

### Bước 4 — Styling preview panel

Preview panel có visual phân biệt rõ với config panel:
- Background `bg-surface-container-lowest` với `rounded-xl border`
- Header: badge "Preview" + tên loại giấy tờ
- Nội dung giống form sinh viên thực tế (dùng lại `FieldRenderer`)
- Fields không thể tương tác thực sự (chỉ để xem — nhưng do dùng FormProvider riêng nên có thể điền thử)

---

## Files cần thay đổi

| File | Thay đổi |
|------|---------|
| `apps/frontend/src/components/forms/FieldRenderer.tsx` | **TẠO MỚI** — tách từ student page |
| `apps/frontend/src/components/forms/FormPreviewPanel.tsx` | **TẠO MỚI** — preview panel |
| `apps/frontend/src/app/student/e-forms/[docTypeId]/page.tsx` | **SỬA** — import FieldRenderer từ shared |
| `apps/frontend/src/app/admin/document-types/[id]/form-builder/page.tsx` | **SỬA** — đổi layout 2 cột, thêm FormPreviewPanel |

---

## Verification

1. Chạy `pnpm dev` (hoặc `npm run dev`) từ `apps/frontend`
2. Vào `/admin/document-types` → chọn một loại giấy tờ → bấm "Biểu mẫu"
3. Kiểm tra:
   - Layout hiển thị 2 cột trái/phải
   - Thêm trường → preview phải cập nhật ngay
   - Đổi label/type/options → preview phản ánh thay đổi realtime
   - Nút Lưu vẫn hoạt động bình thường
   - Trang sinh viên `/student/e-forms/[id]` vẫn render đúng (dùng FieldRenderer shared)
4. Kiểm tra responsive: thu nhỏ cửa sổ → preview ẩn trên mobile
