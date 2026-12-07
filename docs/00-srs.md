# Đặc tả yêu cầu phần mềm — NL2Data

- Tên dự án: Reliable Natural Language to Relational Data System
- Tên viết tắt: NL2Data
- Phiên bản: 3.0
- Ngày: 07/12/2026
- Trạng thái: Đã thống nhất
- Phạm vi triển khai: I1

## 1. Giới thiệu

### 1.1. Mục đích

Tài liệu xác định mục tiêu, phạm vi, yêu cầu chức năng,
yêu cầu phi chức năng và điều kiện hoàn thành của hệ thống
NL2Data.

Đây là đặc tả yêu cầu cho implementation mới trên Microsoft
Azure, thay thế phạm vi triển khai được xác định trong các
phiên bản SRS trước đó.

### 1.2. Tài liệu liên quan

- [Đặc tả đánh giá](00-evaluation.md)
- [Kiểm kê tài sản](transition/asset-inventory.md)
- [Bài học triển khai](transition/implementation-lessons.md)

## 2. Vấn đề và mục tiêu nghiên cứu

### 2.1. Vấn đề nghiên cứu

Các hệ thống chuyển đổi ngôn ngữ tự nhiên thành SQL có thể
sinh ra câu truy vấn thực thi thành công nhưng không phản ánh
đúng ý định của người dùng hoặc ngữ nghĩa nghiệp vụ.

Những khó khăn chủ yếu bao gồm:

- Hiểu đúng yêu cầu được biểu đạt bằng ngôn ngữ tự nhiên.
- Xác định dữ liệu và quan hệ cần thiết.
- Sử dụng đúng định nghĩa và quy tắc nghiệp vụ.
- Xử lý yêu cầu phức tạp hoặc mơ hồ.
- Phát hiện và hiệu chỉnh sai sót trong quá trình xử lý.
- Cung cấp câu trả lời đúng, đầy đủ và có căn cứ.
- Nhận biết trường hợp không thể trả lời đáng tin cậy.

Việc sinh được SQL hợp lệ không đồng nghĩa với việc cung cấp
được câu trả lời đáng tin cậy.

### 2.2. Câu hỏi nghiên cứu

Liệu phương pháp truy xuất tri thức dựa trên đồ thị, kết hợp
suy luận đa tác tử, kiểm chứng độc lập và hiệu chỉnh lặp,
có cải thiện độ chính xác và độ tin cậy của hệ thống chuyển
đổi ngôn ngữ tự nhiên thành kết quả truy vấn dữ liệu quan hệ
so với phương pháp RAG thông thường hay không?

### 2.3. Mục tiêu nghiên cứu

- Xây dựng Baseline sử dụng phương pháp RAG không đồ thị.
- Xây dựng Proposed sử dụng truy xuất tri thức dựa trên
  đồ thị, suy luận đa tác tử, kiểm chứng và hiệu chỉnh.
- Đánh giá hai hệ thống trong điều kiện thực nghiệm
  có kiểm soát và có thể so sánh.
- Phân tích kết quả, nguyên nhân thất bại, chi phí và
  những giới hạn của phương pháp đề xuất.

Nghiên cứu so sánh hai hệ thống hoàn chỉnh.

Kết quả Proposed vượt trội Baseline là kỳ vọng nghiên cứu,
không phải điều kiện bắt buộc để công nhận kết quả thực nghiệm.

## 3. Phạm vi hệ thống

### 3.1. Phạm vi triển khai

Phạm vi triển khai được giới hạn ở I1.

Hệ thống được xây dựng nhằm phục vụ:

- Tương tác truy vấn dữ liệu bằng ngôn ngữ tự nhiên.
- Nghiên cứu và so sánh hai phương pháp xử lý.
- Đánh giá thực nghiệm.
- Phân tích và trình diễn kết quả nghiên cứu.

Hệ thống sử dụng cơ sở dữ liệu Financial từ BIRD Mini-Dev.

Mỗi phiên xử lý hoạt động trên một cơ sở dữ liệu đích
đã được xác định trước.

### 3.2. Đối tượng sử dụng

| Đối tượng | Mục đích |
|---|---|
| Người dùng | Truy vấn dữ liệu bằng ngôn ngữ tự nhiên và nhận kết quả |
| Nhà phát triển | Phát triển, kiểm thử, truy vết và khắc phục lỗi |
| Nhà nghiên cứu | Thực hiện đánh giá và phân tích kết quả |
| Evaluator | Đánh giá độc lập các kết quả thực nghiệm |

### 3.3. Ngoài phạm vi

- Tự động lựa chọn cơ sở dữ liệu giữa nhiều ứng viên.
- Truy vấn liên cơ sở dữ liệu.
- Tự động khám phá và tích hợp cơ sở dữ liệu mới.
- Phân hệ quản trị tri thức đầy đủ.
- Hệ thống quản lý người dùng và phân quyền cấp doanh nghiệp.
- Giao diện quản lý benchmark và chiến dịch đánh giá.
- Nền tảng giám sát toàn hệ thống ở cấp độ sản phẩm.
- Các mục tiêu nghiên cứu thuộc I2 và I3.

## 4. Tổng quan hệ thống

Hệ thống bao gồm năm nhóm năng lực chính:

| Thành phần | Trách nhiệm |
|---|---|
| Giao diện tương tác | Tiếp nhận yêu cầu và trình bày kết quả |
| Nền tảng dùng chung | Cung cấp các năng lực xử lý dùng chung cho hai engines |
| Baseline Engine | Hiện thực phương pháp đối chứng |
| Proposed Engine | Hiện thực phương pháp nghiên cứu đề xuất |
| Evaluation | Đánh giá độc lập hai engines |

Hai engines sử dụng cùng nền tảng dữ liệu, nguồn tri thức
chuẩn và các điều kiện thực nghiệm đã xác định.

Evaluation phải độc lập với quá trình suy luận của engines.

## 5. Yêu cầu chức năng

### FR-01 — Tiếp nhận yêu cầu

Hệ thống phải cho phép người dùng nhập câu hỏi bằng
ngôn ngữ tự nhiên.

Người dùng phải có khả năng lựa chọn Baseline hoặc Proposed
để thực hiện yêu cầu.

### FR-02 — Quản lý phiên xử lý

Hệ thống phải tạo định danh duy nhất cho mỗi phiên xử lý.

Phiên xử lý phải gắn với:

- Câu hỏi gốc.
- Engine được lựa chọn.
- Cơ sở dữ liệu đích.
- Ngữ cảnh tương tác.
- Cấu hình thực thi.

Cơ sở dữ liệu đích không được thay đổi trong cùng một
phiên xử lý.

### FR-03 — Khởi tạo dữ liệu và tri thức

Hệ thống phải hỗ trợ khởi tạo cơ sở dữ liệu, lược đồ và
nguồn tri thức nghiệp vụ từ các tài sản đã được xác minh.

Hệ thống phải có khả năng:

- Kiểm tra tính hợp lệ của dữ liệu và tri thức đầu vào.
- Xác định phiên bản nguồn tri thức.
- Tạo các biểu diễn tri thức phục vụ từng engine.
- Truy xuất và xác định nguồn gốc tri thức.

Baseline và Proposed phải sử dụng nguồn tri thức có nội
dung ngữ nghĩa tương đương.

Không yêu cầu xây dựng giao diện quản trị tri thức.

### FR-04 — Truy xuất tri thức

Hệ thống phải truy xuất được thông tin liên quan đến
yêu cầu của người dùng, bao gồm:

- Lược đồ cơ sở dữ liệu.
- Quan hệ giữa các bảng.
- Thuật ngữ và định nghĩa nghiệp vụ.
- Quy tắc và ràng buộc nghiệp vụ.
- Các công thức hoặc cách tính chỉ số liên quan.

Phương pháp truy xuất của từng engine được xác định tại
mục 6.

### FR-05 — Sinh câu truy vấn SQL

Hệ thống phải có khả năng sinh câu SQL dựa trên câu hỏi,
ngữ cảnh tương tác và tri thức liên quan.

Câu SQL phải hướng đến việc đáp ứng đầy đủ ý định nghiệp vụ
của người dùng.

### FR-06 — Thực thi SQL

Hệ thống phải hỗ trợ thực thi SQL trên cơ sở dữ liệu đích
đã xác định.

Quá trình thực thi phải:

- Chỉ cho phép các thao tác đọc được cấp quyền.
- Tuân thủ các giới hạn an toàn và tài nguyên.
- Bảo toàn kiểu dữ liệu và cấu trúc kết quả.
- Ghi nhận trạng thái và lỗi thực thi.

Hai engines phải sử dụng cùng ranh giới an toàn khi
thực thi SQL.

### FR-07 — Trả lời người dùng

Hệ thống phải cung cấp câu trả lời dựa trên kết quả
truy vấn và thông tin được phép sử dụng.

Câu trả lời có thể được trình bày dưới dạng:

- Văn bản.
- Bảng dữ liệu.
- Kết hợp văn bản và bảng dữ liệu.

Hệ thống không được bổ sung thông tin thiếu căn cứ hoặc
âm thầm loại bỏ các phần quan trọng của kết quả.

### FR-08 — Yêu cầu làm rõ

Hệ thống phải có khả năng yêu cầu người dùng bổ sung
thông tin khi tồn tại sự mơ hồ có ảnh hưởng đáng kể
đến kết quả truy vấn.

Cả hai engines phải hỗ trợ làm rõ nhiều lượt.

Hệ thống phải:

- Bảo toàn câu hỏi gốc.
- Bảo toàn các yêu cầu đã được xác nhận.
- Tiếp nhận thông tin làm rõ trong cùng phiên xử lý.
- Tiếp tục xử lý sau khi có thông tin bổ sung.
- Tuân thủ giới hạn làm rõ theo cấu hình thực thi.

Chính sách làm rõ được xác định tại Đặc tả đánh giá.

### FR-09 — Từ chối yêu cầu

Hệ thống phải có khả năng từ chối khi:

- Yêu cầu không thể được đáp ứng bằng nguồn dữ liệu
  và tri thức được phép sử dụng.
- Yêu cầu nằm ngoài miền nghiệp vụ được hỗ trợ.
- Yêu cầu không liên quan đến mục đích của hệ thống.
- Thông tin cần thiết vẫn còn thiếu và không thể tiếp tục
  làm rõ một cách có ý nghĩa.

Hệ thống phải cung cấp lý do phù hợp khi từ chối.

Không được sử dụng hành vi từ chối để che giấu lỗi kỹ thuật.

### FR-10 — Hành vi phản hồi và trạng thái xử lý

Hệ thống hỗ trợ ba hành vi phản hồi:

| Hành vi | Ý nghĩa |
|---|---|
| Answer | Cung cấp câu trả lời |
| Clarify | Yêu cầu bổ sung thông tin |
| Refuse | Từ chối yêu cầu |

Hành vi phản hồi phải được phân biệt với trạng thái xử lý.

Nguyên nhân FAILED được phân biệt bằng `outcome_reason`. Thông báo giải thích không biến thất bại thành Refuse hợp lệ; giữ `initial_action` đã xảy ra và `terminal_action` là null nếu không có hành vi nghiệp vụ hợp lệ được chuyển giao.

Các trạng thái xử lý chính:

| Trạng thái | Ý nghĩa |
|---|---|
| Processing | Đang xử lý |
| Waiting | Đang chờ thông tin làm rõ |
| Completed | Đã hoàn thành xử lý |
| Failed | Xử lý thất bại do lỗi kỹ thuật, hết khả năng validation hoặc không xác lập được kết quả đáng tin cậy |

Clarify không phải trạng thái kết thúc nếu người dùng
vẫn có thể cung cấp thông tin bổ sung.

Hệ thống phải ghi nhận riêng hành vi ban đầu và kết quả
cuối cùng của phiên xử lý.

### FR-11 — Truy vết phiên xử lý

Hệ thống phải tạo trace ngay khi phiên xử lý được khởi tạo.

Trace phải phản ánh đầy đủ các hoạt động thực tế của phiên
xử lý, từ thời điểm tiếp nhận yêu cầu đến kết quả cuối cùng
hoặc thời điểm thất bại.

Thông tin phải được ghi nhận trong quá trình thực thi,
không chỉ sau khi phiên xử lý hoàn thành.

Hệ thống phải hỗ trợ truy xuất trace theo định danh
phiên xử lý.

Các yêu cầu chi tiết về thông tin truy vết được xác định
tại NFR-03.

### FR-12 — Giao diện xem trace

Hệ thống phải cung cấp giao diện trực quan để người dùng
được cấp quyền có thể xem trace của một phiên xử lý.

Giao diện phải hỗ trợ:

- Xem tổng quan quá trình xử lý.
- Xem các hoạt động và thứ tự thực thi.
- Xác định trạng thái và thời gian của từng hoạt động.
- Xem thông tin truy xuất tri thức, sinh SQL, thực thi,
  kiểm chứng và hiệu chỉnh khi được phép.
- Xác định giai đoạn và nguyên nhân thất bại.
- Xem tổng số token và chi phí ước tính.

Thông tin hiển thị phải tuân thủ quyền truy cập và
chính sách bảo mật dữ liệu.

### FR-13 — Hỗ trợ đánh giá

Hệ thống phải cung cấp giao diện hoặc cơ chế tích hợp
cho evaluator thực hiện các yêu cầu đánh giá.

Evaluator phải có khả năng thu thập đủ bằng chứng
cần thiết để tính năm chỉ số nghiên cứu.

Các yêu cầu đánh giá cụ thể được xác định tại:

[Đặc tả đánh giá](00-evaluation.md)

## 6. Yêu cầu đối với hai engines

### 6.1. Yêu cầu đối với Baseline

| ID | Yêu cầu |
|---|---|
| BR-01 | Sử dụng phương pháp truy xuất tri thức không dựa trên đồ thị |
| BR-02 | Sử dụng lược đồ và tri thức nghiệp vụ liên quan |
| BR-03 | Sinh SQL trực tiếp dựa trên câu hỏi và tri thức truy xuất |
| BR-04 | Sử dụng cơ chế thực thi SQL an toàn dùng chung |
| BR-05 | Hỗ trợ trả lời, làm rõ và từ chối |

Baseline không sử dụng truy xuất dựa trên quan hệ đồ thị.

Baseline không sử dụng cơ chế kiểm chứng ngữ nghĩa độc lập
và vòng lặp hiệu chỉnh theo feedback như Proposed.

Các kiểm tra an toàn bắt buộc và xử lý lỗi kỹ thuật
không bị xem là kiểm chứng ngữ nghĩa độc lập.

Baseline phải được triển khai đầy đủ năng lực cần thiết
để bảo đảm tính công bằng của nghiên cứu.

### 6.2. Yêu cầu đối với Proposed

| ID | Yêu cầu |
|---|---|
| PR-01 | Sử dụng truy xuất tri thức dựa trên đồ thị |
| PR-02 | Tổ chức quá trình xử lý theo các trách nhiệm suy luận đa tác tử |
| PR-03 | Bảo toàn câu hỏi gốc và các yêu cầu đã được xác nhận |
| PR-04 | Sinh SQL dựa trên tri thức truy xuất và ý định nghiệp vụ |
| PR-05 | Thực hiện kiểm chứng ngữ nghĩa độc lập |
| PR-06 | Phát hiện và mô tả các vấn đề cần hiệu chỉnh |
| PR-07 | Hỗ trợ hiệu chỉnh có giới hạn và kiểm chứng lại |
| PR-08 | Hỗ trợ trả lời, làm rõ và từ chối |
| PR-09 | Bảo đảm quá trình xử lý có điều kiện kết thúc rõ ràng |

Quá trình truy xuất dựa trên đồ thị phải khai thác
các quan hệ có ý nghĩa giữa những thành phần tri thức.

Việc sử dụng graph chỉ như một nơi lưu trữ tài liệu,
không khai thác quan hệ tri thức, không đáp ứng yêu cầu
nghiên cứu của Proposed.

Kiểm chứng ngữ nghĩa phải được phân biệt với kiểm tra
an toàn khi thực thi SQL.

Khi phát hiện vấn đề có thể hiệu chỉnh, Proposed phải
có khả năng sử dụng feedback để thực hiện hiệu chỉnh
và kiểm chứng lại.

Quá trình hiệu chỉnh phải có giới hạn và điều kiện dừng,
không được tiếp tục vô hạn.

### 6.3. Năng lực dùng chung

Cả hai engines phải sử dụng các năng lực dùng chung
phù hợp đối với:

- Quản lý phiên xử lý.
- Quản lý cơ sở dữ liệu đích.
- Nguồn tri thức chuẩn.
- Thực thi SQL an toàn.
- Quản lý tương tác làm rõ.
- Cấu hình thực thi.
- Truy vết và ghi nhận lỗi.
- Ghi nhận số liệu sử dụng tài nguyên.
- Cung cấp kết quả và bằng chứng đánh giá.

Sự khác biệt giữa hai engines phải tập trung vào các
đặc trưng kiến trúc phục vụ câu hỏi nghiên cứu.

## 7. Yêu cầu phi chức năng

### NFR-01 — An toàn dữ liệu

Hệ thống phải bảo vệ cơ sở dữ liệu nghiệp vụ khỏi các
thao tác ghi hoặc thay đổi không được phép.

Câu SQL sinh bởi LLM không được mặc nhiên tin cậy.

Hệ thống phải bảo đảm:

- Giới hạn quyền truy cập theo nguyên tắc đặc quyền tối thiểu.
- Thực thi trên đúng cơ sở dữ liệu đích.
- Ngăn chặn các thao tác không được phép.
- Kiểm soát thời gian và tài nguyên truy vấn.

### NFR-02 — Bảo mật thông tin

Hệ thống phải bảo vệ:

- Thông tin xác thực.
- Credentials và secrets.
- Dữ liệu nghiệp vụ.
- Tài sản đánh giá riêng tư.
- Thông tin truy vết có nội dung nhạy cảm.

Không lưu secrets trong mã nguồn, Git, log, trace
hoặc các tài liệu dự án.

Dữ liệu chỉ được gửi đến LLM và trả về người dùng
trong phạm vi được phép.

Quyền truy cập dữ liệu, quyền thực thi SQL, kiểm chứng
ngữ nghĩa và quyền chuyển giao kết quả phải được
phân biệt rõ ràng.

#### Chính sách xác thực theo môi trường

Trong môi trường phát triển tin cậy, không bắt buộc
người dùng thực hiện đăng nhập.

Môi trường không yêu cầu xác thực không được công khai
cho người dùng bên ngoài.

Trong môi trường production, người dùng phải được xác thực
trước khi sử dụng hệ thống.

Hệ thống phải quản lý quyền sở hữu phiên xử lý và
bảo đảm người dùng thông thường chỉ có thể truy cập
các phiên xử lý, câu trả lời, kết quả và trace
thuộc quyền sở hữu của mình.

Các quyền truy cập phục vụ quản trị và đánh giá
phải được cấp riêng.

Kiểm tra quyền truy cập phải được thực hiện tại backend,
không chỉ giới hạn thông tin hiển thị trên giao diện.

Ưu tiên sử dụng cơ chế xác thực có sẵn của nền tảng Azure,
không xây dựng phân hệ quản lý tài khoản riêng
nếu không cần thiết.

### NFR-03 — Khả năng truy vết và quan sát

Mỗi phiên xử lý phải có trace có cấu trúc, phản ánh
đầy đủ các hoạt động đã thực hiện.

Trace phải cung cấp đủ thông tin để:

- Tái hiện quá trình xử lý.
- Phát hiện giai đoạn thất bại.
- Phân tích nguyên nhân lỗi.
- Đánh giá hành vi của từng thành phần.
- Đánh giá hiệu quả truy xuất, kiểm chứng và hiệu chỉnh.
- Phân tích thời gian và chi phí thực thi.

#### NFR-03.1 — Thông tin phiên xử lý

Ghi nhận:

- Run ID.
- Engine.
- Câu hỏi gốc.
- Cơ sở dữ liệu đích.
- Ngữ cảnh tương tác.
- Phiên bản dữ liệu, tri thức và cấu hình.
- Thời điểm bắt đầu và kết thúc.
- Trạng thái xử lý.

#### NFR-03.2 — Thông tin hoạt động

Ghi nhận đối với mỗi hoạt động liên quan:

- Định danh hoạt động.
- Thành phần thực hiện.
- Quan hệ với hoạt động cha hoặc phiên xử lý.
- Đầu vào và đầu ra được phép lưu trữ.
- Thời điểm bắt đầu và kết thúc.
- Trạng thái thực thi.
- Lỗi và thông tin chẩn đoán nếu có.

#### NFR-03.3 — Thông tin truy xuất và xử lý

Ghi nhận khi áp dụng:

- Truy vấn tìm kiếm.
- Tri thức được truy xuất và nguồn gốc.
- Điểm xếp hạng và quan hệ đồ thị được khai thác.
- Ngữ cảnh thực tế được cung cấp cho LLM.
- SQL được sinh ra.
- Kết quả thực thi SQL.
- Kết luận kiểm chứng và feedback.
- Các lần hiệu chỉnh và kết quả sau hiệu chỉnh.
- Các lượt làm rõ.
- Câu trả lời cuối cùng.

#### NFR-03.4 — Thông tin sử dụng LLM

Ghi nhận đối với từng lần gọi LLM hoặc embedding API:

- Model và deployment.
- Định danh yêu cầu nếu dịch vụ cung cấp.
- Số lượng input tokens.
- Số lượng output tokens nếu áp dụng.
- Các loại token khác nếu dịch vụ cung cấp.
- Thời gian xử lý.
- Trạng thái và lỗi.
- Chi phí ước tính theo số liệu sử dụng và đơn giá.

Không yêu cầu thu thập thông tin nội bộ mà API
không cung cấp.

#### NFR-03.5 — Thông tin tổng hợp

Mỗi phiên xử lý phải có khả năng tổng hợp:

- Tổng thời gian xử lý.
- Tổng số lần gọi LLM.
- Tổng số token sử dụng.
- Tổng chi phí ước tính.
- Số lượt làm rõ.
- Số lần hiệu chỉnh.
- Kết quả cuối cùng.
- Giai đoạn thất bại nếu có.

Chi phí ước tính phải được phân biệt với chi phí
thanh toán thực tế của Azure.

Thông tin không được dịch vụ cung cấp phải được
ghi nhận là chưa xác định, không tự gán bằng không.

#### NFR-03.6 — Bảo vệ thông tin truy vết

Trace phải tuân thủ chính sách bảo mật và quyền
truy cập dữ liệu.

Không ghi nhận secrets, access tokens hoặc
thông tin xác thực nhạy cảm.

Không đưa ground truth và thông tin riêng của evaluator
vào trace của engines.

### NFR-04 — Khả năng tái lập

Hệ thống phải cho phép xác định được:

- Phiên bản implementation.
- Phiên bản cơ sở dữ liệu.
- Phiên bản nguồn tri thức.
- Model và cấu hình thực thi.
- Phiên bản benchmark và phương pháp đánh giá.

Hệ thống phải xác định được định danh và phiên bản nội dung
prompt được sử dụng trong từng lần gọi LLM.

Lịch sử thay đổi prompt phải được quản lý để phục vụ
truy vết, tái lập và phân tích kết quả thực nghiệm.

Khả năng tái lập yêu cầu bảo toàn điều kiện thực nghiệm,
không đồng nghĩa với việc LLM luôn sinh cùng một kết quả.

### NFR-05 — Minh bạch thất bại

Hệ thống phải biểu diễn rõ ràng các lỗi và trạng thái
xử lý không thành công.

Không được:

- Che giấu lỗi kỹ thuật bằng câu trả lời không có căn cứ.
- Trình bày kết quả chưa xác minh như kết quả chắc chắn.
- Đánh đồng lỗi kỹ thuật với từ chối nghiệp vụ.
- Âm thầm loại bỏ lỗi khỏi bằng chứng đánh giá.

### NFR-06 — Tính nhất quán thực nghiệm

Hai engines phải được đánh giá trong các điều kiện
có thể so sánh theo Đặc tả đánh giá.

Các khác biệt có chủ đích thuộc kiến trúc nghiên cứu
phải được bảo toàn.

### NFR-07 — Kiểm soát tài nguyên

Hệ thống phải có cơ chế giới hạn phù hợp đối với:

- Số lượt làm rõ.
- Số lần hiệu chỉnh.
- Thời gian xử lý.
- Số lần gọi mô hình.
- Token usage.
- Kích thước ngữ cảnh.
- Tài nguyên thực thi SQL.

Các giới hạn phải có khả năng cấu hình theo mục đích
sử dụng và điều kiện thực nghiệm.

Hệ thống phải có điều kiện kết thúc rõ ràng khi
đạt các giới hạn xử lý.

### NFR-08 — Khả năng bảo trì

Hệ thống phải được tổ chức với trách nhiệm rõ ràng,
hạn chế sự phụ thuộc và độ phức tạp không cần thiết.

Ưu tiên:

- Thiết kế đơn giản.
- Tái sử dụng năng lực dùng chung.
- Kiểm thử được các thành phần quan trọng.
- Phát hiện và khắc phục lỗi thuận tiện.
- Sử dụng cùng implementation cho các chế độ thực thi.

Tách năng lực hệ thống khỏi cấu hình thực nghiệm.

Không xây dựng framework quản lý cấu hình riêng
khi không cần thiết.

### NFR-09 — Khả năng xử lý đồng thời

Hệ thống phải hỗ trợ nhiều phiên xử lý độc lập
hoạt động đồng thời.

Mục tiêu trong phạm vi I1 là hỗ trợ tối thiểu năm
phiên xử lý hoạt động đồng thời trong điều kiện
tài nguyên được cấp phát.

Hệ thống phải bảo đảm:

- Cách ly ngữ cảnh, trạng thái và kết quả giữa các phiên.
- Kiểm soát quyền truy cập phiên xử lý.
- Giới hạn số phiên thực thi đồng thời thông qua cấu hình.
- Không để phiên chờ người dùng làm rõ chiếm tài nguyên
  thực thi không cần thiết.
- Ghi nhận rõ các lỗi do giới hạn tài nguyên.

Khả năng xử lý đồng thời phải được xác minh
thông qua kiểm thử tích hợp.

## 8. Ràng buộc và yêu cầu đánh giá

### 8.1. Ràng buộc triển khai

| Ràng buộc | Giá trị |
|---|---|
| Môi trường phát triển và triển khai | Microsoft Azure ecosystem |
| Ngân sách | Tối đa 100 USD Azure credit |
| Thời gian triển khai | Tháng 12/2026 |
| Phạm vi nghiên cứu | I1 |
| Cơ sở dữ liệu | Financial |

Ưu tiên các dịch vụ Microsoft Azure đã được xác minh
phù hợp với yêu cầu của dự án.

Lựa chọn công nghệ chi tiết thuộc đặc tả công nghệ
và tài liệu thiết kế hệ thống.

### 8.2. Ràng buộc ngôn ngữ

- Tài liệu dự án sử dụng tiếng Việt.
- Mã nguồn, định danh, code comments, docstrings,
  tên file, tên thư mục và Git commit messages
  sử dụng tiếng Anh.

Có thể giữ thuật ngữ kỹ thuật tiếng Anh khi cần
bảo đảm tính chính xác.

### 8.3. Yêu cầu đánh giá

Sử dụng bộ câu hỏi đã được xây dựng và kiểm chứng
trên cơ sở dữ liệu Financial:

- Development: 30 câu.
- Formal: 120 câu.

Báo cáo đầy đủ năm chỉ số:

- SQL Semantic Accuracy (SSA).
- Execution Accuracy (EX).
- Question Type Macro-F1.
- Clarification Success Rate (CSR).
- Faithful/Final Answer Accuracy (FAA).

Nguồn gốc và điều kiện sử dụng bộ câu hỏi đánh giá
phải được xác minh trước formal evaluation.

Mọi định nghĩa, phương pháp chấm điểm và quy trình
đánh giá được xác định tại:

[Đặc tả đánh giá](00-evaluation.md)

## 9. Điều kiện hoàn thành

Phạm vi I1 được xem là hoàn thành khi đáp ứng
các điều kiện sau:

| ID | Điều kiện |
|---|---|
| CC-01 | Financial DB và nguồn tri thức chuẩn được xác minh và sử dụng |
| CC-02 | Baseline hoạt động từ câu hỏi đến kết quả cuối |
| CC-03 | Proposed hoạt động từ câu hỏi đến kết quả cuối |
| CC-04 | Cả hai engines hỗ trợ trả lời, làm rõ và từ chối |
| CC-05 | Proposed hỗ trợ truy xuất đồ thị, kiểm chứng độc lập và hiệu chỉnh có giới hạn |
| CC-06 | Hệ thống cung cấp đủ bằng chứng để đánh giá năm chỉ số |
| CC-07 | Hoàn thành tối thiểu một lần formal evaluation đầy đủ trên cả hai engines |
| CC-08 | Có đủ bằng chứng và phân tích để trả lời câu hỏi nghiên cứu |
| CC-09 | Có hệ thống tương tác và xem trace phục vụ trình diễn |
| CC-10 | Có môi trường chạy đã được xác minh để trình diễn hệ thống |

Mục tiêu triển khai và trình diễn là Microsoft Azure.

Trong trường hợp tồn tại giới hạn hạ tầng hoặc ngân sách,
có thể sử dụng phương án trình diễn dự phòng bằng ứng dụng
chạy cục bộ kết nối với các dịch vụ Azure.

Phương án dự phòng và những giới hạn liên quan phải
được ghi nhận rõ ràng, không được tuyên bố đã hoàn thành
triển khai toàn bộ trên Azure khi chưa có bằng chứng.

Không yêu cầu Proposed phải đạt điểm cao hơn Baseline
để công nhận việc triển khai và đánh giá đã hoàn thành.