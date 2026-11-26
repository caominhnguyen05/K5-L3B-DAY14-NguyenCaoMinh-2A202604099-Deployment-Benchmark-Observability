# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

Các dòng dưới đây thuộc [`01-localhost-vs-production/develop/app.py`](01-localhost-vs-production/develop/app.py).

| Dòng | Anti-pattern | Hậu quả |
|---|---|---|
| 17–18 | **Ghi cứng thông tin xác thực** | API key và thông tin đăng nhập cơ sở dữ liệu nằm trong mã nguồn. Nếu dùng thông tin thật, người có quyền đọc repository hoặc lịch sử Git có thể lấy được chúng. Việc đổi thông tin xác thực cũng đòi hỏi sửa mã. |
| 33–38 | **Dùng `print()` để ghi log và in cả API key** | Log dạng văn bản tự do khó lọc và tổng hợp theo từng trường. In API key còn khiến thông tin xác thực có thể xuất hiện trong log mà người vận hành hoặc hệ thống thu thập log đọc được. |
| 42–43 | **Thiếu endpoint kiểm tra tình trạng hoạt động** | App không có `GET /health` để nền tảng triển khai kiểm tra tiến trình còn phản hồi hay không. |
| 51–52 | **Cố định địa chỉ và cổng lắng nghe** | Bind vào `localhost` giới hạn kết nối ở giao diện loopback, nên dịch vụ bên ngoài container không thể truy cập app. Cổng cố định `8000` cũng có thể khác cổng do nền tảng cấp qua biến `PORT`. |
| 53 | **Luôn bật tự động reload** | `reload=True` theo dõi thay đổi của mã nguồn và khởi động lại tiến trình phục vụ. Tính năng này hữu ích khi phát triển, nhưng trong production có thể làm gián đoạn request nếu tiến trình bị khởi động lại khi file thay đổi. |

### Exercise 1.3: Develop vs Production comparison

| Feature | Basic | Advanced | Tại sao quan trọng? |
|---------|-------|----------|---------------------|
| Config | Hardcode | Env vars | Có thể thay cấu hình giữa các môi trường, đổi credential và dùng cổng do nền tảng cấp mà không phải sửa mã nguồn. |
| Health check |  |  | Nền tảng có thể dùng liveness để phát hiện tiến trình không còn phản hồi, còn bộ cân bằng tải có thể dùng readiness để quyết định khi nào chuyển request tới instance. |
| Logging | print() | JSON | Log có trường dữ liệu giúp tìm và tổng hợp sự kiện, đồng thời giảm nguy cơ lộ credential qua hệ thống thu thập log. |
| Shutdown | Đột ngột | Graceful | Khi nền tảng dừng một instance, graceful shutdown cho tiến trình cơ hội hoàn thành request đang xử lý và dọn tài nguyên trước khi thoát. |

## Part 2: Docker

### Exercise 2.1: Dockerfile cơ bản

1. **Base image** là image nền dùng để build. Bài này dùng `python:3.11`, đã có sẵn Python 3.11.
2. **Working directory** là thư mục làm việc bên trong image và container. `WORKDIR /app` đặt thư mục đó thành `/app`.
3. **Copy `requirements.txt` trước** để Docker có thể dùng lại lớp cài thư viện khi chỉ sửa code và danh sách thư viện vẫn giữ nguyên.
4. **`ENTRYPOINT` và `CMD`** xác định cách container khởi động. `ENTRYPOINT` đặt chương trình chính. `CMD` đặt lệnh mặc định hoặc đối số mặc định cho `ENTRYPOINT` dạng exec. Đối số sau tên image trong `docker run` có thể thay `CMD`. Bài này dùng `CMD ["python", "app.py"]` để chạy agent.

### Exercise 2.2: Build và run

Lệnh `docker images my-agent:develop` báo image `my-agent:develop` có kích thước **1.67 GB** (image ID `b2c0780c7add`).

Khi chạy container từ image này, `POST /ask?question=What%20is%20Docker%3F` trả **HTTP 200 OK** từ Uvicorn với phản hồi sau.

```json
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: Multi-stage build

1. **Stage 1 — Builder.** Dùng `python:3.11-slim`, cài công cụ build như `gcc` và `libpq-dev`, rồi chạy `pip install --user` để cài thư viện vào `/root/.local`.
2. **Stage 2 — Runtime.** Bắt đầu từ một image `python:3.11-slim` mới, copy thư viện đã cài từ builder và thêm mã nguồn. Uvicorn chạy bằng tài khoản `appuser` không có quyền root.
3. **Vì sao image nhỏ hơn?** Bản develop dùng `python:3.11` đầy đủ. Bản advanced dùng base slim và chỉ lấy các thư viện Python đã cài từ builder, nên `gcc`, `libpq-dev` và các lớp cài công cụ build không nằm trong image cuối.

Build từ gốc repo bằng `docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .`. Kết quả đo bằng `docker images my-agent`:

| Image | Kích thước |
|---|---:|
| `my-agent:develop` | 1.67 GB (xấp xỉ 1.670 MB) |
| `my-agent:advanced` | 240 MB |

Image advanced nhỏ hơn khoảng **85,6%** so với develop, tính theo `(1670 - 240) / 1670 × 100%` từ kích thước Docker hiển thị.

### Exercise 2.4: Docker Compose stack

```mermaid
flowchart LR
    Client["Client · localhost:80"]
    subgraph Network["Mạng bridge internal"]
        Nginx["nginx · HTTP :80"]
        Agent["agent · FastAPI :8000"]
        Redis["redis · TCP :6379"]
        Qdrant["qdrant · HTTP :6333"]
    end
    Client -->|HTTP| Nginx
    Nginx -->|Proxy tới agent:8000| Agent
    Agent -.->|REDIS_URL| Redis
    Agent -.->|QDRANT_URL| Qdrant
```

Compose khởi động bốn service, mỗi service một container với cấu hình mặc định. Redis và Qdrant phải qua health check trước khi Compose khởi động agent. Nginx khởi động sau khi container agent đã chạy. Agent chạy hai Uvicorn worker trong cùng container.

Client gọi Nginx qua cổng 80 của máy. Nginx chuyển request sang `agent:8000` qua mạng bridge `internal`. Tên `agent`, `redis` và `qdrant` được Docker DNS phân giải trong mạng đó. Hai đường nét đứt biểu thị URL được cấp qua cấu hình. Handler `/ask` của bài dùng mock LLM và không gọi Redis hay Qdrant. Redis và Qdrant có các volume `redis_data` và `qdrant_data` để lưu dữ liệu.

Từ gốc repo, chạy `docker compose -f 02-docker/production/docker-compose.yml -p k5-day14-docker up -d --build --wait` với file `02-docker/production/.env.local` rỗng. Redis, Qdrant và agent báo `healthy`. Cả hai phản hồi dưới đây có header `Server: nginx`.

| Request qua Nginx | Kết quả thực tế |
|---|---|
| `GET http://localhost/health` | HTTP 200 OK, JSON có `"status":"ok"` và `"version":"2.0.0"`. |
| `POST http://localhost/ask` với JSON `{"question":"Explain microservices"}` | HTTP 200 OK, JSON có `"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."` |

Tham chiếu [cấu hình Compose](02-docker/production/docker-compose.yml) và [cấu hình Nginx](02-docker/production/nginx/nginx.conf).

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment — CP6

Agent Part 6 chạy trên Railway tại [URL public](https://agent-production-dcf19270.up.railway.app). Kiểm tra HTTPS thực tế cho kết quả `/health` **200**, `/ready` **200**, `POST /ask` thiếu API key **401**, và có API key hợp lệ **200**. Chi tiết môi trường và lệnh kiểm thử nằm trong [DEPLOYMENT.md](DEPLOYMENT.md).

### Exercise 3.2: So sánh cấu hình Railway và Render

| Tiêu chí | `railway.toml` | `render.yaml` |
|---|---|---|
| Phạm vi | Cấu hình build và deploy cho một service. Bản Part 6 dùng Dockerfile. | Blueprint mô tả một hoặc nhiều service. Ví dụ của lab khai báo cả web service và Redis. |
| Khởi động và health check | Dockerfile chạy Uvicorn theo `PORT`. File của bài chấm khai báo `healthcheckPath = "/health"`. | Ví dụ dùng `buildCommand` và `startCommand` cho Python, với `healthCheckPath: /health`. Khi dùng image Part 6, web service có thể dùng `runtime: docker`. |
| Biến môi trường | Đặt `AGENT_API_KEY` và tham chiếu Redis trong Variables của service agent. | Blueprint dùng `envVars`. Có thể yêu cầu điền secret qua `sync: false` hoặc tạo giá trị bằng `generateValue: true`. |

### Exercise 3.3: Cloud Run pipeline

1. Cloud Build cài dependencies và chạy `pytest`.
2. Bước build tạo Docker image, gắn tag theo commit SHA và tag `latest`.
3. Pipeline push các tag lên container registry, rồi deploy image theo commit SHA lên Cloud Run.
4. `service.yaml` mô tả cổng, tài nguyên, giới hạn scale, health probes và tham chiếu secret trong Secret Manager.

## Part 4: API Security

### Exercise 4.1: API Key authentication

1. **API key được check ở đâu?** Trong hàm `verify_api_key()` của `04-api-gateway/develop/app.py`. FastAPI gọi hàm này qua `Depends(verify_api_key)` trước khi chạy handler `POST /ask`. Hàm so sánh giá trị header `X-API-Key` với key lấy từ biến môi trường `AGENT_API_KEY`.
2. **Điều gì xảy ra nếu sai key?** Nếu gửi key sai, API trả `403 Forbidden` với thông báo `Invalid API key.`. Nếu thiếu header hoặc giá trị rỗng, API trả `401 Unauthorized`. Cả hai trường hợp đều dừng trước khi handler xử lý câu hỏi.
3. **Làm sao rotate key?** Đặt giá trị mới cho biến môi trường `AGENT_API_KEY`, khởi động lại server để đọc key mới, rồi cập nhật header `X-API-Key` ở client. Bản này chỉ chấp nhận một key tại một thời điểm.

Kết quả thực tế từ `curl.exe -i` khi gửi `POST /ask` với JSON `{"question":"Hello"}` đến bản develop. Các đoạn dưới giữ dòng trạng thái, header liên quan và body.

**Thiếu header `X-API-Key`**

```http
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

**Có header `X-API-Key` hợp lệ**

```http
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

### Exercise 4.2: JWT authentication (Advanced)

`POST /auth/token` trên bản production với tài khoản mẫu `student` trả `HTTP/1.1 200 OK`, nhận được `access_token` với `token_type: bearer` và thời hạn 60 phút. Dùng token đó trong header `Authorization: Bearer [đã che]` để gọi `POST /ask`. Server xác minh chữ ký và hạn dùng trước khi lấy username và role từ JWT.

```http
HTTP/1.1 200 OK
content-type: application/json

{"question":"Explain JWT","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}
```

### Exercise 4.3: Rate limiting

1. **Algorithm nào được dùng? (Token bucket? Sliding window?)** Sliding window. Với mỗi người dùng, limiter lưu thời điểm của từng request đã được chấp nhận trong một `deque`, loại bỏ các timestamp cũ hơn 60 giây rồi đếm số request còn lại. Cách lưu từng timestamp này là sliding window log.
2. **Limit là bao nhiêu requests/minute?** Mỗi tài khoản thường được phép 10 request trong 60 giây. Mỗi tài khoản admin được phép 100 request trong 60 giây. Khi vượt ngưỡng, API trả `429 Too Many Requests` kèm header `Retry-After`.
3. **Làm sao bypass limit cho admin?** Sau khi xác minh JWT, `app.py` chọn `rate_limiter_admin` nếu role là `admin`. Admin được áp dụng ngưỡng riêng 100 request trong 60 giây và vẫn qua bước kiểm tra `limiter.check(username)`.

Vòng lặp gửi 20 request `POST /ask` liên tiếp bằng `curl.exe -i` với cùng JWT của `student` vào bản production mới khởi động. Kết quả thực tế là **10 phản hồi `200` và 10 phản hồi `429`**. Đây là phản hồi của request số 11.

```http
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost guard

`check_budget(user_id, estimated_cost)` dùng khóa Redis `budget:<user_id>:<YYYY-MM>` để lưu tổng chi phí ước tính cho từng người dùng và từng tháng. Khóa chưa tồn tại thì tổng là 0. Nếu tổng hiện tại cộng chi phí request mới vượt **10 USD**, hàm trả `False`. Nếu còn trong ngưỡng, hàm cộng khoản ước tính bằng `INCRBYFLOAT`, đặt TTL 32 ngày và trả `True`. Tháng mới dùng khóa mới nên tổng bắt đầu lại từ 0. TTL giúp dọn khóa cũ.

Rate limit kiểm soát số request trong 60 giây. Cost guard kiểm soát số tiền tích lũy vì hai request có thể dùng lượng token khác nhau, và nhiều request gửi đúng giới hạn tốc độ vẫn có thể vượt ngân sách tháng.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks

[`05-scaling-reliability/develop/app.py`](05-scaling-reliability/develop/app.py) có hai endpoint với hai mục đích khác nhau.

| Endpoint | Loại probe | Câu hỏi trả lời | Khi nào trả lỗi | Nền tảng làm gì khi lỗi |
|---|---|---|---|---|
| `GET /health` | Liveness | Tiến trình còn sống và phản hồi không? | Chỉ khi tiến trình treo hoặc chết (không phản hồi) | Khởi động lại container |
| `GET /ready` | Readiness | Instance đã sẵn sàng nhận traffic chưa? | `503` khi đang khởi động, đang shutdown hoặc dependency (Redis) chưa kết nối | Load balancer ngừng route request vào instance, **không** restart |

Tách hai endpoint vì restart không sửa được mọi lỗi. Khi Redis mất kết nối, restart agent không làm Redis sống lại, nên `/health` vẫn trả 200 còn `/ready` trả 503 để load balancer chuyển traffic sang instance khác.

Kết quả thực tế khi chạy `python app.py` (bản develop):

```http
GET /health → HTTP/1.1 200 OK
{"status":"degraded","uptime_seconds":0.8,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T09:44:05.633059+00:00","checks":{"memory":{"status":"degraded","used_percent":92.5}}}

GET /ready → HTTP/1.1 200 OK
{"ready":true,"in_flight_requests":1}
```

`status` là `degraded` vì máy chạy test đang dùng 92,5% RAM (ngưỡng 90%). Endpoint vẫn trả 200 vì tiến trình còn sống. Đây là cảnh báo, không phải lý do để restart.

### Exercise 5.2: Graceful shutdown

Hàm `shutdown_handler(signum, frame)` trong [`develop/app.py`](05-scaling-reliability/develop/app.py) làm đủ bốn bước của đề:

1. **Ngừng nhận request mới.** Đặt `_is_ready = False` (`/ready` và `/ask` trả 503) và `server.should_exit = True` để Uvicorn đóng listening socket.
2. **Hoàn thành request đang xử lý.** Middleware `track_requests` đếm `_in_flight_requests`. Uvicorn chờ các request này tối đa `GRACEFUL_TIMEOUT = 30` giây, sau đó lifespan shutdown chờ thêm cho tới khi bộ đếm về 0.
3. **Đóng kết nối.** Lifespan shutdown gọi `close_connections()` (chỗ đóng DB, Redis, HTTP client).
4. **Thoát.** `server.run()` trả về và chương trình gọi `sys.exit(0)`. Nhận signal lần hai thì force exit.

Uvicorn 0.30 tự cài signal handler riêng và ghi đè `signal.signal(...)` đặt ở cấp module. Vì vậy app dùng lớp `GracefulServer(uvicorn.Server)`, override `capture_signals()` để SIGTERM/SIGINT đi vào `shutdown_handler`.

**Test:** gửi hai `POST /ask` song song (mock LLM mất khoảng 3 giây), sau 0,5 giây gửi SIGTERM, sau đó 0,5 giây gửi thêm một request mới. Trên Windows, `kill -TERM` từ tiến trình khác sẽ gọi `TerminateProcess` (tắt ngang), nên script test chạy app trong cùng tiến trình và dùng `signal.raise_signal(SIGTERM)`.

| Request | Kết quả |
|---|---|
| `/ask` #1 (đang chạy khi nhận SIGTERM) | `200 OK` sau 3,05 giây |
| `/ask` #2 (đang chạy khi nhận SIGTERM) | `200 OK` sau 3,05 giây |
| `/ask` mới, gửi sau SIGTERM | Bị từ chối (`URLError`, socket đã đóng) |
| Exit code của tiến trình | `0` |

```
INFO Received SIGTERM - starting graceful shutdown (2 in-flight request(s))
INFO:     Shutting down
INFO:     Waiting for connections to close. (CTRL+C to force quit)
INFO:     127.0.0.1:51834 - "POST /ask?question=Long%20task HTTP/1.1" 200 OK
INFO:     127.0.0.1:51833 - "POST /ask?question=Long%20task HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
INFO 🔄 Graceful shutdown initiated...
INFO Closing connections (DB / Redis / HTTP clients)...
INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO 👋 Process exiting
```

Không request nào bị cắt ngang. Nếu shutdown đột ngột, hai request đang xử lý sẽ mất kết nối giữa chừng.

### Exercise 5.3: Stateless design

**Vì sao state trong RAM hỏng khi chạy nhiều instance?** Mỗi instance là một tiến trình có RAM riêng. Load balancer chia các request của cùng một user cho nhiều instance, nên instance B không thấy history mà instance A lưu trong RAM của nó. State trong RAM cũng mất khi container restart, bị scale down hoặc bị deploy lại.

Bản có sẵn của [`05-scaling-reliability/production/app.py`](05-scaling-reliability/production/app.py) đã dùng Redis nhưng chưa thật sự stateless. Các thay đổi:

| Vấn đề trong bản gốc | Hậu quả | Sửa |
|---|---|---|
| Không kết nối được Redis lúc import thì fallback sang dict `_memory_store` trong RAM và giữ như vậy mãi | Đúng anti-pattern của đề. Session bị chia mảnh giữa các instance | Bỏ fallback. Redis là nơi duy nhất giữ state. Redis down thì `/ready` và `/chat` trả 503, redis-py tự kết nối lại khi Redis lên |
| History lưu dạng JSON, mỗi lần thêm message thì đọc → sửa → ghi lại cả object | Hai instance cùng ghi một session thì một bên ghi đè bên kia (lost update) | Dùng Redis list `history:{session_id}`: `RPUSH` + `LTRIM` (giữ 20 messages) + `EXPIRE` (TTL 3600 giây) trong một transaction `MULTI/EXEC`; đọc bằng `LRANGE` |
| `turn` tính sai một đơn vị | Hiển thị sai lượt hỏi | Đếm số message `user` trong history |

Ngoài ra, `INSTANCE_ID` lấy theo hostname (container ID), mỗi message ghi thêm `served_by`, và `/chat` chạy trong threadpool để mock LLM (dùng `time.sleep`) không chặn event loop.

### Exercise 5.4: Load balancing

```bash
cd 05-scaling-reliability/production
docker compose -p k5-day14-scaling up -d --build --scale agent=3
```

Compose khởi động `redis` (đợi `healthy`), ba container `agent` và `nginx` (cổng `8080` của máy → `80` của Nginx). Nginx dùng `upstream agent_cluster { server agent:8000; }`. Docker DNS trả về ba IP cho tên `agent`, và Nginx chia request round-robin cho ba IP đó.

10 lần `POST /chat` qua `http://localhost:8080` được chia như sau:

| Instance (`served_by`) | Số request |
|---|---:|
| `instance-1e7f636902d3` | 4 |
| `instance-cba57ee28944` | 3 |
| `instance-ff76ecfd8dfe` | 3 |

`docker compose -p k5-day14-scaling logs agent` cho kết quả khớp: `agent-1` 3, `agent-2` 4, `agent-3` 3 request `POST /chat`.

**Khi một instance chết.** Lần test đầu, sau khi `docker stop` một instance, request được Nginx gửi tới IP của nó bị treo tới timeout. Container bị stop thì IP biến mất khỏi mạng, nên kết nối bị treo chứ không bị từ chối ngay, và `proxy_connect_timeout` mặc định 60 giây lâu hơn timeout của client. Đã sửa [`nginx.conf`](05-scaling-reliability/production/nginx.conf): `proxy_connect_timeout 2s`, `max_fails=1 fail_timeout=10s` (bỏ qua instance lỗi 10 giây), `proxy_next_upstream error timeout http_502 http_503`. Sau khi sửa, traffic chuyển sang hai instance còn lại (kết quả ở Exercise 5.5).

Cũng sửa `docker-compose.yml`: `.env.local` bị `.gitignore` nên repo vừa clone không có file này và `compose up` lỗi. Đã đánh dấu `env_file` là `required: false`.

### Exercise 5.5: Test stateless

`python test_stateless.py` gửi 5 câu hỏi trong cùng một session qua Nginx rồi đọc `GET /chat/{session_id}/history`. Script đã được bổ sung: kiểm tra history có đủ `2 × 5 = 10` message (thiếu thì exit code 1) và tùy chọn `--kill`. Với `--kill`, sau request 3 script `docker stop` instance vừa phục vụ, gửi tiếp request 4–5, đọc history rồi `docker start` lại instance đó.

**Chạy mặc định** (exit code `0`):

```
Request 1: [instance-ff76ecfd8dfe] turn=1
Request 2: [instance-1e7f636902d3] turn=2
Request 3: [instance-cba57ee28944] turn=3
Request 4: [instance-ff76ecfd8dfe] turn=4
Request 5: [instance-1e7f636902d3] turn=5
Instances used: {'instance-cba57ee28944', 'instance-ff76ecfd8dfe', 'instance-1e7f636902d3'}
✅ All requests served despite different instances!
Total messages: 10 (đọc bởi instance-cba57ee28944)
✅ Session history preserved across all instances via Redis! (10/10 messages)
```

**Chạy với `--kill`** (exit code `0`):

```
Request 3: [instance-cba57ee28944] turn=3
💥 docker stop cba57ee28944  (instance vừa phục vụ request 3)
Request 4: [instance-ff76ecfd8dfe] turn=4
Request 5: [instance-1e7f636902d3] turn=5
Total messages: 10 (đọc bởi instance-ff76ecfd8dfe)
🔁 docker start cba57ee28944 (khôi phục instance)
✅ Session history preserved across all instances via Redis! (10/10 messages, kể cả sau khi kill 1 instance)
```

**Giải thích kết quả.** Năm câu hỏi của cùng một session được ba instance khác nhau xử lý xen kẽ, nhưng `turn` vẫn tăng liên tục 1 → 5 và history đọc từ một instance bất kỳ vẫn đủ 10 message. Ở lần `--kill`, instance trả lời request 4–5 chưa từng xử lý request 1–3 mà vẫn có đủ context, và việc tắt instance `cba57ee28944` không làm mất dữ liệu nào. Lý do là state nằm trong Redis, không nằm trong RAM của instance. Kiểm tra trực tiếp trong Redis: `LLEN history:<session_id>` = `10`, `TTL` = `3596` giây.

**Khi mất Redis** (`docker compose -p k5-day14-scaling stop redis`):

| Request | Kết quả |
|---|---|
| `GET /ready` | `503 Service Unavailable` · `{"detail":"Redis not available"}` |
| `GET /health` | `200 OK` · `"status":"degraded"`, `"redis_connected":false` |
| `POST /chat` | `503 Service Unavailable` · `{"detail":"Session store unavailable"}` |
| `GET /ready` sau khi `start redis` | `200 OK` · `{"ready":true,...}`, không cần restart agent |

Agent không âm thầm chuyển sang lưu trong RAM. Agent báo not-ready cho tới khi Redis quay lại. Xong bài, dọn stack bằng `docker compose -p k5-day14-scaling down`.

## Part 6: Final Project — CP5

Chạy `python check_production_ready.py` ở chế độ đầy đủ trong WSL với Docker Desktop. Docker image **63 MB** theo script chấm. Trong test `SIGTERM`, request đang chạy vẫn trả `200` và process thoát với mã `0`. Trong test container, `docker stop` hoàn tất sau **0,8 giây** với mã thoát `0`.

```text
📋 Checklist Deliverable
   ✅ Dockerfile (multi-stage, < 500 MB)
   ✅ docker-compose.yml (agent + redis)
   ✅ .dockerignore
   ✅ Health check endpoint (GET /health)
   ✅ Readiness endpoint (GET /ready)
   ✅ API Key authentication
   ✅ Rate limiting
   ✅ Cost guard
   ✅ Config từ environment variables
   ✅ Structured logging
   ✅ Graceful shutdown
   ✅ Public URL ready (Railway / Render config)

Result: 12/12 tiêu chí đạt · 41/41 checks passed
🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

## AI log

- **Part 6, Step 2.** Tôi yêu cầu AI triển khai cấu hình từ biến môi trường. AI cập nhật `06-lab-complete/app/config.py` và `06-lab-complete/.env.example`, rồi kiểm tra giá trị mặc định, giá trị ghi đè và kiểu dữ liệu của cấu hình. Script `--static-only` báo các kiểm tra tĩnh về cấu hình đạt. Phần kiểm tra API lúc chạy sẽ thực hiện khi nối cấu hình vào các endpoint ở những bước sau.
- **Part 6, Step 2–7.** Tôi yêu cầu AI triển khai các bước này dựa trên mẫu ở Part 1, 4 và 5. AI nối cấu hình vào API, thêm health/readiness, log JSON, API key, rate limit và cost guard dùng Redis, cùng hook shutdown. AI chạy script chấm gốc bằng `--skip-docker` trong WSL với Redis thật. Các kiểm tra runtime đạt, bao gồm request đang chạy vẫn trả `200` sau SIGTERM và tiến trình thoát với mã `0`. Thử 20 lượt đồng thời với hạn mức 5 cho kết quả 5 lượt được chấp nhận và 15 lượt bị `429`. Bản kiểm tra nhanh đạt `7/12`. Phần Docker và cấu hình cloud sẽ được kiểm tra ở các bước sau.
- **Part 6, CP5.** Tôi yêu cầu AI hoàn thiện Part 6. AI triển khai Dockerfile multi-stage, `.dockerignore`, Compose với Redis và cấu hình Railway cho bài chấm. AI chạy script gốc đầy đủ trong WSL với Docker và ghi lại kết quả `PASS 12/12`, image 63 MB, container dừng sau 0,8 giây với mã thoát 0.
- **Part 6, CP6.** AI deploy source trong `06-lab-complete/` lên project Railway, cấu hình Redis và API key qua Variables, rồi gọi bốn request HTTPS để kiểm tra agent. Kết quả thực tế và cách chạy lại đã được ghi trong `DEPLOYMENT.md`.
- **Part 7, CP7.** Tôi yêu cầu AI hoàn thành Exercise 7.1–7.3. AI thêm histogram độ dài câu hỏi, chạy load test và eval trên agent local, rồi đọc hai ca trượt trước khi sửa knowledge base. Lần eval sau sửa đạt 23/23 và không có regression. AI lưu JSON gốc, điền số liệu vào `BENCHMARK_REPORT.md` và tạo workflow quality gate 85%.
- **Part 7, CP8.** Tôi yêu cầu AI hoàn thành Exercise 7.4–7.7 để chuẩn bị nộp. AI sửa đường dẫn thư viện trong image agent, chạy Locust cho 1 và 3 replica, đối chiếu metrics và trace với log, đo thời gian hai alert firing và chụp các UI local. AI điền `BENCHMARK_REPORT.md` từ kết quả thực tế và đối chiếu các file JSON, CSV và ảnh minh chứng ở gốc repo.
