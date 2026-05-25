# Project Mô Tả

## 1. Tổng quan

Project này xây dựng một chatbot hỏi đáp các nội quy, quy định và thủ tục của trường đại học.

Hướng đi chính của project:

- RAG và system prompt là năng lực chính khi triển khai thật.
- Fine-tune được dùng để chuẩn hóa hành vi trả lời của model.
- Model cần học cách trả lời đúng format, có trích dẫn, biết từ chối khi thiếu căn cứ, và biết hỏi lại khi câu hỏi mơ hồ.

Phiên bản hiện tại trong workspace đã chuyển trọng tâm sang `Qwen2.5-1.5B-Instruct` để dễ demo local hơn so với bản `7B`.

## 2. Mục tiêu fine-tune

Project không nhằm nhồi toàn bộ kiến thức quy định vào weights của model.

Mục tiêu fine-tune cụ thể:

- Trả lời với giọng điệu trang trọng, rõ ràng.
- Biết bám sát căn cứ tài liệu được cung cấp.
- Luôn có phần `Căn cứ` khi đủ thông tin.
- Từ chối trả lời nếu không đủ căn cứ.
- Hỏi lại nếu câu hỏi của sinh viên mơ hồ.
- Giữ format trả lời ổn định:

```md
Trả lời ngắn:
...

Căn cứ:
- ...

Chi tiết:
...

Lưu ý:
...
```

## 3. Cấu trúc project hiện tại

### File chính

- [README.md](<D:\VIN AI Action\LLM finetune\README.md>): tài liệu mô tả project.
- [demo_qwen_1_5b_terminal.py](<D:\VIN AI Action\LLM finetune\demo_qwen_1_5b_terminal.py>): file demo terminal, chạy lên là load model merged và trả lời 1 câu hỏi mẫu có sẵn trong code.
- [finetune_qwen2_5_1_5b_student_chatbot_kaggle.ipynb](<D:\VIN AI Action\LLM finetune\finetune_qwen2_5_1_5b_student_chatbot_kaggle.ipynb>): notebook Kaggle để fine-tune `Qwen2.5-1.5B-Instruct`.
- [finetune_plan_chatbot_noi_quy.md](<D:\VIN AI Action\LLM finetune\finetune_plan_chatbot_noi_quy.md>): kế hoạch fine-tune tổng thể.
- [huong_dan_xay_dataset_chatbot_noi_quy.md](<D:\VIN AI Action\LLM finetune\huong_dan_xay_dataset_chatbot_noi_quy.md>): hướng dẫn xây dataset.
- [pyproject.toml](<D:\VIN AI Action\LLM finetune\pyproject.toml>): metadata project cho Python/uv.

### Thư mục dữ liệu

- [finetune data](<D:\VIN AI Action\LLM finetune\finetune data>): chứa `train.jsonl`, `val.jsonl`, `test.jsonl`.
- [markdown](<D:\VIN AI Action\LLM finetune\markdown>): các tài liệu markdown đã chuẩn hóa từ thông báo, quy chế, thủ tục.
- [student-form-data-clean](<D:\VIN AI Action\LLM finetune\student-form-data-clean>): các mẫu đơn và biểu mẫu đã làm sạch.

### Model artifact

- [qwen2_5_1_5b_student_chatbot_merged](<D:\VIN AI Action\LLM finetune\qwen2_5_1_5b_student_chatbot_merged>): merged model local để demo.

Thư mục merged hiện có các file chính:

- `model.safetensors`
- `config.json`
- `generation_config.json`
- `tokenizer.json`
- `tokenizer_config.json`
- `chat_template.jinja`

## 4. Dataset và format

Dataset fine-tune dùng format chat:

```json
{
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."}
  ],
  "metadata": {
    "category": "...",
    "source_doc": "...",
    "source_section": "..."
  }
}
```

Bộ dữ liệu hiện tại được chia thành:

- `train.jsonl`
- `val.jsonl`
- `test.jsonl`

Nội dung tập trung vào:

- câu hỏi có căn cứ rõ ràng,
- câu hỏi về thủ tục nhiều bước,
- câu hỏi cần hỏi lại,
- câu hỏi thiếu căn cứ cần từ chối,
- cách trả lời giống phong cách hành chính học đường.

## 5. Notebook fine-tune Kaggle

Notebook `1.5B` giữ cùng pipeline đã dùng cho bản `7B`, gồm:

1. Cài thư viện.
2. Load và validate dataset.
3. Tokenize bằng chat template.
4. Load `Qwen/Qwen2.5-1.5B-Instruct`.
5. Fine-tune bằng QLoRA 4-bit.
6. Lưu adapter.
7. Chạy inference demo.
8. So sánh `base model` và `fine-tuned model`.
9. Merge model để phục vụ demo local.

Notebook được thiết kế để chạy trên Kaggle GPU.

## 6. Demo local

Project hiện ưu tiên demo local bằng merged model `1.5B`.

Chạy file:

```powershell
.\.venv\Scripts\python.exe .\demo_qwen_1_5b_terminal.py
```

Script sẽ:

- load merged model từ thư mục `qwen2_5_1_5b_student_chatbot_merged`,
- dùng sẵn 1 câu hỏi demo trong code,
- dùng sẵn 1 đoạn nguồn tài liệu demo,
- in trực tiếp câu trả lời ra terminal.

Lưu ý:

- Môi trường `.venv` hiện đang nhìn thấy `torch` và `transformers` từ Python hệ thống.
- Trạng thái hiện tại đang chạy được trên CPU.
- Nếu muốn demo nhanh hơn, cần cài `torch` bản CUDA phù hợp với GPU NVIDIA trên máy.

## 7. Trạng thái hiện tại

Những gì đã có sẵn:

- dataset train/val/test,
- notebook fine-tune `1.5B`,
- merged model `1.5B`,
- file demo terminal chạy một phát là ra kết quả,
- tài liệu hướng dẫn xây dataset và kế hoạch fine-tune.

Những gì nên làm tiếp nếu mở rộng project:

- cài `torch` bản CUDA để chạy GPU local,
- bổ sung script demo cho nhiều câu hỏi mẫu,
- thêm giao diện web nhẹ nếu cần trình bày,
- ghép với pipeline RAG khi triển khai thật.

## 8. Ghi chú

- Bản `1.5B` được giữ lại để dễ demo trên máy cá nhân.
- Hướng nghiệp vụ vẫn là `RAG + prompt + fine-tuned behavior`.
- Bản `7B` phù hợp hơn cho đánh giá chất lượng trên Kaggle/Colab, nhưng không còn giữ artifact trong workspace hiện tại.

## 9. Tài liệu task breakdown

Để theo dõi công việc theo từng bước nhỏ, xem thêm file `TASKS.md` trong cùng thư mục. File này chia phần việc theo các nhóm: dữ liệu, huấn luyện, đánh giá, demo và tích hợp triển khai.
