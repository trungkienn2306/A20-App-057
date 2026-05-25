# Tài liệu Tóm tắt: Tối ưu hóa LLM từ Full Fine-tune đến LoRA/QLoRA

Nguồn: `Tài liệu Tóm tắt_ Tối ưu hóa LLM từ Full Fine-tune đến LoRA_QLoRA.docx`

## Tóm tắt Điều hành

Tài liệu này tổng hợp các kiến thức chuyên sâu về quá trình tinh chỉnh các Mô hình Ngôn ngữ Lớn (LLM), tập trung vào sự chuyển dịch từ phương pháp Fine-tune toàn phần (Full Fine-tune) sang các kỹ thuật hiệu quả về tài nguyên như LoRA và QLoRA.

Các điểm mấu chốt quan trọng:

- Chiến lược ưu tiên: Luôn bắt đầu với Prompt Engineering và RAG trước khi cân nhắc Fine-tune. Fine-tune được sử dụng để điều chỉnh phong cách (style) và định dạng (format), không phải để cập nhật kiến thức mới.
- Dân chủ hóa AI: QLoRA cho phép huấn luyện các mô hình 7B-8B thông số trên các GPU phổ thông như RTX 3090, giảm đáng kể rào cản về hạ tầng.
- Chất lượng dữ liệu là then chốt: Ưu tiên chất lượng hơn số lượng với quy tắc "500 mẫu hoàn hảo tốt hơn 10.000 mẫu nhiễu".
- Tối ưu hóa hiệu năng: Việc sử dụng các công cụ như Unsloth và Flash Attention 2 có thể giúp tăng tốc độ huấn luyện từ 2-4 lần và giảm đến 60% mức tiêu thụ VRAM.

---

## 1. Chiến lược lựa chọn: Khi nào cần Fine-tune?

Việc quyết định sử dụng Fine-tune cần dựa trên sự phân tích kỹ lưỡng giữa hiệu quả và chi phí. Trong bối cảnh các mô hình Frontier như GPT-4o, Claude 3.5, Gemini 2 đã đủ tốt cho hầu hết các tác vụ, Fine-tune chỉ nên là lựa chọn cuối cùng sau khi Prompt Engineering và RAG không đáp ứng được yêu cầu.

Ma trận ra quyết định:

- Prompt Engineering: Giải quyết được hơn 80% các tác vụ thông thường.
- RAG (Retrieval-Augmented Generation): Cần thiết khi muốn bổ sung kiến thức mới hoặc cập nhật thông tin liên tục cho mô hình.
- Fine-tune: Được thực hiện khi:
- Cần định dạng riêng hoặc thuật ngữ chuyên ngành.
- Cần giảm chi phí vận hành ở quy mô lớn.
- Yêu cầu độ trễ thấp.
- Khi prototype bằng prompting có khoảng cách hiệu quả lớn hơn 15% và lưu lượng lớn hơn 50k request mỗi ngày.

Lưu ý quan trọng: Fine-tune không dùng để sửa lỗi thiếu kiến thức mà dùng để tinh chỉnh phong cách và định dạng.

---

## 2. So sánh các phương thức triển khai

Việc lựa chọn giữa sử dụng API của các nhà cung cấp lớn hay tự vận hành phụ thuộc vào nhu cầu kiểm soát và ngân sách.

| Tiêu chí | API Fine-tuning (OpenAI/Anthropic) | Self-hosted LoRA/QLoRA |
| --- | --- | --- |
| Quản lý hạ tầng | Không cần quản lý | Tự thiết lập GPU và pipeline |
| Khả năng kiểm soát | Hạn chế (hyperparam) | Toàn quyền (rank, layers, data) |
| Chi phí mỗi token | Cao | Thấp khi khối lượng lớn |
| Độ trễ | Phụ thuộc mạng và hàng đợi | Thấp, ví dụ vLLM dưới 200ms |
| Bảo mật dữ liệu | Gửi qua API provider | Hoàn toàn nội bộ (on-prem) |
| Thời gian triển khai | Vài giờ | Vài ngày |

---

## 3. Cơ chế kỹ thuật: LoRA và QLoRA

### LoRA (Low-Rank Adaptation)

LoRA hoạt động dựa trên ý tưởng đóng băng toàn bộ trọng số gốc của mô hình và chỉ chèn thêm một phần nhỏ các tham số huấn luyện, tức low-rank update `ΔW = B · A`.

Phép ẩn dụ: Giống như việc dán thêm các "tờ giấy ghi chú" vào sách giáo khoa thay vì viết lại toàn bộ cuốn sách.

Ưu điểm:

- Không tăng độ trễ khi suy luận vì có thể gộp adapter vào trọng số gốc.
- Rank `r` là tham số quan trọng. Thông thường `r=8` hoặc `r=16` là điểm cân bằng tốt giữa hiệu năng và tài nguyên.

### QLoRA (Quantized LoRA)

QLoRA là bước cải tiến giúp giảm yêu cầu phần cứng xuống mức tối thiểu bằng cách lượng tử hóa mô hình nền xuống 4-bit (NF4).

Đặc điểm:

- Sử dụng Paged AdamW để đẩy dữ liệu sang RAM CPU khi GPU hết bộ nhớ.
- Sử dụng Double Quantization để tiết kiệm thêm tài nguyên.

Hiệu quả:

- Chỉ giảm 2-5% chất lượng so với LoRA 16-bit nhưng giảm đáng kể lượng VRAM cần thiết.

So sánh chi phí tài nguyên cho mô hình 7B:

- Full Fine-tune: Cần khoảng 60GB VRAM, huấn luyện 100% tham số, yêu cầu GPU A100 80GB.
- LoRA (fp16): Cần khoảng 28GB VRAM, huấn luyện khoảng 1% tham số, yêu cầu GPU A100 40GB.
- QLoRA (4-bit): Cần khoảng 10GB VRAM, huấn luyện khoảng 1% tham số, có thể chạy trên RTX 3090 24GB.

---

## 4. Quy trình chuẩn bị dữ liệu và huấn luyện

### Chuẩn bị dữ liệu: Chất lượng trên số lượng

Sự thành công của Fine-tune phụ thuộc chủ yếu vào bộ dữ liệu huấn luyện.

Quy mô cần thiết:

- Thay đổi phong cách hoặc định dạng: 500-2.000 mẫu chất lượng cao.
- Thích nghi tên miền (domain adaptation): hơn 10.000 mẫu.
- Quy tắc vàng: 500 mẫu hoàn hảo tốt hơn 10.000 mẫu nhiễu.

Rủi ro:

- Cần kiểm tra hiện tượng nhiễm chéo dữ liệu giữa tập huấn luyện và tập kiểm tra để đảm bảo độ tin cậy.

### Quy trình huấn luyện

1. Dataset Prep & Clean: Làm sạch, khử trùng lặp dữ liệu.
2. Config PEFT + QLoRA: Thiết lập rank, target modules.
3. Train (Unsloth/TRL): Thực hiện huấn luyện với các kỹ thuật tối ưu.
4. Eval & Deploy: Đánh giá, gộp adapter và triển khai.

---

## 5. Các công nghệ tối ưu hóa hiệu năng

Để quá trình huấn luyện diễn ra nhanh chóng và tiết kiệm tài nguyên, các công nghệ sau được khuyến nghị:

- Flash Attention 2: Tăng tốc độ từ 2-4 lần bằng cách tối ưu hóa việc đọc/ghi ma trận attention trong bộ nhớ. Yêu cầu GPU kiến trúc Ampere trở lên như A100, RTX 30xx, 40xx.
- Unsloth: Sử dụng các nhân CUDA tùy chỉnh, giúp huấn luyện nhanh hơn 2 lần và giảm 60% mức sử dụng VRAM.
- Sequence Packing: Gộp nhiều mẫu dữ liệu vào một chuỗi duy nhất để tận dụng tối đa chiều dài ngữ cảnh, giúp tăng gấp đôi throughput.
- Gradient Checkpointing: Giảm 60% VRAM bằng cách tính toán lại các activation trong quá trình lan truyền ngược, đổi lại thời gian huấn luyện tăng thêm khoảng 20%.

---

## 6. Kết luận và bài học chính

- QLoRA là bước ngoặt: Cho phép các cá nhân và doanh nghiệp nhỏ tiếp cận việc tinh chỉnh mô hình 7B-8B chỉ với GPU tiêu dùng.
- Dữ liệu là "vua": Sự đầu tư vào chất lượng dữ liệu mang lại lợi ích lớn hơn nhiều so với việc tăng số lượng.
- Công cụ hỗ trợ: Luôn bật `packing=True` và sử dụng Flash Attention để tối ưu hóa thời gian và chi phí.
- Tính linh hoạt: Các LoRA adapter có khả năng tháo lắp linh hoạt, cho phép phục vụ nhiều lĩnh vực khác nhau trên cùng một mô hình nền.
