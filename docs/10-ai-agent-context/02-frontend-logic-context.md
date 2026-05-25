# AI20K-013: Frontend Logic Context — Quy tắc & Mẫu Code Thực tế

> [!IMPORTANT]
> **DÀNH CHO AI AGENT CODE FRONTEND (Next.js 15 / React 19).**
> Đây là Ground Truth về cách viết code UI trong dự án này. Đọc kỹ trước khi tạo bất kỳ file mới nào.
> Stack đã cài: `next@15`, `react@19`, `react-hook-form@7`, `zod@3`, `@tanstack/react-query@5`, `zustand@5`, `tailwindcss@4`, `@radix-ui/*`, `lucide-react`, `date-fns`, `axios`.
> **AI AGENT INSTRUCTION:** Bắt buộc phải QUAN SÁT VÀ REVIEW lại code hiện tại ở các chức năng/màn hình khác trong quá trình làm việc. Nếu thấy code cũ có lỗi, vi phạm kiến trúc hoặc cần nâng cấp để đồng bộ với tính năng mới, NHẤT ĐỊNH PHẢI CHỦ ĐỘNG SỬA LẠI (Review code và sửa) thay vì chỉ chăm chăm code mỗi tính năng được giao.

---

## 1. Cấu trúc Thư mục (File Structure Rules)

```
apps/frontend/src/
├── app/                    # Next.js App Router (Page files)
│   ├── admin/              # Chỉ ADMIN mới vào được
│   │   ├── layout.tsx      # Admin shell (auth guard)
│   │   ├── dashboard/
│   │   ├── departments/    # SCR-ADM-01 ✅ ĐÃ CÓ
│   │   ├── document-types/ # SCR-ADM-02 ✅ ĐÃ CÓ
│   │   └── users/          # SCR-ADM-03 ✅ ĐÃ CÓ
│   ├── staff/              # STAFF + APPROVER
│   │   ├── layout.tsx
│   │   ├── dashboard/      # SCR-STF-01 ✅ ĐÃ CÓ
│   │   └── documents/[id]/ # SCR-STF-02 ✅ ĐÃ CÓ
│   ├── student/            # STUDENT role
│   │   ├── layout.tsx
│   │   ├── documents/      # SCR-STU-01 ✅ ĐÃ CÓ
│   │   ├── documents/[id]/ # SCR-STU-02 ✅ ĐÃ CÓ
│   │   ├── upload/         # SCR-STU-03 ✅ ĐÃ CÓ (Luồng SCAN)
│   │   └── e-forms/[id]/   # SCR-STU-04 ✅ ĐÃ CÓ Dynamic Renderer
│   └── login/              # SCR-AUTH-01 ✅ ĐÃ CÓ
├── components/
│   ├── ui/                 # Shared design system components
│   ├── forms/              # DynamicEForm.tsx (skeleton có, logic chưa đủ)
│   ├── student/            # Student-specific components
│   ├── staff/              # Staff-specific components
│   └── layout/             # AppShell, TopNav
└── services/               # API service functions (axios)
```

---

## 2. Quy tắc CRUD — Mẫu Chuẩn (MANDATORY PATTERN)

Toàn bộ dự án dùng **1 mẫu CRUD duy nhất** cho mọi trang danh sách. Không được tạo mẫu mới.

```typescript
// ── MẪUcrud CHUẨN (Xem thực tế tại: admin/departments/page.tsx) ─────────────
"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { ApiError } from "@/lib/api-client";
// Import service functions từ @/services/[entity]
// Import type từ @/types

export default function EntityPage() {
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<EntityRead | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<EntityRead | null>(null);

  // ── READ ──────────────────────────────────────────────────────────────────
  const { data: items = [], isLoading } = useQuery({
    queryKey: ["entity-key"],
    queryFn: fetchEntities,
  });

  // ── CREATE ────────────────────────────────────────────────────────────────
  const createMut = useMutation({
    mutationFn: createEntity,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["entity-key"] });
      toast.success("Tạo thành công");
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  // ── UPDATE ────────────────────────────────────────────────────────────────
  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: EntityCreate }) =>
      updateEntity(id, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["entity-key"] });
      toast.success("Cập nhật thành công");
      setEditTarget(null);
      setFormOpen(false);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  // ── DELETE ────────────────────────────────────────────────────────────────
  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteEntity(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["entity-key"] });
      toast.success("Đã xóa");
      setDeleteTarget(null);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Có lỗi xảy ra");
    },
  });

  function handleFormSubmit(data: EntityCreate) {
    if (editTarget) {
      updateMut.mutate({ id: editTarget.id, data });
    } else {
      createMut.mutate(data);
    }
  }

  return (
    <>
      {/* PageHeader + Stat Cards + Filter Chips + Table/CardList + Pagination */}
      {/* Modal: <EntityFormModal initial={editTarget} onSubmit={handleFormSubmit} /> */}
      {/* <ConfirmDialog> cho Delete */}
    </>
  );
}
```

---

## 3. Component Design System (Quy tắc Component)

### 3.1 Dùng Component Có sẵn — KHÔNG tự tạo
Tất cả các component giao diện cơ bản đều đã được tạo tại `components/ui/`. Chỉ được import, không viết mới từ đầu.

| Component | Import Path | Dùng khi nào |
|---|---|---|
| `Button` | `@/components/ui/button` | Mọi nút bấm |
| `Badge` | `@/components/ui/badge` | Tag trạng thái, labels |
| `Card / CardContent` | `@/components/ui/card` | Bao ngoài block content |
| `Skeleton` | `@/components/ui/skeleton` | Loading state (BẮT BUỘC) |
| `ConfirmDialog` | `@/components/ui/ConfirmDialog` | Confirm xóa |
| `PaginationBar` | `@/components/ui/PaginationBar` | Phân trang |
| `StatusBadge` | `@/components/ui/StatusBadge` | Badge trạng thái hồ sơ |
| `WorkflowTimeline` | `@/components/ui/WorkflowTimeline` | Hiển thị timeline duyệt |
| `FilterChipGroup` | `@/components/ui/FilterChipGroup` | Nhóm chip lọc |
| `PageHeader` | `@/components/ui/PageHeader` | Header chuẩn mỗi trang |

### 3.2 Mẫu Stat Card (Bắt buộc dùng trên mọi trang danh sách)
```tsx
<Card className="rounded-xl shadow-ambient">
  <CardContent className="p-5 flex items-center gap-4">
    <div className="w-11 h-11 rounded-full bg-primary/10 flex items-center justify-center text-primary">
      <IconComponent size={18} />
    </div>
    <div>
      <p className="text-3xl font-headline font-bold text-primary leading-none">{value}</p>
      <p className="text-xs font-body text-on-surface-variant mt-1">{label}</p>
    </div>
  </CardContent>
</Card>
```

### 3.3 Mẫu Form Modal (Dùng Zod + react-hook-form)
```tsx
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

const schema = z.object({
  name: z.string().min(2, "Tên phải có ít nhất 2 ký tự"),
  // ...
});

type FormData = z.infer<typeof schema>;

function EntityFormModal({ initial, onSubmit, onClose, isPending }) {
  const { register, handleSubmit, formState: { errors } } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: initial ?? {},
  });

  return (
    <dialog> {/* Dùng @radix-ui/react-dialog */}
      <form onSubmit={handleSubmit(onSubmit)}>
        <input {...register("name")} />
        {errors.name && <p>{errors.name.message}</p>}
        <Button type="submit" disabled={isPending}>Lưu</Button>
      </form>
    </dialog>
  );
}
```

---

## 3. Department-Scoped Access — Quy tắc Bảo mật UI (CORE)

> [!CAUTION]
> **AI Agent BẮT BUỘC đọc phần này trước khi viết code Staff layout.**

### 3.1 Layout Guard (Staff Shell)
```typescript
// apps/frontend/src/app/staff/layout.tsx
// KHAI BÁO: Layout này chỉ cho STAFF và APPROVER.
// user.dept_id phải TỒN TạI trong token. Nếu null → redirect /login.

import { useAuthStore } from '@/store/auth';

export default function StaffLayout({ children }) {
  const user = useAuthStore(state => state.user);

  // Guard 1: role check
  if (!['STAFF', 'APPROVER'].includes(user?.role)) redirect('/login');

  // Guard 2: dept binding check — CRITICAL
  if (!user?.dept_id) {
    // Tài khoản chưa được gán phòng ban — chặn truy cập
    return <ErrorPage message="Tài khoản chưa được gán phòng ban. Liên hệ Admin." />;
  }

  return <>{children}</>;
}
```

### 3.2 API Query — Không thêm filter dept_id thủ công
```typescript
// ✅ ĐÚNG: Backend tự biết dept_id của user qua JWT
const { data } = useQuery({
  queryKey: ['staff-documents'],
  queryFn: () => api.get('/api/v1/documents/grouped'),
});

// ❌ SAI: KHÔNG truyền dept_id lên URL như này
// queryFn: () => api.get(`/api/v1/staff/documents/grouped?dept_id=${user.dept_id}`),
// Lý do: Backend đã đọc JWT — truyền thêm là dư thừa và tạo lỗ hổng spoofing
```

### 3.3 UserFormModal — dept_id conditional rendering
```tsx
// apps/frontend/src/app/admin/users/UserFormModal.tsx

const NEEDS_DEPT = ['STAFF', 'APPROVER'];

const schema = z.object({
  role: z.enum(['STUDENT', 'STAFF', 'APPROVER', 'ADMIN']),
  dept_id: z.string().uuid().optional(),
}).superRefine((data, ctx) => {
  if (NEEDS_DEPT.includes(data.role) && !data.dept_id) {
    ctx.addIssue({
      path: ['dept_id'],
      code: z.ZodIssueCode.custom,
      message: 'Nhân viên/Approver bắt buộc phải được gán phòng ban',
    });
  }
});

// Trong JSX — chỉ hiện dept_id select khi role cần
const watchedRole = watch('role');
{NEEDS_DEPT.includes(watchedRole) && (
  <FormField
    name="dept_id"
    label="Phòng ban *"
    render={() => <DepartmentSelect />}
  />
)}
```

---

## 4. Dynamic Form Builder — Hướng dẫn Cụ thể

> [!TIP]
> **Giải pháp được khuyến nghị:** Dự án ĐÃ cài `react-hook-form` + `zod` + `@hookform/resolvers`.
> KHÔNG cài thêm `@rjsf/core` hay bất kỳ thư viện form ngoài nào.

### 4.1 Cấu trúc JSON `form_schema` từ Backend
```json
{
  "fields": [
    { "id": "f1", "type": "SHORT_TEXT", "label": "Họ và tên", "required": true, "max_length": 150 },
    { "id": "f2", "type": "PARAGRAPH", "label": "Lý do xin nghỉ", "required": true },
    { "id": "f3", "type": "SINGLE_CHOICE", "label": "Hình thức", "required": true, "options": ["Trực tiếp", "Trực tuyến"] },
    { "id": "f4", "type": "MULTI_CHOICE", "label": "Ngày nghỉ", "required": true, "options": ["Thứ 2", "Thứ 3", "Thứ 4"] },
    { "id": "f5", "type": "DROPDOWN", "label": "Học kỳ", "required": true, "options": ["HK1", "HK2"] },
    { "id": "f6", "type": "DATE", "label": "Ngày bắt đầu", "required": true },
    { "id": "f7", "type": "SCALE", "label": "Mức độ cấp bách", "required": false, "min": 1, "max": 5 },
    { "id": "f8", "type": "FILE_UPLOAD", "label": "Minh chứng", "required": false, "accept": ".pdf,.jpg,.png" }
  ]
}
```

### 4.2 Cách Build Zod Schema động từ `form_schema`
```typescript
// File: components/forms/DynamicEForm.tsx
function buildZodSchema(fields: FormField[]) {
  const shape: Record<string, z.ZodTypeAny> = {};
  for (const field of fields) {
    let validator: z.ZodTypeAny;
    switch (field.type) {
      case "SHORT_TEXT":
      case "PARAGRAPH":
        validator = z.string();
        if (field.max_length) validator = (validator as z.ZodString).max(field.max_length);
        break;
      case "SINGLE_CHOICE":
      case "DROPDOWN":
        validator = z.string();
        break;
      case "MULTI_CHOICE":
        validator = z.array(z.string());
        break;
      case "DATE":
        validator = z.string().datetime({ offset: true }).or(z.string().regex(/^\d{4}-\d{2}-\d{2}$/));
        break;
      case "SCALE":
        validator = z.number().min(field.min ?? 1).max(field.max ?? 10);
        break;
      case "FILE_UPLOAD":
        validator = z.any(); // File handled separately
        break;
      default:
        validator = z.any();
    }
    shape[field.id] = field.required ? validator : validator.optional();
  }
  return z.object(shape);
}
```

### 4.3 Render Component theo type
```tsx
function FieldRenderer({ field, register, control, errors }) {
  switch (field.type) {
    case "SHORT_TEXT":
      return <Input {...register(field.id)} placeholder={field.label} />;
    case "PARAGRAPH":
      return <Textarea {...register(field.id)} />;
    case "SINGLE_CHOICE":
      return field.options.map(opt => (
        <label key={opt}><input type="radio" value={opt} {...register(field.id)} />{opt}</label>
      ));
    case "MULTI_CHOICE":
      return field.options.map(opt => (
        <Checkbox key={opt} onCheckedChange={...} /> // @radix-ui/react-checkbox
      ));
    case "DROPDOWN":
      return (
        <Select onValueChange={...}> // @radix-ui/react-select
          {field.options.map(opt => <SelectItem value={opt}>{opt}</SelectItem>)}
        </Select>
      );
    case "DATE":
      return <Input type="date" {...register(field.id)} />;
    case "SCALE":
      return <input type="range" min={field.min} max={field.max} {...register(field.id, { valueAsNumber: true })} />;
    case "FILE_UPLOAD":
      return <Input type="file" accept={field.accept} onChange={handleFileUpload} />;
  }
}
```

---

## 5. Dynamic Rejection Routing — UI Pattern

### 5.1 Đọc `on_reject` config từ API
```typescript
// API trả về cấu hình khi load Chi tiết Hồ sơ:
// GET /api/v1/documents/{id}
// Response bao gồm doc.doc_type.workflow_steps[]

const currentStep = doc.doc_type.workflow_steps[doc.current_step_index];
const onReject = currentStep?.on_reject ?? { action: 'TERMINAL_REJECT', reason_required: true };
```

### 5.2 RejectDialog — Link mô tả hành động routing
```tsx
// components/staff/RejectDialog.tsx

function getRejectRouteDescription(onReject, workflowSteps) {
  switch (onReject.action) {
    case 'RETURN_TO_STUDENT':
      return '📤 Hồ sơ sẽ được trả về sinh viên để bổ sung';
    case 'ROUTE_TO_STEP': {
      const target = workflowSteps[onReject.target_step_index];
      return `🔄 Hồ sơ sẽ quay về: ${target?.dept_name} (Bước ${onReject.target_step_index})`;
    }
    case 'ROUTE_TO_DEPT':
      return `🏢 Hồ sơ sẽ chuyển đến phòng ban xử lý đặc biệt`;
    case 'TERMINAL_REJECT':
      return '🔴 Hồ sơ sẽ Bị HỦY VĨNH VIỄN';
    default:
      return '❌ Từ chối vĩnh viễn';
  }
}

export function RejectDialog({ doc, onConfirm, onClose }) {
  const [comment, setComment] = useState('');
  const onReject = doc.doc_type.workflow_steps[doc.current_step_index]?.on_reject
    ?? { action: 'TERMINAL_REJECT', reason_required: true };

  const routeDesc = getRejectRouteDescription(onReject, doc.doc_type.workflow_steps);
  const canSubmit = onReject.reason_required ? comment.trim().length > 0 : true;

  return (
    <Dialog>
      <DialogHeader>Xác nhận Từ chối Hồ sơ</DialogHeader>
      <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-sm">
        <p className="font-semibold text-amber-800">⚠️ Hành động sau khi từ chối:</p>
        <p className="text-amber-700 mt-1">{routeDesc}</p>
      </div>
      <Textarea
        placeholder="Lý do từ chối *"
        value={comment}
        onChange={(e) => setComment(e.target.value)}
      />
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>Hủy bỏ</Button>
        <Button
          variant="destructive"
          disabled={!canSubmit}
          onClick={() => onConfirm({ comment })}
        >
          Xác nhận Từ chối
        </Button>
      </DialogFooter>
    </Dialog>
  );
}
```

### 5.3 Student NEEDS_UPDATE Resubmit Banner
```tsx
// app/student/documents/[id]/page.tsx

// Lấy lý do từ chối gần nhất
const lastRejection = doc.approvals
  .filter(a => a.action === 'REJECTED')
  .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))[0];

{doc.status === 'NEEDS_UPDATE' && lastRejection && (
  <div className="rounded-xl border border-amber-300 bg-amber-50 p-4">
    <div className="flex items-start gap-3">
      <AlertTriangle className="text-amber-600 mt-0.5" size={18} />
      <div>
        <p className="font-semibold text-amber-800">Hồ sơ yêu cầu bổ sung</p>
        <p className="text-sm text-amber-700 mt-1">
          Lý do: <em>"{lastRejection.comment}"</em>
        </p>
        <p className="text-xs text-amber-600 mt-0.5">
          Từ: {lastRejection.dept_name} — {formatDate(lastRejection.created_at)}
        </p>
      </div>
    </div>
    <Button asChild className="mt-3" size="sm">
      <Link href={`/student/e-forms/${doc.doc_type_id}?resubmit=${doc.id}`}>
        📎 Bổ sung &amp; Nộp lại
      </Link>
    </Button>
  </div>
)}
```

---

## 6. Trạng thái Hoàn thiện Màn hình (Implementation Status)

| Priority | Màn hình | Route | Trạng thái |
|---|---|---|---|
| 🟢 P1 | Form Builder UI | `/admin/document-types/[id]/form-builder` | ✅ Đã hoàn thiện |
| 🟢 P1 | User Management | `/admin/users` | ✅ Đã hoàn thiện |
| 🟢 P1 | WorkflowBuilder on_reject | Tích hợp vào SCR-ADM-02 | ✅ Đã hoàn thiện |
| 🟢 P2 | E-Form Dynamic Renderer | `/student/e-forms/[id]` | ✅ Đã hoàn thiện |
| 🟢 P2 | NEEDS_UPDATE Resubmit Flow | `/student/documents/[id]` | ✅ Đã hoàn thiện |
| 🟢 P2 | RejectDialog on_reject Preview | SCR-STF-02 | ✅ Đã hoàn thiện |
| 🟢 P2 | Notification Bell | Toàn hệ thống (TopNav) | ✅ Đã hoàn thiện |
| 🟡 P3 | Bulk Approval | Tích hợp Staff Dashboard | ❌ Chưa có |


---

## 7. Quy tắc Bất di bất dịch (NEVER BREAK)

1. **LUÔN có Skeleton loading** — Mọi trang phải hiển thị `<Skeleton>` khi `isLoading === true`.
2. **LUÔN bắt lỗi API** — `onError: (err) => toast.error(err instanceof ApiError ? err.message : "Có lỗi")`.
3. **KHÔNG alert() hay console.error()** — Chỉ dùng `react-hot-toast`.
4. **KHÔNG tự viết CSS inline** — Chỉ dùng Tailwind class từ design token đã định nghĩa.
5. **LUÔN dùng `font-headline` cho tiêu đề, `font-body` cho nội dung** — Nhất quán typography.
6. **AI Features = MOCK DATA** — Mọi tính năng AI (OCR confidence, extracted text) hiển thị dữ liệu giả. Không gọi API AI ngoài.
7. **KHÔNG truyền `dept_id` lên URL query** — Backend đọc JWT tự động. Truyền thêm là tạo lỗ hổng bảo mật (IDOR).
8. **RejectDialog LUÔN đọc `on_reject` config** — Không hardcode hành vi từ chối. Mọìch thông báo cho Staff trước khi xác nhận.
