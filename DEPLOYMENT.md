# Triển khai agent Part 6 — CP6

## URL public

[Agent Part 6](https://agent-production-dcf19270.up.railway.app)

- Nền tảng **Railway**, project `lab-day14-docker`, môi trường `production`.
- Service `agent` được deploy từ `06-lab-complete/` bằng Dockerfile. Service `Redis` ở cùng môi trường và được agent truy cập qua mạng riêng của Railway.
- Đặt `ENVIRONMENT=production`, `AGENT_API_KEY` và `REDIS_URL` trong Variables của agent. `REDIS_URL` tham chiếu biến của service `Redis`. Railway cấp `PORT` khi chạy. Health check triển khai dùng `/health`.
- Dashboard dùng để lấy minh chứng. [Project](https://railway.com/project/577ab377-430a-469b-8425-f83320c20268) · [Service và bản deploy](https://railway.com/project/577ab377-430a-469b-8425-f83320c20268/service/18150861-7233-4d53-972e-783da49f3b2f?id=dc847cc3-4eab-477f-8404-118456108f18)

## Kết quả kiểm thử thực tế

Kiểm tra từ máy local ngày **26/11/2026 (GMT+7)** bằng `curl.exe` qua HTTPS.

| Request | HTTP |
|---|---:|
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` với `{"question":"Hello"}`, thiếu API key | 401 |
| `POST /ask` với `{"question":"Hello"}`, có API key hợp lệ | 200 |

## Chạy lại phép thử trong PowerShell

Chạy từ `06-lab-complete/` sau khi đăng nhập Railway CLI và liên kết thư mục với project. Đoạn lệnh chỉ hiển thị mã HTTP.

```powershell
$base = 'https://agent-production-dcf19270.up.railway.app'
$key = (railway.cmd variable list --service agent --json | ConvertFrom-Json).AGENT_API_KEY
if (-not $key) { throw 'Thiếu API key của service agent' }
curl.exe -sS -o NUL -w "GET /health: %{http_code}\n" "$base/health"
curl.exe -sS -o NUL -w "GET /ready: %{http_code}\n" "$base/ready"
'{"question":"Hello"}' | curl.exe -sS -o NUL -w "POST /ask (no key): %{http_code}\n" "$base/ask" -H 'Content-Type: application/json' --data-binary '@-'
'{"question":"Hello"}' | curl.exe -sS -o NUL -w "POST /ask (valid key): %{http_code}\n" "$base/ask" -H 'Content-Type: application/json' -H "X-API-Key: $key" --data-binary '@-'
Remove-Variable key
```

## Ảnh minh chứng

Ba ảnh dưới đây cần được chụp từ dashboard và PowerShell để hoàn tất hồ sơ nộp CP6.

- `screenshots/dashboard.png` — Canvas của project hiển thị agent và Redis.
- `screenshots/running.png` — Tab Deployments của agent hiển thị bản deploy đang chạy và URL public.
- `screenshots/test.png` — Cửa sổ PowerShell hiển thị bốn mã HTTP ở trên, với API key được giữ trong biến.
