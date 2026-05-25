# Task Breakdown cho `llm-finetune`

## Mục tiêu

Chia nhỏ công việc trong thư mục `apps/ai-worker/src/llm-finetune` thành các đầu việc có thể thực hiện, kiểm tra và bàn giao độc lập.

## Nguyên tắc triển khai

1. Ưu tiên `RAG + prompt` là nguồn tri thức chính.
2. Fine-tune chỉ dùng để chuẩn hóa hành vi trả lời.
3. Mỗi task phải có đầu ra cụ thể và tiêu chí kiểm tra ngắn gọn.

## Task theo giai đoạn

### Giai đoạn 1: Chuẩn hóa tài liệu và phạm vi

| ID | Task | Đầu ra | Verify |
| --- | --- | --- | --- |
| T1 | Chốt mục tiêu của bài toán fine-tune | README và plan mô tả rõ phạm vi, mục tiêu, giới hạn | Đọc `README.md` và `finetune_plan_chatbot_noi_quy.md` không còn mâu thuẫn |
| T2 | Chuẩn hóa danh sách artifact hiện có trong thư mục | README liệt kê đúng dataset, notebook, model merged, script demo | Đối chiếu với cây file thực tế |
| T3 | Tạo task board triển khai | File `TASKS.md` | File tồn tại và bao phủ đủ các nhóm việc chính |

### Giai đoạn 2: Dữ liệu fine-tune

| ID | Task | Đầu ra | Verify |
| --- | --- | --- | --- |
| D1 | Rà soát schema JSONL cho train/val/test | Schema thống nhất cho `messages` và `metadata` | Mở ngẫu nhiên vài dòng từ `train.jsonl`, `val.jsonl`, `test.jsonl` |
| D2 | Kiểm tra phân loại mẫu dữ liệu | Mẫu được chia đúng nhóm: grounded, refusal, clarification, procedure | Đếm hoặc đọc mẫu đại diện theo `metadata.category` |
| D3 | Kiểm tra chất lượng citation | Câu trả lời có phần `Căn cứ` khi đủ thông tin | Soát mẫu ngẫu nhiên trong dataset |
| D4 | Kiểm tra mẫu từ chối | Câu thiếu căn cứ không bị bịa nội dung | Soát nhóm `refusal_no_evidence` |
| D5 | Kiểm tra mẫu hỏi lại | Câu mơ hồ có yêu cầu làm rõ | Soát nhóm `clarification_needed` |
| D6 | Viết checklist làm sạch dataset | Checklist chất lượng cho người biên soạn dữ liệu | Bổ sung vào tài liệu hướng dẫn dataset nếu cần |

### Giai đoạn 3: Notebook huấn luyện

| ID | Task | Đầu ra | Verify |
| --- | --- | --- | --- |
| N1 | Xác nhận notebook dùng đúng base model `Qwen2.5-1.5B-Instruct` | Notebook khớp với định hướng demo hiện tại | Tìm chuỗi model name trong notebook |
| N2 | Xác nhận pipeline tokenize theo chat template | Bước tokenize rõ ràng, không sai format hội thoại | Soát cell tiền xử lý |
| N3 | Xác nhận cấu hình QLoRA | Có target modules, quantization, learning rate, epoch | Soát cell cấu hình train |
| N4 | Xác nhận bước lưu adapter và merge model | Notebook có flow train -> save adapter -> merge -> demo | Soát cell cuối notebook |
| N5 | Ghi lại yêu cầu môi trường Kaggle | Tài liệu nêu GPU, package, giới hạn VRAM | Đối chiếu README và plan |

### Giai đoạn 4: Artifact model và demo local

| ID | Task | Đầu ra | Verify |
| --- | --- | --- | --- |
| M1 | Kiểm tra tính đầy đủ của merged model | Có đủ config, tokenizer, weights, template | Soát thư mục `qwen2_5_1_5b_student_chatbot_merged` |
| M2 | Kiểm tra script demo terminal | Script load đúng model merged và in ra câu trả lời | Chạy `demo_qwen_1_5b_terminal.py` khi môi trường sẵn sàng |
| M3 | Ghi rõ giới hạn demo CPU | README nêu rõ trạng thái CPU và hướng nâng cấp CUDA | Đọc phần demo local trong README |
| M4 | Mở rộng demo nhiều câu hỏi mẫu | Script hoặc file test prompt cho nhiều tình huống | Có danh sách prompt hoặc script demo mở rộng |

### Giai đoạn 5: Đánh giá mô hình

| ID | Task | Đầu ra | Verify |
| --- | --- | --- | --- |
| E1 | Chốt bộ test hành vi bắt buộc | Danh sách câu hỏi đánh giá theo từng nhóm | Đối chiếu với mục test trong plan |
| E2 | So sánh base model và fine-tuned model | Bảng before/after theo cùng test set | Có file hoặc báo cáo đánh giá |
| E3 | Theo dõi các metric chính | Format, citation, refusal, clarification, hallucination | Có bảng metric tối thiểu |
| E4 | Thu thập ví dụ lỗi tiêu biểu | Danh sách failure cases để quay lại sửa dataset | Có ghi chú lỗi hoặc report |

### Giai đoạn 6: Tích hợp triển khai

| ID | Task | Đầu ra | Verify |
| --- | --- | --- | --- |
| I1 | Xác định interface giữa RAG và model fine-tuned | Prompt contract hoặc input schema | Có mô tả rõ input gồm câu hỏi + ngữ cảnh |
| I2 | Chốt format phản hồi đưa sang AI worker | Response format ổn định cho tầng ứng dụng gọi tới | Có tài liệu hoặc schema trả lời |
| I3 | Xác định chiến lược fallback khi thiếu căn cứ | Luồng từ chối hoặc yêu cầu làm rõ rõ ràng | Soát logic trong tài liệu thiết kế |
| I4 | Xác định hướng đóng gói cho backend hoặc worker | Danh sách bước tích hợp thực tế | Có checklist triển khai |

## Thứ tự ưu tiên đề xuất

1. `T1-T3`: chốt phạm vi và tài liệu.
2. `D1-D6`: ổn định dataset trước khi chỉnh huấn luyện.
3. `N1-N5`: xác nhận notebook và môi trường train.
4. `M1-M4`: bảo đảm demo local chạy được và dễ trình bày.
5. `E1-E4`: đánh giá có cấu trúc thay vì chỉ xem output cảm tính.
6. `I1-I4`: chuẩn bị ghép vào pipeline thật.

## Checklist bàn giao tối thiểu

- README mô tả đúng hiện trạng thư mục.
- Có file task breakdown để theo dõi công việc.
- Dataset có train/val/test rõ ràng.
- Notebook thể hiện rõ pipeline QLoRA.
- Model merged đủ artifact để demo.
- Có kế hoạch đánh giá base model và fine-tuned model.
