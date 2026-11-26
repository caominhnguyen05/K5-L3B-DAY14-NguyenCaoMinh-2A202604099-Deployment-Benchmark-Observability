# Benchmark & Observability Report — Day 14

**Họ tên:** Nguyễn Cao Minh  
**Ngày chạy:** 26/11/2026 (GMT+7)  
**Môi trường CP7:** Windows 11 x64, Python 3.12.5, 20 CPU logic, RAM 15,6 GiB. Agent chạy local trên `127.0.0.1`, v1 ở cổng `8001` và v2 ở cổng `8002`, cùng dùng `mock-llm-small`.

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | ≤ 500 ms | Ngưỡng mặc định của `load_test.py`, theo dõi trải nghiệm của phần lớn request thành công. |
| Error rate `/ask` | ≤ 2% | Ngưỡng mặc định của `load_test.py`, đo riêng số request không nhận `200`. |
| Accuracy trên golden dataset | ≥ 85% trong CI | Ngưỡng của Exercise 7.3. Lần eval cuối của CP7 dùng ngưỡng 100% và kiểm tra regression với baseline v2. |

### Exercise 7.1 — Metrics quan sát được

Sau khi gửi câu hỏi “Prometheus thu thập metrics như thế nào?” tới v2, `GET /metrics` hiển thị:

```text
# TYPE http_requests_total counter
http_requests_total{method="POST",route="/ask",status="200"} 1.0
# TYPE agent_in_flight_requests gauge
agent_in_flight_requests 0.0
# TYPE agent_question_length_chars histogram
agent_question_length_chars_count 1.0
agent_question_length_chars_sum 40.0
```

Counter tăng khi request hoàn tất. Gauge có thể tăng hoặc giảm theo số request đang xử lý. Histogram gom độ dài câu hỏi vào các bucket cố định. Phép thử ghi nhận một câu hỏi dài 40 ký tự.

Hai request tới URL thử nghiệm khác nhau cùng trả `404` và được gom vào một series `http_requests_total{method="GET",route="unmatched",status="404"} 2.0`. Nếu làm label từ URL đầy đủ, mỗi URL lạ có thể tạo một nhóm time series mới cho Counter và Histogram. Điều đó làm số series tăng nhanh và tăng chi phí bộ nhớ, lưu trữ và truy vấn của Prometheus.

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4,31 | 204,7 | 244,9 | 1696,0 | 1,33% | PASS |
| 10 | 35,17 | 200,9 | 289,9 | 1708,4 | 1,00% | PASS |
| 50 | 101,80 | 209,6 | 327,3 | 1726,1 | 1,67% | PASS |
| 100 | 41,02 | 901,2 | 5356,2 | 5527,5 | 0,67% | FAIL — p95 |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

Mỗi lần gửi 300 request, giữ `MOCK_SLOW_RATE=0.03` và `MOCK_ERROR_RATE=0.01`. RPS tăng từ 4,31 lên 101,80 ở concurrency 50, rồi giảm xuống 41,02 ở concurrency 100. Việc tăng số request đồng thời giúp tận dụng thời gian chờ của các phép gọi async ở mức tải thấp. Ở mức 100, p95 vượt 5 giây và RPS giảm. Mẫu này cho thấy có thêm thời gian chờ dưới tải cao, nhưng số liệu hiện tại chưa xác định chính xác hàng đợi hay tài nguyên nào gây chậm. Latency trong bảng tính trên response `200`, còn error rate tính trên toàn bộ request. [JSON từng mức tải](06-lab-complete/benchmark-observability/develop/reports/)

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 200,1 | 237,3 | 263,6 |
| 0.03 (mặc định) | 246,9 | 253,6 | 1718,2 |
| 0.1 | 386,1 | 1702,6 | 1722,2 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

Ba lần chạy đều gửi 300 request ở concurrency 20. Khi slow rate từ 0 lên 3%, average chỉ tăng **46,8 ms**, còn p99 tăng **1454,6 ms** vì percentile này nằm trong nhóm request chậm. Khi slow rate lên 10%, p95 cũng nhảy lên **1702,6 ms** và vi phạm SLO. p50 là mức giữa mẫu, còn p95 và p99 cho thấy phần đuôi phân phối. Dùng p95 làm ngưỡng trong lab, theo dõi thêm p99 để phát hiện nhóm nhỏ request rất chậm. [JSON ba mức slow rate](06-lab-complete/benchmark-observability/develop/reports/)

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4,35% (1/23) | 91,30% (21/23) | 100% (23/23) |
| Avg tokens / câu | 57,5 | 108,8 | 114,0 |
| Tổng cost (USD) | 0,000409 | 0,000758 | 0,000793 |
| Cost / câu đúng (USD) | 0,00040935 | 0,00003607 | 0,00003449 |
| p95 eval (ms) | 205,7 | 231,0 | 337,3 |
| Quality gate | FAIL (ngưỡng 80%) | PASS (ngưỡng 80%, 0 regression so với v1) | PASS (ngưỡng 100%, 0 regression so với v2 ban đầu) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm tài liệu mô tả JWT có chữ ký và thời điểm hết hạn, cùng cách server xác minh. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm tài liệu về Kubernetes HPA và ba nhóm chỉ số dùng để điều chỉnh số pod. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

Eval chạy trên cùng bộ 23 câu, với `MOCK_ERROR_RATE=0` và `MOCK_SLOW_RATE=0` để tránh lỗi mô phỏng và giảm dao động do request chậm bất thường. V2 dùng nhiều token hơn vì thêm tài liệu retrieval vào prompt. Tổng chi phí tăng, nhưng chi phí cho một câu đúng giảm từ **0,00040935 USD** ở v1 xuống **0,00003449 USD** ở v2 sau sửa. Cost/câu đúng tính cả số tiền đã chi cho câu sai, nên phản ánh hiệu quả trên tập eval tốt hơn khi hai bản có accuracy khác nhau. p95 của lần eval sau sửa cao hơn lần trước. Tập này chỉ có 23 request mỗi lần, nên dùng số liệu ở mục 2 để đánh giá hiệu năng chịu tải. [Report v1](06-lab-complete/benchmark-observability/develop/reports/eval_v1.json) · [Report v2](06-lab-complete/benchmark-observability/develop/reports/eval_v2.json) · [Report v2 sau sửa](06-lab-complete/benchmark-observability/develop/reports/eval_v2_fixed.json)

### Quality gate trong CI

Workflow chạy trên pull request, đợi agent v2 sẵn sàng rồi gọi `eval/run_eval.py --min-accuracy 0.85`. Nếu accuracy dưới 85%, script thoát với mã 1 và job thất bại. Khi repo đặt job này là required check, PR chỉ merge được sau khi job đạt. Chạy local cùng ngưỡng 85% cho kết quả v1 thất bại và v2 sau sửa đạt. Lần eval cuối CP7 còn dùng `--baseline reports/eval_v2.json` để phát hiện câu từng đúng nhưng bị sai sau sửa. [Workflow](.github/workflows/eval.yml)

---

## 4. Observability stack (production)

Stack chạy local bằng Docker Compose với project `k5-day14-observability`. Nginx chuyển request từ Locust tới agent, Prometheus scrape metrics nội bộ, Grafana đọc Prometheus, và Jaeger nhận trace OTLP. Đã thêm `PYTHONUSERBASE=/home/agent/.local` vào Dockerfile phần observability để Python của user non-root tìm đúng thư viện đã cài trong image.

### 4.1 Screenshot

- [x] [Dashboard Grafana có tải, hiển thị Golden Signals](screenshots/grafana-dashboard.png)
- [x] [Trace chậm trong Jaeger](screenshots/jaeger-slow-trace.png)
- [x] [Trace lỗi trong Jaeger với event `exception`](screenshots/jaeger-error-trace.png)
- [x] [Trang Alerts của Prometheus với ít nhất 2 alert cùng firing](screenshots/prometheus-alert-firing.png)

**Exercise 7.4.** Lấy mẫu từ các truy vấn của dashboard trong lúc chạy 30 người dùng Locust (ramp 5 người/giây, 2 replica). Bộ truy vấn dùng cửa sổ 1 phút.

| Chỉ số | Giá trị đo được |
|---|---:|
| p95 của `POST /ask` | 296,2 ms |
| Latency trung bình của `POST /ask` | 244,7 ms |
| Requests/s ở `172.22.0.6:8000` | 9,54 |
| Requests/s ở `172.22.0.4:8000` | 9,47 |
| Input tokens/s | 1.386,37 |
| Output tokens/s | 738,74 |
| p95 của lời gọi LLM | 198,6 ms |

- p95 cao hơn trung bình **51,5 ms**. Một nhóm request mất nhiều thời gian hơn mức mà số trung bình thể hiện.
- Hai replica nhận khoảng **50,2% và 49,8%** lưu lượng `/ask` tại thời điểm lấy mẫu. Nginx chia khá đều trong lượt chạy này.
- Input tokens/s cao hơn output tokens/s vì v2 gửi system prompt, câu hỏi và tài liệu retrieval đầu vào, còn mock trả lời ngắn.
- `GET http://localhost:8080/metrics` trả **404**. Nginx chặn route này và Prometheus scrape trực tiếp từng agent qua mạng Docker.

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 91,7 giây | Error rate |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 146,3 giây | Latency p95 |

Chạy A và B đồng thời trên 2 replica với 30 người dùng Locust, ramp 5 người/giây. Thời gian đo từ lúc áp dụng cấu hình tới lần polling đầu tiên quan sát trạng thái `firing`, với khoảng polling 2 giây. Khi cả hai cùng firing, tỷ lệ lỗi là **17,47%** và p95 là **1,897 giây**, vượt ngưỡng alert production lần lượt **5%** và **1 giây**. Hai rule phải giữ điều kiện trong **1 phút** và **2 phút** tương ứng. Ảnh cũng ghi nhận `LLMCostBurnRateHigh` đang firing, trong khi hai thời gian ở bảng chỉ dành cho A và B. Bộ test rule bằng `promtool` trả `SUCCESS`.

**Phát hiện suy giảm chất lượng khi đổi sang v1.** Các alert hiện đo lỗi HTTP, độ trễ, khả dụng của instance và chi phí. V1 vẫn có thể trả `200` và giữ độ trễ thấp trong khi accuracy giảm. Chạy golden dataset trước khi merge hoặc deploy, đối chiếu với baseline để bắt regression, rồi chạy eval định kỳ trên các câu hỏi đại diện trong production.

### 4.3 Debug bằng trace

**Trace chậm.** Đối chiếu các request chậm từ lượt 30 người dùng với Jaeger và chọn trace có thời lượng lớn nhất trong các ứng viên đã kiểm tra.

- `trace_id` là `bfb811142816352a98fba8d52957d919`.
- Span `POST /ask` kéo dài **1.726,3 ms**. Trong các bước xử lý, `chat mock-llm-small` chiếm **1.705,7 ms**, tương đương **98,8%** của request. `agent.retrieve_context` chỉ mất **16,4 ms**.
- Dòng log có cùng `trace_id`:

```json
{"ts":"2026-11-26T14:05:51.675979+00:00","level":"INFO","service":"observable-agent","instance":"5041f3595b39","event":"llm_call","trace_id":"bfb811142816352a98fba8d52957d919","span_id":"631ef9d400b4a201","request_id":"92158d571053","model":"mock-llm-small","agent_version":"v2","input_tokens":74,"output_tokens":37,"cost_usd":3.3e-05,"llm_ms":1689.2}
```

**Trace lỗi.** `POST /ask` trả **503** sau **100,1 ms**. Span `chat mock-llm-small` kéo dài **78,0 ms** và có event `exception` với loại lỗi `utils.mock_llm.LLMError` và thông báo upstream `503 Service Unavailable (mock)`. Log của cùng trace:

```json
{"ts":"2026-11-26T14:05:11.585800+00:00","level":"INFO","service":"observable-agent","instance":"5041f3595b39","event":"llm_error","trace_id":"6593a1eb11de9b53362a5ed48169504a","span_id":"38fbaed09e8a6a65","request_id":"b3789eaf259b","error":"Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 65,57 | 200 | 310 | 1.700 | 87 / 7.806 (1,11%) |
| 3 | 65,55 | 190 | 280 | 1.700 | 75 / 7.798 (0,96%) |

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

Hai lượt dùng cùng cấu hình `100` người dùng, ramp `10` người/giây, thời lượng `2m`. Bảng lấy dòng `Aggregated`, gồm cả `/ask` và `/health`. Tăng từ 1 lên 3 replica giảm p95 **30 ms** (khoảng **9,7%**), nhưng throughput gần như giữ nguyên và p99 vẫn **1.700 ms**. Với số người dùng và thời gian nghỉ giữa các request cố định trong Locust, kết quả này chưa cho thấy tăng công suất. Đuôi latency gần với thời lượng span LLM của trace chậm. Thêm replica chia tải HTTP nhưng thời gian của một lần gọi LLM mô phỏng vẫn giữ nguyên. [CSV 1 replica](benchmark-results/scale_1_stats.csv) · [CSV 3 replica](benchmark-results/scale_3_stats.csv)

---

## 6. Kết luận

1. Mức tải ảnh hưởng đến p95 và throughput theo những cách khác nhau. Cần giữ cùng cấu hình Locust và đọc RPS, percentile lẫn tỷ lệ lỗi trước khi kết luận về scaling.
2. Metrics cho biết mức độ ảnh hưởng, trace xác định bước chậm, và log có cùng `trace_id` cho biết lỗi cụ thể.
3. Eval bắt regression chất lượng mà dashboard hạ tầng có thể bỏ sót. Theo dõi cả accuracy và chi phí cho mỗi câu đúng giúp so sánh bản phát hành.

Khi chạy production, tôi sẽ thêm tỷ lệ `502/504` và upstream latency tại Nginx để thấy lỗi giữa load balancer và agent, cùng eval định kỳ và cảnh báo accuracy giảm theo nhóm câu hỏi.
