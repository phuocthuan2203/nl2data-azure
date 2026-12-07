# Thiết kế hệ thống — NL2Data

- Phiên bản: 1.0 (thiết kế I1)
- Ngày: 07/12/2026
- Phạm vi: I1 — implementation mới trên Microsoft Azure
- Trạng thái: P3.1–P3.5 đã thống nhất; P3.6 đã rà soát nội bộ, đối chiếu tài liệu hiện hành tại repository trước khi triển khai

## 1. Mục đích và nguyên tắc

Tài liệu chuyển các yêu cầu đã thống nhất thành thiết kế đủ để triển khai Baseline và Proposed, phục vụ nghiên cứu, tương tác và đánh giá end-to-end. Không thay thế SRS hoặc đặc tả đánh giá.

Tài liệu liên quan: [SRS](00-srs.md), [Đặc tả đánh giá](00-evaluation.md), [Đặc tả công nghệ](00-tech-stack.md), [Bài học triển khai](transition/implementation-lessons.md), [Kiểm kê tài sản](transition/asset-inventory.md).

- Ưu tiên thông luồng end-to-end sớm; hoàn thiện từng năng lực dựa trên kiểm thử thực tế.
- Dùng chung hạ tầng và dữ liệu, tách biệt logic tạo nên khác biệt nghiên cứu.
- Không cố tình làm yếu Baseline. Không yêu cầu Proposed phải thắng.
- Tách năng lực hệ thống khỏi cấu hình thực nghiệm; không xây dựng framework riêng không cần thiết.
- Tài liệu bằng tiếng Việt; mã nguồn, định danh, comments, docstrings, commit messages và prompt thực thi bằng tiếng Anh. Benchmark, câu hỏi làm rõ và câu trả lời cho người dùng bằng tiếng Anh rõ ràng, dễ hiểu. Business knowledge, UI và thông báo lỗi hướng người dùng thống nhất tiếng Anh; không triển khai đa ngôn ngữ trong I1.
- Các quyết định phạm vi, phương pháp nghiên cứu, kiến trúc có ảnh hưởng lớn, bảo mật, quyền và ngân sách cần chủ dự án thống nhất. Tham số thông thường và chi tiết triển khai được giao cho agent lựa chọn, kiểm thử và điều chỉnh trên development set; không tinh chỉnh bằng formal set.
- Các sơ đồ trong tài liệu là thiết kế, không phải bằng chứng implementation đã hoạt động.

## 2. P3.1 — Kiến trúc tổng thể

### 2.1. AD-01 — Modular Monolith

Một ứng dụng FastAPI, một đơn vị triển khai, nhiều module có trách nhiệm rõ ràng. Các AI Agent không phải microservice độc lập. Evaluator nằm ngoài ứng dụng và độc lập với runtime.

```mermaid
flowchart TB
    U[Người dùng]
    EV[Evaluator độc lập]
    subgraph APP[Ứng dụng NL2Data]
        UI[Web UI]
        API[HTTP API]
        AS[Application Service]
        RM[Run Manager]
        B[Baseline Engine]
        P[Proposed Engine]
        subgraph F[Nền tảng dùng chung]
            L[LLM Integration]
            K[Knowledge Access]
            S[SQL Executor]
            T[Trace and Usage]
            D[Persistence]
            C[Configuration]
        end
        UI --> API --> AS --> RM
        RM --> B
        RM --> P
        B --> F
        P --> F
        RM --> D
    end
    U --> UI
    EV <--> API
    L --> OAI[Azure OpenAI]
    K --> AIS[Azure AI Search]
    K --> G[Cosmos DB Gremlin]
    S --> FD[(Financial DB)]
    D --> AD[(Application DB)]
    T --> AD
    T -.-> AM[Azure Monitor]
    F -.-> KV[Azure Key Vault]
```

### 2.2. AD-02 — Phân tầng thực dụng

```mermaid
flowchart TD
    P[Presentation] --> A[Application]
    A --> E[Engine]
    A --> I[Infrastructure]
    E --> I
```

| Tầng | Trách nhiệm |
|---|---|
| Presentation | HTTP API, giao diện tương tác và xem trace |
| Application | Vòng đời run, lựa chọn engine, điều phối yêu cầu |
| Engine | Phương pháp truy xuất, suy luận và xử lý riêng của mỗi engine |
| Infrastructure | Tích hợp Azure, lưu trữ, thực thi SQL, telemetry |

Không đặt logic nghiệp vụ trong HTTP route. Chỉ tạo interface tại ranh giới cần thiết, không áp dụng máy móc Clean Architecture/DDD hoặc tạo abstraction cho mọi class.

### 2.3. AD-03 — Chia sẻ năng lực và quản lý phiên bản prompt

| Dùng chung | Riêng từng engine |
|---|---|
| LLM/embedding integration, cấu hình, run/context, persistence | Prompt và chiến lược suy luận |
| Canonical knowledge và lược đồ cấu trúc đầy đủ | Biểu diễn và phương pháp retrieval |
| SQL Executor, kiểm tra an toàn | Điều phối nội bộ |
| Trace, usage, trình bày kết quả xác định | Graph traversal, kiểm chứng ngữ nghĩa độc lập và hiệu chỉnh chỉ thuộc Proposed |

Prompt lưu thành file trong repository, có định danh ổn định và SHA-256 của nội dung template. Git lưu lịch sử thay đổi; mỗi lần gọi LLM ghi prompt ID, hash, phiên bản implementation, model/configuration, ngữ cảnh/prompt thực tế trong phạm vi cho phép, output, usage và latency. Không xây Prompt Management Service hoặc lưu bản sao thủ công cho từng phiên bản.

```mermaid
flowchart LR
    P[Prompt file] --> H[SHA-256]
    P --> R[Render context]
    R --> L[LLM invocation]
    H --> T[Run trace]
    L --> T
    G[Git revision] --> T
```

Cần phân biệt prompt template hash với nội dung request sau khi render. Ghi nhận đúng phiên bản thực tế được dùng; không tuyên bố Git commit đại diện cho thay đổi chưa commit. Không kết luận thay đổi điểm số do prompt riêng lẻ nếu các yếu tố khác đồng thời thay đổi.

### 2.4. AD-04 — Hợp đồng chung giữa Application và Engine

Hai engine cung cấp `start(context)` và `resume(context)` ở mức hợp đồng khái niệm. Application không cần biết số lượng agent, chiến lược retrieval hoặc luồng hiệu chỉnh. Engine trả về hành vi, trạng thái, phản hồi, tham chiếu kết quả và lỗi nếu có; bằng chứng chi tiết lưu riêng. Hợp đồng Python cụ thể được hiện thực khi triển khai.

### 2.5. AD-05 — Thực thi độc lập và đồng thời

- Run được tạo và lưu trước khi trả Run ID cho client. Việc thực thi không phụ thuộc thời gian sống của HTTP request.
- Dùng FastAPI, asyncio, hàng đợi có giới hạn và semaphore trong tiến trình. Một application replica, một worker process cho I1. Không triển khai Celery/Redis/message broker/WebSocket.
- Mục tiêu kiểm thử: năm run thực thi đồng thời; `max_concurrent_runs=5` mặc định. Run chờ clarification không chiếm slot. UI dùng HTMX polling.
- Evaluation mặc định tuần tự (`evaluation_concurrency=1`); nếu cần chạy đồng thời thì áp dụng nhất quán và cố định trước formal experiment.
- Dùng I/O bất đồng bộ hoặc cô lập thao tác blocking; quản lý connection pool, retry và timeout có giới hạn. Không để context/trace/kết quả lẫn giữa các run.
- Không tự động phục hồi chính xác từng bước suy luận sau khi tiến trình dừng. Chính sách restart tại FD-05.

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant API as HTTP API
    participant RM as Run Manager
    participant DB as Application DB
    participant E as Engine
    U->>API: Gửi câu hỏi
    API->>RM: Tạo run
    RM->>DB: Lưu run và cấu hình
    RM-->>API: Run ID
    API-->>U: Run ID
    RM->>E: Thực thi khi có slot
    loop Trong khi xử lý
        E->>DB: Ghi trace và bằng chứng
        U->>API: Poll trạng thái
        API->>DB: Đọc trạng thái
        API-->>U: Cập nhật
    end
    E-->>RM: EngineResult
    RM->>DB: Lưu trạng thái và phản hồi
    U->>API: Lấy kết quả
    API-->>U: Phản hồi
```

Khả năng năm run đồng thời là mục tiêu cần chứng minh bằng integration test với tài nguyên thực tế, không phải năng lực đã được xác nhận.

### 2.6. AD-06 — Evaluator độc lập

```mermaid
flowchart LR
    subgraph EV[Evaluator độc lập]
        B[Benchmark] --> R[Runner]
        R --> J[Scoring và LLM Judge]
        G[Ground truth và typed oracle] --> J
        J --> M[Năm chỉ số]
    end
    subgraph APP[NL2Data]
        A[HTTP API] --> E[Engine]
        E --> T[Run evidence]
    end
    R -->|Câu hỏi và thông tin làm rõ được phép| A
    A -->|Phản hồi và evidence được cấp quyền| R
```

Evaluator sử dụng cùng luồng xử lý end-to-end qua HTTP API, không gọi tắt hàm sinh SQL. Ground truth, oracle, frozen replies chưa được phép cung cấp và bằng chứng chấm riêng không được đưa vào runtime. Evaluator là CLI tự động do owner khởi chạy, theo [đặc tả đánh giá](00-evaluation.md#công-cụ-evaluator-và-tiếp-tục-phiên). Session, context, storage và quyền phải cách ly thực tế; có thể dùng lại tài khoản Codex nếu không lộ context và credentials riêng sang engineering. Không coi thư mục hoặc prompt riêng là đủ cách ly.

### 2.7. Xác thực và quyền sở hữu

| Development | Production |
|---|---|
| Không bắt buộc đăng nhập, chỉ trong môi trường tin cậy không công khai | Bắt buộc xác thực |
| Owner phát triển mặc định | Owner lấy từ danh tính đã xác thực, không tin owner do client tự khai |
| Kiểm thử thuận tiện | Backend kiểm tra quyền đọc run, kết quả, trace và tiếp tục clarification |

Mỗi run có `owner_id` ngay từ đầu. Người dùng thông thường chỉ truy cập run và dữ liệu kết quả của mình; quyền quản trị và evaluator cấp riêng. Không xây hệ thống tài khoản doanh nghiệp. Ưu tiên xác thực tích hợp Azure Container Apps với Entra ID; xác minh tại mốc deployment. Chính sách sở hữu run không thay thế quyền truy cập dữ liệu nghiệp vụ hoặc kiểm soát gửi dữ liệu đến LLM.

## 3. P3.2 — Nền tảng dùng chung

```mermaid
flowchart TB
    RM[Run Manager] --> RC[RunContext]
    RM --> EP[ExecutionProfile]
    RM --> B[Baseline]
    RM --> P[Proposed]
    B --> L[LLM Integration]
    P --> L
    B --> S[SQL Executor]
    P --> S
    L --> PM[Prompt Registry]
    L --> U[Usage Tracker]
    L --> T[Trace Recorder]
    S --> T
    B --> T
    P --> T
    RM --> T
    RM --> D[Persistence]
    U --> D
    T --> D
    D --> AD[(Application DB)]
    S --> FD[(Financial DB)]
    L --> AI[Azure OpenAI]
    T -.-> AM[Azure Monitor]
```

Chín nhóm trách nhiệm không bắt buộc tương ứng chín package/service. Foundation không trở thành tầng kiểm duyệt ngữ nghĩa hoặc contract cồng kềnh.

### 3.1. FD-01 — Run

Một run đại diện cho một yêu cầu nghiệp vụ hoàn chỉnh, gồm toàn bộ clarification và hoạt động nội bộ. `run_id`, `owner_id`, `engine`, `target_database`, `original_question`, `execution_profile`/snapshot, `status`, `initial_action`, `terminal_action`, `outcome_reason`, `created_at`, `completed_at` là thông tin chính. Câu hỏi gốc, engine, database đích không bị thay đổi giữa chừng.

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Processing: Có slot
    Processing --> Waiting: Clarify
    Waiting --> Queued: Nhận reply
    Processing --> Completed: Answer hoặc Refuse
    Processing --> Failed: Lỗi kỹ thuật hoặc thất bại xử lý
    Queued --> Failed: Không thể thực thi
    Completed --> [*]
    Failed --> [*]
```

| Trạng thái | Ý nghĩa |
|---|---|
| QUEUED | Chờ tài nguyên |
| PROCESSING | Đang xử lý |
| WAITING | Chờ thông tin bổ sung |
| COMPLETED | Kết thúc bằng Answer hoặc Refuse |
| FAILED | Lỗi kỹ thuật hoặc thất bại xử lý không tạo được kết quả nghiệp vụ hợp lệ |

`Answer`, `Clarify`, `Refuse` là hành vi, không phải trạng thái. Hành vi đầu tiên được ghi riêng, không bị ghi đè bởi hành vi cuối. Clarify không kết thúc run. Lỗi kỹ thuật hoặc thất bại suy luận không giả dạng refusal. FAILED có `outcome_reason` và thông báo lỗi; `terminal_action` để null nếu không có hành vi nghiệp vụ hợp lệ được chuyển giao. Bảo toàn initial_action đã thực sự xảy ra theo đặc tả đánh giá, không suy ra từ thông báo lỗi. Các bước retrieval/generation/validation/correction nằm trong trace, không tạo thêm trạng thái run tương ứng.

### 3.2. FD-02 — RunContext

| Nhóm | Nội dung |
|---|---|
| Original request | Câu hỏi gốc bất biến |
| Interaction history | Câu hỏi làm rõ, reply và yêu cầu đã xác nhận |
| Execution context | Engine, target, snapshot cấu hình và định danh run |
| Engine state | Trạng thái riêng cần lưu/khôi phục để tiếp tục |

```mermaid
flowchart TD
    Q[Câu hỏi gốc] --> C[RunContext]
    H[Lịch sử tương tác] --> C
    E[Cấu hình thực thi] --> C
    S[Trạng thái engine] --> C
    C --> B[Baseline]
    C --> P[Proposed]
```

Biểu diễn ý định đã chuẩn hóa chỉ hỗ trợ suy luận, không thay thế câu hỏi gốc. Reply mới bổ sung thông tin chứ không xóa yêu cầu đã có. Cùng một run phải tiếp tục được sau clarification. Proposed cần ExecutionBoard có cấu trúc để các agent cộng tác; thiết kế tại mục 5.4, không đưa mọi intermediate artifact vào RunContext chung.

### 3.3. FD-03 — EngineResult và kết quả truy vấn

```mermaid
classDiagram
    class EngineResult {
        run_id
        status
        action
        response
        result_reference
        outcome_reason
        error
    }
    class ResponseContent {
        message
        table
    }
    class QueryResult {
        columns
        rows
        row_count
        is_complete
    }
    class ErrorInfo {
        code
        message
        stage
    }
    EngineResult --> ResponseContent
    EngineResult --> QueryResult : references
    EngineResult --> ErrorInfo
```

- `EngineResult`: kết quả bước tương tác, action có thể không có khi FAILED; `outcome_reason` phân biệt lỗi kỹ thuật, lỗi SQL không thể xử lý, giới hạn tài nguyên và thất bại suy luận. `result_reference` trên đường Answer chỉ trỏ đến kết quả được chọn để chuyển giao; candidate thất bại vẫn có evidence riêng.
- `QueryResult`: kết quả thực thi đầy đủ có kiểu dữ liệu, phục vụ EX.
- `ResponseContent`: nội dung thực sự được cung cấp cho người dùng, phục vụ FAA.

Preview/phân trang không thay thế kết quả truy vấn đầy đủ. Người dùng phải có cách truy cập đầy đủ kết quả được phép khi câu hỏi yêu cầu. Khi giới hạn tài nguyên khiến kết quả không đầy đủ, ghi rõ trạng thái, không coi preview là oracle hoặc kết quả thành công đầy đủ. Không để việc thiếu preview hoặc lỗi diễn giải ngăn chuyển giao kết quả hợp lệ một cách vô lý.

### 3.4. FD-04 — ExecutionProfile

Dùng cấu hình có kiểu (Pydantic), YAML và biến môi trường khi phù hợp. Ba nhóm: application configuration (môi trường, auth, concurrency), execution profile (model, quota, timeout), infrastructure configuration (endpoint, database, secret references). Không tạo dynamic configuration service.

| Tham số | Interactive | Evaluation |
|---|---|---|
| max_clarification_turns | 3 | 1 |
| max_correction_attempts (Proposed) | 2 | 2 |
| model | GPT-4.1 mini ban đầu | GPT-4.1 mini ban đầu |
| sql_timeout / processing_timeout | Có giới hạn | Có giới hạn |

Lưu snapshot cấu hình có hiệu lực theo run, không chứa secret values. Không áp dụng ngầm cấu hình mới lên run đang chạy hoặc đang chờ clarification. Mô hình và điều kiện formal được cố định theo đặc tả đánh giá.

### 3.5. FD-05 — Run Manager

Quản lý tạo run, chọn engine, enqueue, giới hạn concurrency, start/resume, lưu trạng thái, xử lý lỗi cấp run. Không điều phối từng agent, không phán quyết ngữ nghĩa. Run Manager khác Orchestrator của Proposed.

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant API as HTTP API
    participant RM as Run Manager
    participant DB as Application DB
    participant E as Engine
    U->>API: Gửi câu hỏi
    API->>RM: Tạo run
    RM->>DB: Lưu run và snapshot
    RM-->>API: Run ID
    API-->>U: Run ID
    RM->>E: start(context)
    E->>DB: Ghi evidence
    E-->>RM: Clarify
    RM->>DB: Lưu reply request và Waiting
    U->>API: Poll
    API-->>U: Câu hỏi làm rõ
    U->>API: Gửi reply
    API->>RM: Tiếp tục run
    RM->>DB: Kiểm tra owner và trạng thái, lưu reply
    RM->>E: resume(context) khi có slot
    E-->>RM: Answer
    RM->>DB: Lưu kết quả cuối
    U->>API: Poll
    API-->>U: Câu trả lời
```

Tiếp nhận reply và chuyển trạng thái phải nguyên tử để ngăn thực thi trùng lặp. Kiểm tra quyền tại backend. Giải phóng slot khi Waiting hoặc kết thúc. Hàng đợi hữu hạn, không tiếp nhận vô hạn khi quá tải.

| Trạng thái khi restart | Chính sách |
|---|---|
| QUEUED | Có thể enqueue lại sau khi kiểm tra trạng thái bền vững và khả năng tiếp tục |
| PROCESSING | Đánh dấu FAILED do gián đoạn, không âm thầm chạy lại |
| WAITING | Bảo toàn context/state để tiếp tục |
| COMPLETED / FAILED | Không đổi |

Không cam kết checkpoint chính xác từng bước suy luận. Người dùng có thể tạo run mới nếu run trước thất bại.

### 3.6. FD-06 — Shared SQL Executor

```mermaid
flowchart TD
    S[Generated SQL] --> G{Safety check}
    G -->|Không được phép| R[Safety rejected]
    G -->|Được phép| E[Read-only execution]
    E --> D[(Financial DB)]
    D -->|Thành công| Q[Typed query result]
    D -->|Lỗi| F[Execution error]
    R --> T[Trace]
    Q --> T
    F --> T
```

| Lớp bảo vệ | Trách nhiệm |
|---|---|
| Database role | Chỉ đọc dữ liệu được phép, tách quyền setup và runtime |
| SQL safety check | Kiểm tra cấu trúc SQL thuộc phạm vi cho phép; pglast là ứng viên chưa kiểm chứng |
| Read-only transaction | Bảo vệ bổ sung |
| Execution limits | Timeout, giới hạn tài nguyên, kết quả |
| Target binding | Chỉ truy vấn Financial DB đã gắn với run, không truy cập Application DB |

Không chỉ dùng Regex; parser không phải ranh giới bảo mật duy nhất. Không đưa kiểm chứng ngữ nghĩa vào Executor. Proposed Validator chịu trách nhiệm ngữ nghĩa; evaluator độc lập đánh giá ground truth. Kết quả gồm `SUCCESS`, `SAFETY_REJECTED`, `EXECUTION_ERROR`, `TIMEOUT`, `RESOURCE_LIMIT`; bảo toàn native typed result và thông tin lỗi. Không cắt dữ liệu âm thầm.

### 3.7. FD-07 — LLM Integration và Prompt Registry

Tích hợp Azure OpenAI dùng chung: xác thực, model/configuration, invocation, structured output khi cần, retry/timeout hữu hạn, trace và usage. Tận dụng client/middleware của Microsoft Agent Framework khi phù hợp, không xây lại SDK. Embedding integration cũng ghi usage. Không cho mỗi agent tự thiết lập chính sách gọi model riêng thiếu kiểm soát.

Prompt Registry chỉ là thành phần đọc/định danh prompt từ file (ví dụ `prompts/baseline/`, `prompts/proposed/`, `prompts/shared/`), áp dụng quy tắc AD-03. Prompt riêng cho Interpreter, SQL Planner và Validator theo PD-01; tên file/ID cụ thể giao implementation. Ghi bằng chứng request thực tế, loại bỏ thông tin nhạy cảm; không yêu cầu suy luận nội bộ mà API không cung cấp.

### 3.8. FD-08 — Trace Recorder và Usage Tracker

```mermaid
flowchart TD
    R[Run] --> A[Span: Retrieval]
    R --> B[Span: SQL generation]
    R --> C[Span: SQL execution]
    B --> L[Span: LLM invocation]
    A --> E1[Event: Knowledge retrieved]
    L --> E2[Event: Usage reported]
    C --> E3[Event: Query executed]
```

Trace phân cấp Run–Span–Event; Span có `span_id`, `run_id`, `parent_span_id`, operation/component, thời điểm bắt đầu/kết thúc, trạng thái, input/output được phép, error. Event ghi sự kiện trong hoạt động. Lưu khi bắt đầu và cập nhật trong quá trình thực thi, không chờ run hoàn thành. Payload lớn lưu riêng và tham chiếu khi phù hợp.

Thông tin tối thiểu theo NFR-03: câu hỏi gốc, interactions, phiên bản code/config/data/knowledge, retrieval query, knowledge IDs/scores/graph relationships, prompt thực tế được phép lưu, SQL ứng viên và SQL cuối, typed result, validation/feedback/correction, phản hồi đã chuyển giao, lỗi và giai đoạn thất bại.

Usage ghi theo từng invocation thực tế (kể cả retry phát sinh usage): run/span, model/deployment, request ID nếu có, input/output/cached tokens và loại token khác nếu có, duration, status/error, estimated cost, pricing version. Tương quan telemetry SDK/framework tránh đếm trùng. Giá trị chưa biết không gán 0; tổng hợp phải thể hiện phần chưa xác định. Chi phí ước tính không phải hóa đơn thực tế Azure.

```mermaid
flowchart TD
    E[Engine operations] --> T[Trace Recorder]
    T --> P[Bằng chứng nghiên cứu]
    T --> O[OpenTelemetry]
    P --> D[(Application DB)]
    O --> M[Azure Monitor / Application Insights]
    D --> UI[View Trace]
    D --> EV[Evaluator được cấp quyền]
```

Application DB là nguồn evidence bền vững, không chịu sampling của Azure Monitor. Azure Monitor phục vụ chẩn đoán kỹ thuật; không sao chép toàn bộ payload. Lỗi xuất telemetry không nhất thiết dừng run, nhưng lỗi lưu bằng chứng/trạng thái bắt buộc phải được ghi nhận rõ, không tuyên bố evidence đầy đủ. View Trace hiển thị cây/timeline, latency, trạng thái, usage, chi phí, lỗi theo Run ID. Quyền xem tại backend; không log keys, tokens, authorization headers, secrets, oracle hoặc tài sản evaluator riêng. Prompt/dữ liệu nghiệp vụ chỉ lưu/xuất trong phạm vi được phép.

### 3.9. FD-09 — Application Persistence

Một Azure PostgreSQL server, hai database logic tách quyền. Financial chỉ đọc trong runtime truy vấn; Application DB đọc/ghi trong phạm vi được cấp. Psycopg 3 cho SQL nghiệp vụ, SQLAlchemy 2/Alembic cho dữ liệu ứng dụng.

```mermaid
erDiagram
    RUNS ||--o{ MESSAGES : contains
    RUNS ||--o{ TRACE_SPANS : records
    RUNS ||--o{ QUERY_RESULTS : produces
    RUNS ||--o{ LLM_USAGE : consumes
    TRACE_SPANS o|--o{ TRACE_SPANS : parent_of
    TRACE_SPANS o|--o{ QUERY_RESULTS : references
    TRACE_SPANS o|--o{ LLM_USAGE : records
    RUNS {
        uuid run_id PK
        string owner_id
        string engine
        string target_database
        string status
        string initial_action
        string terminal_action
        string outcome_reason
        text original_question
        jsonb execution_config
        jsonb engine_state
        datetime created_at
        datetime completed_at
    }
    MESSAGES {
        uuid message_id PK
        uuid run_id FK
        string role
        string action
        jsonb content
        datetime created_at
    }
    TRACE_SPANS {
        uuid span_id PK
        uuid run_id FK
        uuid parent_span_id FK
        string operation
        string status
        jsonb attributes
        jsonb events
        datetime started_at
        datetime ended_at
    }
    QUERY_RESULTS {
        uuid result_id PK
        uuid run_id FK
        uuid span_id FK
        text sql
        string status
        jsonb typed_result
        int row_count
        boolean is_complete
    }
    LLM_USAGE {
        uuid usage_id PK
        uuid run_id FK
        uuid span_id FK
        string model
        int input_tokens
        int output_tokens
        decimal estimated_cost
        string pricing_version
    }
```

Đây là ERD khái niệm, không phải DDL cuối. Các trường có thể null như terminal_action, parent_span_id và token/chi phí chưa biết cần được mô hình hóa phù hợp; LLM_USAGE lưu cả embedding invocation. Các trường usage/trace chi tiết tuân thủ FD-08; liên kết cần bảo đảm không tham chiếu chéo run. Dùng cột quan hệ cho định danh/trạng thái/thời gian và JSONB cho cấu hình, engine state, trace attributes/events, payload thay đổi. Typed result phải có quy ước bảo toàn kiểu (Decimal, Date, Timestamp, NULL, cấu trúc, trùng lặp, thứ tự khi áp dụng); JSONB tự nó không đủ bảo toàn mọi kiểu PostgreSQL. Không stringify toàn bộ giá trị để chấm EX.

Chưa cần bảng users/roles, prompt_versions, agent_executions, correction_attempts hoặc bảng benchmark/scoring trong runtime. Chỉ bổ sung khi có nhu cầu thực tế; tài sản đánh giá thuộc evaluator độc lập.

### 3.10. Kiểm chứng Foundation

Ưu tiên luồng thật đơn giản trước, không đợi mọi abstraction hoàn thiện:

```mermaid
flowchart LR
    Q[Question] --> L[LLM] --> S[SQL] --> E[Executor] --> D[(Financial DB)] --> R[Typed result] --> A[Final answer]
    L --> T[Trace]
    E --> T
    A --> T
```

| ID | Kiểm thử | Điều kiện đạt |
|---|---|---|
| FT-01 | Khởi tạo run | ID, owner, config và trace ban đầu được lưu |
| FT-02 | SQL hợp lệ | Kết quả đầy đủ có kiểu |
| FT-03 | SQL không được phép | Bị chặn ở ranh giới an toàn |
| FT-04 | Clarification nhiều lượt | Bảo toàn câu hỏi gốc và yêu cầu đã xác nhận |
| FT-05 | LLM invocation | Response, prompt version, usage, trace |
| FT-06 | Technical failure | Xác định hoạt động và lỗi |
| FT-07 | Concurrent runs | Năm run độc lập, không lẫn context/trace/kết quả, không mất hoặc chạy trùng; clarification không giữ slot, giới hạn được tôn trọng |
| FT-08 | Restart | Nhận biết run gián đoạn; bảo toàn run Waiting |
| FT-09 | Access isolation | Người dùng production không truy cập run của người khác |
| FT-10 | Trace completeness | Truy xuất evidence bắt buộc theo Run ID |

FT-09 kiểm chứng khi thiết lập xác thực production. Foundation có thể được hoàn thiện tăng dần cùng Baseline; không cần một dự án con riêng.

## 4. P3.3 — Baseline Engine

### 4.1. Tổng quan

Baseline là RAG không đồ thị, một bước suy luận chính mỗi lượt xử lý, thực thi SQL trực tiếp, không có semantic validator độc lập hoặc vòng lặp sửa SQL.

```mermaid
flowchart TD
    Q[Original question and interaction context] --> R[Hybrid retrieval]
    K[(Business knowledge index)] --> R
    R --> L[Direct LLM processing]
    Q --> L
    S[Full structural schema] --> L
    L --> A{Action}
    A -->|Clarify| C[Clarification request]
    C --> W[Wait for reply]
    W --> Q
    A -->|Refuse| F[Refusal]
    A -->|Answer path| SQL[Generated SQL]
    SQL --> E[Shared SQL Executor]
    E -->|Success| D[Typed query result]
    E -->|Failure| X[Explicit failure]
    D --> P[Response Composer]
    P --> O[Final answer]
```

Action Answer ở đầu ra suy luận là đường xử lý nhằm trả lời, chưa tự nó chứng minh câu trả lời đã được cung cấp. Ghi nhận hành vi ban đầu và kết quả thực tế theo đặc tả đánh giá.

### 4.2. BD-01 — Hybrid Retrieval

Azure AI Search kết hợp keyword/BM25 và vector search; dùng RRF tích hợp của dịch vụ, không tự hiện thực lại. Truy xuất theo câu hỏi gốc cùng ngữ cảnh làm rõ, không chỉ dùng reply gần nhất.

```mermaid
flowchart TD
    Q[Question and context] --> K[Keyword search]
    Q --> E[Embedding]
    E --> V[Vector search]
    K --> F[RRF]
    V --> F
    F --> T[Top-K business knowledge]
```

| Tham số | Giá trị khởi đầu |
|---|---|
| Embedding | text-embedding-3-small, 1536 dimensions |
| Top-K đầu ra | 10 |
| Vector candidates | 50 |
| Rank fusion | RRF tích hợp |
| Semantic reranking | Tắt |
| Query expansion | Tắt |

Các giá trị là cấu hình khởi đầu được giao lựa chọn, không phải tối ưu đã chứng minh. Tinh chỉnh theo development set; formal phải freeze. Không thêm tầng retrieval phức tạp nếu chưa có bằng chứng cần thiết.

### 4.3. BD-02 — Full Structural Schema + Dynamic Business Knowledge Retrieval

**Quyết định cuối thay thế đề xuất truy xuất lược đồ riêng hoặc chỉ cung cấp schema retrieved trước đó.** Trong I1, cả Baseline và Proposed nhận toàn bộ lược đồ cấu trúc từ cùng nguồn đã xác minh: tên bảng/cột, kiểu dữ liệu, PK/FK và ràng buộc cấu trúc cần thiết. Chỉ truy xuất động tri thức nghiệp vụ: định nghĩa, quy tắc, mã dữ liệu, công thức, ánh xạ sang schema. Không đưa toàn bộ dữ liệu bản ghi hoặc toàn bộ business knowledge vào prompt mặc định.

Financial có schema nhỏ (8 bảng/55 cột đã đối chiếu trong P3.5.1; kiểm tra lại khi nạp target Azure). Việc cung cấp full schema giúp giảm nguy cơ bỏ sót bảng trung gian JOIN, nhưng không đảm bảo lựa chọn đúng đường dẫn nghiệp vụ. Cả hai engine có cùng nền tảng cấu trúc để nghiên cứu tập trung vào khai thác business knowledge, multi-agent reasoning, validation và correction.

```mermaid
flowchart TD
    CAT[Verified physical catalog] --> S[Full structural schema]
    C[Canonical knowledge]
    C --> B[Business knowledge units]
    C --> M[Verified schema mappings]
    B --> D[Business search documents]
    M --> D
    D --> I[(Azure AI Search)]
    Q[Question and context] --> R[Hybrid retrieval]
    I --> R
    Q --> L[Direct LLM processing]
    S --> L
    R --> L
```

Canonical knowledge vẫn phân biệt schema, business knowledge và mapping. Khi tạo business search document, bảo toàn mapping đã xác minh tới bảng/cột liên quan; không để LLM tự bịa mapping khi lập chỉ mục, không sao chép toàn bộ schema của bảng vào mọi business document. Đơn vị tài liệu phải có ý nghĩa hoàn chỉnh, không chia máy móc theo token.

| Trường tài liệu đề xuất | Ý nghĩa |
|---|---|
| document_id / knowledge_ids | Định danh và nguồn tri thức |
| title / content / category | Nội dung có ý nghĩa nghiệp vụ |
| related_tables / related_columns | Mapping đã xác minh |
| embedding | Vector |
| knowledge_version | Phiên bản nguồn |

Schema cấu trúc đầy đủ được cung cấp trực tiếp, không phụ thuộc top-K. Việc lưu schema documents trong index nếu cần tái sử dụng tài sản không được làm thay đổi chính sách retrieval của I1; luồng suy luận chỉ cần retrieval business knowledge. Chi tiết projection/index theo KD-02 tại mục 6.2.

Ví dụ minh họa (không thay thế bản ghi canonical đã nghiệm thu):

```yaml
document_id: business_loan_status
category: business_rule
title: Loan Repayment Status
content: Loan status represents the repayment condition of a loan, not its approval status.
related_tables: [loan]
related_columns: [loan.status]
```

Mapping trong tài liệu phẳng không đồng nghĩa graph traversal. Proposed vẫn phải khai thác quan hệ có ý nghĩa để truy xuất tri thức gián tiếp. Chỉ triển khai schema mode `full`; `retrieved` và `hybrid` là hướng tương lai. I1 không chứng minh khả năng thu hẹp schema trên database lớn. Chưa đo token thực tế của schema và chưa thực nghiệm so sánh ba chế độ trên Financial.

### 4.4. BD-03 — Một bước suy luận chính

Một lần gọi LLM chính mỗi lượt nhận câu hỏi gốc, lịch sử clarification, full structural schema và business knowledge truy xuất; hiểu yêu cầu, xác định Answer/Clarify/Refuse, sinh SQL nếu answerable. Không tách riêng Interpreter và SQL Generator thành các agent độc lập trong Baseline.

Ví dụ hợp đồng khái niệm (chưa phải JSON Schema cuối):

```json
{"action":"answer","sql":"SELECT ...","message":null}
```

```json
{"action":"clarify","sql":null,"message":"Do you mean all loans or only successfully repaid loans?"}
```

Khi clarification hợp lệ, lưu câu hỏi, chuyển Waiting, tiếp tục cùng run sau reply, giữ quota theo profile. Khi thiếu dữ liệu hoặc không thể tiếp tục có ý nghĩa vì thiếu thông tin nghiệp vụ, refusal có lý do; không dùng refusal để che lỗi kỹ thuật hoặc thất bại sinh SQL.

### 4.5. BD-04 — Thực thi trực tiếp

Sử dụng Shared SQL Executor (FD-06). Cho phép retry lỗi kết nối tạm thời/rate limit trong giới hạn chung. Không sinh lại SQL dựa trên lỗi cú pháp/thực thi hoặc feedback ngữ nghĩa; đó là khác biệt có chủ đích của Proposed. Không có vòng lặp semantic validation/correction.

Lỗi sau khi retry hết giới hạn phải được ghi nhận theo từng metric bị ảnh hưởng, không loại khỏi denominator hoặc mặc nhiên quy cho phương pháp retrieval. Tách lỗi hạ tầng và lỗi nghiệp vụ khi phân tích.

### 4.6. BD-05 — Trình bày kết quả

Ưu tiên trình bày xác định đối với scalar/table và phân trang dữ liệu đầy đủ; LLM diễn giải tùy nhu cầu, không bắt buộc thêm một lần gọi model nếu kết quả đã đủ rõ. Câu trả lời tiếng Anh dễ hiểu, đúng đơn vị và ý định đã xác nhận, không thêm nội dung thiếu căn cứ. Trình bày kết quả dùng chung khi phù hợp; Proposed sử dụng cơ chế tổng hợp tại mục 5.7. Không để composer chặn kết quả hợp lệ vì thiếu preview.

```mermaid
flowchart TD
    R[Complete typed result] --> P[Deterministic presentation]
    P --> A[Final response]
    R -. Khi cần .-> L[LLM explanation]
    L --> A
```

### 4.7. Trách nhiệm thành phần

| Thành phần | Trách nhiệm |
|---|---|
| Baseline Controller | Điều phối luồng trực tiếp và start/resume |
| Hybrid Retriever | Truy xuất business knowledge qua Azure AI Search |
| Direct SQL Generator | Một bước suy luận chính, lựa chọn hành vi và SQL |
| Response Composer | Trình bày kết quả cuối |

Không bắt buộc mỗi trách nhiệm là service/class/agent riêng. Dùng Foundation cho LLM, prompt, SQL, trace và persistence.

### 4.8. Kiểm chứng Baseline

| ID | Kiểm thử | Điều kiện đạt |
|---|---|---|
| BT-01 | Direct Answer | Câu hỏi đơn giản chạy end-to-end |
| BT-02 | Schema knowledge | Sử dụng đúng cấu trúc và JOIN liên quan |
| BT-03 | Business knowledge | Áp dụng đúng định nghĩa nghiệp vụ |
| BT-04 | Clarification | Tiếp tục cùng run, giữ context |
| BT-05 | Refusal | Từ chối phù hợp, có lý do |
| BT-06 | Execution failure | Lỗi SQL được ghi nhận rõ |
| BT-07 | Response delivery | Kết quả đầy đủ được cung cấp |
| BT-08 | Trace | Evidence, prompt version và usage |
| BT-09 | Development evaluation | Chạy bộ 30 câu, tính năm metrics |

Không đặt ngưỡng accuracy tùy ý. Triển khai Baseline trước để kiểm chứng luồng Foundation thực tế, sau đó mở rộng Proposed.

## 5. P3.4 — Proposed Engine

### 5.1. Tổng quan

Proposed kết hợp truy xuất tri thức dựa trên đồ thị, suy luận đa tác tử, kiểm chứng ngữ nghĩa độc lập và hiệu chỉnh có giới hạn. Dùng cùng full structural schema, nguồn tri thức chuẩn, mô hình thực nghiệm, chính sách làm rõ, SQL Executor và điều kiện đánh giá với Baseline. Không cố tình làm yếu Baseline; ưu tiên kiểm chứng năng lực xử lý tình huống khó, không đặt điều kiện Proposed phải thắng.

```mermaid
flowchart TD
    S([Start hoặc Resume]) --> I[Interpreter]
    I --> A{Đánh giá yêu cầu}
    A -->|Clarify| C[Clarification Handler]
    A -->|Refuse| R[Refusal]
    A -->|Proceed| K{Cần truy xuất?}
    K -->|Có| G[Graph Retriever]
    G --> M[Hợp nhất tri thức]
    M --> P[SQL Planner]
    K -->|Không| P
    P --> PA{Hành vi Planner}
    PA -->|Clarify| C
    PA -->|Refuse| R
    PA -->|SQL| E[Shared SQL Executor]
    E --> EO{Kết quả thực thi}
    EO -->|Thành công| V[Validator]
    EO -->|Lỗi SQL có thể sửa| F[Prepare Feedback]
    EO -->|Lỗi không thể phục hồi| X[Failed]
    V -->|ACCEPT| O[Response Composer]
    V -->|REVISE| F
    V -->|CLARIFY| C
    V -->|CANNOT_RESOLVE| X
    F --> B{Còn quota hiệu chỉnh?}
    B -->|Không| X
    B -->|Có| N{Thiếu tri thức?}
    N -->|Có| G
    N -->|Không| P
    C --> CQ{Còn quota làm rõ?}
    CQ -->|Có| W[Waiting]
    W --> U[Cập nhật RunContext]
    U --> I
    CQ -->|Không| R
    O --> Z([Final Answer])
```

Nhánh Refuse chỉ dành cho trường hợp có căn cứ nghiệp vụ, bao gồm thiếu thông tin thiết yếu khi không còn khả năng làm rõ. Lỗi suy luận hoặc thực thi không được giả dạng refusal. Thất bại suy luận ánh xạ FAILED với outcome_reason theo FD-01/FD-03, không thêm trạng thái mới.

### 5.2. PD-01 — Trách nhiệm agent

| Thành phần | Trách nhiệm | Cách hiện thực |
|---|---|---|
| Interpreter | Hình thành ý định ban đầu, nhu cầu tri thức; phát hiện mơ hồ rõ ràng hoặc yêu cầu không liên quan | AI Agent |
| SQL Planner | Cụ thể hóa ý định dựa trên tri thức, sinh SQL hoặc hiệu chỉnh SQL; đề xuất làm rõ/từ chối khi có căn cứ | AI Agent |
| Validator | Kiểm chứng độc lập SQL, ngữ nghĩa nghiệp vụ và bằng chứng thực thi | AI Agent |
| Orchestrator | Điều phối, chuẩn bị đầu vào, quản lý ExecutionBoard và quota | Logic xác định |
| Graph Retriever | Tìm seed, duyệt quan hệ, lựa chọn và hình thành ngữ cảnh | Dịch vụ truy xuất |
| SQL Executor | An toàn, thực thi, kết quả có kiểu | Foundation |
| Response Composer | Trình bày kết quả, diễn giải khi cần | Logic xác định, LLM tùy nhu cầu |

Không tạo thêm SQL Generator, Correction Agent, Executor Agent, Retrieval Agent hoặc Orchestrator Agent. Interpreter không cần được gọi lần thứ hai sau retrieval trong luồng thông thường: SQL Planner nhận cả câu hỏi gốc, lịch sử làm rõ, cách hiểu ban đầu, full structural schema và tri thức đã truy xuất để cụ thể hóa yêu cầu và sinh SQL. Interpreter không tự suy đoán bảng/cột, JOIN, mã nghiệp vụ chưa có căn cứ. Không kết luận thiếu dữ liệu hoặc không trả lời được chỉ vì Interpreter chưa truy xuất tri thức.

Ví dụ minh họa: “What is the total loan amount of account owners living in Prague?” Interpreter xác định đối tượng là chủ tài khoản, điều kiện nơi cư trú, chỉ số tổng tiền vay; nhu cầu tri thức gồm định nghĩa chủ tài khoản, nơi cư trú, quan hệ chủ tài khoản với khoản vay và số tiền vay. Retriever tìm tri thức tương ứng; Planner áp dụng ánh xạ và đường dẫn JOIN đã được xác minh; Validator kiểm tra không nhầm nơi cư trú với địa phương tài khoản hoặc chủ tài khoản với người được ủy quyền. Đây là mô phỏng thiết kế, không phải kết quả thực nghiệm hay định nghĩa nghiệp vụ chính thức.

```mermaid
sequenceDiagram
    actor U as User
    participant O as Orchestrator
    participant I as Interpreter
    participant R as Graph Retriever
    participant P as SQL Planner
    participant E as SQL Executor
    participant V as Validator
    participant C as Response Composer
    U->>O: Question
    O->>I: Question and interaction context
    I-->>O: Initial intent and knowledge needs
    O->>R: Question, intent and knowledge needs
    R-->>O: Relevant knowledge and relationships
    O->>P: Question, intent, full schema, knowledge
    P-->>O: SQL candidate
    O->>E: Execute candidate
    E-->>O: Typed result
    O->>V: Question, schema, knowledge, SQL and result
    V-->>O: ACCEPT
    O->>C: Selected result and context
    C-->>O: Final response
    O-->>U: Answer
```

### 5.3. PD-02 — Orchestrator và điều phối

Sử dụng Microsoft Agent Framework để hiện thực agent và workflow có điều kiện; ưu tiên API ổn định. Orchestrator không gọi LLM để quyết định bước điều phối thông thường. Chuẩn bị đầu vào, cập nhật ExecutionBoard, phân loại outcome, kiểm soát quota và điều kiện kết thúc. Run Manager quản lý vòng đời bên ngoài; Orchestrator chỉ quản lý suy luận bên trong Proposed.

Feedback đến từ hai nguồn:

| Nguồn | Ví dụ | Hướng xử lý |
|---|---|---|
| SQL Executor | Sai cú pháp, cột không tồn tại, lỗi kiểu dữ liệu có thể sửa | Chuẩn hóa lỗi rồi đưa Planner hiệu chỉnh, không gọi Validator chỉ để xác nhận lỗi đã biết |
| Validator | Sai đối tượng, JOIN, điều kiện nghiệp vụ, phép tổng hợp | Feedback có căn cứ để Planner sửa hoặc truy xuất bổ sung |
| Hạ tầng | Mất kết nối, rate limit | Retry kỹ thuật có giới hạn; không sinh SQL khác để chữa lỗi kết nối |

Prepare Feedback là thao tác bằng code, không phải agent. Ví dụ lỗi `undefined_column` của SQL Executor được gắn candidate ID và thông báo lỗi đã lọc thông tin nhạy cảm; Planner quyết định cách sửa dựa trên schema. Không nới lỏng ranh giới an toàn khi hiệu chỉnh SQL bị từ chối. SAFETY_REJECTED chỉ được hiệu chỉnh nếu có phương án hợp lệ trong phạm vi quyền hiện tại; TIMEOUT/RESOURCE_LIMIT chỉ được hiệu chỉnh khi có căn cứ SQL có thể sửa trong giới hạn hiện hành, không tự nâng giới hạn. Lỗi hạ tầng retry theo FD-07/FD-06 rồi FAILED nếu hết giới hạn.

### 5.4. PD-03 — ExecutionBoard

ExecutionBoard là trạng thái có cấu trúc riêng của Proposed, gắn với một Run; không thay thế RunContext. Orchestrator chuẩn bị đầu vào theo trách nhiệm và cập nhật board từ đầu ra có kiểu của các thành phần. Không cho agent tùy ý ghi đè trạng thái chung, không gửi toàn bộ board vào mọi prompt.

| Nhóm | Nội dung |
|---|---|
| intent_assessment | Cách hiểu và nhu cầu tri thức theo ngữ cảnh hiện tại |
| retrieved_knowledge | Lịch sử tri thức đã truy xuất, nguồn gốc và quan hệ |
| active_knowledge_context | Ngữ cảnh được chọn cho lần suy luận hiện tại |
| sql_candidates | Các SQL candidate có định danh riêng |
| execution_outcomes | Tham chiếu SQL và typed result tương ứng |
| validation_records | Verdict và feedback liên kết đúng candidate/result |
| correction_state | Quota đã sử dụng và feedback hiện tại |
| selected_result | Tham chiếu SQL và kết quả cuối được chọn |

```mermaid
flowchart TD
    RC[(RunContext)] --> O[Orchestrator]
    EB[(ExecutionBoard)] <--> O
    O --> I[Interpreter]
    O --> R[Graph Retriever]
    O --> P[SQL Planner]
    O --> V[Validator]
    I -->|Intent| O
    R -->|Knowledge| O
    P -->|Candidate| O
    V -->|Verdict| O
    O <--> E[SQL Executor]
```

| Thông tin | Interpreter | Retriever | Planner | Validator |
|---|---|---|---|---|
| Câu hỏi gốc và lịch sử làm rõ | Có | Có | Có | Có |
| Full structural schema | Không bắt buộc | Không bắt buộc | Có | Có |
| Ý định và nhu cầu tri thức | Tạo mới | Có | Có | Có khi cần |
| Tri thức hiện có | Tóm tắt khi resume | Khi bổ sung | Có | Có |
| SQL và kết quả hiện tại | Không | Khi cần feedback | Khi hiệu chỉnh | Có |
| Feedback | Khi cần làm rõ | Khi bổ sung | Khi hiệu chỉnh | Khi kiểm chứng lại |
| Ground truth | Không | Không | Không | Không |

Bảo toàn lịch sử các candidate, execution và validation, không ghi đè candidate trước bằng candidate sau. Payload lớn lưu ở Foundation, board chỉ tham chiếu. Trace ghi đầu vào thực tế đã cung cấp và đầu ra trong phạm vi quyền. Không xây dựng hệ thống approval/dependency/contract reconciliation riêng. Lưu trạng thái cần thiết để resume; kết quả cũ không mặc nhiên hợp lệ khi ý định thay đổi.

### 5.5. PD-04 — Kiểm chứng và hiệu chỉnh

Mặc định kiểm chứng ngữ nghĩa sau thực thi SQL an toàn. Không thêm một Validator LLM trước thực thi. Validator độc lập về trách nhiệm, prompt và lần suy luận, không bắt buộc khác model; không có ground truth. Kiểm tra câu hỏi gốc, điều kiện đã xác nhận, đối tượng, JOIN, filter, aggregation, quy tắc nghiệp vụ, tính đầy đủ và bằng chứng kết quả. ACCEPT không phải chứng minh hình thức về tính đúng đắn. Không bắt Validator đọc toàn bộ kết quả lớn nếu không cần; không coi preview là toàn bộ kết quả hoặc là bằng chứng đủ khi thiếu thông tin quyết định.

| Verdict | Ý nghĩa |
|---|---|
| ACCEPT | Không phát hiện lỗi quan trọng với bằng chứng hiện có |
| REVISE | Có vấn đề cụ thể có thể hiệu chỉnh |
| CLARIFY | Cần thông tin thiết yếu từ người dùng |
| CANNOT_RESOLVE | Không đủ căn cứ hoặc năng lực để tiếp tục đáng tin cậy |

**DEC-03 — Evidence-based Semantic Validation.** Câu hỏi gốc và clarification đã xác nhận là nguồn ý định có thẩm quyền; intent của Interpreter chỉ hỗ trợ và phải được đối chiếu để phát hiện sai lệch. Validator ghi nhận ngắn gọn từng yêu cầu ngữ nghĩa trọng yếu và căn cứ quan sát được, với trạng thái `SUPPORTED`, `UNMET`, `CONTRADICTED` hoặc `MISSING_EVIDENCE`. Các khía cạnh áp dụng gồm đối tượng và quan hệ, predicate nghiệp vụ, phạm vi và filter, JOIN, aggregation/grouping, định nghĩa nghiệp vụ và tính đầy đủ kết quả. Không suy nghĩa nghiệp vụ cần định nghĩa chỉ từ FK hoặc tên cột; thực thi thành công không chứng minh đúng nghĩa.

`ACCEPT` yêu cầu ít nhất một assessment, tất cả yêu cầu được khai báo đều `SUPPORTED` và không có knowledge cần thiết bị thiếu. Output không nhất quán hoặc thiếu assessment khi `ACCEPT` là lỗi kỹ thuật Validator, không phải refusal nghiệp vụ. Giới hạn retrieval phải được xem xét theo ảnh hưởng tới yêu cầu trọng yếu; cảnh báo `coverage_unverified` không tự động ngăn trả lời. Khi thiếu tri thức có thể tìm được, `REVISE` nêu nhu cầu cụ thể để retrieval bổ sung trong correction quota hiện có. Lần kiểm tra candidate mới nhận feedback gần nhất, assessment trước đó trong lượt hiện tại nếu có và số lần correction; Validator vẫn tự đánh giá candidate mới, không dựa vào kết luận của Planner hoặc giả định sửa thành công. Assessment chỉ là đánh giá dựa trên mô hình, không phải chứng minh hình thức.

Feedback phải nêu lỗi cụ thể, căn cứ và hướng hiệu chỉnh; không chỉ yêu cầu thử lại. Nếu thiếu tri thức, truy xuất bổ sung trong cùng vòng hiệu chỉnh; nếu áp dụng sai tri thức đã có, Planner sửa SQL. Không mở vòng retrieval vô hạn độc lập.

```mermaid
flowchart LR
    P1[Candidate 1] --> E1[Execution 1]
    E1 --> V1[Validation 1]
    V1 -->|REVISE| F[Feedback]
    F --> N{Thiếu tri thức?}
    N -->|Có| R[Additional Retrieval]
    R --> M[Merge and Select Context]
    M --> P2[Candidate 2]
    N -->|Không| P2
    P2 --> E2[Execution 2]
    E2 --> V2[Validation 2]
    V2 -->|ACCEPT| S[Selected Result]
```

Hợp nhất tri thức theo ID và phiên bản, loại trùng, bảo toàn provenance và lịch sử truy xuất. Chọn lại active context theo ý định hiện tại và feedback; không ghi đè toàn bộ và không nối mọi tài liệu vào prompt. Xử lý mâu thuẫn dựa trên nguồn chuẩn và thẩm quyền, không mặc định kết quả mới nhất đúng hơn. Chiến lược lựa chọn và giữ tri thức quyết định theo KD-06/KD-07.

Cấu hình khởi đầu: tối đa 2 lần hiệu chỉnh trong toàn Run cho cả profile interactive và evaluation; một chuỗi sinh SQL ban đầu và hiệu chỉnh có tối đa 3 candidate. Clarification có thể tạo candidate mới không tính là correction nếu do thay đổi yêu cầu; không reset quota correction. Dừng sớm nếu không có tiến triển đáng kể. Ghi riêng candidate cuối được engine chọn/đánh giá trước khi kết thúc, kể cả khi không được phép chuyển giao; không để evaluator chọn lại candidate có điểm tốt nhất. Candidate không được chọn làm Answer không được chuyển giao như kết quả đã chấp nhận. Các giới hạn thời gian/tổng lần gọi vẫn áp dụng. Tham số được điều chỉnh trên development set.

Evaluator độc lập đánh giá Wrong→Correct, Wrong→Wrong, Correct→Wrong, Correct→Correct dựa trên bằng chứng trước/sau, không lấy verdict của Validator làm ground truth. Phát hiện lỗi không đồng nghĩa với sửa lỗi thành công.

### 5.6. PD-05 — Làm rõ, từ chối và kết thúc

Interpreter, Planner hoặc Validator có thể đề xuất làm rõ; Orchestrator kiểm tra quota và trả EngineResult với đề nghị WAITING; Run Manager lưu/chuyển trạng thái bền vững. Khi nhận reply, cập nhật RunContext rồi Interpreter phân tích lại câu hỏi gốc và thông tin đã xác nhận. Tái sử dụng tri thức còn phù hợp, truy xuất bổ sung khi cần, sinh SQL mới và kiểm chứng theo ý định mới. Không quay thẳng về Validator để xác nhận kết quả cũ; không chạy lại mọi retrieval một cách máy móc. Interpreter có thể nhận tóm tắt tri thức hiện có và xác định nhu cầu mới; không thêm LLM call riêng chỉ để kiểm tra độ đầy đủ, ưu tiên retrieval bổ sung khi không chắc chắn.

```mermaid
flowchart TD
    W[Waiting] --> U[User Reply]
    U --> C[Update RunContext]
    C --> I[Interpreter]
    I --> N{Cần thêm tri thức?}
    N -->|Có| R[Additional Retrieval]
    R --> M[Merge Context]
    M --> P[SQL Planner]
    N -->|Không| P
    P --> E[SQL Executor]
    E --> V[Validator]
    V -->|ACCEPT| A[Response Composer]
    V -->|CLARIFY, còn quota| W
    V -->|REVISE| F[Correction Flow]
```

Lịch sử SQL/result/verdict cũ được giữ, không được chọn làm kết quả cho ý định mới nếu chưa được xác nhận phù hợp. Clarification quota: evaluation 1, interactive mặc định 3. Không đặt lại correction budget khi resume.

Phân biệt refusal có căn cứ nghiệp vụ, lỗi kỹ thuật và thất bại suy luận. Khi hết correction hoặc không thể xác nhận, lưu lý do như `validation_exhausted` hoặc `cannot_resolve`, bảo toàn candidate/result/verdict, thông báo tiếng Anh dễ hiểu rằng chưa thể cung cấp câu trả lời đáng tin cậy. Không tính đó là Answer thành công hoặc Refuse đúng chỉ vì có thông báo. Ánh xạ FAILED, `terminal_action=null`, `outcome_reason=validation_exhausted` hoặc `cannot_resolve` theo FD-01/FD-03. Không tạo trạng thái mới. Initial action đã ghi nhận được giữ nguyên; evaluator áp dụng eligibility và rubric riêng cho từng metric, không biến lỗi engine thành UNRESOLVED của evaluator hoặc Refuse đúng. EX có thể đạt nếu có SQL/kết quả cuối hợp lệ theo rubric dù FAA thất bại; không chọn candidate trung gian tốt nhất sau khi biết oracle.

### 5.7. PD-06 — Tổng hợp và chuyển giao

Dùng chung cơ chế trình bày với Baseline. Composer nhận kết quả đã được chọn cùng ngữ cảnh cần thiết; kiểm tra liên kết đúng Run/candidate/result và quyền chuyển giao. Không kiểm chứng ngữ nghĩa lại hoặc yêu cầu LLM đọc toàn bộ hàng để được phép hiển thị. Ưu tiên scalar/table xác định, phân trang không mất dữ liệu, diễn giải tiếng Anh đơn giản khi cần. Nếu LLM diễn giải thất bại, dùng cách trình bày xác định khi vẫn đáp ứng đầy đủ yêu cầu. Không bỏ qua quyền truy cập hoặc validation thất bại để chuyển giao kết quả.

### 5.8. Ranh giới Graph Retrieval (chi tiết tại mục 6)

Interpreter tạo IntentAssessment và KnowledgeNeeds ở mức nghiệp vụ; Orchestrator truyền câu hỏi gốc, lịch sử làm rõ, intent, nhu cầu tri thức, và khi bổ sung thì truyền tri thức hiện có cùng feedback. Retriever không yêu cầu Interpreter đoán trước node ID hoặc ánh xạ vật lý chưa biết.

```mermaid
flowchart LR
    I[Intent and Knowledge Needs] --> S[Seed Discovery]
    Q[Question and Context] --> S
    A[(Azure AI Search)] --> S
    S --> E[Graph Expansion]
    G[(Cosmos DB Gremlin)] --> E
    E --> K[Knowledge Selection]
    K --> C[Context Construction]
    C --> P[SQL Planner]
```

| Bước | Trách nhiệm |
|---|---|
| Seed discovery | Dùng Hybrid Search của Azure AI Search làm cấu hình ban đầu để tìm node khởi đầu, không thay thế graph traversal |
| Graph expansion | Khai thác các quan hệ có ý nghĩa, giới hạn phạm vi duyệt |
| Knowledge selection | Lựa chọn theo nhu cầu, quan hệ, độ liên quan và ngân sách ngữ cảnh; theo KD-06 |
| Context construction | Tạo phát biểu nghiệp vụ, ánh xạ, quan hệ và provenance dễ sử dụng, không gửi Gremlin thô cho Planner |

Seed discovery là lựa chọn ban đầu, kiểm chứng hiệu quả trên dev set trước khi đề xuất thay đổi. Không khẳng định tốt hơn keyword/LLM selection khi chưa có bằng chứng. Trace ghi nhu cầu tri thức, seed candidates/selected seeds, đường dẫn/quan hệ đã duyệt, tri thức truy xuất và tri thức thực sự đưa vào prompt, nhu cầu chưa được đáp ứng nếu xác định được, latency và usage. Không giả định retrieval đã đầy đủ chỉ vì có kết quả.

### 5.9. Công bằng và năng lực xử lý tình huống khó

Hai engine dùng cùng schema đầy đủ, cùng nội dung tri thức chuẩn và cùng điều kiện đánh giá; graph không được bổ sung sự kiện nghiệp vụ riêng mà Baseline không có quyền tiếp cận. Baseline dùng Hybrid Search lấy tài liệu nghiệp vụ, Proposed dùng Hybrid Search tìm seed rồi khai thác quan hệ. Khác biệt về cách hình thành query, số bước suy luận, retrieval và correction là đặc trưng chủ đích; ghi nhận chi phí và thời gian tương ứng. Không yêu cầu hai hệ thống có số LLM call giống nhau hoặc làm yếu Baseline để Proposed thắng.

Ưu tiên kiểm chứng các câu hỏi cần phối hợp nhiều quy tắc nghiệp vụ, JOIN nhiều bảng, phân biệt khái niệm gần nhau, mơ hồ và hiệu chỉnh lỗi. Phân tích theo nhóm độ khó và nhu cầu business knowledge đã có trong benchmark, không thay đổi bộ formal hay chọn lọc ca thuận lợi. Chỉ kết luận vượt trội khi có bằng chứng; so sánh hai hệ thống hoàn chỉnh không chứng minh riêng tác động của graph.

### 5.10. Kiểm chứng và trình tự triển khai

| ID | Kiểm thử | Điều kiện đạt |
|---|---|---|
| PT-01 | Direct Answer | Luồng đơn giản chạy E2E |
| PT-02 | Graph Retrieval | Thực sự khai thác quan hệ |
| PT-03 | Intent Preservation | Không mất yêu cầu qua các agent |
| PT-04 | ExecutionBoard | Liên kết đúng intermediate artifacts |
| PT-05 | Independent Validation | Phát hiện SQL sai trong ca kiểm thử có căn cứ |
| PT-06 | Correction | Ít nhất một ca sai được sửa đúng qua luồng thực tế |
| PT-07 | Correction Exhaustion | Kết thúc minh bạch khi không thể sửa |
| PT-08 | Clarification | Tiếp tục cùng Run, bảo toàn ý định |
| PT-09 | Response Delivery | Chuyển giao đầy đủ kết quả được phép |
| PT-10 | Trace and Usage | Truy vết agent, SQL, verdict, token, chi phí |
| PT-11 | Development Evaluation | Chạy 30 câu và tính năm metrics |

```mermaid
flowchart TD
    A[Interpreter và SQL Planner] --> B[Graph Retrieval]
    B --> C[SQL Execution và Response]
    C --> D[Kiểm chứng E2E đơn giản]
    D --> E[Independent Validator]
    E --> F[Correction Loop]
    F --> G[Clarification và Failure Handling]
    G --> H[Development Evaluation]
```

Luồng E2E đầu tiên chưa có Validator chỉ là mốc tích hợp, không phải Proposed hoàn chỉnh. PT-06 chứng minh năng lực kỹ thuật, không phải kết luận nghiên cứu. Không chờ toàn bộ workflow hoàn thiện mới kiểm chứng câu hỏi đầu tiên.


## 6. P3.5 — Biểu diễn tri thức và Graph Retrieval

### 6.1. KD-01 — Canonical Knowledge và tiếp nhận tài sản

P3.5.1 đã kiểm kê và tiếp nhận tài sản từ implementation cũ. Căn cứ: [Danh mục tài sản](transition/asset-inventory.md) và [Kiểm toán tri thức Financial](transition/financial-knowledge-audit.md). Chỉ sử dụng release `i1-financial-v1`, revision nguồn `965a744a946c2553e5ece700cbb3ff33662d2990`, manifest phê duyệt 01/12/2026. Không trộn bản Foundation P3 (108 đơn vị) hoặc đề xuất trung gian (81 đơn vị) vào runtime.

| Tài sản | Giá trị đã xác minh trong báo cáo P3.5.1 |
|---|---|
| Financial | 8 bảng, 55 cột, 8 PK, 8 FK, 1.079.680 dòng |
| Canonical release | 79 đơn vị: 76 query-enabling, 3 context-only |
| Review | 108 dispositions: 51 ACCEPT, 28 REVISE, 27 MERGE, 2 UNRESOLVED |
| Mapping và dependency | 251 cặp knowledge–column; 93 dependency có hướng |
| Giới hạn | 21 exclusions không dùng làm sự kiện; 0 trường formula khác null |

Tài sản nguồn nằm dưới `data/financial/`; canonical tại `data/financial/knowledge/canonical/i1-financial-v1/`. Hash, revision, phương pháp phục hồi và đối chiếu snapshot được quản lý trong manifest và danh mục tài sản, không sao chép toàn bộ vào đặc tả này. Báo cáo P3.5.1 xác nhận đã khôi phục nguyên byte release, schema metadata và kiểm tra phục hồi PostgreSQL cục bộ theo hash từng bảng. Chưa xác nhận receipt K1 gốc trực tiếp, quyền phân phối lại codebook PKDD’99, hoặc phục hồi trên Azure.

Canonical là nguồn nội dung nghiệp vụ duy nhất. Catalog vật lý là nguồn tên, kiểu, PK/FK và ràng buộc. Hai projection giữ cùng phát biểu đã duyệt (`validated_statement`), `physical_grounding`, predicate, encoded values, scope, quyền sử dụng, dependency và provenance. Ba đơn vị K042, K095, K105 chỉ cung cấp ngữ cảnh/giới hạn, không được nâng thành căn cứ sinh truy vấn trái quyền sử dụng. Exclusions và dispositions phục vụ audit, không lập chỉ mục như sự kiện nghiệp vụ. Không tự sinh công thức hoặc mở rộng nghĩa từ nguồn chưa duyệt.

Lifecycle tối thiểu: kiểm tra manifest/hash và catalog → tạo projection xác định → kiểm tra tương đương nội dung và readback → kích hoạt phiên bản cho cả hai engine → pin phiên bản theo Run. Không xây CRUD tri thức hoặc cập nhật nóng trong I1. Không sử dụng trạng thái nộp review lịch sử để suy ra release chưa được duyệt; không kích hoạt khi projection chưa đạt kiểm tra.

### 6.2. KD-02 — Baseline Knowledge Projection

Một tài liệu tìm kiếm có ý nghĩa cho mỗi KnowledgeUnit, cùng khóa K-ID và phiên bản nguồn. Azure AI Search lập chỉ mục nội dung tiếng Anh, tên và alias đã xác minh (không nhầm SQL alias với từ đồng nghĩa nghiệp vụ), phân loại, ánh xạ bảng/cột, dependency ID và vai trò, điều kiện áp dụng, quyền sử dụng, provenance và embedding. Full structural schema cung cấp riêng từ catalog. Không lập chỉ mục lịch sử review hoặc dữ liệu dòng như tri thức nghiệp vụ.

Dùng cùng tập 79 tài liệu và cùng embedding model cho Baseline retrieval và Proposed seed discovery; ưu tiên dùng chung index có bộ lọc database/version. Có thể dùng hai index nếu cần kỹ thuật, nhưng phải kiểm chứng tương đương nội dung, embedding và quyền tiếp cận. Baseline dùng câu hỏi gốc và lịch sử làm rõ, Hybrid Search/RRF theo BD-01; không duyệt dependency. Nội dung/metadata dependency phải thực sự khả dụng cho Planner của Baseline trong tài liệu được chọn, không chỉ tồn tại trong kho dữ liệu mà không được chuyển giao. Không bổ sung riêng sự kiện cho Proposed.

```mermaid
flowchart LR
    C[Canonical knowledge] --> D[Business documents]
    D --> A[(Azure AI Search)]
    A --> B[Baseline Hybrid Retriever]
    A --> S[Proposed Seed Discovery]
    C --> G[(Cosmos DB Gremlin)]
    S --> T[Graph Traversal]
    G --> T
    B --> P1[Direct SQL Generator]
    T --> P2[SQL Planner]
```

### 6.3. KD-03 — Graph Schema

Giữ Database và HAS_TABLE để mở rộng cấu trúc sau I1; không triển khai routing hoặc truy vấn đa database. Dựa trên canonical Financial thực tế, không sao chép schema ETF.

| Vertex label | Số dự kiến | Nội dung |
|---|---:|---|
| Database | 1 | Định danh database, phiên bản/snapshot |
| Table | 8 | Tên bảng, metadata cấu trúc và grain có căn cứ |
| Column | 55 | Tên, kiểu, nullable, default, định danh bảng |
| KnowledgeUnit | 79 | K-ID, phiên bản, phát biểu, phân loại, grounding, quyền, scope, provenance |
| **Tổng** | **143** | |

| Edge label | Hướng | Số dự kiến | Ý nghĩa |
|---|---|---:|---|
| HAS_TABLE | Database → Table | 8 | Sở hữu cấu trúc |
| HAS_COLUMN | Table → Column | 55 | Sở hữu cột |
| REFERENCES | Column → Column | 8 | FK vật lý, giữ constraint ID, hướng và thứ tự thành phần |
| USES_COLUMN | KnowledgeUnit → Column | 251 | Grounding cột đã duyệt |
| DEPENDS_ON | KnowledgeUnit → KnowledgeUnit | 93 | Prerequisite hoặc giới hạn, giữ dependency_roles |
| **Tổng** | | **415** | |

```mermaid
flowchart LR
    D[Database] -->|HAS_TABLE| T[Table]
    T -->|HAS_COLUMN| C1[Column]
    C1 -->|REFERENCES| C2[Column]
    K1[KnowledgeUnit] -->|USES_COLUMN| C1
    K1 -->|DEPENDS_ON| K2[KnowledgeUnit]
```

Không giữ BusinessConcept/HKBRecord/SUPPORTS vì projection canonical cũ dùng các bản ghi một-đối-một; thay bằng thuộc tính và provenance. Bỏ APPLIES_TO vì 114 ánh xạ cấp bảng đều suy ra từ mapping cột, không có applicability độc lập; vẫn giữ nội dung scope của canonical. Không tạo cạnh chỉ vì hai đơn vị chung chủ đề/cột hoặc có lineage review. Không tạo FK ảo. Khóa node được định phạm vi database, schema/version phù hợp; graph traversal luôn gắn target và phiên bản của Run. Partition key, property serialization và Gremlin driver cụ thể kiểm chứng lúc triển khai. Số đỉnh/cạnh là kỳ vọng cho release này, chưa phải readback Cosmos DB.

### 6.4. KD-04 — Seed Discovery

Orchestrator cung cấp câu hỏi gốc, lịch sử làm rõ, intent và knowledge needs; khi hiệu chỉnh thêm feedback và context hiện có. Tạo query tìm kiếm theo từng nhu cầu nghiệp vụ, dùng Hybrid Search trên Azure AI Search để lấy K-ID rồi ánh xạ sang đỉnh KnowledgeUnit tương ứng. Giữ câu hỏi gốc làm ngữ cảnh tìm kiếm, không chỉ dùng cụm từ do Interpreter sinh. Dùng rank theo từng nhu cầu và hợp nhất có kiểm soát; không so sánh trực tiếp điểm RRF từ các query khác nhau như một thang tuyệt đối. Không dùng LLM riêng chọn seed mặc định. Khi không có nhu cầu cụ thể, có thể tìm theo câu hỏi và lịch sử; không giả định schema-only luôn không cần tri thức.

Đây là phương án tạm chọn để kiểm chứng trên development set, không phải kết luận Azure AI Search tìm seed tốt nhất. Ghi retrieval query, candidate, rank/score, selected seed và lý do giới hạn; phát hiện ID/version không khớp thay vì âm thầm bỏ qua.

### 6.5. KD-05 — Graph Expansion

| Quan hệ | Chính sách |
|---|---|
| DEPENDS_ON | Ưu tiên theo hướng KnowledgeUnit → prerequisite, giữ vai trò và scope |
| USES_COLUMN | Lấy grounding; dò ngược KnowledgeUnit trên cột có ý nghĩa khi đáp ứng nhu cầu |
| REFERENCES | Dò đường FK có giới hạn, giữ trọn constraint và vai trò nghiệp vụ của đường nối |
| HAS_COLUMN | Xác định bảng cha và phạm vi, không mở rộng vô điều kiện mọi cột |
| HAS_TABLE | Kiểm tra membership/target; không đi qua Database để lấy mọi bảng ngang hàng |

Trong 93 dependency, 60 xuất phát từ 8 đơn vị tổng quan bảng, 33 từ các đơn vị còn lại. Dependency của đơn vị cụ thể ưu tiên bảo toàn prerequisite cần cho cách sử dụng đang xét; với đơn vị tổng quan chọn theo nhu cầu, không coi toàn bộ cạnh là bắt buộc cho mọi câu hỏi. Vai trò scope limitation vẫn phải giữ khi liên quan. Ví dụ K060 → K012 → K002 bảo toàn quy tắc hướng giao dịch và ngoại lệ VYBER. K105 → K042 là giới hạn scope, không phải giấy phép sinh truy vấn.

Dò ngược qua cột chỉ sinh ứng viên, không suy ra quan hệ nghiệp vụ tự động. `district.district_id` nối 24 đơn vị, `account.account_id` nối 22; ưu tiên cột mang nghĩa và kiểm soát fan-out ở cột phổ biến. Có 814 cặp đơn vị chung ít nhất một cột; không tạo cạnh riêng cho tất cả. Đường FK có thể duyệt hai chiều khi tìm JOIN nhưng giữ hướng gốc và phân biệt đường vật lý với nghĩa nghiệp vụ (ví dụ nơi cư trú và địa phương tài khoản). Full schema vẫn cung cấp riêng cho cả hai engine.

```mermaid
flowchart TD
    S[Selected seeds] --> D[Dependency expansion]
    S --> M[Schema mapping expansion]
    M --> F[Relevant FK paths]
    M --> R[Selective reverse lookup]
    D --> C[Candidate knowledge]
    F --> C
    R --> C
    C --> K[Knowledge selection]
```

### 6.6. KD-06 — Knowledge Selection

Không chỉ lấy Top-K toàn cục. Ưu tiên bao phủ từng nhu cầu, bảo toàn dependency cần thiết để áp dụng đúng, giữ predicate/mapping/scope và loại tri thức bổ sung ít liên quan trước. Lựa chọn có thể dùng rank, quan hệ, độ phủ nhu cầu và ngân sách bằng code; không thêm agent. Không coi một seed hoặc một score cao là chứng minh nhu cầu đã được đáp ứng. Dependency bắt buộc của đơn vị được chọn có thể vượt giới hạn độ sâu thông thường trong giới hạn tài nguyên cứng. Nếu không thể giữ cả đơn vị và prerequisite cần thiết thì không trình bày đơn vị đó như căn cứ đầy đủ; ghi thiếu hụt và chuyển thông tin cho Planner/Validator.

| Cấu hình khởi đầu | Giá trị |
|---|---:|
| Seed tối đa mỗi nhu cầu | 3 |
| Tổng seed tối đa mỗi retrieval | 12 |
| Độ sâu mở rộng thông thường | 2 cạnh |
| Node ứng viên tối đa mỗi retrieval | 60 |
| Số KnowledgeUnit mục tiêu | 12 |
| Business knowledge context budget mỗi lần suy luận | 4.000 token |

Giới hạn 4.000 token áp dụng tương đương cho cả hai engine, tính nội dung nghiệp vụ thực sự render bao gồm metadata/quan hệ dùng cho suy luận, không gồm full structural schema. Không bắt buộc số đơn vị hoặc tổng token cả Run giống nhau; Proposed có thêm retrieval/correction và phải báo cáo chi phí. Các tham số là điểm xuất phát, không phải tối ưu đã chứng minh; thay đổi bằng dev evidence, freeze trước formal. Giới hạn node/seed, thời gian và số lần gọi là giới hạn tài nguyên; không mở traversal vô hạn để giữ dependency.

### 6.7. KD-07 — Knowledge Context Construction

Hợp nhất theo K-ID, database và release đã pin, bảo toàn nội dung gốc, provenance và đường truy xuất. Lưu lịch sử `retrieved_knowledge`, chọn lại `active_knowledge_context` theo ý định hiện tại và feedback; không ghi đè làm mất lịch sử. Không giải quyết mâu thuẫn bằng thứ tự retrieval. Dữ liệu khác release hoặc vi phạm scope không được dùng như sự kiện. Render phát biểu, mapping, predicate, encoded values, prerequisite và giới hạn thành ngữ cảnh tiếng Anh dễ dùng; không gửi Gremlin thô. Giữ liên kết K-ID để truy vết. Planner và Validator nhận context tương ứng với candidate; khi bổ sung hoặc làm rõ cần ghi phiên bản context và kiểm chứng lại candidate mới.

```mermaid
flowchart LR
    H[Prior retrieved knowledge] --> M[Merge by ID and version]
    N[New retrieved knowledge] --> M
    M --> R[Retrieval history]
    M --> S[Select for current intent]
    S --> C[Active context]
    C --> P[SQL Planner]
    C --> V[Validator]
    R --> T[Trace]
```

### 6.8. KD-08 — Retrieval Verification

| ID | Kiểm thử | Điều kiện đạt |
|---|---|---|
| KT-01 | Asset integrity | Manifest/hash/catalog và snapshot đúng release |
| KT-02 | Projection equivalence | Cả hai projection giữ đủ 79 K-ID, nội dung, mapping, dependency, scope và quyền; không đưa exclusions thành facts |
| KT-03 | Graph ingestion | Readback 143 đỉnh/415 cạnh theo từng label, đầu mút, thuộc tính và constraint; không chỉ đếm tổng |
| KT-04 | Seed discovery | Ghi query/rank/seed và kiểm tra tìm được K-ID cần thiết trên ca kiểm thử hợp lệ |
| KT-05 | Dependency | Giữ chuỗi K060–K012–K002 khi cần; kiểm soát mở rộng từ đơn vị tổng quan |
| KT-06 | Schema paths | Phân biệt đường client–district và account–district, bảo toàn FK qua disp/account khi liên quan |
| KT-07 | Selection/merge | Không mất prerequisite cần thiết, không trùng lặp, ghi thiếu hụt, tôn trọng scope và budget |
| KT-08 | Development retrieval | Phân tích độ phủ tri thức, bổ sung từ graph, nhiễu, latency, token/cost và tác động E2E |

Ca kiểm thử kỹ thuật lấy từ canonical và ví dụ tổng hợp, không lấy câu hỏi/oracle riêng của evaluator. Độ phủ cần thiết chỉ tính khi có căn cứ xác định tập tri thức cần thiết; không dùng điểm similarity làm ground truth. Đánh giá dev 30 ca thông qua evaluator độc lập, giữ cùng điều kiện và phân tích theo độ khó/nhu cầu nghiệp vụ. Không kết luận graph riêng lẻ gây cải thiện nếu so sánh hai hệ thống hoàn chỉnh.

## 7. P3.6 — Tổng hợp và kiểm tra nhất quán

Đã rà soát toàn bộ bản v0.2 do chủ dự án cung cấp, bổ sung KD-01–KD-08 từ các quyết định đã duyệt và đối chiếu hai báo cáo P3.5.1. Các điều chỉnh bên dưới làm rõ thiết kế, không mở rộng phạm vi I1.

| Nội dung audit | Kết quả / xử lý |
|---|---|
| Vòng đời Run | Thống nhất FAILED cho lỗi kỹ thuật và thất bại xử lý, phân biệt outcome_reason với action; Run Manager là nơi lưu trạng thái |
| Correction và clarification | Hai lần correction toàn Run theo cấu hình ban đầu, không reset khi resume; SQL mới do clarification không mặc nhiên tính correction |
| Evidence và delivery | Phân biệt SQL/result cuối để đánh giá với kết quả được phép chuyển giao; không chọn lại candidate theo oracle; giữ lỗi và lịch sử |
| Knowledge | Chốt release 79 đơn vị, graph 4 label đỉnh/5 label cạnh, dependency/scope và projection tương đương |
| Fairness | Cùng snapshot, schema, nguồn tri thức, model và budget context; khác biệt workflow là chủ đích; không ép kết quả Proposed thắng |
| An toàn | Giữ ranh giới executor, quyền owner, egress và evaluator; không nới quyền khi correction |
| Trace | Ghi phiên bản, context thực tế, candidate, verdict, usage và evidence bền vững; phân biệt embedding/LLM và chi phí chưa biết |
| Sơ đồ và tham chiếu | Rà soát văn bản, luồng chính và ID; chưa chạy Mermaid renderer hoặc xác minh link tương đối trong repository thực |

### 7.1. Ranh giới kiểm tra liên tài liệu

Bản SRS có sẵn để đối chiếu là v2.0 lịch sử, không phải v3.0 của repository Azure; `00-evaluation.md` và `00-tech-stack.md` hiện hành không có trong tài liệu được cung cấp cho lượt audit này. Vì vậy đã đối chiếu các quyết định hiện hành trong thảo luận và báo cáo, nhưng chưa thể xác nhận nhất quán từng yêu cầu với ba file hiện hành. Không dùng SRS v2.0 để thay đổi phạm vi I1 đã thống nhất. Trước triển khai, đối chiếu nhanh ba file hiện hành, đặc biệt các ID NFR, ánh xạ FAILED/action và quy tắc tính metric; chỉ xử lý chênh lệch có ảnh hưởng thực tế, không mở thêm vòng thiết kế hình thức.

Năm chỉ số I1 đã thống nhất: SSA, EX, FAA, QT Macro-F1 và CSR. Dev 30 ca, formal 120 ca; SQL-eligible 24/96, CSR 8/24 theo thứ tự dev/formal. EX là độ đúng kết quả typed theo oracle, không phải tỷ lệ chạy SQL không lỗi. FAA đánh giá câu trả lời thực sự chuyển giao. Lỗi engine không được loại khỏi mẫu số hợp lệ; UNRESOLVED dành cho thiếu căn cứ đánh giá, không dùng để che lỗi runtime. Đặc tả đánh giá hiện hành là nguồn thẩm quyền cho rubric, eligibility, aggregation và freeze; cần đối chiếu các con số và quy tắc trên trước formal. Không đưa ground truth vào runtime.

## 8. Danh mục quyết định

| ID | Quyết định | Trạng thái |
|---|---|---|
| AD-01 | Modular Monolith | Đã thống nhất |
| AD-02 | Phân tầng thực dụng | Đã thống nhất |
| AD-03 | Chia sẻ hạ tầng, tách logic, prompt versioning | Đã thống nhất |
| AD-04 | Hợp đồng start/resume chung | Đã thống nhất |
| AD-05 | Run độc lập, polling, concurrency có giới hạn | Đã thống nhất |
| AD-06 | Evaluator độc lập qua HTTP API | Đã thống nhất |
| FD-01 | Vòng đời run và owner | Đã thống nhất |
| FD-02 | RunContext bảo toàn yêu cầu; Proposed có ExecutionBoard riêng | Đã thống nhất |
| FD-03 | Tách EngineResult, QueryResult và ResponseContent | Đã thống nhất |
| FD-04 | ExecutionProfile có kiểu, snapshot theo run | Đã thống nhất |
| FD-05 | Run Manager và chính sách restart | Đã thống nhất |
| FD-06 | SQL Executor an toàn và typed result | Đã thống nhất |
| FD-07 | LLM integration, prompt versioning | Đã thống nhất |
| FD-08 | Trace/usage và evidence bền vững | Đã thống nhất |
| FD-09 | PostgreSQL, năm bảng nền tảng và JSONB | Đã thống nhất |
| BD-01 | Hybrid Retrieval | Đã thống nhất |
| BD-02 | Full structural schema + dynamic business knowledge | Đã thống nhất, phiên bản cuối |
| BD-03 | Một bước suy luận chính | Đã thống nhất |
| BD-04 | Thực thi trực tiếp, không correction | Đã thống nhất |
| BD-05 | Trình bày xác định, diễn giải khi cần | Đã thống nhất |
| PD-01 | Ba agent, Planner cụ thể hóa ý định sau retrieval | Đã thống nhất |
| PD-02 | Orchestrator xác định, feedback từ Executor và Validator | Đã thống nhất |
| PD-03 | ExecutionBoard có cấu trúc, Orchestrator quản lý đầu vào và trạng thái | Đã thống nhất theo yêu cầu chốt Proposed |
| PD-04 | Kiểm chứng sau thực thi, hiệu chỉnh và hợp nhất tri thức | Đã thống nhất |
| PD-05 | Phân tích lại ý định sau clarification, tái sử dụng tri thức | Đã thống nhất |
| PD-06 | Trình bày xác định, diễn giải tùy nhu cầu | Đã thống nhất |
| KD-01 | Canonical Financial release 79 đơn vị, tài sản đã xác minh | Đã thống nhất |
| KD-02 | Projection tài liệu nghiệp vụ tương đương | Đã thống nhất |
| KD-03 | Graph Schema 4 loại node, 5 loại edge | Đã thống nhất |
| KD-04 | Azure AI Search Hybrid Seed Discovery | Đã thống nhất, cấu hình ban đầu |
| KD-05 | Traversal có định hướng, kiểm soát dependency và fan-out | Đã thống nhất |
| KD-06 | Selection theo nhu cầu và prerequisite | Đã thống nhất |
| KD-07 | Context construction, hợp nhất và bảo toàn lịch sử | Đã thống nhất |
| KD-08 | Retrieval verification và development evaluation | Đã thống nhất |

## 9. Nội dung còn mở và giới hạn triển khai

| Nội dung | Thời điểm xử lý |
|---|---|
| Đối chiếu SRS v3.0, evaluation, tech stack hiện hành và quy tắc FAILED/action | Trước triển khai/P4 |
| TSD-07 | Đã thống nhất; kiểm chứng và pin phiên bản tương thích khi triển khai |
| DDL, Python contracts, typed serialization, pglast, SDK/MAF/Gremlin, pool/timeout/retry | Implementation và test |
| Azure rights, Key Vault, ngân sách, evaluator isolation | P4 |
| Dataset import Azure, projection/index/graph readback, retrieval/correction hiệu quả | Implementation và dev evaluation |
| Receipt K1 gốc; quyền phân phối codebook PKDD’99 | Khi đối chiếu evidence hoặc trước phân phối; không tự phân phối nguồn chưa rõ quyền |
| Xác thực production, network từ Container Apps đến PostgreSQL | Deployment |
| Mô hình, scorer/rubric, QT edge cases, formal freeze và repetitions | Theo đặc tả đánh giá trước formal |
| Mermaid renderer và kiểm tra đường dẫn repository | Khi tích hợp tài liệu |

Phiên bản 1.0 bảo toàn thiết kế đã duyệt và hoàn tất rà soát nội bộ; chưa phải chứng nhận implementation, ingestion Azure, quyền truy cập hoặc kết quả nghiên cứu. Thông số kỹ thuật mới ở mục 6 là giá trị khởi đầu được giao lựa chọn; KT-01–KT-08 và cách ánh xạ FAILED là làm rõ để triển khai, cần đối chiếu đặc tả hiện hành như mục 7.1. Không dùng formal set để tinh chỉnh.

### DEC-01 và DEC-02 — Accounting và lựa chọn context

DEC-01 dùng serializer và token accounting chung tại [shared contracts](01-shared-contracts.md). DEC-02 dựng closure dependency canonical đầy đủ cho từng ứng viên, kể cả overview; không dùng việc có mặt trong Search seed làm điều kiện giữ prerequisite. Khi vai trò không đủ để chứng minh một cạnh overview là tùy chọn, triển khai bảo toàn cạnh đó và loại cả nhóm nếu vượt giới hạn.

Sau khi thu seed và ứng viên mở rộng có giới hạn, bộ chọn ưu tiên số need chưa được bao phủ có từ trùng, số từ trùng câu hỏi, độ đặc hiệu từ trùng so với độ dài statement, số từ trùng need, rank tốt nhất trong từng query, rồi K-ID để phá hòa. So khớp dùng tiền tố ba ký tự của từ sau khi bỏ một số từ chức năng tiếng Anh; không so điểm RRF xuyên query. Các nhóm được thử theo thứ tự này, khử dependency chung trước khi đếm token; nhóm không vừa bị loại nguyên vẹn, cùng lý do. Các tín hiệu từ vựng không chứng minh độ liên quan ngữ nghĩa hay coverage và có thể bỏ sót từ đồng nghĩa; giới hạn graph cứng vẫn có thể làm thiếu ứng viên khi nhóm đầu tiêu thụ nhiều tài nguyên; `coverage_unverified` vẫn được giữ. Kết quả chỉ chứng minh hành vi fixture, không chứng minh accuracy.

### Nguyên tắc clarification của Interpreter trước retrieval

Khi mục tiêu đã rõ, Interpreter tiến hành với toàn bộ phạm vi dữ liệu áp dụng nếu người dùng không yêu cầu restriction tùy chọn; không tự thêm filter, và giữ mọi restriction đã nêu. Câu hỏi gốc cùng clarification đã xác nhận là nguồn ý định có thẩm quyền. Thiếu schema, định nghĩa nghiệp vụ hoặc mapping kỹ thuật thường là knowledge need để retrieval, không tự động là câu hỏi cho người dùng. Clarification phù hợp khi thiếu referent hoặc có các cách hiểu hợp lý khác nhau làm thay đổi kết quả mong muốn mà hội thoại, schema và knowledge retrieval không thể giải quyết hợp lý. Chất lượng quyết định phụ thuộc model; kiểm thử fixture không đo chất lượng model, và development evaluation còn chờ.
