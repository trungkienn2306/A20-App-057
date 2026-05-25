# Document Template Matching and Vision Pipeline

## Purpose

This document explains how the project validates uploaded student documents against administrator-managed sample documents, and how the AI worker vision pipeline is organized in `apps/ai-worker/src/vision stages`.

## Feature summary

The platform supports document-type-specific sample files. When a student uploads a scanned document for a document type that has a ready sample file, the backend dispatches an asynchronous AI verification job. The AI worker preprocesses both the uploaded file and the sample file, compares them directly with OpenAI `gpt-5`, and returns an accept/reject decision plus a human-readable analysis.

If a document type does not have a ready sample file, the backend does not block submission. The document is routed to manual review instead.

## Main actors

| Actor | Responsibility |
|---|---|
| Admin | Upload and maintain sample files for each document type. |
| Student | Submit scanned PDF/image documents for verification. |
| Backend | Store files, enqueue jobs, and persist verification results. |
| AI worker Celery | Validate sample files and run document verification jobs. |
| OpenAI `gpt-5` | Compare upload pages and sample pages in the direct vision step. |

## End-to-end flow

```mermaid
flowchart TD
    Admin[Admin] -->|Upload sample file| Backend[Backend API]
    Backend -->|Store original sample| S3[(S3 / MinIO)]
    Backend -->|Enqueue ai_worker.process_sample| Queue[(Redis / Celery queue)]
    Queue --> SampleWorker[AI worker Celery]
    SampleWorker -->|Download sample| S3
    SampleWorker -->|Run preprocess.py| Preprocess[Preprocess pages]
    Preprocess -->|Sample is readable| SampleCallback[Internal callback]
    SampleCallback -->|Mark sample ready| DocType[Document type sample state]

    Student[Student] -->|Upload PDF / image| Backend
    Backend -->|Store uploaded file| S3
    Backend -->|Create document record| Document[(Document record)]
    DocType -->|Sample ready| VerifyDecision{Ready sample exists?}
    Document --> VerifyDecision
    VerifyDecision -->|Yes| VerifyQueue[Enqueue ai_worker.verify_document]
    VerifyQueue --> Queue
    Queue --> VerifyWorker[AI worker Celery]
    VerifyWorker -->|Download upload + sample| S3
    VerifyWorker -->|Run preprocess_markdown_verify.py| VerifyPipeline[Preprocess + direct vision verify]
    VerifyPipeline -->|preprocess.py| Preprocess
    VerifyPipeline -->|LLM_verify_file.py with gpt-5| VisionModel[Direct template comparison]
    VisionModel --> VerifyCallback[Internal document callback]
    VerifyCallback -->|accepted + ai_result| Backend
    Backend -->|Update document state| Document
    VerifyDecision -->|No| ManualReview[Route to manual review]
    Backend --> ManualReview
    VerifyWorker -->|Dead-letter / ai_error fallback| ManualReview
```

### 1. Sample preparation flow

1. Admin uploads a sample file for a document type.
2. Backend stores the original file in S3/MinIO.
3. Backend enqueues `ai_worker.process_sample`.
4. `apps/ai-worker/src/worker.py` downloads the sample file.
5. The worker runs `preprocess.py` to confirm the sample can be decoded and preprocessed into pages.
6. If preprocessing succeeds, the worker calls the backend internal callback for the document type.
7. The sample file is marked ready for later document verification.

This flow validates the original sample file itself. The current pipeline does not require legacy sample markdown to perform runtime verification.

### 2. Student verification flow

1. Student uploads a PDF, JPEG, or PNG document.
2. Backend stores the file and creates the document record.
3. If the document type has a ready sample file, backend enqueues `ai_worker.verify_document`.
4. The worker downloads both the uploaded file and sample file from S3/MinIO.
5. `preprocess_markdown_verify.py` orchestrates preprocessing and direct vision verification.
6. `preprocess.py` converts the upload and sample into cleaned page images.
7. `LLM_verify_file.py` sends both page sets to OpenAI `gpt-5` for template and completeness comparison. When PDF text-layer precheck is available and the OpenAI vision request fails transiently, the worker returns a degraded non-accepting result from the precheck instead of retrying the whole verification job.
8. The worker patches the backend internal document endpoint with `accepted` and `ai_result`.
9. Backend updates the document state. If the AI job dead-letters, the worker sends `ai_error` so the document falls back to manual review.

## Pipeline stages in `apps/ai-worker/src/vision stages`

The folder name intentionally contains a space because `worker.py` loads it dynamically through `sys.path`.

| File | Role |
|---|---|
| `preprocess.py` | Stage 1 preprocessing for PDF/image inputs. Converts pages, detects document bounds, applies perspective correction, grayscale, denoise, and binarization. |
| `LLM_verify_file.py` | Stage 2 direct vision comparison. Encodes processed pages and asks OpenAI `gpt-5` to compare uploaded and sample documents. |
| `preprocess_markdown_verify.py` | Current orchestration path for verification jobs. Runs preprocessing first, then direct comparison against the sample. |
| `preprocess_markdown.py` | Legacy preprocessing-to-markdown helper retained for older workflows and experiments. |
| `VLLM_image_to_markdown.py` | Legacy image-to-markdown conversion path. |
| `ai_pipeline_architecture.md` | Local implementation note describing the current vision-stage layout and execution order. |

## Stage details

### Stage 1: preprocessing

`preprocess.py` handles both PDFs and image files.

- PDF inputs are rendered page by page into images.
- The document scanner attempts to locate the document region.
- Perspective correction aligns the page.
- Image cleanup prepares the page for downstream visual comparison.

Output: `list[np.ndarray]`, where each item is one processed page image.

### Stage 2: direct vision verification

`LLM_verify_file.py` receives processed upload pages and processed sample pages.

- Each page is encoded to an image payload.
- Upload and sample pages are sent in the same request.
- The model evaluates form-template similarity and content completeness.
- The current result contract includes:

```python
{
    "result": str,
    "accepted": bool,
    "OCR_upload_confidence": -1.0,
    "OCR_sample_confidence": -1.0,
}
```

The confidence fields stay at `-1.0` because this direct-vision path does not use a separate OCR confidence score.

## Runtime integration points

### Backend integration

Relevant backend behavior:

- Sample upload triggers asynchronous sample validation.
- Student scan upload triggers asynchronous verification only when a ready sample file exists.
- Internal callbacks are used to update sample readiness and document AI results.
- Duplicate callbacks are handled idempotently by the worker job-state mechanism.

### AI worker integration

`apps/ai-worker/src/worker.py` is the runtime boundary for:

- dynamic loading of `vision stages`
- S3/MinIO downloads
- deadline enforcement
- retry vs permanent-failure classification
- Redis job-state tracking
- dead-letter handling
- backend fallback patching

## Reliability model

The verification flow treats failures differently based on whether retry can help.

| Failure type | Behavior |
|---|---|
| Temporary OpenAI model/network failures after successful PDF text precheck | Return a degraded non-accepting result from the text precheck, preserving signature checks. |
| Other temporary model/network/timeout/process failures | Retry with bounded exponential backoff. |
| Permanent vision-input failures such as unreadable or empty pages | Skip retry and send directly to the dead-letter queue. |
| Exhausted verification retries | Dead-letter the job and patch backend `ai_error` so the document is routed to manual review. |

Important runtime notes:

- Document verification is bounded by `VERIFY_DOCUMENT_TIMEOUT_SECONDS`.
- Celery applies late ack, single-item prefetch, and bounded retries.
- Dead-letter entries are pushed to `CELERY_DLQ_KEY`.
- Sample processing only checks that the original sample file can be preprocessed; it does not produce runtime markdown for the current verification decision.

## Operational constraints

- The `vision stages` directory name contains a space and should not be renamed casually because `worker.py` imports from that exact location.
- On Windows, Celery should run with `-P solo`.
- The AI worker requires `OPENAI_API_KEY` or the selected LLM provider key, plus backend internal callback and S3 configuration.

## Related files

| Path | Purpose |
|---|---|
| `apps/ai-worker/src/worker.py` | Celery entry point and retry/dead-letter orchestration. |
| `apps/ai-worker/src/vision stages/preprocess.py` | Vision preprocessing stage. |
| `apps/ai-worker/src/vision stages/LLM_verify_file.py` | Direct upload-vs-sample comparison stage. |
| `apps/ai-worker/src/vision stages/preprocess_markdown_verify.py` | Current verification orchestration entry. |
| `apps/ai-worker/src/vision stages/ai_pipeline_architecture.md` | Local pipeline implementation note. |
| `docs/project/en/architecture_documentation.md` | Project-wide architecture context. |
| `docs/project/en/ai_worker_runbook.md` | Operational details for runtime, retries, DLQ, and rollback. |
