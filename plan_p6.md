# Kế hoạch Part 6 — Production-ready AI Agent

Làm các mục bắt buộc trong `06-lab-complete/` của repo hiện tại. Mốc **CP5** là script chấm đầy đủ báo `PASS 12/12`. Mốc **CP6** là chính agent này chạy trên cloud và có bằng chứng để nộp. `RUBRIC.md` dành 60 điểm thô cho Part 6, gồm cả phần triển khai. Ba mục mở rộng ở cuối kế hoạch không cộng điểm theo rubric K5. [Đề bài](CODE_LAB.md#part-6-final-project-60-phút) · [Hợp đồng API và Docker](06-lab-complete/README.md) · [Rubric K5](RUBRIC.md#part-6--final-project-60-điểm)

## 0. Chuẩn bị môi trường và lấy kết quả ban đầu

- [ ] Trên Windows, mở **Ubuntu WSL2** và bật tích hợp Ubuntu trong Docker Desktop. Trong WSL, vào gốc repo rồi chạy các lệnh dưới đây. Theo yêu cầu lab, chọn **Python 3.11 trở lên** để tạo venv. Nếu `python3 --version` vẫn ra 3.10, dùng tên lệnh của bản Python mới hơn đã cài trong WSL, chẳng hạn `python3.11`, ở bước tạo venv. Kết quả `os.name` phải là `posix` để script gửi được `SIGTERM`.

```bash
cd 06-lab-complete
python3 --version
docker info
python3 -m venv .venv
source .venv/bin/activate
python -c "import os; print(os.name)"
python -m pip install -r requirements.txt
python check_production_ready.py --static-only
```

- [ ] Ghi lại các tiêu chí đang ❌ để biết phần nào sẽ thay đổi. Chạy lại `--static-only` sau các nhóm sửa file. Chế độ này đọc cấu hình và mã nguồn. Chế độ đầy đủ ở bước 9 mới xác nhận hành vi thực tế.
- [ ] Giữ nguyên `check_production_ready.py` và đường dẫn `app.main:app`. Các lệnh bên dưới chạy từ `06-lab-complete/` trừ khi có ghi rõ thư mục khác. [Lưu ý Windows](README.md) · [Checkpoint CP5](CHECKPOINTS.md#cp5--final-project-150--250)

## 1. Đọc cấu hình từ môi trường

- [ ] Trong `app/config.py`, cho `Settings` đọc `AGENT_API_KEY`, `REDIS_URL`, `PORT`, `ENVIRONMENT`, `RATE_LIMIT_PER_MINUTE` và `DAILY_BUDGET_USD`. Dùng ngân sách ngày làm lựa chọn chính để bám theo hàm khung. Parse cổng và rate limit thành số nguyên, ngân sách thành số. Có thể giữ mặc định local từ khung như cổng 8000, 10 request/phút và ngân sách ngày 1 USD.
- [ ] Liệt kê sáu biến trong `.env.example`. Để trống `AGENT_API_KEY` trong mẫu và đặt key thử nghiệm trong môi trường local. Giữ `.env` trong danh sách Git bỏ qua. Biến môi trường do môi trường chạy hoặc script chấm cấp phải có ưu tiên.
- [ ] **Đạt khi** `--static-only` nhận diện đủ cấu hình và app dùng đúng giá trị khi đổi cổng, key và giới hạn qua env.

## 2. Làm `/health`, logging và `/ready`

- [ ] Trong `app/main.py`, thêm `GET /health` trả `200` với JSON đơn giản như `{"status":"ok"}`. Route này không gọi Redis. Nó cho biết tiến trình HTTP còn hoạt động.
- [ ] Tạo JSON formatter bằng `json.dumps()` và gắn vào logger của app. Ghi các trường như thời gian UTC, mức log, event, path, HTTP status và thời lượng. Dùng một JSON object trên mỗi dòng, kể cả khi log lỗi. Giữ API key, Redis URL có mật khẩu và nội dung nhạy cảm ngoài log.
- [ ] Trong `app/redis_client.py`, tạo client từ `settings.redis_url` với timeout ngắn. Để client kết nối khi có thao tác thay vì bắt buộc ping thành công lúc import hoặc startup. Cho `redis_healthy()` ping Redis và trả `False` khi có lỗi Redis.
- [ ] Nối `GET /ready` với `redis_healthy()`. Redis dùng được thì trả `200`, không dùng được thì trả `503` và thông báo ngắn. Sau khi kết nối lại, lần kiểm tra tiếp theo có thể trả `200`.
- [ ] **Đạt khi** Redis chạy thì cả hai endpoint trả `200`. Redis dừng hoặc URL sai thì `/health` vẫn `200`, `/ready` trả `503` và app vẫn khởi động được.

## 3. Bảo vệ `POST /ask` bằng API key

- [ ] Trong `app/auth.py`, dùng `APIKeyHeader(name="X-API-Key", auto_error=False)`. `verify_api_key()` đọc header và so sánh với `settings.agent_api_key`. Thiếu, rỗng hoặc sai key đều trả `401`. Nếu server chưa có key cấu hình, giữ `/ask` đóng.
- [ ] Trong `app/main.py`, gọi dependency qua `Depends(verify_api_key)` và giữ body JSON `{"question":"..."}`. Giữ giới hạn độ dài câu hỏi của model Pydantic. Giữ phản hồi thành công có `question` và `answer`.
- [ ] **Đạt khi** thiếu hoặc sai key trả `401`, key đúng và JSON hợp lệ trả `200`, key đúng và câu hỏi rỗng trả `422`. Hai probe vẫn gọi được trực tiếp.

## 4. Làm rate limiting dùng chung giữa các worker

- [ ] Trong `app/rate_limiter.py`, dùng một Redis sorted set cho mỗi API key. Có thể băm key xác thực trước khi đưa vào tên khóa Redis. Mỗi entry có timestamp làm score và ID duy nhất làm member để hai request cùng thời điểm vẫn được đếm riêng.
- [ ] Trong cửa sổ trượt 60 giây, xóa entry cũ, đếm số entry còn lại, rồi thêm request mới nếu chưa tới ngưỡng `RATE_LIMIT_PER_MINUTE`. Đặt TTL cho khóa. Gom thao tác kiểm tra và ghi thành một thao tác nguyên tử, chẳng hạn dùng Lua trên Redis, để hai worker không cùng chấp nhận khi chỉ còn một chỗ.
- [ ] Khi hết hạn mức, trả `429` với `Retry-After`. Khi Redis không truy cập được, trả lỗi dịch vụ rõ ràng, ví dụ `503`, và ngừng xử lý request trước khi gọi LLM.
- [ ] **Đạt khi** đặt giới hạn 5/phút thì request thứ sáu nhận `429`. Khởi động lại agent trong cùng cửa sổ, giữ nguyên Redis và API key, request kế tiếp vẫn nhận `429`.

## 5. Làm cost guard và ghép luồng `/ask`

- [ ] Trong `app/cost_guard.py`, dùng một khóa Redis theo ngày UTC để lưu tổng chi phí của agent. Khóa chưa tồn tại có chi phí 0. `check_budget()` so sánh với `DAILY_BUDGET_USD` và trả `402` qua `HTTPException` khi ngân sách đã hết. Đây là ngân sách chung theo hàm khung `check_budget()`, khác với bài 4.4 tính theo user và tháng.
- [ ] `record_cost(input_tokens, output_tokens)` tính phí bằng các hằng giá theo 1.000 token trong file, rồi cộng vào Redis bằng `INCRBYFLOAT`. Đặt TTL để dọn khóa cũ. Dùng số token ước tính từ câu hỏi và câu trả lời của mock. Với thiết kế của đề, chi phí được ghi sau khi call thành công. Request cuối có thể làm tổng chạm hoặc vượt ngưỡng, và request sau sẽ bị chặn.
- [ ] Nối luồng trong `app/main.py` theo thứ tự **xác thực → rate limit → kiểm tra ngân sách → gọi mock LLM → ghi chi phí → trả JSON**. Giữ mã lỗi của từng lớp và trả JSON lỗi rõ ràng. Rate limit kiểm soát số request, cost guard kiểm soát chi phí tích lũy.
- [ ] **Đạt khi** tăng rate limit và đặt `DAILY_BUDGET_USD=0.000001` trong môi trường thử riêng thì vài request hợp lệ đã đủ để quan sát `402` thay vì `429`.

## 6. Hoàn thiện graceful shutdown

- [ ] Dùng `lifespan` của FastAPI để đóng client Redis và các tài nguyên app sở hữu ở đoạn sau `yield`. Để Uvicorn xử lý `SIGTERM`, đóng cổng nhận kết nối mới và chờ request đang chạy. Bản khung có route `/ask` đồng bộ, phù hợp với mock đang dùng `time.sleep()` vì FastAPI chạy route đồng bộ qua worker thread.
- [ ] Giữ entry point `uvicorn app.main:app --workers 2`. Nếu bổ sung signal handler, kiểm tra nó chuyển tiếp đến handler của Uvicorn. Xác nhận cả thời gian dừng và exit code, vì trả xong một request mới chỉ là một phần của tiêu chí.
- [ ] **Đạt khi** gửi `SIGTERM` trong WSL lúc `/ask` đang chạy, request vẫn nhận `200` và server thoát. Bài kiểm tra Docker còn yêu cầu `docker stop` hoàn tất dưới 10 giây với exit code `0`. [Solution và tiêu chí kiểm tra](CODE_LAB.md#part-6-final-project-60-phút)

## 7. Đóng gói với Dockerfile và Compose

- [ ] **Dockerfile.** Dùng hai stage `python:3.11-slim`. Stage builder cài dependencies vào một thư mục cố định, ví dụ venv `/opt/venv`. Stage runtime copy venv ở cùng đường dẫn, thêm `app/` và `utils/`, đặt `PATH` đến venv và chạy bằng user non-root.
- [ ] **Lệnh khởi động.** Dùng dạng `CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2"]`. `exec` thay shell bằng Uvicorn để Uvicorn là PID 1. Thêm `HEALTHCHECK` gọi `/health` theo cùng biến cổng. Python standard library đủ cho health check.
- [ ] **`.dockerignore`.** Loại trừ `.env`, `__pycache__`, `venv` và `.venv`. Có thể loại `benchmark-observability/` khỏi context của Part 6 vì image này chỉ cần code agent.
- [ ] **`docker-compose.yml`.** Service `agent` build từ Dockerfile, map cổng local, đọc `.env` tùy chọn và đặt `REDIS_URL=redis://redis:6379/0`. Service `redis` dùng `redis:7-alpine` và health check `redis-cli ping`. Khai báo `depends_on` từ agent tới Redis. Có thể chờ Redis healthy khi chạy stack, đồng thời giữ khả năng chạy image agent riêng khi thiếu Redis.
- [ ] **Đạt khi** `docker compose config` hợp lệ, agent và Redis chạy cùng nhau, image nhỏ hơn 500 MB và chạy được dưới user non-root. Thử image riêng với `PORT` khác 8000 để xác nhận lệnh khởi động đọc env.

## 8. Chuẩn bị cấu hình cloud

- [ ] Ưu tiên Railway vì đã có project `lab-day14-docker`. Điền `railway.toml` với `[build]` dùng `builder = "DOCKERFILE"` và `[deploy]` có `healthcheckPath = "/health"`. Giữ lệnh khởi động theo `PORT` của container. Nếu chọn Render, dùng `type: web`, `runtime: docker`, `healthCheckPath: /health`, và khai báo secret qua `generateValue: true` hoặc `sync: false`.
- [ ] **Đạt khi** `--static-only` chấp nhận file nền tảng đã chọn. Chỉ cần cấu hình một nền tảng để đạt tiêu chí. Hai file có nội dung thì cả hai phải hợp lệ. [Yêu cầu deploy config](06-lab-complete/README.md#script-chấm-dựa-vào-những-tiêu-chí-dưới-đây)

## 9. Kiểm thử CP5 và lưu bằng chứng

1. Tạo `.env` local từ mẫu nếu chưa có và điền một key chỉ dùng trên máy. Bật stack rồi xem trạng thái.

   ```bash
   docker compose config --quiet
   docker compose up -d --build
   docker compose ps
   curl -i http://127.0.0.1:8000/health
   curl -i http://127.0.0.1:8000/ready
   curl -i -H 'Content-Type: application/json' \
     -d '{"question":"Hello"}' http://127.0.0.1:8000/ask
   read -r -s -p 'API key local: ' P6_KEY
   printf '\n'
   curl -i -H "X-API-Key: $P6_KEY" -H 'Content-Type: application/json' \
     -d '{"question":"Hello"}' http://127.0.0.1:8000/ask
   ```

   Kết quả lần lượt là `200`, `200`, `401`, `200`. Thử thêm sai key, JSON thiếu `question`, rate limit và cost guard qua các môi trường test tương ứng.
2. Dừng riêng Redis bằng `docker compose stop redis`, gọi lại hai probe để thấy `200/503`, rồi bật lại bằng `docker compose start redis`. Kiểm tra log ứng dụng bằng `docker compose logs agent`.
3. Chạy script nguyên bản để xác nhận runtime và Docker. Chạy bước nhanh khi đang chỉnh sửa. Dùng bước cuối để chốt CP5.

   ```bash
   python check_production_ready.py --static-only
   python check_production_ready.py --skip-docker
   python check_production_ready.py
   ```

   Script có thể lấy Redis từ `REDIS_URL` hoặc tự khởi động Redis tạm. Khi chạy script trong WSL, `redis://redis:6379/0` chỉ phù hợp bên trong mạng Compose. Để script tự chuẩn bị Redis, hoặc đặt URL mà chính tiến trình WSL truy cập được.
4. Khi báo **`PASS 12/12`**, dán phần **Checklist Deliverable** vào `MISSION_ANSWERS.md` ở gốc repo. Mục ⚠️ vẫn chưa đạt. Nếu đang dùng AI cho code hoặc câu trả lời, ghi AI log theo quy định và mô tả bạn đã tự xác minh gì. [Checkpoint CP5](CHECKPOINTS.md#cp5--final-project-150--250) · [Quy định AI log](RULES.md#1-dùng-ai)

## 10. Triển khai chính agent Part 6 và chốt CP6

- [ ] Từ `06-lab-complete/`, liên kết thư mục này với project Railway hiện có rồi tạo hoặc chọn service `agent`. Tạo Redis trong cùng môi trường và đặt `REDIS_URL` của agent trỏ tới Redis. Đặt `AGENT_API_KEY` trong Variables của service. Triển khai source từ thư mục này, sau đó tạo domain public cho agent.
- [ ] Đổi `BASE` thành domain HTTPS thật, rồi chạy đủ bốn request. Kết quả lần lượt là **200, 200, 401, 200**. Các lệnh kiểm tra chỉ in mã HTTP để có thể chụp ảnh mà không để lộ key. Có thể chạy thêm `python check_production_ready.py --public-url "$BASE"` để script kiểm tra `/health` public.

  ```bash
  BASE='https://your-agent.up.railway.app'
  read -r -s -p 'API key cloud: ' P6_CLOUD_KEY
  printf '\n'
  curl -sS -o /dev/null -w 'Health: %{http_code}\n' "$BASE/health"
  curl -sS -o /dev/null -w 'Ready: %{http_code}\n' "$BASE/ready"
  curl -sS -o /dev/null -w 'Ask without key: %{http_code}\n' \
    -H 'Content-Type: application/json' -d '{"question":"Hello"}' "$BASE/ask"
  curl -sS -o /dev/null -w 'Ask with key: %{http_code}\n' \
    -H "X-API-Key: $P6_CLOUD_KEY" -H 'Content-Type: application/json' \
    -d '{"question":"Hello"}' "$BASE/ask"
  unset P6_CLOUD_KEY
  ```

- [ ] Tạo `DEPLOYMENT.md` ở gốc repo, ghi URL, nền tảng, lệnh test và tên các biến đã cấu hình. Lưu `dashboard.png`, `running.png` và `test.png` trong `screenshots/`. Điền URL vào Part 3 của `MISSION_ANSWERS.md`. Để lấy đủ điểm Part 3, thêm so sánh Railway/Render và mô tả pipeline Cloud Run 3–5 dòng theo rubric K5. [Checkpoint CP6](CHECKPOINTS.md#cp6--cloud-deployment-250--315) · [Yêu cầu nộp](SUBMISSION.md#cấu-trúc-phải-nộp)

## Mở rộng tùy chọn sau khi CP5 và CP6 đã đạt

Rubric K5 ghi rõ lab **không có điểm bonus**. Ba mục sau là phần mở rộng được khuyến khích trong `CODE_LAB.md`. Sau mỗi mục, chạy lại script đầy đủ để kiểm tra 12 tiêu chí. [Mục Bonus](RUBRIC.md#bonus)

| Mở rộng | Các bước làm | Cách tự kiểm tra |
|---|---|---|
| **Conversation history trong Redis** | Thêm `session_id` tùy chọn, tạo ID khi thiếu. Lưu mỗi lượt hỏi–đáp dưới khóa theo người dùng và session. Có thể dùng Redis List với append, giới hạn số phần tử và TTL thực hiện cùng nhau. Thêm endpoint đọc lịch sử có xác thực. Giữ request JSON hiện tại vẫn dùng được khi client chưa gửi `session_id`. | Gửi nhiều request với cùng ID, restart agent và đọc lại đủ lịch sử. Gửi session khác để xác nhận dữ liệu tách biệt. Có thể tham khảo Part 5, rồi kiểm tra thêm các lượt ghi đồng thời. |
| **Streaming response** | Thêm route riêng như `POST /ask/stream` dùng `StreamingResponse` và mock `ask_stream()`. Áp dụng API key, rate limit và kiểm tra ngân sách trước khi gửi dữ liệu. Ghi phí một lần cho mỗi stream. Giữ `POST /ask` trả JSON như hợp đồng. | Dùng `curl -N` và xác nhận client nhận từng phần trước khi stream kết thúc. Kiểm tra request thiếu key, hết hạn mức và trường hợp client ngắt kết nối. |
| **Nginx và 3 replica agent** | Tạo cấu hình Compose riêng cho bài mở rộng, gồm Nginx, agent và Redis. Chỉ Nginx publish cổng host. Service agent dùng cổng nội bộ và có thể scale bằng `--scale agent=3`. Nginx chuyển request vào service agent qua mạng chung. Thêm ID instance vào log hoặc header để thấy replica xử lý request. | Dùng `docker compose ps` để thấy ba replica. Gọi qua Nginx và xem nhiều instance nhận request. Dùng cùng session qua các replica nếu đã làm history. Kiểm tra hạn mức vẫn dùng chung và thử dừng một replica để quan sát hành vi. |
