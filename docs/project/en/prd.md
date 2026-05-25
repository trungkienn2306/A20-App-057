# Product Requirements Document

## Product name

Academic Document Workflow Management Platform.

## Summary

The product supports academic document submission, review, approval, notification, and AI-assisted guidance. Students submit scanned documents or dynamic e-forms. Staff and approvers review submissions through department-specific queues. Admins manage users, departments, document types, form schemas, and workflows. The AI worker provides student/admin chat agents and a RAG endpoint for answering policy or process questions from indexed institutional documents.

## Goals

| Goal | Description |
|---|---|
| Digitize submissions | Replace manual academic paperwork with online uploads and e-forms. |
| Standardize workflows | Configure document-type-specific approval steps, departments, roles, and SLA targets. |
| Improve review speed | Give staff grouped queues, claim locking, workflow actions, and SLA indicators. |
| Improve student visibility | Let students track document status, AI analysis, routing history, and revision requests. |
| Add AI assistance | Provide student and admin/staff chat agents plus RAG-backed answers over institutional documents. |
| Preserve auditability | Store immutable approval history, chat history, notifications, and trace metadata where implemented. |

## User roles

| Role | Main needs |
|---|---|
| Student | Submit documents, complete e-forms, ask process questions, track status, resubmit when requested. |
| Staff | Review assigned department queue, claim documents, inspect data, approve/reject/request revision. |
| Approver | Perform higher-level approval steps according to configured workflow roles. |
| Admin | Manage users, departments, document types, workflows, form schemas, samples, and system stats. |

## Core features

### Authentication and authorization

- Email/password registration and login.
- JWT access and refresh tokens.
- Roles: `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`.
- Backend document access guard enforces owner-only access for students, department/step access for staff and approvers, and unrestricted document access for admins.

### Student submission

- File upload submission with PDF/JPEG/PNG validation and 10 MB limit.
- Dynamic e-form submission using document-type form schemas.
- Student document list with status filters and search.
- Student detail page with status, AI analysis, routing history, and revision CTA.

### Staff review workflow

- Department queue grouped by document type.
- Claim/unclaim locking to avoid concurrent review conflicts.
- Workflow actions: approve, reject, request revision, verify, transfer where configured.
- Approval history and timeline display.
- SIS/HRM mock integration panels for external context.

### Admin management

- Department CRUD.
- User create/update and soft-disable through inactive status.
- Document type CRUD.
- Workflow builder and dynamic form builder.
- Sample document file upload/URL management, with optional legacy markdown metadata.
- Dashboard statistics.

### Notifications

- User notifications for document status and queue events.
- Mark-all-read endpoint.

### AI worker

- Student chatbot for document/process guidance and form-triggered workflows.
- Admin/staff chatbot for queue insights, workload/SLA questions, and admin-only write actions with confirmation.
- RAG endpoint for evidence-backed Vietnamese answers over indexed text and graph evidence.

## Functional requirements

| Area | Requirement |
|---|---|
| Auth | Users can register, login, refresh access tokens, and be routed by role. |
| Documents | Students can upload or submit e-forms tied to active document types. |
| Workflow | Staff/approvers can act only on documents they are authorized to process. |
| Locking | A document can be claimed by one reviewer at a time. |
| Forms | Admins can configure document-type form schemas; students complete generated forms. |
| Storage | Uploaded files and samples are stored through S3-compatible storage with presigned URLs. |
| Integrations | Mock SIS and HRM endpoints provide student/staff reference data. |
| Chat | Chat sessions and messages are persisted in PostgreSQL chat tables. |
| RAG | Queries are embedded, retrieved with hybrid search, optionally enriched with graph evidence, reranked, packed, and answered with citations. |

## Non-functional requirements

| Category | Requirement |
|---|---|
| Security | JWT auth, role checks, row-level ownership filters, parameterized SQL, no hardcoded secrets. |
| Reliability | Graceful degradation for RAG reranking and graph retrieval; explicit HTTP errors for unavailable agent pipelines. |
| Auditability | Approval actions are stored as immutable audit rows; chat history is persisted by session. |
| Observability | Correlation IDs, structured logging, RAG trace spans, and metadata for retrieval/rerank/answer steps. |
| Maintainability | Layered backend, role-specific frontend routes, separate AI worker, and docs/source separation. |

## Key success metrics

- Time from student submission to first review.
- Percentage of submissions completed through e-forms.
- Number of documents breaching SLA.
- Staff queue size and claim conflict rate.
- Student chatbot resolution rate and form-trigger completion rate.
- RAG answer citation coverage and fallback rate.

## Current limitations and risks

- Admin and student agent router response fields should be verified against their Pydantic schemas before relying on generated OpenAPI output.
- Chat SQL tools contain assumptions about legacy column names in some read tools; validate against the current database schema during integration testing.
- The RAG plan references RRF fusion, but current hybrid search code performs best-score merge and dedupe rather than explicit RRF.
- Graph evidence is used in answer context but not returned as public API citations.
