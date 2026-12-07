# Đặc tả công nghệ — NL2Data

- Phiên bản: 1.0
- Ngày: 07/12/2026
- Phạm vi: I1

## 1. Mục đích

Tài liệu xác định các công nghệ được sử dụng để phát triển,
đánh giá và triển khai hệ thống NL2Data trên Microsoft Azure.

Các lựa chọn công nghệ phải đáp ứng yêu cầu phần mềm,
mục tiêu nghiên cứu và những giới hạn về thời gian,
ngân sách của dự án.

Tài liệu liên quan:

- [Đặc tả yêu cầu phần mềm](00-srs.md)
- [Đặc tả đánh giá](00-evaluation.md)
- [Kiểm kê tài sản](transition/asset-inventory.md)
- [Bài học triển khai](transition/implementation-lessons.md)

## 2. Nguyên tắc lựa chọn công nghệ

- Ưu tiên hệ sinh thái Microsoft Azure.
- Tận dụng kết quả kiểm chứng từ Azure Experiment.
- Ưu tiên công nghệ có khả năng tích hợp trực tiếp.
- Hạn chế số lượng công nghệ và độ phức tạp vận hành.
- Ưu tiên các API ổn định và cố định phiên bản dependencies.
- Không xây dựng lại những năng lực đã được cung cấp
  đầy đủ bởi thư viện hoặc dịch vụ phù hợp.
- Bảo đảm khả năng truy vết, kiểm thử và tái lập thực nghiệm.
- Tuân thủ ngân sách Azure tối đa 100 USD.
- Tách năng lực hệ thống khỏi cấu hình thực nghiệm.

Chỉ bổ sung công nghệ mới khi có yêu cầu thực tế
mà các công nghệ hiện tại không đáp ứng được.

## 3. Tổng quan công nghệ

```mermaid
flowchart TB
    U[Người dùng]

    subgraph App["Ứng dụng NL2Data"]
        UI["Jinja2 / HTMX / Bootstrap"]
        API[FastAPI]
        B[Baseline Engine]
        P["Proposed Engine / Microsoft Agent Framework"]
        F[Nền tảng dùng chung]
    end

    subgraph AI["Dịch vụ AI"]
        L[Azure OpenAI]
        E[Azure OpenAI Embeddings]
        S[Azure AI Search]
        G[Cosmos DB Gremlin]
    end

    subgraph DB["Azure PostgreSQL"]
        FD[(Financial DB)]
        AD[(Application DB)]
    end

    subgraph Platform["Nền tảng Azure"]
        KV[Azure Key Vault]
        ID[Microsoft Entra ID]
        M[Azure Monitor]
        ACA[Azure Container Apps]
        ACR[Azure Container Registry]
    end

    U --> UI --> API
    API --> B
    API --> P

    B --> F
    P --> F

    B --> S
    P --> G

    F --> L
    F --> E
    F --> FD
    F --> AD

    F -. Telemetry .-> M
    F -. Xác thực .-> ID
    F -. Secrets .-> KV

    ACR --> ACA
    ACA -. Triển khai .-> App
```

Sơ đồ thể hiện các nhóm công nghệ và quan hệ tổng quát,
không phải thiết kế kiến trúc chi tiết của hai engines.

Việc sử dụng Azure AI Search trong Proposed sẽ được
quyết định tại giai đoạn thiết kế hệ thống.

## 4. Danh mục công nghệ

### 4.1. Nền tảng phát triển ứng dụng

| Công nghệ | Mục đích |
|---|---|
| Python 3.13 | Ngôn ngữ lập trình chính |
| uv | Quản lý môi trường và dependencies |
| FastAPI | Backend và HTTP API |
| Microsoft Agent Framework | Hiện thực các luồng xử lý AI Agent |
| Jinja2 | Sinh giao diện HTML |
| HTMX | Tương tác động giữa giao diện và backend |
| Bootstrap 5 | Bố cục và thành phần giao diện |
| Docker | Đóng gói ứng dụng |
| Git | Quản lý phiên bản |

Phiên bản cụ thể của các thư viện phải được cố định
trong quá trình thiết lập môi trường triển khai.

### 4.2. Dịch vụ AI và tri thức

| Công nghệ | Mục đích |
|---|---|
| Azure OpenAI | Cung cấp LLM |
| Azure OpenAI Embeddings | Biểu diễn tri thức dưới dạng vector |
| Azure AI Search | Lập chỉ mục và truy xuất tri thức không đồ thị |
| Azure Cosmos DB for Apache Gremlin | Lưu trữ và truy vấn đồ thị tri thức |
| Gremlin Python | Kết nối và truy vấn Cosmos DB Gremlin |

### 4.3. Lưu trữ dữ liệu

| Công nghệ | Mục đích |
|---|---|
| Azure Database for PostgreSQL | Lưu dữ liệu nghiệp vụ và dữ liệu ứng dụng |
| Psycopg 3 | Kết nối và thực thi SQL nghiệp vụ |
| SQLAlchemy 2 | Quản lý dữ liệu ứng dụng |
| Alembic | Quản lý thay đổi lược đồ ứng dụng |

### 4.4. Truy vết và giám sát

| Công nghệ | Mục đích |
|---|---|
| OpenTelemetry | Thu thập trace, span và số liệu vận hành |
| Azure Monitor | Giám sát và chẩn đoán hoạt động trên Azure |
| Application Insights | Quan sát hoạt động của ứng dụng |
| PostgreSQL | Lưu bằng chứng xử lý phục vụ truy vết và đánh giá |

### 4.5. Xác thực và bảo mật

| Công nghệ | Mục đích |
|---|---|
| Microsoft Entra ID | Quản lý định danh và xác thực |
| Azure Identity SDK | Xác thực ứng dụng với dịch vụ Azure |
| Azure CLI | Xác thực trong môi trường phát triển cục bộ |
| Managed Identity | Xác thực ứng dụng triển khai trên Azure |
| Azure Key Vault | Quản lý secrets cần thiết |

### 4.6. Hạ tầng triển khai

| Công nghệ | Mục đích |
|---|---|
| Azure Container Registry | Lưu trữ container images |
| Azure Container Apps | Chạy ứng dụng dưới dạng container |
| Azure Resource Group | Tổ chức tài nguyên của dự án |
| Azure Cost Management | Theo dõi chi phí sử dụng Azure |

### 4.7. Công cụ đánh giá và kiểm thử

Các công nghệ hỗ trợ đã được chấp nhận theo TSD-07; phiên bản tương thích được kiểm chứng và pin khi thiết lập:

| Công nghệ | Mục đích |
|---|---|
| Python | Evaluation runner và scoring |
| Pydantic | Kiểm tra cấu trúc dữ liệu |
| HTTPX | Tích hợp evaluator với HTTP API |
| pytest | Kiểm thử tự động |
| Ruff | Kiểm tra và định dạng mã nguồn |

## 5. Mô hình LLM và Embedding

### 5.1. Cấu hình phát triển ban đầu

| Mục đích | Mô hình |
|---|---|
| Baseline | GPT-4.1 mini |
| Proposed | GPT-4.1 mini |
| Embedding | text-embedding-3-small |
| Evaluator LLM Judge | Chưa xác định |

GPT-4.1 mini và text-embedding-3-small đã được kiểm chứng
ở mức tích hợp trong Azure Experiment.

Năng lực xử lý nghiệp vụ Financial cần được kiểm chứng
trong quá trình phát triển.

### 5.2. Cấu hình thực nghiệm

Cả hai engines phải sử dụng cùng mô hình và cấu hình
có thể so sánh trong cùng một thực nghiệm.

Cho phép thay đổi mô hình trong giai đoạn phát triển
dựa trên kết quả development evaluation.

Không thay đổi mô hình giữa các lần đánh giá thuộc
cùng một thực nghiệm đã được cố định.

Mô hình chính thức và mô hình evaluator phải được
xác định trước formal evaluation.

Không sử dụng formal benchmark để lựa chọn mô hình.

## 6. Công nghệ giao diện người dùng

Sử dụng FastAPI kết hợp Jinja2, HTMX và Bootstrap 5.

Giao diện và backend được triển khai trong cùng
một ứng dụng.

```mermaid
flowchart LR
    U[Người dùng] --> B[Trình duyệt]

    subgraph App["Ứng dụng NL2Data"]
        UI["Jinja2 / HTMX / Bootstrap"]
        API[FastAPI]
        E[Engines]
        T[Truy xuất trace]

        UI <--> API
        API --> E
        API --> T
    end

    B <--> UI
    T --> DB[(Application DB)]
```

Các năng lực giao diện chính:

- Nhập câu hỏi bằng ngôn ngữ tự nhiên.
- Lựa chọn engine.
- Tương tác làm rõ nhiều lượt.
- Hiển thị câu trả lời và bảng kết quả.
- Hiển thị trạng thái xử lý.
- Xem trace theo Run ID.
- Hiển thị token usage, thời gian và chi phí ước tính.

Không xây dựng frontend độc lập nếu chưa xuất hiện
yêu cầu mà công nghệ hiện tại không đáp ứng được.

## 7. Lưu trữ dữ liệu

### 7.1. Tách biệt dữ liệu nghiệp vụ và ứng dụng

Sử dụng một Azure PostgreSQL server với hai
cơ sở dữ liệu logic độc lập.

```mermaid
flowchart TD
    A[Ứng dụng NL2Data]

    A --> E[SQL Executor]
    A --> P[Tầng lưu trữ ứng dụng]

    E -->|Chỉ đọc| F
    P -->|Đọc và ghi| N

    subgraph PG["Azure PostgreSQL Server"]
        F[(Financial DB)]
        N[(Application DB)]
    end
```

| Database | Mục đích |
|---|---|
| Financial DB | Lưu dữ liệu nghiệp vụ phục vụ truy vấn |
| Application DB | Lưu trạng thái, tương tác và bằng chứng xử lý |

Application DB hỗ trợ lưu trữ:

- Phiên xử lý.
- Ngữ cảnh tương tác.
- Trạng thái xử lý.
- Trace và bằng chứng thực thi.
- Token usage và chi phí ước tính.
- Kết quả xử lý được phép lưu trữ.

Lược đồ chi tiết thuộc tài liệu thiết kế hệ thống.

### 7.2. Ranh giới truy cập

Financial DB sử dụng định danh hoặc database role
chỉ có quyền đọc cần thiết cho runtime.

Application DB sử dụng định danh hoặc database role
có quyền đọc và ghi theo phạm vi cần thiết.

Không cho phép SQL do LLM sinh ra truy cập
Application DB.

Quyền khởi tạo và thay đổi lược đồ phải được
phân biệt với quyền xử lý truy vấn thông thường.

Không bổ sung dịch vụ lưu trữ trạng thái riêng
nếu PostgreSQL vẫn đáp ứng yêu cầu.

## 8. Truy vết và giám sát

### 8.1. Phân chia trách nhiệm

```mermaid
flowchart TD
    R[Phiên xử lý]

    R --> O[OpenTelemetry]
    R --> E[Bằng chứng xử lý]

    O --> M[Azure Monitor]
    M --> I[Application Insights]

    E --> P[(Application DB)]

    P --> V[View Trace]
    P --> EV[Evaluator được cấp quyền]
```

| Thành phần | Trách nhiệm |
|---|---|
| OpenTelemetry | Thu thập thông tin quan sát hoạt động |
| Azure Monitor | Giám sát và chẩn đoán kỹ thuật |
| Application Insights | Phân tích trace, lỗi và hiệu năng ứng dụng |
| Application DB | Lưu bằng chứng xử lý và nghiên cứu |
| View Trace | Hiển thị trực quan quá trình xử lý |

Thông tin giữa các nguồn được liên kết thông qua
Run ID, Trace ID hoặc các định danh tương quan phù hợp.

Không yêu cầu lưu trữ toàn bộ nội dung trace
trùng lặp trên nhiều hệ thống.

### 8.2. Bằng chứng nghiên cứu

Application DB là nguồn bằng chứng xử lý phục vụ
View Trace và tích hợp evaluator.

Không phụ thuộc hoàn toàn vào dữ liệu telemetry
của Azure Monitor để tính các chỉ số nghiên cứu.

Các bằng chứng cần thiết phải được ghi nhận đầy đủ,
không bị loại bỏ bởi telemetry sampling.

Yêu cầu nội dung truy vết được xác định tại
NFR-03 của Đặc tả yêu cầu phần mềm.

### 8.3. Token và chi phí

Ghi nhận số liệu sử dụng của từng lần gọi LLM
và embedding API khi dịch vụ cung cấp.

Chi phí ước tính được tính dựa trên:

- Mô hình.
- Số lượng token theo từng loại.
- Đơn giá tương ứng.
- Điều kiện tính phí áp dụng.

Phân biệt chi phí ước tính ở cấp độ phiên xử lý
với chi phí thực tế được Azure ghi nhận.

Không tự gán giá trị bằng không cho những số liệu
không xác định được.

### 8.4. Bảo vệ thông tin truy vết

Không ghi nhận:

- API keys.
- Access tokens.
- Authorization headers.
- Secrets.
- Thông tin riêng tư của evaluator không được phép chia sẻ.

Kiểm soát dữ liệu nghiệp vụ, prompt và kết quả truy vấn
được phép lưu trữ hoặc xuất sang Azure Monitor.

Giới hạn quyền xem trace theo đối tượng sử dụng.

Không xuất toàn bộ nội dung nhạy cảm sang dịch vụ
giám sát chỉ để phục vụ chẩn đoán.

## 9. Xác thực và quản lý secrets

### 9.1. Nguyên tắc

- Ưu tiên Microsoft Entra ID thay cho API keys.
- Sử dụng Managed Identity khi triển khai trên Azure.
- Sử dụng Azure Key Vault cho secrets cần thiết.
- Áp dụng nguyên tắc đặc quyền tối thiểu.
- Tách quyền thiết lập hạ tầng khỏi quyền runtime.
- Không lưu secrets trong repository hoặc tài liệu.
- Không xây dựng cơ chế quản lý secrets riêng.

### 9.2. Mô hình xác thực

```mermaid
flowchart TD
    subgraph Dev["Phát triển cục bộ"]
        A[Ứng dụng và công cụ phát triển]
        C[Azure CLI Credential]
        A --> C
    end

    subgraph Cloud["Triển khai Azure"]
        B[Azure Container Apps]
        M[Managed Identity]
        B --> M
    end

    C --> I[Microsoft Entra ID]
    M --> I

    I --> S[Dịch vụ hỗ trợ Entra ID]
    I --> K[Azure Key Vault]

    K -->|Secret được cấp quyền| G[Dịch vụ cần API key]
```

### 9.3. Phương thức xác thực dự kiến

| Dịch vụ | Phát triển cục bộ | Triển khai |
|---|---|---|
| Azure OpenAI | Azure CLI Credential | Managed Identity |
| Azure PostgreSQL | Microsoft Entra ID | Managed Identity |
| Azure AI Search | Entra ID hoặc API key | Managed Identity hoặc API key |
| Cosmos DB Gremlin | Secret từ Key Vault | Secret từ Key Vault |
| Azure Key Vault | Azure CLI Credential | Managed Identity |

Phương thức xác thực thực tế phải được xác minh
theo cấu hình, quyền truy cập và khả năng hỗ trợ
của từng dịch vụ.

Các API keys cần thiết phải được lấy và sử dụng
thông qua cơ chế được cấp quyền.

### 9.4. Hỗ trợ agent triển khai tự hành

Người quản lý dự án thực hiện hoặc phê duyệt các
thao tác thiết lập ban đầu liên quan đến:

- Tạo định danh và cấp quyền.
- Thiết lập Azure CLI authentication.
- Thiết lập Key Vault.
- Khởi tạo quyền truy cập cơ sở dữ liệu.
- Phê duyệt thao tác có ảnh hưởng đến chi phí,
  bảo mật hoặc phạm vi tài nguyên.

Sau khi thiết lập, agent được phép tự hành trong
phạm vi công việc và quyền đã được cấp.

```mermaid
flowchart TD
    O[Người quản lý dự án]
    O --> S[Thiết lập định danh và quyền]
    S --> V[Xác minh quyền cần thiết]
    V --> A[Agent thực hiện công việc]

    A --> D{Có đủ quyền?}
    D -->|Có| R[Tiếp tục triển khai]
    D -->|Không| B[Xác định blocker cụ thể]

    B --> T{Còn công việc độc lập?}
    T -->|Có| R
    T -->|Không| E[Yêu cầu hỗ trợ cần thiết]

    E --> O
```

Agent phải có khả năng sử dụng credentials hợp lệ
thông qua runtime mà không cần biết hoặc hiển thị
giá trị secrets trong cuộc trò chuyện.

Không cho phép agent:

- Tự ý mở rộng quyền.
- Vượt qua cơ chế kiểm soát truy cập.
- Sao chép secrets sang repository.
- In credentials hoặc access tokens.
- Tạo tài nguyên phát sinh chi phí ngoài phạm vi được duyệt.

Khi gặp blocker, agent phải xác định rõ thao tác
bị chặn, nguyên nhân và quyền còn thiếu.

Không dừng toàn bộ công việc nếu vẫn còn các
nhiệm vụ độc lập có thể thực hiện an toàn.

Thiết lập quyền, quy trình sử dụng credentials và
ranh giới truy cập của evaluator sẽ được hoàn thiện
tại giai đoạn chuẩn bị triển khai.

## 10. Môi trường phát triển và triển khai

### 10.1. Môi trường phát triển

Ứng dụng chạy cục bộ và kết nối đến các dịch vụ
được quản lý trên Azure.

```mermaid
flowchart LR
    subgraph Local["Máy phát triển"]
        A[Development Agents]
        P[Ứng dụng NL2Data]
        A --> P
    end

    subgraph Azure["Microsoft Azure"]
        L[Azure OpenAI]
        S[Azure AI Search]
        G[Cosmos DB Gremlin]
        D[(Azure PostgreSQL)]
        K[Azure Key Vault]
    end

    P --> L
    P --> S
    P --> G
    P --> D
    P --> K
```

Không yêu cầu triển khai container mới trên Azure
sau mỗi lần thay đổi mã nguồn.

### 10.2. Môi trường triển khai

```mermaid
flowchart LR
    C[Mã nguồn] --> D[Docker Image]
    D --> R[Azure Container Registry]
    R --> A[Azure Container Apps]

    A --> L[Azure OpenAI]
    A --> S[Azure AI Search]
    A --> G[Cosmos DB Gremlin]
    A --> P[(Azure PostgreSQL)]
    A --> K[Azure Key Vault]
    A -. Telemetry .-> M[Azure Monitor]
```

Sử dụng cùng codebase và cùng công nghệ tích hợp
giữa môi trường phát triển và triển khai.

Cho phép khác biệt về cấu hình xác thực, kết nối
và giới hạn tài nguyên theo môi trường.

### 10.3. Kiểm chứng triển khai

Thực hiện kiểm chứng triển khai Azure tại các mốc
phù hợp trong quá trình phát triển.

Vấn đề kết nối mạng giữa Azure Container Apps
và Azure PostgreSQL cần được giải quyết trước khi
công nhận triển khai Azure hoàn chỉnh.

Không mặc định cấp phát NAT Gateway hoặc hạ tầng
mạng bổ sung khi chưa đánh giá chi phí và nhu cầu.

Phương án trình diễn dự phòng tuân thủ
Đặc tả yêu cầu phần mềm.

## 11. Công nghệ đánh giá và kiểm thử

Công cụ hỗ trợ đã được chấp nhận theo TSD-07; phiên bản cụ thể được kiểm chứng và pin khi thiết lập.

Evaluator sử dụng Python để thực hiện:

- Gửi yêu cầu đến engine.
- Xử lý protocol làm rõ.
- Thu thập kết quả và bằng chứng.
- Chấm các chỉ số nghiên cứu.
- Xuất dữ liệu phục vụ phân tích.

```mermaid
flowchart LR
    subgraph EV["Môi trường đánh giá độc lập"]
        B[Benchmark]
        R[Evaluation Runner]
        S[Scoring]
        G[Ground Truth và Oracle]
        O[Kết quả đánh giá]

        B --> R
        R --> S
        G --> S
        S --> O
    end

    subgraph App["Ứng dụng NL2Data"]
        API[HTTP API]
        E[Baseline hoặc Proposed]
        API --> E
    end

    R -->|Câu hỏi và thông tin làm rõ được phép| API
    API -->|Kết quả và bằng chứng được phép| R
```

Không cung cấp ground truth, oracle hoặc gợi ý
chấm điểm riêng cho engines.

Ưu tiên tái sử dụng các tài sản đánh giá đã nghiệm thu
khi đáp ứng yêu cầu của đặc tả đánh giá mới.

Không xây dựng framework quản lý thực nghiệm
phức tạp nếu không cần thiết.

## 12. Kiểm soát chi phí

Ngân sách Azure tối đa của dự án là 100 USD.

Các nguyên tắc kiểm soát chi phí:

- Ưu tiên các gói dịch vụ miễn phí hoặc chi phí thấp
  nếu đáp ứng yêu cầu.
- Theo dõi token usage và chi phí ước tính theo run.
- Theo dõi chi phí thực tế bằng Azure Cost Management.
- Giới hạn dữ liệu telemetry được xuất sang Azure Monitor.
- Kiểm soát số lần gọi LLM và tài nguyên thực thi.
- Kiểm kê các tài nguyên đang phát sinh chi phí.
- Không cấp phát hạ tầng bổ sung khi chưa có căn cứ.
- Bảo đảm đủ nguồn lực cho formal evaluation.

Thiết lập cảnh báo ngân sách nếu dịch vụ và loại
subscription hỗ trợ.

Cảnh báo ngân sách không được xem là cơ chế
tự động ngăn phát sinh chi phí.

Cấu hình tài nguyên, phân bổ ngân sách và quyền
tạo tài nguyên sẽ được hoàn thiện trước triển khai.

## 13. Rủi ro công nghệ

| ID | Rủi ro | Hướng xử lý |
|---|---|---|
| TR-01 | API của Microsoft Agent Framework tiếp tục thay đổi | Ưu tiên API ổn định, cố định phiên bản và kiểm thử tích hợp |
| TR-02 | Gremlin Python đã kiểm chứng nhưng khác phiên bản Microsoft khuyến nghị | Cố định phiên bản đã kiểm chứng và kiểm thử traversal thực tế |
| TR-03 | Kết nối từ Container Apps đến PostgreSQL chưa ổn định | Xử lý tại mốc kiểm chứng triển khai, đánh giá chi phí trước khi bổ sung hạ tầng |
| TR-04 | Azure Monitor có thể phát sinh chi phí telemetry | Giới hạn nội dung, dung lượng và chính sách thu thập |
| TR-05 | GPT-4.1 mini chưa được kiểm chứng trên Financial | Sử dụng development evaluation trước khi chốt mô hình |
| TR-06 | Chi phí Azure phụ thuộc tài nguyên và mức sử dụng | Theo dõi chi phí, kiểm soát quota và phê duyệt tài nguyên |

### 13.1. Microsoft Agent Framework

Azure Experiment đã kiểm chứng khả năng tích hợp
Microsoft Agent Framework.

Một số API workflow đã sử dụng trong experiment
có tính chất thử nghiệm.

Thiết kế mới phải ưu tiên API ổn định nếu đáp ứng
được yêu cầu kiến trúc.

Không đưa API thử nghiệm vào implementation chỉ
vì đã xuất hiện trong mã nguồn experiment.

### 13.2. Cosmos DB Gremlin

Azure Experiment đã thực thi thành công truy vấn
Cosmos DB Gremlin với Gremlin Python 3.8.2
và GraphSON V2.

Đây là bằng chứng tương thích thực nghiệm trong
môi trường đã kiểm chứng, không phải bảo đảm
hỗ trợ chính thức của Microsoft.

Cần xác minh phiên bản driver và các thao tác
graph thực tế trước khi cố định implementation.

### 13.3. Phạm vi kiểm chứng

Không mặc nhiên coi toàn bộ technology stack
đã được kiểm chứng end-to-end trên Financial.

Các công nghệ mới được bổ sung, bao gồm giao diện,
lưu trữ ứng dụng, telemetry và Key Vault, cần được
kiểm chứng khi triển khai thành phần tương ứng.

Không tổ chức thêm một giai đoạn thử nghiệm công nghệ
độc lập nếu chưa xuất hiện blocker đáng kể.

## 14. Các quyết định công nghệ

| ID | Quyết định | Trạng thái |
|---|---|---|
| TSD-01 | GPT-4.1 mini và text-embedding-3-small cho phát triển ban đầu | Đã thống nhất |
| TSD-02 | FastAPI, Jinja2, HTMX và Bootstrap 5 | Đã thống nhất |
| TSD-03 | Một PostgreSQL server, hai database logic; Psycopg, SQLAlchemy và Alembic | Đã thống nhất |
| TSD-04 | OpenTelemetry, Azure Monitor và PostgreSQL cho bằng chứng xử lý | Đã thống nhất |
| TSD-05 | Entra ID, Managed Identity, Azure Identity SDK và Key Vault | Đã thống nhất |
| TSD-06 | Phát triển cục bộ kết nối Azure-managed services, triển khai container theo mốc | Đã thống nhất |
| TSD-07 | Python 3.13, Pydantic, HTTPX, pytest và Ruff | Đã thống nhất |

## 15. Các nội dung chưa quyết định

Những nội dung sau được chuyển sang giai đoạn phù hợp:

| Nội dung | Giai đoạn |
|---|---|
| Kiến trúc chi tiết của hai engines | P3 |
| Vai trò và trách nhiệm của từng AI Agent | P3 |
| Phương pháp tìm điểm khởi đầu cho Graph Retrieval | P3 |
| Graph schema và phương pháp traversal | P3 |
| Lược đồ Application DB | P3 |
| Cấu trúc trace và cơ chế lưu bằng chứng | P3 |
| Phân bổ ngân sách Azure | P4 |
| Cấu hình tài nguyên Azure cụ thể | P4 |
| Quyền truy cập và credential management cho agents | P4 |
| Tổ chức agent teams và evaluator độc lập | P4 |
| Phiên bản dependencies cụ thể | P4/P5 |
| Mô hình thực nghiệm chính thức | Trước P6 |
| Mô hình Evaluator LLM Judge | Trước khi sử dụng để chấm điểm |
| Giải pháp kết nối mạng khi triển khai Azure | Mốc kiểm chứng deployment |

Không xem các nội dung chưa quyết định trên là
rào cản đối với việc bắt đầu thiết kế hệ thống.

Chỉ giải quyết chúng tại thời điểm cần thiết,
dựa trên yêu cầu và bằng chứng thực tế.