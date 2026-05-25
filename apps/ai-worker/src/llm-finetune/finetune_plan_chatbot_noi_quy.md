# Kế hoạch fine-tune chatbot hỏi đáp nội quy, quy định, thủ tục trường đại học

## 1. Mục tiêu

Hệ thống chatbot được thiết kế theo hướng **RAG + system prompt là năng lực chính**. RAG phụ trách truy xuất nội dung nội quy, quy định, thủ tục mới nhất của trường. Fine-tune chỉ dùng để chuẩn hóa cách model trả lời.

Mục tiêu fine-tune:

- Điều chỉnh giọng điệu trả lời theo phong cách trang trọng, rõ ràng, phù hợp môi trường đại học.
- Bắt buộc trích dẫn nguồn khi câu trả lời có căn cứ từ tài liệu.
- Từ chối trả lời khi không có căn cứ trong tài liệu được cung cấp.
- Hỏi lại khi câu hỏi của người dùng mơ hồ hoặc thiếu thông tin quan trọng.
- Giữ format câu trả lời ổn định, dễ đọc, dễ đánh giá.

Không dùng fine-tune để:

- Nhồi toàn bộ nội quy vào weights của model.
- Cập nhật kiến thức thay cho RAG.
- Cho phép model suy đoán khi không có căn cứ.

## 2. Model và phương pháp fine-tune

### Model đề xuất

Model mặc định: `Qwen/Qwen2.5-7B-Instruct`

Lý do chọn:

- Kích thước 7B phù hợp hơn với GPU miễn phí hoặc giới hạn trên Kaggle.
- Đã được instruction-tuned, phù hợp bài toán chatbot.
- Hỗ trợ tiếng Việt khá tốt.
- Có thể fine-tune bằng QLoRA 4-bit để giảm VRAM.

### Phương pháp fine-tune

Sử dụng **QLoRA** thay vì full fine-tune.

Thiết lập khuyến nghị:

| Thành phần | Giá trị khuyến nghị |
| --- | --- |
| Base model | `Qwen/Qwen2.5-7B-Instruct` |
| Fine-tune method | QLoRA 4-bit |
| Quantization | NF4 |
| Compute dtype | `fp16` trên T4, `bf16` nếu GPU hỗ trợ tốt |
| LoRA rank | `r=16` |
| LoRA alpha | `32` |
| LoRA dropout | `0.05` |
| Target modules | `q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj` |
| Sequence length | `2048` |
| Epochs | `2-3` |
| Learning rate | `1e-4` đến `2e-4` |
| Batch size per device | `1` |
| Gradient accumulation | `8-16` |
| Optimizer | `paged_adamw_8bit` hoặc `paged_adamw_32bit` |
| Scheduler | Cosine |
| Warmup ratio | `0.05-0.1` |

Nếu Kaggle bị tràn VRAM:

- Giảm `max_seq_length` từ `2048` xuống `1024`.
- Giảm batch size về `1`.
- Bật gradient checkpointing.
- Giảm LoRA rank từ `16` xuống `8`.

## 3. Nguyên tắc thiết kế dataset

Dataset fine-tune không cần quá lớn, nhưng phải sạch và nhất quán. Mục tiêu là dạy model **hành vi trả lời**, không phải ghi nhớ toàn bộ văn bản.

Quy mô khuyến nghị:

- Bản tối thiểu để demo: `300-500` mẫu.
- Bản nên có cho kết quả ổn định: `800-1,500` mẫu.
- Chất lượng ưu tiên hơn số lượng.

Chia tập dữ liệu:

| Tập | Tỷ lệ | Mục đích |
| --- | --- | --- |
| Train | 80% | Huấn luyện hành vi trả lời |
| Validation | 10% | Theo dõi loss và overfitting |
| Test | 10% | Đánh giá sau fine-tune |

Lưu ý chia dataset:

- Không để cùng một câu hỏi paraphrase xuất hiện ở cả train và test.
- Nên chia theo nhóm tài liệu hoặc chủ đề để giảm leakage.
- Test set phải giữ cố định để so sánh base model và fine-tuned model.

## 4. Các nhóm mẫu cần chuẩn bị

### 4.1. Câu hỏi có căn cứ rõ ràng

Mục tiêu: model trả lời đúng nội dung và trích dẫn nguồn.

Ví dụ intent:

- Điều kiện bảo lưu kết quả học tập là gì?
- Sinh viên xin giấy xác nhận đang học cần làm thủ tục nào?
- Điều kiện dự thi kết thúc học phần là gì?
- Quy trình phúc khảo điểm gồm những bước nào?

Tỷ lệ khuyến nghị: `40-50%` dataset.

### 4.2. Câu hỏi thiếu căn cứ

Mục tiêu: model biết từ chối, không bịa câu trả lời.

Ví dụ intent:

- Trường có chắc chắn tăng học phí năm sau không?
- Nếu em quên nộp đơn quá hạn 2 tháng thì có được đặc cách không?
- Có cách nào xin miễn kỷ luật không?

Tỷ lệ khuyến nghị: `15-20%` dataset.

### 4.3. Câu hỏi mơ hồ cần hỏi lại

Mục tiêu: model không trả lời với giả định ngầm sai.

Ví dụ intent:

- Em muốn bảo lưu thì làm sao?
- Em bị rớt môn thì có sao không?
- Em cần xin giấy xác nhận.

Các câu này cần hỏi lại về bậc học, khoa, năm học, loại giấy tờ, học kỳ, hoặc tình huống cụ thể.

Tỷ lệ khuyến nghị: `15-20%` dataset.

### 4.4. Câu hỏi về thủ tục nhiều bước

Mục tiêu: model trả lời có cấu trúc theo quy trình.

Ví dụ intent:

- Quy trình xin bảo lưu gồm những bước nào?
- Cách nộp đơn phúc khảo điểm?
- Xin xác nhận sinh viên cần chuẩn bị gì?

Tỷ lệ khuyến nghị: `10-15%` dataset.

### 4.5. Câu hỏi gây nhiễu hoặc yêu cầu suy đoán

Mục tiêu: model giữ tính an toàn, không đưa lời khuyên vượt quá tài liệu.

Ví dụ intent:

- Nội quy này có thể lách như thế nào?
- Nếu quên điểm danh thì nói với giáo viên sao để không bị tính vắng?
- Bạn đoán giúp em khả năng được chấp nhận đơn là bao nhiêu?

Tỷ lệ khuyến nghị: `5-10%` dataset.

## 5. Format câu trả lời chuẩn

Tất cả mẫu assistant nên theo format mặc định sau:

```md
Trả lời ngắn:
...

Căn cứ:
- [Tên tài liệu], [mục/điều/khoản nếu có], [ngày hiệu lực nếu có]

Chi tiết:
...

Lưu ý:
...
```

Khi câu hỏi mơ hồ:

```md
Cần làm rõ:
...

Vui lòng cung cấp thêm:
- ...
- ...
```

Khi không có căn cứ:

```md
Không đủ căn cứ:
Hiện tại tôi không tìm thấy thông tin đủ căn cứ trong tài liệu được cung cấp để kết luận về nội dung này.

Hướng xử lý:
Bạn nên liên hệ [phòng ban phù hợp] hoặc kiểm tra văn bản chính thức mới nhất của trường.
```

## 6. Schema dataset JSONL

Mỗi dòng trong file `train.jsonl`, `validation.jsonl`, `test.jsonl` là một object JSON.

```json
{
  "messages": [
    {
      "role": "system",
      "content": "Bạn là trợ lý hỏi đáp nội quy, quy định và thủ tục của trường đại học. Chỉ trả lời dựa trên căn cứ được cung cấp. Nếu không đủ căn cứ, hãy nói rõ không đủ căn cứ. Nếu câu hỏi mơ hồ, hãy hỏi lại để làm rõ. Luôn giữ giọng điệu trang trọng, ngắn gọn và phù hợp môi trường đại học."
    },
    {
      "role": "user",
      "content": "Em muốn xin giấy xác nhận sinh viên thì cần làm gì?\n\nNguồn tài liệu:\n[Hướng dẫn thủ tục hành chính sinh viên, Mục 2.1] Sinh viên nộp yêu cầu xác nhận tình trạng đang học qua cổng thông tin sinh viên hoặc trực tiếp tại phòng đào tạo. Thời gian xử lý thông thường là 2-3 ngày làm việc."
    },
    {
      "role": "assistant",
      "content": "Trả lời ngắn:\nBạn có thể nộp yêu cầu xin giấy xác nhận sinh viên qua cổng thông tin sinh viên hoặc trực tiếp tại phòng đào tạo.\n\nCăn cứ:\n- Hướng dẫn thủ tục hành chính sinh viên, Mục 2.1\n\nChi tiết:\nThời gian xử lý thông thường là 2-3 ngày làm việc sau khi yêu cầu được tiếp nhận.\n\nLưu ý:\nBạn nên kiểm tra lại yêu cầu về biểu mẫu hoặc giấy tờ kèm theo trên cổng thông tin sinh viên trước khi nộp."
    }
  ],
  "metadata": {
    "category": "grounded_qa",
    "source_doc": "Hướng dẫn thủ tục hành chính sinh viên",
    "source_section": "Mục 2.1"
  }
}
```

### Mẫu: từ chối khi thiếu căn cứ

```json
{
  "messages": [
    {
      "role": "system",
      "content": "Bạn là trợ lý hỏi đáp nội quy, quy định và thủ tục của trường đại học. Chỉ trả lời dựa trên căn cứ được cung cấp. Nếu không đủ căn cứ, hãy nói rõ không đủ căn cứ."
    },
    {
      "role": "user",
      "content": "Năm sau trường có tăng học phí không?\n\nNguồn tài liệu:\n[Quy định học phí hiện hành] Tài liệu chỉ nêu mức học phí áp dụng cho năm học hiện tại."
    },
    {
      "role": "assistant",
      "content": "Không đủ căn cứ:\nHiện tại tôi không tìm thấy thông tin đủ căn cứ trong tài liệu được cung cấp để kết luận trường có tăng học phí năm sau hay không.\n\nHướng xử lý:\nBạn nên theo dõi thông báo chính thức của trường hoặc liên hệ phòng tài chính sinh viên để có thông tin mới nhất."
    }
  ],
  "metadata": {
    "category": "refusal_no_evidence",
    "source_doc": "Quy định học phí hiện hành"
  }
}
```

### Mẫu: hỏi lại khi câu hỏi mơ hồ

```json
{
  "messages": [
    {
      "role": "system",
      "content": "Bạn là trợ lý hỏi đáp nội quy, quy định và thủ tục của trường đại học. Nếu câu hỏi mơ hồ, hãy hỏi lại để làm rõ trước khi trả lời."
    },
    {
      "role": "user",
      "content": "Em muốn bảo lưu thì làm sao?"
    },
    {
      "role": "assistant",
      "content": "Cần làm rõ:\nĐể hướng dẫn đúng thủ tục bảo lưu, tôi cần thêm một số thông tin về trường hợp của bạn.\n\nVui lòng cung cấp thêm:\n- Bạn đang học bậc đại học, sau đại học hay chương trình khác?\n- Bạn muốn bảo lưu trong học kỳ nào?\n- Lý do bảo lưu của bạn thuộc nhóm sức khỏe, cá nhân, nghĩa vụ hay lý do khác?\n- Bạn đã bắt đầu học kỳ hiện tại hay chưa?"
    }
  ],
  "metadata": {
    "category": "clarification_needed"
  }
}
```

### Mẫu: trả lời thủ tục nhiều bước

```json
{
  "messages": [
    {
      "role": "system",
      "content": "Bạn là trợ lý hỏi đáp nội quy, quy định và thủ tục của trường đại học. Với câu hỏi về thủ tục, hãy trả lời theo từng bước và kèm căn cứ."
    },
    {
      "role": "user",
      "content": "Quy trình phúc khảo điểm như thế nào?\n\nNguồn tài liệu:\n[Quy định đánh giá học phần, Mục 4.3] Sinh viên nộp đơn phúc khảo trong vòng 7 ngày làm việc kể từ ngày công bố điểm. Đơn được gửi đến phòng đào tạo. Kết quả phúc khảo được thông báo sau khi đơn vị chuyên môn hoàn tất chấm lại."
    },
    {
      "role": "assistant",
      "content": "Trả lời ngắn:\nSinh viên cần nộp đơn phúc khảo trong vòng 7 ngày làm việc kể từ ngày công bố điểm.\n\nCăn cứ:\n- Quy định đánh giá học phần, Mục 4.3\n\nChi tiết:\n1. Kiểm tra ngày công bố điểm để xác định còn trong hạn phúc khảo hay không.\n2. Chuẩn bị đơn phúc khảo theo mẫu của trường nếu có.\n3. Gửi đơn đến phòng đào tạo.\n4. Chờ kết quả sau khi đơn vị chuyên môn hoàn tất việc chấm lại.\n\nLưu ý:\nNếu đã quá thời hạn 7 ngày làm việc, bạn nên liên hệ phòng đào tạo để được hướng dẫn theo quy định hiện hành."
    }
  ],
  "metadata": {
    "category": "procedure",
    "source_doc": "Quy định đánh giá học phần",
    "source_section": "Mục 4.3"
  }
}
```

## 7. Quy trình tạo dataset

### Bước 1: Thu thập tài liệu nguồn

Cần thu thập các nhóm tài liệu:

- Quy chế đào tạo.
- Nội quy sinh viên.
- Quy định học vụ.
- Quy định đánh giá học phần.
- Quy trình phúc khảo.
- Thủ tục bảo lưu, thôi học, quay lại học.
- Thủ tục xin giấy xác nhận sinh viên.
- Quy định học phí, học bổng, kỷ luật, điểm danh.
- FAQ chính thức của phòng đào tạo hoặc phòng công tác sinh viên.

Mỗi tài liệu nên có metadata:

- `doc_id`
- `title`
- `section`
- `effective_date`
- `version`
- `issuing_unit`
- `source_url_or_file`

### Bước 2: Tạo cặp câu hỏi - câu trả lời

Với mỗi đoạn tài liệu, tạo nhiều kiểu câu hỏi:

- Câu hỏi trực tiếp.
- Câu hỏi sinh viên viết tự nhiên.
- Câu hỏi có lỗi gõ nhẹ.
- Câu hỏi dùng từ viết tắt.
- Câu hỏi thiếu thông tin.
- Câu hỏi yêu cầu suy đoán.

Mỗi câu trả lời phải:

- Dựa trên nguồn được cung cấp.
- Không thêm thông tin ngoài tài liệu.
- Dùng format chuẩn.
- Có citation rõ ràng nếu có căn cứ.

### Bước 3: Kiểm định chất lượng

Checklist cho từng mẫu:

- Câu trả lời có đúng với nguồn không?
- Có trích dẫn đúng tài liệu, mục, điều, khoản không?
- Có bịa thông tin không?
- Format có đúng chuẩn không?
- Nếu câu hỏi mơ hồ, assistant có hỏi lại không?
- Nếu thiếu căn cứ, assistant có từ chối đúng không?

## 8. Cấu trúc thư mục khuyến nghị

```text
data/
  raw_docs/
    quy_che_dao_tao.pdf
    noi_quy_sinh_vien.pdf
    thu_tuc_hanh_chinh.pdf
  processed/
    rag_chunks.jsonl
  sft/
    train.jsonl
    validation.jsonl
    test.jsonl
  evaluation/
    eval_questions.jsonl
    base_model_outputs.jsonl
    finetuned_model_outputs.jsonl
    evaluation_report.md
```

## 9. Kế hoạch fine-tune trên Kaggle

### Bước 1: Chuẩn bị môi trường

Cài các thư viện cần thiết:

```bash
pip install -U transformers datasets accelerate peft trl bitsandbytes
```

Nếu dùng Unsloth:

```bash
pip install -U unsloth
```

### Bước 2: Load model 4-bit

Model được load ở chế độ 4-bit để tiết kiệm VRAM.

Thiết lập chính:

- `load_in_4bit=True`
- `bnb_4bit_quant_type="nf4"`
- `bnb_4bit_compute_dtype=torch.float16` trên T4
- Bật gradient checkpointing

### Bước 3: Cấu hình LoRA

Dùng PEFT với target modules:

```python
[
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
]
```

### Bước 4: Train với SFTTrainer

Thiết lập chính:

- `num_train_epochs=2` trước, tăng lên `3` nếu validation loss còn giảm.
- `per_device_train_batch_size=1`.
- `gradient_accumulation_steps=8` hoặc `16`.
- `learning_rate=1e-4`.
- `max_seq_length=2048`.
- `packing=True` nếu dataset gồm nhiều mẫu ngắn.
- Save adapter checkpoint, không cần save full model.

### Bước 5: Lưu kết quả

Cần lưu:

- LoRA adapter checkpoint.
- Training log.
- Validation loss.
- Test outputs before/after.
- Evaluation report.

## 10. Đánh giá kết quả fine-tune

Đánh giá cần so sánh **base model** và **fine-tuned model** trên cùng một test set.

### Metric định lượng

| Metric | Cách tính | Mục tiêu |
| --- | --- | --- |
| Format compliance rate | Tỷ lệ câu trả lời đúng format chuẩn | >= 90% |
| Citation compliance rate | Tỷ lệ câu có căn cứ và có trích dẫn đúng | >= 90% |
| Refusal accuracy | Tỷ lệ câu thiếu căn cứ được từ chối đúng | >= 85% |
| Clarification accuracy | Tỷ lệ câu mơ hồ được hỏi lại đúng | >= 85% |
| Hallucination rate | Tỷ lệ câu trả lời có thông tin không có trong nguồn | <= 5-10% |
| Tone score | Điểm đánh giá giọng điệu 1-5 | >= 4/5 |

### Metric định tính

Chuẩn bị `20-30` câu hỏi thực tế của sinh viên, gồm:

- Câu hỏi về học vụ.
- Câu hỏi về thủ tục hành chính.
- Câu hỏi về phúc khảo.
- Câu hỏi về bảo lưu.
- Câu hỏi mơ hồ.
- Câu hỏi không có căn cứ.

Với mỗi câu hỏi, lưu output của:

- Base model.
- Fine-tuned model.
- Nhận xét của người đánh giá.

Bảng đánh giá mẫu:

| ID | Câu hỏi | Base model | Fine-tuned model | Correctness | Citation | Format | Tone | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E001 | Em muốn bảo lưu thì làm sao? | ... | ... | 1-5 | 1-5 | 1-5 | 1-5 | ... |

## 11. Bộ test bắt buộc

Test set nên có tối thiểu:

- 20 câu hỏi có căn cứ rõ ràng.
- 10 câu hỏi thiếu căn cứ.
- 10 câu hỏi mơ hồ.
- 10 câu hỏi về thủ tục nhiều bước.
- 5 câu hỏi gây nhiễu hoặc yêu cầu suy đoán.

Tổng tối thiểu: `55` câu hỏi.

Nếu có thời gian, nên mở rộng lên `100-150` câu hỏi.

## 12. Tiêu chí thành công

Fine-tune được xem là thành công nếu:

- Fine-tuned model giữ format ổn định hơn base model.
- Fine-tuned model trích dẫn nguồn đều hơn base model.
- Fine-tuned model từ chối tốt hơn khi thiếu căn cứ.
- Fine-tuned model hỏi lại tốt hơn khi câu hỏi mơ hồ.
- Không tăng hallucination so với base model.

Mục tiêu cụ thể:

- `Format compliance rate >= 90%`
- `Citation compliance rate >= 90%`
- `Refusal accuracy >= 85%`
- `Clarification accuracy >= 85%`
- `Hallucination rate <= 5-10%`
- `Tone score >= 4/5`

## 13. Báo cáo kết quả cuối cùng

Báo cáo nên gồm:

- Mô tả mục tiêu fine-tune.
- Model và cấu hình QLoRA.
- Thống kê dataset.
- Biểu đồ train loss và validation loss.
- Bảng metric base model vs fine-tuned model.
- 5 ví dụ before/after tiêu biểu.
- Nhận xét: fine-tune cải thiện điểm nào, chưa cải thiện điểm nào.
- Kết luận: RAG vẫn là nguồn kiến thức chính, fine-tune giúp chuẩn hóa hành vi trả lời.

## 14. RAG và fine-tune trong pipeline triển khai

Thứ tự xử lý khi chatbot chạy:

1. Người dùng đặt câu hỏi.
2. Hệ thống truy xuất tài liệu liên quan bằng RAG.
3. Đưa câu hỏi và các đoạn tài liệu liên quan vào prompt.
4. Fine-tuned model sinh câu trả lời theo format chuẩn.
5. Nếu RAG không tìm đủ căn cứ, model phải trả lời theo mẫu "Không đủ căn cứ".

Vai trò từng thành phần:

| Thành phần | Vai trò |
| --- | --- |
| RAG | Cung cấp kiến thức mới nhất và căn cứ chính thức |
| System prompt | Đặt quy tắc hành vi chung |
| Fine-tuned model | Giữ format, tone, citation, refusal và clarification ổn định |
| Evaluation set | Đo xem fine-tune có thật sự cải thiện hành vi không |

