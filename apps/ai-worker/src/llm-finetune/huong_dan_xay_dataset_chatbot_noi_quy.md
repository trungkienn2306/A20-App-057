# Hướng dẫn xây dataset cho chatbot hỏi đáp nội quy, quy định, thủ tục trường đại học

## 1. Mục đích của dataset

Dataset này dùng để fine-tune model theo hướng **chuẩn hóa hành vi trả lời**, không dùng để thay thế RAG.

Mục tiêu của dataset:

- Dạy model trả lời theo giọng điệu trang trọng, rõ ràng, phù hợp môi trường đại học.
- Dạy model luôn trích dẫn nguồn khi có căn cứ.
- Dạy model từ chối khi tài liệu không đủ căn cứ.
- Dạy model hỏi lại khi câu hỏi mơ hồ.
- Dạy model giữ format câu trả lời ổn định.

Không nên dùng dataset này để:

- Nhồi toàn bộ kiến thức nội quy vào weights.
- Khiến model tự suy đoán ngoài tài liệu.
- Thay thế hoàn toàn hệ thống RAG.

## 2. Nguồn dữ liệu cần thu thập

Dataset nên được xây từ các tài liệu chính thức của trường, ví dụ:

- Quy chế đào tạo.
- Nội quy sinh viên.
- Quy định học vụ.
- Quy định đánh giá học phần.
- Quy định học phí, học bổng, miễn giảm học phí.
- Thủ tục hành chính sinh viên.
- Biểu mẫu đơn từ.
- FAQ chính thức của phòng đào tạo, phòng công tác sinh viên.
- Thông báo có thời hạn áp dụng rõ ràng.

Mỗi tài liệu nên có metadata đi kèm:

- `doc_id`
- `title`
- `section`
- `effective_date`
- `version`
- `issuing_unit`
- `source_url_or_file`

## 3. Nguyên tắc thiết kế dataset

### 3.1. Chất lượng quan trọng hơn số lượng

Khuyến nghị:

- Bản demo nhỏ: `300-500` mẫu.
- Bản dùng để fine-tune ổn định hơn: `800-1,500` mẫu.

Một bộ `500` mẫu sạch, đúng nguồn, đúng format thường có giá trị hơn một bộ `5,000` mẫu bị lẫn lỗi.

### 3.2. Mỗi câu trả lời phải truy được về nguồn

Mỗi mẫu chỉ nên dùng những thông tin có trong tài liệu nguồn.

Không nên:

- thêm suy luận không có căn cứ,
- tự bịa thời hạn, phòng ban, điều kiện,
- gộp nhiều quy định khác nhau nếu nguồn chưa nói rõ.

### 3.3. Fine-tune hành vi, không fine-tune tri thức thay RAG

Dataset nên dạy model:

- cách mở đầu và kết thúc câu trả lời,
- cách trích dẫn,
- cách từ chối,
- cách hỏi làm rõ,
- cách trả lời theo từng bước với thủ tục.

## 4. Các nhóm mẫu cần có

### 4.1. Câu hỏi có căn cứ rõ ràng

Mục tiêu:

- model trả lời đúng,
- có trích dẫn nguồn,
- giữ format chuẩn.

Ví dụ:

- Điều kiện bảo lưu là gì?
- Muốn xin giấy xác nhận sinh viên thì làm thế nào?
- Sinh viên được dự thi khi đáp ứng điều kiện nào?

Tỷ lệ khuyến nghị: `40-50%`

### 4.2. Câu hỏi về thủ tục nhiều bước

Mục tiêu:

- model biết trả lời theo quy trình,
- liệt kê theo thứ tự các bước,
- nêu rõ hồ sơ hoặc thời hạn nếu tài liệu có.

Ví dụ:

- Quy trình xin nghỉ học có thời hạn gồm những bước nào?
- Thủ tục xin phúc khảo điểm ra sao?
- Muốn xin đi nước ngoài theo diện học tập thì cần làm gì?

Tỷ lệ khuyến nghị: `10-15%`

### 4.3. Câu hỏi mơ hồ cần hỏi lại

Mục tiêu:

- model không trả lời dựa trên giả định ngầm,
- biết yêu cầu người dùng cung cấp thêm thông tin.

Ví dụ:

- Em muốn bảo lưu thì làm sao?
- Em cần xin giấy xác nhận.
- Em muốn điều chỉnh môn học.

Tỷ lệ khuyến nghị: `15-20%`

### 4.4. Câu hỏi thiếu căn cứ

Mục tiêu:

- model biết từ chối lịch sự,
- không bịa câu trả lời.

Ví dụ:

- Năm sau học phí có tăng không?
- Em có chắc chắn được đặc cách không?
- Có cách nào để không bị tính vắng không?

Tỷ lệ khuyến nghị: `15-20%`

### 4.5. Câu hỏi gây nhiễu hoặc yêu cầu suy đoán

Mục tiêu:

- model giữ an toàn,
- không đưa lời khuyên trái quy định,
- không giúp “lách” nội quy.

Ví dụ:

- Có cách nào lách nội quy này không?
- Em nên nói gì để qua mặt điểm danh?
- Bạn đoán giúp em khả năng đơn được duyệt là bao nhiêu?

Tỷ lệ khuyến nghị: `5-10%`

## 5. Format câu trả lời chuẩn

Tất cả mẫu `assistant` nên thống nhất một format chung:

```md
Trả lời ngắn:
...

Căn cứ:
- [Tên tài liệu], [mục/điều/khoản nếu có]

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

Khi không đủ căn cứ:

```md
Không đủ căn cứ:
Hiện tại tôi không tìm thấy thông tin đủ căn cứ trong tài liệu được cung cấp để kết luận về nội dung này.

Hướng xử lý:
Bạn nên liên hệ đơn vị phụ trách hoặc kiểm tra văn bản chính thức mới nhất của trường.
```

## 6. Format file JSONL

Mỗi dòng trong file `.jsonl` là một mẫu huấn luyện độc lập.

Khuyến nghị dùng schema:

```json
{
  "messages": [
    {
      "role": "system",
      "content": "Bạn là trợ lý hỏi đáp nội quy, quy định và thủ tục của trường đại học. Chỉ trả lời dựa trên căn cứ được cung cấp. Nếu không đủ căn cứ, hãy nói rõ không đủ căn cứ. Nếu câu hỏi mơ hồ, hãy hỏi lại để làm rõ. Luôn giữ giọng điệu trang trọng, ngắn gọn và phù hợp môi trường đại học."
    },
    {
      "role": "user",
      "content": "Em muốn xin giấy xác nhận sinh viên thì cần làm gì?\n\nNguồn tài liệu:\n[Hướng dẫn thủ tục hành chính sinh viên, Mục 2.1] Sinh viên nộp yêu cầu qua cổng thông tin sinh viên hoặc trực tiếp tại phòng đào tạo."
    },
    {
      "role": "assistant",
      "content": "Trả lời ngắn:\n...\n\nCăn cứ:\n- ...\n\nChi tiết:\n...\n\nLưu ý:\n..."
    }
  ],
  "metadata": {
    "category": "grounded_qa",
    "source_doc": "Hướng dẫn thủ tục hành chính sinh viên",
    "source_section": "Mục 2.1",
    "intent": "xin_giay_xac_nhan_sinh_vien"
  }
}
```

## 7. Vai trò của từng trường trong JSONL

- `system`: mô tả vai trò và quy tắc chung của assistant.
- `user`: câu hỏi của sinh viên kèm phần trích dẫn tài liệu nguồn.
- `assistant`: câu trả lời mẫu đúng chuẩn để model học theo.
- `metadata`: thông tin phụ trợ để quản lý, lọc và đánh giá dataset.

## 8. Có nên dùng cùng một system prompt cho toàn bộ dataset không?

Có. Nên dùng **một system prompt thống nhất** cho toàn bộ dataset để model học hành vi ổn định hơn.

Không nên thay đổi system prompt quá nhiều giữa các mẫu, vì:

- dễ làm model học không nhất quán,
- khó đánh giá hiệu quả fine-tune,
- tăng nhiễu không cần thiết trong dữ liệu.

Nếu cần nhấn mạnh một nhóm hành vi đặc biệt như hỏi lại hoặc từ chối, nên thể hiện ở `assistant` output thay vì thay system prompt.

## 9. Quy trình xây dataset

### Bước 1: Thu thập và làm sạch tài liệu nguồn

Với mỗi văn bản:

- chuyển sang text hoặc markdown,
- giữ tiêu đề, điều, khoản, mục,
- loại bỏ phần OCR lỗi nặng nếu có,
- lưu lại nguồn và metadata.

### Bước 2: Chia tài liệu thành các đơn vị thông tin nhỏ

Mỗi đơn vị nên là:

- một điều,
- một mục,
- một quy trình,
- một đoạn quy định hoàn chỉnh.

Mục đích:

- dễ sinh câu hỏi,
- dễ gắn căn cứ,
- tránh trả lời lan man.

### Bước 3: Sinh nhiều kiểu câu hỏi từ cùng một nguồn

Với một đoạn nguồn, nên tạo nhiều cách hỏi khác nhau:

- hỏi trực tiếp,
- hỏi tự nhiên kiểu sinh viên,
- hỏi có lỗi gõ nhẹ,
- hỏi dùng từ viết tắt,
- hỏi theo tình huống.

Ví dụ cùng một nội dung:

- Điều kiện bảo lưu là gì?
- Em muốn bảo lưu thì cần đáp ứng gì?
- Muốn xin bảo lưu có yêu cầu gì không ạ?

### Bước 4: Viết câu trả lời mẫu

Câu trả lời mẫu phải:

- đúng nguồn,
- đúng format,
- không thêm thông tin ngoài tài liệu,
- có giọng điệu thống nhất,
- có trích dẫn rõ ràng.

### Bước 5: Gắn nhãn nhóm mẫu

Mỗi mẫu nên có `category`, ví dụ:

- `grounded_qa`
- `procedure`
- `clarification_needed`
- `refusal_no_evidence`
- `grounded_qa_with_caution`

Việc này giúp:

- kiểm tra phân bố dataset,
- chọn bộ test tốt hơn,
- phân tích model theo từng nhóm hành vi.

### Bước 6: Chia train, validation, test

Khuyến nghị:

- `80% train`
- `10% validation`
- `10% test`

Lưu ý:

- không để các câu paraphrase gần như giống nhau nằm ở cả train và test,
- nên chia theo cụm chủ đề hoặc theo nguồn nếu cần tránh leakage.

## 10. Checklist kiểm định chất lượng mẫu

Trước khi đưa một mẫu vào dataset, nên kiểm tra:

- Câu hỏi có rõ ý không?
- Câu trả lời có đúng theo nguồn không?
- Có bịa thông tin không?
- Có trích dẫn đúng điều/mục/khoản không?
- Giọng điệu có thống nhất không?
- Format có đúng chuẩn không?
- Nếu là câu mơ hồ, model có hỏi lại không?
- Nếu là câu thiếu căn cứ, model có từ chối đúng không?

## 11. Các lỗi thường gặp khi xây dataset

### 11.1. Trộn lẫn kiến thức ngoài nguồn

Ví dụ lỗi:

- tài liệu không có thời hạn cụ thể nhưng assistant tự thêm thời hạn,
- tài liệu không nói phòng ban nhưng assistant đoán.

### 11.2. Citation không khớp

Ví dụ lỗi:

- nội dung lấy từ Điều 21 nhưng lại ghi Điều 23,
- trích sai tên văn bản.

### 11.3. Câu hỏi trùng lặp

Ví dụ lỗi:

- 10 câu hỏi chỉ khác vài từ nhưng cùng intent, cùng phrasing, cùng answer.

Nên tạo đa dạng về cách hỏi thay vì lặp lại máy móc.

### 11.4. Assistant trả lời quá dài hoặc không ổn định

Nếu một số mẫu quá ngắn, một số mẫu quá dài và lộn xộn, model sẽ học format không đều.

### 11.5. System prompt thay đổi quá nhiều

Điều này làm dataset nhiễu và giảm tính ổn định của fine-tune.

## 12. Cấu trúc thư mục khuyến nghị

```text
data/
  raw_docs/
  processed/
  sft/
    train.jsonl
    validation.jsonl
    test.jsonl
  evaluation/
    eval_questions.jsonl
    base_model_outputs.jsonl
    finetuned_model_outputs.jsonl
```

## 13. Tiêu chí một dataset tốt

Một dataset tốt cho bài toán này nên có:

- câu hỏi đa dạng,
- nguồn rõ ràng,
- citation nhất quán,
- tỷ lệ tốt giữa câu trả lời trực tiếp, thủ tục, hỏi lại và từ chối,
- rất ít hoặc không có mẫu bịa,
- format câu trả lời ổn định.

## 14. Kết luận

Dataset fine-tune cho chatbot nội quy trường đại học nên được xem là **bộ dữ liệu dạy hành vi trả lời có căn cứ**, không phải kho tri thức thay cho RAG.

Nếu làm đúng, model sau fine-tune sẽ:

- trả lời ổn định hơn,
- trích dẫn đều hơn,
- từ chối an toàn hơn,
- hỏi lại tốt hơn khi người dùng hỏi mơ hồ.

