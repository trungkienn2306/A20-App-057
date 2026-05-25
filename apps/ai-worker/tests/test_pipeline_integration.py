# Tests: Integration — Full Pipeline
# Chạy toàn bộ LangGraph pipeline với mock LLM responses.
# Kiểm tra:
#   - Happy path: ảnh hợp lệ → extracted_data đúng schema
#   - Early-exit path: ảnh rỗng → status = INVALID_IMAGE_REJECTED
#   - Evidence path: doc_type cần minh chứng → evidence node được gọi
#   - Low confidence path → status = PENDING_REVIEW_MANUAL
