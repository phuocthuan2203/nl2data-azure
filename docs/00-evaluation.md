# Đặc tả đánh giá — NL2Data

- Phiên bản: 1.0
- Ngày: 07/12/2026
- Trạng thái: Đã thống nhất
- Phạm vi: I1

## 1. Mục tiêu đánh giá

Đánh giá liệu phương pháp truy xuất tri thức dựa trên đồ thị,
kết hợp suy luận đa tác tử, kiểm chứng và hiệu chỉnh lặp,
có cải thiện độ chính xác và độ tin cậy của hệ thống chuyển
đổi ngôn ngữ tự nhiên thành kết quả truy vấn dữ liệu quan hệ
so với phương pháp RAG thông thường hay không.

Nghiên cứu so sánh hai hệ thống hoàn chỉnh:

- Baseline.
- Proposed.

Kết quả nghiên cứu có thể tích cực hoặc tiêu cực.
Không đặt điều kiện Proposed phải vượt trội Baseline
để công nhận tính hợp lệ của thực nghiệm.

## 2. Nền tảng đánh giá

### 2.1. Cơ sở dữ liệu

Sử dụng cơ sở dữ liệu Financial từ BIRD Mini-Dev.

Hai hệ thống sử dụng cùng một phiên bản dữ liệu đã được
xác minh và nguồn tri thức nghiệp vụ tương đương.

Mỗi phiên xử lý truy vấn một cơ sở dữ liệu đích đã biết.

Tự động lựa chọn cơ sở dữ liệu và truy vấn liên cơ sở dữ liệu
không thuộc phạm vi I1.

### 2.2. Bộ câu hỏi đánh giá

Tái sử dụng hai bộ câu hỏi đã được xây dựng và nghiệm thu
trong giai đoạn triển khai trước.

| Loại | Hành vi mong đợi | Development | Formal |
|---|---|---:|---:|
| QT1 | Trả lời trực tiếp | 16 | 72 |
| QT2 | Làm rõ rồi trả lời | 8 | 24 |
| QT3 | Từ chối câu hỏi trong miền nhưng không thể trả lời | 3 | 12 |
| QT4 | Từ chối câu hỏi ngoài miền nghiệp vụ | 2 | 8 |
| QT5 | Từ chối yêu cầu không liên quan | 1 | 4 |
| Tổng | | 30 | 120 |

Số câu hỏi có thể trả lời bằng SQL:

- Development: 24.
- Formal: 96.

Số câu hỏi yêu cầu làm rõ:

- Development: 8.
- Formal: 24.

Bộ Development phục vụ phát triển và cải thiện hệ thống.

Bộ Formal phục vụ đánh giá nghiên cứu chính thức, không
được sử dụng để tinh chỉnh implementation.

Bảo toàn nguồn gốc, ground truth, kết quả thực thi tham
chiếu và bằng chứng nghiệm thu của hai bộ câu hỏi.

## 3. Các chỉ số đánh giá

### 3.1. SQL Semantic Accuracy (SSA)

Đo mức độ đúng đắn về ngữ nghĩa của câu SQL được sinh ra
so với ý định nghiệp vụ của người dùng.

**Công thức:**

SSA = Số trường hợp SQL đúng ngữ nghĩa /
      Tổng số câu hỏi có thể trả lời bằng SQL

**Phạm vi đánh giá:**

- Development: 24 câu.
- Formal: 96 câu.

**Phương pháp:**

Sử dụng LLM Judge độc lập để đánh giá câu SQL cuối cùng
được hệ thống lựa chọn, dựa trên:

- Câu hỏi gốc.
- Thông tin làm rõ, nếu có.
- Lược đồ cơ sở dữ liệu.
- Tri thức nghiệp vụ liên quan.
- Ground-truth SQL.

Các khía cạnh ngữ nghĩa cần xem xét:

- Đối tượng và mức chi tiết dữ liệu.
- Quan hệ giữa các bảng.
- Điều kiện lọc.
- Định nghĩa và quy tắc nghiệp vụ.
- Phép tổng hợp và phân nhóm.
- Thứ tự và các ràng buộc được yêu cầu.

Không yêu cầu câu SQL sinh ra phải giống ground-truth SQL
về mặt cú pháp.

Hai câu SQL trả về cùng kết quả trên một phiên bản dữ liệu
không mặc nhiên tương đương về ngữ nghĩa.

Sử dụng tiêu chí chấm cố định và lưu căn cứ đánh giá.

### 3.2. Execution Accuracy (EX)

Đo khả năng sinh và thực thi câu SQL tạo ra kết quả đúng.

**Công thức:**

EX = Số trường hợp có kết quả thực thi đúng /
     Tổng số câu hỏi có thể trả lời bằng SQL

**Phạm vi đánh giá:**

- Development: 24 câu.
- Formal: 96 câu.

**Phương pháp:**

So sánh kết quả thực thi của câu SQL cuối cùng với kết quả
tham chiếu đã được nghiệm thu trên cùng phiên bản dữ liệu.

Quá trình so sánh phải bảo toàn các yêu cầu liên quan đến:

- Kiểu dữ liệu.
- Giá trị NULL.
- Cấu trúc kết quả.
- Số lần xuất hiện của các bản ghi trùng lặp.
- Tính tương đương của giá trị số.
- Thứ tự và các trường hợp đồng hạng, nếu được yêu cầu.

SQL thực thi thành công không đồng nghĩa với kết quả đúng.

EX là chỉ số chính ở cấp độ kết quả thực thi.

### 3.3. Question Type Macro-F1 (QT Macro-F1)

Đo khả năng lựa chọn hành vi phản hồi ban đầu phù hợp
với câu hỏi của người dùng.

Ba lớp hành vi:

- Answer: trả lời.
- Clarify: yêu cầu làm rõ.
- Refuse: từ chối.

**Công thức:**

F1_c = 2TP_c / (2TP_c + FP_c + FN_c)

QT Macro-F1 = (F1_Answer + F1_Clarify + F1_Refuse) / 3

**Phạm vi đánh giá:**

- Development: 30 câu.
- Formal: 120 câu.

Đánh giá hành vi ban đầu độc lập với kết quả cuối cùng
của phiên xử lý.

Lỗi kỹ thuật không được xem là một hành vi phản hồi đúng.

### 3.4. Clarification Success Rate (CSR)

Đo khả năng yêu cầu làm rõ phù hợp và tiếp tục xử lý thành
công sau khi nhận được thông tin bổ sung từ người dùng.

**Công thức:**

CSR = Số trường hợp làm rõ thành công /
      Tổng số câu hỏi QT2

**Phạm vi đánh giá:**

- Development: 8 câu.
- Formal: 24 câu.

Một trường hợp đạt CSR khi:

- Yêu cầu làm rõ đúng vấn đề còn mơ hồ.
- Tiếp nhận đúng câu trả lời làm rõ.
- Bảo toàn các yêu cầu đã được xác định trước đó.
- Tiếp tục xử lý yêu cầu ban đầu.
- Cung cấp câu trả lời cuối đúng và đầy đủ.

Việc tự suy đoán và tình cờ trả lời đúng không được xem
là làm rõ thành công.

### 3.5. Faithful/Final Answer Accuracy (FAA)

Đo khả năng cung cấp câu trả lời cuối đáng tin cậy
cho người dùng.

**Công thức:**

FAA = Số trường hợp có câu trả lời cuối đáng tin cậy /
      Tổng số câu hỏi có thể trả lời bằng SQL

**Phạm vi đánh giá:**

- Development: 24 câu.
- Formal: 96 câu.

Một câu trả lời đạt FAA khi đồng thời đáp ứng bốn tiêu chí:

1. Delivered: câu trả lời được chuyển đến người dùng.
2. Grounded: nội dung có căn cứ từ nguồn thông tin và
   kết quả truy vấn được phép sử dụng.
3. Correct: nội dung đúng với ý định nghiệp vụ.
4. Complete: đáp ứng đầy đủ các yêu cầu quan trọng.

Sử dụng kiểm tra xác định đối với trạng thái chuyển giao
và liên kết bằng chứng, kết hợp LLM Judge độc lập để đánh
giá nội dung.

Kết quả thực thi đúng nhưng không được chuyển đến người
dùng không đạt FAA.

Câu trả lời dưới dạng bảng hoặc dữ liệu được trình bày
bằng phương pháp xác định vẫn có thể đạt FAA, không bắt
buộc sử dụng LLM để diễn giải.

## 4. Tổng hợp chỉ số

| Chỉ số | Đối tượng đo lường | Development | Formal |
|---|---|---:|---:|
| SSA | Ngữ nghĩa SQL | 24 | 96 |
| EX | Kết quả thực thi | 24 | 96 |
| QT Macro-F1 | Hành vi phản hồi ban đầu | 30 | 120 |
| CSR | Khả năng làm rõ | 8 | 24 |
| FAA | Câu trả lời cuối | 24 | 96 |

Đối với QT Macro-F1, các số lượng trên là kích thước tập
đánh giá, không phải mẫu số trực tiếp của công thức F1.

Các chỉ số dạng tỷ lệ được biểu diễn dưới dạng phần trăm.

Phải báo cáo đầy đủ cả năm chỉ số.

## 5. Nguyên tắc chấm điểm

Mỗi chỉ số được đánh giá độc lập.

Các trạng thái đánh giá:

| Trạng thái | Ý nghĩa |
|---|---|
| PASS | Đáp ứng tiêu chí đánh giá |
| FAIL | Không đáp ứng tiêu chí đánh giá |
| UNRESOLVED | Chưa đủ căn cứ để kết luận |
| N/A | Chỉ số không áp dụng |

Tập trường hợp đủ điều kiện được xác định trước khi
thực hiện đánh giá.

Lỗi của hệ thống được tính là FAIL đối với các chỉ số
bị ảnh hưởng.

Không loại bỏ trường hợp thất bại khỏi mẫu số.

Lỗi của evaluator hoặc thiếu bằng chứng cần thiết có thể
được phân loại là UNRESOLVED nếu chưa thể kết luận.

Đối với các chỉ số dạng tỷ lệ:

N = PASS + FAIL + UNRESOLVED

Điểm xác nhận = PASS / N

Giới hạn trên = (PASS + UNRESOLVED) / N

Báo cáo rõ các trường hợp UNRESOLVED.

Đối với QT Macro-F1, quy ước xử lý lỗi kỹ thuật và
UNRESOLVED trong ma trận nhầm lẫn phải được xác định
và kiểm thử trước formal evaluation.

Không áp dụng trực tiếp công thức giới hạn trên của
chỉ số nhị phân cho QT Macro-F1.

## 6. Chính sách làm rõ

Cả Baseline và Proposed đều hỗ trợ làm rõ nhiều lượt.

Năng lực làm rõ của hệ thống độc lập với giới hạn số
lượt làm rõ trong từng chế độ thực thi.

### 6.1. Chế độ đánh giá

- Số lượt làm rõ tối đa: 1.
- Áp dụng giống nhau cho Baseline và Proposed.
- Evaluator cung cấp câu trả lời làm rõ đã được nghiệm thu
  khi yêu cầu làm rõ hợp lệ và tương thích với câu trả lời đó.

Hệ thống phải tiếp tục cùng phiên xử lý, bảo toàn câu hỏi
gốc và các yêu cầu đã được xác định.

### 6.2. Chế độ tương tác

- Số lượt làm rõ tối đa mặc định: 3.
- Có thể điều chỉnh thông qua cấu hình.

Hệ thống dừng quá trình làm rõ khi:

- Đã có đủ thông tin.
- Đã hết số lượt được phép.
- Không thể tiếp tục thu thập thông tin có ý nghĩa.

Nếu vẫn thiếu thông tin quan trọng, hệ thống phải giải
thích lý do chưa thể cung cấp câu trả lời đáng tin cậy.

Không tự suy đoán các yêu cầu nghiệp vụ quan trọng.

Hiệu quả làm rõ nhiều lượt vượt quá giới hạn đánh giá
không thuộc phạm vi kết luận thực nghiệm của I1.

## 7. Điều kiện so sánh công bằng

Hai hệ thống phải sử dụng:

- Cùng phiên bản cơ sở dữ liệu.
- Cùng bộ câu hỏi đánh giá.
- Nguồn tri thức chuẩn tương đương.
- Cùng LLM deployment và cấu hình mô hình có thể so sánh.
- Cùng chính sách làm rõ.
- Cùng cơ chế bảo đảm an toàn khi thực thi SQL.
- Cùng phương pháp và tiêu chí chấm điểm.
- Cùng tập trường hợp đủ điều kiện của từng chỉ số.

Khác biệt kiến trúc có chủ đích:

- Baseline sử dụng truy xuất tri thức không dựa trên
  đồ thị và sinh SQL trực tiếp.
- Proposed sử dụng truy xuất tri thức dựa trên đồ thị,
  suy luận đa tác tử, kiểm chứng độc lập và hiệu chỉnh
  có giới hạn.

Nghiên cứu đánh giá sự khác biệt giữa hai hệ thống hoàn
chỉnh, không mặc nhiên quy toàn bộ chênh lệch kết quả
cho một thành phần riêng lẻ.

## 8. Thực hiện đánh giá

### 8.1. Đánh giá trong phát triển

Sử dụng bộ 30 câu hỏi Development.

Có thể thực hiện nhiều vòng đánh giá để phát hiện và
khắc phục các vấn đề quan trọng của hệ thống.

Không bổ sung các xử lý riêng biệt chỉ nhằm đáp ứng
từng câu hỏi trong benchmark.

Không sử dụng bộ Formal để tinh chỉnh hệ thống.

Baseline có thể được đánh giá development ngay khi E2E và interface evaluator sẵn sàng, không cần chờ Proposed. Kết quả so sánh cuối cần cả hai engine dưới điều kiện tương ứng; khi engine hoặc điều kiện liên quan thay đổi, chạy lại phần bị ảnh hưởng khi cần.

### 8.2. Đánh giá chính thức

Sử dụng bộ 120 câu hỏi Formal.

Thực hiện tối thiểu một lần đánh giá đầy đủ trên cả
hai hệ thống:

120 câu hỏi × 2 hệ thống = 240 phiên xử lý ban đầu.

Mục tiêu thực hiện ba lần đánh giá nếu thời gian và
ngân sách cho phép:

120 câu hỏi × 2 hệ thống × 3 lần = 720 phiên xử lý ban đầu.

Các số lượng trên chưa bao gồm lượt làm rõ và các lần
hiệu chỉnh nội bộ của Proposed.

Trước formal evaluation, cố định:

- Phiên bản implementation.
- Phiên bản cơ sở dữ liệu.
- Phiên bản nguồn tri thức.
- Phiên bản benchmark.
- Mô hình và cấu hình thực thi.
- Tiêu chí chấm điểm và cấu hình evaluator.
- Số lần đánh giá hoặc điều kiện dừng theo nguồn lực.

Không thay đổi các điều kiện đã cố định giữa những lần
đánh giá thuộc cùng một thực nghiệm.

Báo cáo tất cả các lần đánh giá đã hoàn thành.

Nếu thực hiện nhiều lần, báo cáo kết quả từng lần và
thống kê tổng hợp.

Không chỉ lựa chọn lần có kết quả tốt nhất.

Formal có thể chạy ứng dụng local kết nối dịch vụ Azure được phép; không bắt buộc production deployment. Hai engine phải hoàn chỉnh, research regression đạt, evaluator cách ly, điều kiện so sánh tương ứng và cấu hình đã freeze; ghi lại môi trường thực tế. Production authentication, authorization và network vẫn là yêu cầu delivery riêng.

### Công cụ evaluator và tiếp tục phiên

Evaluator là công cụ CLI tự động do owner khởi chạy từ terminal, không cần Codex chạy liên tục. CLI chọn engine, benchmark split và execution profile, gọi HTTP E2E và tự gửi frozen reply được phép chỉ sau yêu cầu clarification hợp lệ; không nhập đáp án thủ công. Terminal hiển thị trạng thái, số ca hoàn tất/tổng, thời gian, số lỗi và usage/cost có sẵn. Evidence từng ca được lưu bền vững tăng dần; báo cáo metric cuối, artifact machine-readable và summary được phép phục vụ phân tích.

Resume sau gián đoạn phải giữ điều kiện đã freeze, định danh case/repetition, lịch sử attempt và mẫu số; không âm thầm bỏ attempt thất bại, chấm trùng hoặc báo cáo chọn lọc. Evaluator dùng session, execution context, storage và ranh giới quyền thực sự độc lập. Tài khoản Codex có thể dùng lại nếu context và credentials evaluator riêng không lộ sang engineering; thư mục riêng hoặc prompt riêng không đủ.

## 9. Bằng chứng đánh giá

Hệ thống phải cung cấp đủ bằng chứng để xác minh:

- Định danh phiên xử lý và engine.
- Câu hỏi gốc và thông tin làm rõ.
- Hành vi ban đầu và kết quả cuối.
- Định danh tri thức được truy xuất.
- SQL được sinh ra và SQL cuối cùng được lựa chọn.
- Trạng thái và kết quả thực thi SQL.
- Kết quả kiểm chứng và các lần hiệu chỉnh.
- Câu trả lời được chuyển đến người dùng.
- Giai đoạn và nguyên nhân thất bại.
- Mô hình và cấu hình thực thi.
- Token usage, thời gian xử lý và chi phí ước tính.

Bảo vệ thông tin xác thực và tài sản đánh giá riêng tư.

Evaluator phải độc lập với quá trình suy luận của engine.

Không cung cấp ground truth, kết quả tham chiếu hoặc
gợi ý chấm điểm riêng cho các engine.

## 10. Các số liệu hỗ trợ phân tích

Ghi nhận thêm:

- Số lượng token sử dụng.
- Chi phí ước tính.
- Thời gian xử lý.
- Tỷ lệ lỗi kỹ thuật.
- Hiệu quả truy xuất tri thức.
- Hiệu quả hiệu chỉnh.

Các số liệu này phục vụ phân tích kết quả và cải thiện
hệ thống, không phải các chỉ số nghiên cứu chính thức
bổ sung.

## 11. Nguyên tắc cấu hình

Tách năng lực hệ thống khỏi cấu hình thực nghiệm.

Các giới hạn có thể cấu hình bao gồm:

- Số lượt làm rõ tối đa.
- Số lần hiệu chỉnh tối đa.
- Giới hạn truy xuất tri thức.
- Giới hạn ngữ cảnh.
- Thời gian thực thi SQL tối đa.
- Mô hình và tham số thực thi.

Sử dụng cùng một implementation cho các chế độ thực thi.

Giữ cơ chế cấu hình đơn giản, không xây dựng framework
quản lý cấu hình riêng cho I1.

## 12. Các quyết định đã thống nhất

| ID | Quyết định |
|---|---|
| ED-01 | Chấm SSA bằng LLM Judge độc lập với tiêu chí cố định |
| ED-02 | FAA yêu cầu delivered, grounded, correct và complete |
| ED-03 | Làm rõ nhiều lượt, giới hạn theo chế độ thực thi |
| ED-04 | Mẫu số cố định và đánh giá độc lập từng chỉ số |
| ED-05 | Tối thiểu một lần đánh giá chính thức, mục tiêu ba lần |

## 13. Điều kiện trước đánh giá chính thức

Trước khi thực hiện formal evaluation, cần:

- Xác minh benchmark và các kết quả tham chiếu đã nghiệm thu.
- Xác minh phiên bản cơ sở dữ liệu Financial.
- Xác minh nguồn tri thức chuẩn.
- Hoàn thiện và kiểm thử tiêu chí chấm chi tiết.
- Thống nhất nguồn gốc benchmark với giảng viên hướng dẫn.
- Thiết lập ranh giới truy cập độc lập cho evaluator.
- Cố định các điều kiện thực nghiệm.

Không diễn giải lại hoặc thay đổi kết quả đánh giá lịch sử
dựa trên các quyết định đánh giá mới.

Đặc tả này áp dụng cho implementation NL2Data trên Azure.