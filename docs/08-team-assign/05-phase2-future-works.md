# Roadmap Tương Lai: Chuyển đổi Số Toàn Diện (Phase 2 - Automation Level 2)

**Phân luồng định hướng:** Sau khi giai đoạn MVP đạt độ ổn định vận hành, Giai đoạn 2 (Phase 2) sẽ tập trung tối ưu hóa các thành phần hỗ trợ AI (`Future-Ready`) nhằm nâng cao tỷ lệ tự động hóa toàn trình.

## Nhóm 1: Hệ Thống AI Đại Diện Xử Lý (Auto-Routing)

1. **Kích hoạt Cơ chế Tự động Định tuyến (`ai_auto_route_capable`):**
   - *Logic:* Nâng cấp dịch vụ điều phối (Routing Engine). Trong cấu hình quản trị, nếu thuộc tính tự động phê duyệt được kích hoạt đối với các bước xử lý đơn giản, hệ thống AI sẽ thực hiện kiểm tra và phản hồi trạng thái `APPROVED_BY_AI`. Quy trình sẽ tự động chuyển tiếp hồ sơ đến đơn vị thụ lý kế tiếp (`step_index + 1`) mà không cần sự can thiệp thủ công từ chuyên viên tại bước đó (Workflow Automation).
2. **Hệ thống Phát hiện Gian lận (AI Anti-Fraud Engine):**
   - *Logic:* Áp dụng các thuật toán thị giác máy tính nâng cao (Computer Vision Analysis) như phân tích Error Level Analysis (ELA) và đối soát siêu dữ liệu (Metadata EXIF). Trường hợp phát hiện dấu hiệu can thiệp dữ liệu kỹ thuật số (như chỉnh sửa thông tin trên minh chứng y tế), hệ thống sẽ kích hoạt cảnh báo `FRAUD_SUSPECTED` và chuyển hồ sơ về hàng đợi kiểm soát thủ công.
3. **Nhận diện Hồ sơ Trùng lặp (Smart Duplicate Detection):**
   - Ứng dụng công nghệ Tìm kiếm Vector (Vector Search) trên nội dung trích xuất. Hệ thống thực hiện đối soát và ngăn chặn các hành vi gửi hồ sơ trùng lặp trong khoảng thời gian ngắn nhằm tối ưu hóa tài nguyên xử lý.

## Nhóm 2: Hệ Thống Tương Tác Hành Vi (AI Chatbots)

1. **Trợ lý Ảo hỗ trợ Sinh viên (AI Student Assistant):**
   - *Chức năng:* Tích hợp mô hình RAG (Retrieval-Augmented Generation) phục vụ giải đáp thắc mắc trực tuyến. Người dùng có thể truy vấn trạng thái hồ sơ thông qua ngôn ngữ tự nhiên. Hệ thống tự động thực hiện truy vấn cơ sở dữ liệu và phản hồi thông tin thời gian thực.
2. **Phân tích Dữ liệu qua Ngôn ngữ tự nhiên (Text-to-SQL Analytics):**
   - *Chức năng:* Hỗ trợ cán bộ quản lý trích xuất báo cáo thống kê thông qua các câu lệnh văn bản. Hệ thống chuyển đổi yêu cầu từ ngôn ngữ tự nhiên thành truy vấn SQL tương ứng (ví dụ: truy xuất danh sách hồ sơ quá hạn theo đơn vị). Đảm bảo hiệu suất thông qua kiến trúc bản sao chỉ đọc (Read-Replica).

## Nhóm 3: Tiện ích Số Toàn Diện

1. **Chữ ký Số hóa (Electronic Signature Integration):**
   - Tích hợp mô-đun ký số (Digital Signature) lên các tệp tin kết quả (PDF). Hệ thống hỗ trợ việc phê duyệt và ban hành văn bản quy chuẩn có giá trị pháp lý thông qua chữ ký số, cho phép người dùng tiếp nhận kết quả trực tuyến.
2. **Bộ khởi tạo Biểu mẫu Động (Drag-and-Drop Form Builder):**
   - Phát triển giao diện quản trị cho phép xây dựng các biểu mẫu nhập liệu động (TypeForm-like experience). Quản trị viên có thể tùy biến các trường dữ liệu bắt buộc (`required_fields`) thông qua thao tác trực quan, giúp giảm thiểu sự can thiệp trực tiếp vào mã nguồn khi có biểu mẫu mới phát sinh.
