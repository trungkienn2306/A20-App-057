# Database Schema

## Overview

The project uses PostgreSQL for application data and chat persistence, and Neo4j for RAG retrieval/indexing.

## PostgreSQL application schema

Persisted application timestamps are timezone-aware UTC values. PostgreSQL stores timestamp columns as `timestamp with time zone` (`timestamptz`) where supported, and API responses serialize datetimes with an explicit offset such as `2026-05-16T10:00:00+00:00`.

### Entity relationship overview

```mermaid
erDiagram
    DEPARTMENTS ||--o{ USERS : assigned_to
    DEPARTMENTS ||--o{ DOCUMENTS : current_owner
    DOCUMENT_TYPES ||--o{ DOCUMENTS : classifies
    USERS ||--o{ DOCUMENTS : submits
    USERS ||--o{ DOCUMENTS : locks
    DOCUMENTS ||--o{ APPROVALS : has_history
    USERS ||--o{ APPROVALS : acts
    DEPARTMENTS ||--o{ APPROVALS : records_step
    USERS ||--o{ NOTIFICATIONS : receives
    DOCUMENTS ||--o{ NOTIFICATIONS : references
    USERS ||--o{ CHAT_SESSIONS : owns
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    CHAT_SESSIONS ||--o{ CHAT_AUDIT_LOGS : audits
```

## Tables

### `departments`

Stores academic and administrative departments.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key. |
| `name` | string | Unique/indexed department name. |
| `code` | string | Unique/indexed code. |
| `type` | enum `departmenttype` | Examples: office/faculty. |
| `created_at` | timestamptz | Creation timestamp. |

### `users`

Stores all system users.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key, DB default added by migration. |
| `email` | string | Unique login identifier. |
| `hashed_password` | string | Password hash. |
| `full_name` | string | Display name. |
| `role` | enum `userrole` | `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`. |
| `status` | enum `userstatus` | `ACTIVE`, `INACTIVE`, `LOCKED`. |
| `student_id` | string nullable | Unique student identifier when applicable. |
| `dept_id` | UUID nullable | Primary department assignment. |
| `current_dept_id` | UUID nullable | Current department context. |
| `created_at` | timestamptz | Creation timestamp. |
| `updated_at` | timestamptz | Update timestamp. |
| `last_login_at` | timestamptz nullable | Last successful login. |

Relationships:

- `dept_id -> departments.id`.
- `current_dept_id -> departments.id`.
- Users submit documents and perform approval actions.

### `document_types`

Defines document categories, workflow configuration, and dynamic form metadata.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key. |
| `name` | string | Unique document type name. |
| `description` | text nullable | Human-readable description. |
| `sla_hours` | integer | Target completion time. |
| `is_active` | boolean | Public availability flag. |
| `allow_scan` | boolean | Whether file upload is allowed. |
| `allow_eform` | boolean | Whether e-form submission is allowed. |
| `workflow_steps` | JSONB | Ordered workflow step definitions. |
| `form_schema` | JSONB | Dynamic form schema. |
| `required_fields` | JSONB | Required data/extraction fields. |
| `sample_markdown` | text nullable | Optional legacy sample markdown content. |
| `sample_markdown_url` | string nullable | Sample file URL used for direct verify flows. |
| `sample_status` | string nullable | Sample processing/readiness status. |
| `created_at` | timestamptz | Creation timestamp. |
| `updated_at` | timestamptz | Update timestamp. |

### `documents`

Stores student submissions and workflow state.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key. |
| `student_id` | UUID | FK to submitting user. |
| `doc_type_id` | UUID | FK to document type. |
| `current_dept_id` | UUID nullable | Department currently responsible for processing. |
| `locked_by_id` | UUID nullable | Reviewer who claimed the document. |
| `submission_type` | enum `submissiontype` | Scan/file or e-form style submission. |
| `current_step_index` | integer | Workflow step pointer. |
| `status` | enum `documentstatus` | Current document state. |
| `locked_at` | timestamptz nullable | Claim timestamp. |
| `sla_deadline` | timestamptz nullable | SLA target. |
| `ai_confidence` | float nullable | AI extraction/analysis confidence. |
| `ocr_raw_text` | text nullable | OCR output. |
| `extracted_data` | JSONB nullable | AI-extracted fields. |
| `external_context` | JSONB nullable | SIS/HRM/integration context. |
| `file_url` | string nullable | Uploaded file location. |
| `file_name` | string nullable | Original file name. |
| `file_size` | integer nullable | Uploaded file size. |
| `content_type` | string nullable | MIME type. |
| `form_data` | JSONB nullable | E-form payload. |
| `created_at` | timestamptz | Creation timestamp. |
| `updated_at` | timestamptz | Update timestamp. |

Indexes:

- `ix_documents_dept_status_sla(current_dept_id, status, sla_deadline)` for staff queues and SLA sorting.

### `approvals`

Immutable audit trail for workflow transitions.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key. |
| `document_id` | UUID | FK to document. |
| `actor_id` | UUID | FK to user who performed action. |
| `dept_id` | UUID nullable | Department context for the action. |
| `action` | enum `approvalaction` | Workflow action. |
| `step_index` | integer nullable | Workflow step at time of action. |
| `previous_status` | enum/string nullable | State before action. |
| `new_status` | enum/string nullable | State after action. |
| `comment` | text nullable | Reviewer comment. |
| `created_at` | timestamptz | Action timestamp. |

### `notifications`

User-facing notifications.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID | Primary key. |
| `user_id` | UUID | FK to recipient; cascades on user delete. |
| `doc_id` | UUID nullable | FK to document; set null on document delete. |
| `type` | string/enum | Notification category. |
| `title` | string | Short title. |
| `body` | text | Message body. |
| `is_read` | boolean | Read marker. |
| `created_at` | timestamptz | Creation timestamp. |

## Chat tables

Chat tables are defined by migrations and used by AI worker session/history persistence.

### `chat_sessions`

| Column | Notes |
|---|---|
| `id` | Session ID. |
| `user_id` | Owner user. |
| `agent_type` | Student/admin agent type, added by migration. |
| `title` | Optional session title. |
| `created_at`, `updated_at` | Timezone-aware UTC timestamps. |

### `chat_messages`

| Column | Notes |
|---|---|
| `id` | Message ID. |
| `session_id` | FK to chat session. |
| `role` | `user` or `assistant`. |
| `content` | Message text. |
| `intent` | Optional detected/handled intent. |
| `created_at` | Timezone-aware UTC timestamp. |

### `chat_audit_logs`

Stores durable chatbot audit rows consumed from Redis Stream audit events. `event_id` is a nullable idempotency UUID with a partial unique index for duplicate-safe consumers; `metadata_json` stores small sanitized context such as channel, write-action status, or error category. Raw prompts, JWTs, credentials, file contents, and raw SQL literals are not stored in audit metadata.

## Enums

| Enum | Values / purpose |
|---|---|
| `userrole` | `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`. |
| `userstatus` | `ACTIVE`, `INACTIVE`, `LOCKED`. |
| `departmenttype` | Department category such as office/faculty. |
| `documentstatus` | Submission/review lifecycle states. |
| `approvalaction` | Workflow actions such as approve/reject/request revision/verify/transfer. |
| `submissiontype` | File scan/upload vs e-form submission. |

## Migration timeline

| Revision | Purpose |
|---|---|
| `0001_init` | Initial enums and core tables: users, departments, document types, documents, approvals. |
| `0002_add_missing_columns` | Adds submission type, form data, document type metadata, approval state fields. |
| `0003_add_uuid_default_to_users_id` | Adds UUID default for `users.id`. |
| `0004_create_notifications_table` | Adds notifications. |
| `0005_create_chat_tables` | Adds chat sessions/messages. |
| `0006_create_chat_audit_logs` | Adds chat audit logs. |
| `0007_add_agent_type_to_chat_sessions` | Adds `agent_type`. |
| `0008_add_title_to_chat_sessions` | Adds chat session title. |
| `0008_seed_document_type_form_schema` | Seeds canonical form schemas. |
| `0009_add_sample_markdown_to_document_types` | Adds sample markdown metadata. |
| `0010_merge_doc_types_and_chat_heads` | Merges migration heads. |
| `0011_add_chat_audit_event_id` | Adds chat audit event idempotency and sanitized metadata storage. |
| `0012_timezone_aware_timestamps` | Converts persisted application and chat timestamps to timezone-aware UTC storage. |

## Neo4j RAG schema

Neo4j stores document chunks, entities, relationships, and vector embeddings for RAG.

### Nodes

| Label | Purpose | Key properties |
|---|---|---|
| `Document` / `SourceDocument` | Source document metadata. | `doc_id`, title/source fields. |
| `Chunk` | Searchable content chunk. | `chunk_id`, `content`, `legal_path`, `keywords`, `embedding`. |
| `Entity` | Canonical entity. | `entity_id`, `name`, `normalized_name`, `aliases`, `description`, `embedding_text`, `embedding`. |

### Relationships

| Relationship | Purpose |
|---|---|
| `HAS_CHUNK` | Connects documents to chunks. |
| `MENTIONS` | Connects chunks to entities they mention. |
| Semantic relation types | Domain graph relations between entities, such as `REQUIRES`, `APPLIES_TO`, `PART_OF`, `PROHIBITS`, `DEFINED_BY`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, `AMENDS`, `RELATES_TO`. |

### Indexes and constraints

- Unique constraints on document ID, chunk ID, and entity ID.
- Full-text index on chunk content, legal path, and keywords.
- Full-text index on entity names, aliases, and descriptions.
- Vector index `chunk_embedding` using cosine similarity and configured embedding dimension.
- Vector index `entity_embedding` using cosine similarity and configured embedding dimension.

## Data ownership rules

- Students can only read their own `documents` rows.
- Staff/approvers can process documents assigned to their current workflow department/step.
- Admin users have broad administrative access.
- Chat session history is owner-scoped.
- Internal callbacks require shared backend API key validation.
