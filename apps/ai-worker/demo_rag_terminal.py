from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


AI_WORKER_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(AI_WORKER_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from src.rag.retrieval.models import Citation, RetrievalQuery
from src.rag.retrieval.service import RagAnswerService, build_rag_answer_service


EXIT_COMMANDS = {"exit", "quit", ":q"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Interactive terminal demo for the UET regulation RAG chatbot."
    )
    parser.add_argument(
        "--question",
        help="Ask one question and exit instead of starting interactive chat.",
    )
    parser.add_argument(
        "--session-id",
        default="terminal-demo",
        help="Session identifier used for tracing. Default: terminal-demo",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Optional max number of context chunks to keep.",
    )
    return parser.parse_args()


async def ask_once(
    service: RagAnswerService,
    *,
    question: str,
    session_id: str,
    top_k: int | None,
) -> None:
    result = await service.answer(
        RetrievalQuery(
            query=question,
            session_id=session_id,
            top_k=top_k,
        )
    )
    print_answer(question, result.answer, result.citations, result.metadata)


def print_answer(
    question: str,
    answer: str,
    citations: list[Citation],
    metadata: dict[str, object],
) -> None:
    print("\n" + "=" * 80)
    print("Cau hoi:")
    print(question.strip())
    print("\nTra loi:")
    print(answer.strip() or "(rong)")

    if citations:
        print("\nCan cu:")
        for idx, citation in enumerate(citations, start=1):
            legal_path = citation.legal_path.strip() or "(khong co legal_path)"
            document_name = citation.document_name.strip() or "(khong co document_name)"
            page_text = _format_pages(citation.page_start, citation.page_end)
            print(f"{idx}. {document_name}")
            print(f"   - legal_path: {legal_path}")
            print(f"   - chunk_id: {citation.chunk_id}")
            if page_text:
                print(f"   - pages: {page_text}")
    else:
        print("\nCan cu:\n(khong co citation)")

    if metadata:
        print("\nThong tin truy hoi:")
        for key in sorted(metadata):
            print(f"- {key}: {metadata[key]}")
    print("=" * 80)


def _format_pages(page_start: int | None, page_end: int | None) -> str:
    if page_start is None and page_end is None:
        return ""
    if page_start is not None and page_end is not None:
        if page_start == page_end:
            return str(page_start)
        return f"{page_start}-{page_end}"
    return str(page_start if page_start is not None else page_end)


async def interactive_chat(
    service: RagAnswerService,
    *,
    session_id: str,
    top_k: int | None,
) -> None:
    print("RAG chatbot noi quy UET")
    print("Nhap cau hoi va nhan Enter. Dung bang: exit, quit, :q")

    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nThoat.")
            return

        if not question:
            continue
        if question.lower() in EXIT_COMMANDS:
            print("Thoat.")
            return

        try:
            await ask_once(
                service,
                question=question,
                session_id=session_id,
                top_k=top_k,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"\n[Loi] {type(exc).__name__}: {exc}")


async def _main() -> int:
    args = parse_args()
    service = build_rag_answer_service()
    try:
        if args.question:
            await ask_once(
                service,
                question=args.question,
                session_id=args.session_id,
                top_k=args.top_k,
            )
            return 0

        await interactive_chat(
            service,
            session_id=args.session_id,
            top_k=args.top_k,
        )
        return 0
    finally:
        service.close()


def main() -> int:
    return asyncio.run(_main())


if __name__ == "__main__":
    raise SystemExit(main())
