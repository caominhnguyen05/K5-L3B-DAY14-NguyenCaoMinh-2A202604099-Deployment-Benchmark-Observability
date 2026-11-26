"""
BASIC — Health Check + Graceful Shutdown

Hai tính năng tối thiểu cần có trước khi deploy:
  1. GET /health  — liveness: "agent có còn sống không?"
  2. GET /ready   — readiness: "agent có sẵn sàng nhận request chưa?"
  3. Graceful shutdown: hoàn thành request hiện tại trước khi tắt

Chạy:
    python app.py

Test health check:
    curl http://localhost:8000/health
    curl http://localhost:8000/ready

Simulate shutdown:
    # Trong terminal khác
    kill -SIGTERM <pid>
    # Xem agent log graceful shutdown message
"""
import os
import sys
import time
import signal
import asyncio
import logging
import contextlib
from datetime import datetime, timezone
from contextlib import asynccontextmanager


from fastapi import FastAPI, HTTPException
import uvicorn
from utils.mock_llm import ask

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

START_TIME = time.time()
_is_ready = False
_in_flight_requests = 0  # đếm số request đang xử lý


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_ready

    # ── Startup ──
    logger.info("Agent starting up...")
    logger.info("Loading model and checking dependencies...")
    time.sleep(0.2)  # simulate startup time
    _is_ready = True
    logger.info("✅ Agent is ready!")

    yield

    # ── Shutdown ──
    _is_ready = False
    logger.info("🔄 Graceful shutdown initiated...")

    # 2. Chờ request đang xử lý hoàn thành (uvicorn đã chờ trước khi gọi
    #    lifespan shutdown; vòng này là lớp bảo vệ thêm). Dùng asyncio.sleep
    #    để không block event loop.
    timeout = 30
    elapsed = 0
    while _in_flight_requests > 0 and elapsed < timeout:
        logger.info(f"Waiting for {_in_flight_requests} in-flight requests...")
        await asyncio.sleep(1)
        elapsed += 1

    # 3. Đóng connections
    close_connections()
    logger.info("✅ Shutdown complete")


def close_connections():
    """
    Đóng tài nguyên dùng chung: DB pool, Redis client, HTTP client tới LLM...
    App demo chưa mở connection thật nào nên chỉ log; trong production gọi
    vd. redis_client.close(), db_pool.close(), await http_client.aclose().
    """
    logger.info("Closing connections (DB / Redis / HTTP clients)...")


app = FastAPI(title="Agent — Health Check Demo", lifespan=lifespan)


@app.middleware("http")
async def track_requests(request, call_next):
    """Theo dõi số request đang xử lý."""
    global _in_flight_requests
    _in_flight_requests += 1
    try:
        response = await call_next(request)
        return response
    finally:
        _in_flight_requests -= 1


# ──────────────────────────────────────────────────────────
# Business Logic
# ──────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {"message": "AI Agent with health checks!"}


@app.post("/ask")
async def ask_agent(question: str):
    if not _is_ready:
        raise HTTPException(503, "Agent not ready")
    # mock LLM dùng time.sleep (blocking) → chạy trong thread để không block
    # event loop (nhiều request song song + shutdown vẫn xử lý được)
    return {"answer": await asyncio.to_thread(ask, question)}


# ──────────────────────────────────────────────────────────
# HEALTH CHECKS — Phần quan trọng nhất của file này
# ──────────────────────────────────────────────────────────

@app.get("/health")
def health():
    """
    LIVENESS PROBE — "Agent có còn sống không?"

    Cloud platform (Railway, Render, K8s) gọi endpoint này định kỳ.
    Nếu trả về non-200 hoặc timeout → platform restart container.

    Nên trả về:
    - status: "ok" hoặc "degraded"
    - uptime: seconds
    - version: để biết đang chạy version nào
    """
    uptime = round(time.time() - START_TIME, 1)

    # Kiểm tra dependencies quan trọng
    checks = {}

    # Check memory (ví dụ đơn giản)
    try:
        import psutil
        mem = psutil.virtual_memory()
        checks["memory"] = {
            "status": "ok" if mem.percent < 90 else "degraded",
            "used_percent": mem.percent,
        }
    except ImportError:
        checks["memory"] = {"status": "ok", "note": "psutil not installed"}

    overall_status = "ok" if all(
        v.get("status") == "ok" for v in checks.values()
    ) else "degraded"

    return {
        "status": overall_status,
        "uptime_seconds": uptime,
        "version": "1.0.0",
        "environment": os.getenv("ENVIRONMENT", "development"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }


@app.get("/ready")
def ready():
    """
    READINESS PROBE — "Agent có sẵn sàng nhận request chưa?"

    Load balancer dùng endpoint này để quyết định có route
    traffic vào instance này không.

    Trả về 503 khi:
    - Đang khởi động (model chưa load xong)
    - Đang shutdown
    - Database/dependencies chưa connect
    """
    if not _is_ready:
        raise HTTPException(
            status_code=503,
            detail="Agent not ready. Check back in a few seconds.",
        )
    return {
        "ready": True,
        "in_flight_requests": _in_flight_requests,
    }


# ──────────────────────────────────────────────────────────
# GRACEFUL SHUTDOWN
# ──────────────────────────────────────────────────────────

GRACEFUL_TIMEOUT = int(os.getenv("GRACEFUL_TIMEOUT", 30))
_server: "uvicorn.Server | None" = None  # gán trong __main__


def shutdown_handler(signum, frame):
    """
    Handle SIGTERM from container orchestrator.

    SIGTERM là signal platform (Docker, K8s, Railway...) gửi khi muốn dừng
    container. Khác với SIGKILL (không thể catch được) — sau grace period
    platform sẽ gửi SIGKILL, nên phải tắt xong trong khoảng đó.

      1. Stop accepting new requests — _is_ready=False (/ready trả 503 để LB
         ngừng route, /ask trả 503) và báo uvicorn đóng listening socket.
      2. Finish current requests — uvicorn chờ các request in-flight
         (tối đa GRACEFUL_TIMEOUT giây), sau đó lifespan shutdown chạy.
      3. Close connections — lifespan shutdown gọi close_connections().
      4. Exit — server.run() return, __main__ gọi sys.exit(0).

    Nhận signal lần 2 (vd. Ctrl+C hai lần) → force exit, không chờ nữa.
    """
    global _is_ready
    sig_name = signal.Signals(signum).name

    if _server is None:
        # Server chưa chạy → không có gì để chờ
        sys.exit(0)

    if _server.should_exit:
        logger.warning(f"Received {sig_name} again - forcing exit")
        _server.force_exit = True
        return

    logger.info(f"Received {sig_name} - starting graceful shutdown "
                f"({_in_flight_requests} in-flight request(s))")
    # 1. Ngừng nhận request mới
    _is_ready = False
    # 1 + 2. uvicorn đóng socket, chờ request in-flight, rồi chạy lifespan shutdown
    _server.should_exit = True


class GracefulServer(uvicorn.Server):
    """
    uvicorn mặc định tự cài signal handler của nó (ghi đè signal.signal ở module
    level). Override capture_signals để SIGTERM/SIGINT đi vào shutdown_handler.
    """

    @contextlib.contextmanager
    def capture_signals(self):
        signal.signal(signal.SIGTERM, shutdown_handler)
        signal.signal(signal.SIGINT, shutdown_handler)
        yield


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    logger.info(f"Starting agent on port {port} (pid={os.getpid()})")
    config = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=port,
        # ✅ Thời gian tối đa chờ request in-flight khi shutdown
        timeout_graceful_shutdown=GRACEFUL_TIMEOUT,
    )
    _server = GracefulServer(config)
    _server.run()
    # 4. Exit
    logger.info("👋 Process exiting")
    sys.exit(0)
