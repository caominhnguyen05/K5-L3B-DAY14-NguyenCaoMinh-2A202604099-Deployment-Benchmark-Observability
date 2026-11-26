"""
ADVANCED — Stateless Agent với Redis Session

Stateless = agent không giữ state trong memory.
Mọi state (session, conversation history) lưu trong Redis.

Tại sao stateless quan trọng khi scale?
  Instance 1: User A gửi request 1 → lưu session trong memory
  Instance 2: User A gửi request 2 → KHÔNG có session! Bug!

  ✅ Giải pháp: Lưu session trong Redis
  Bất kỳ instance nào cũng đọc được session của user.

Demo:
  docker compose up
  # Sau đó test multi-turn conversation
  python test_stateless.py
"""
import os
import json
import time
import socket
import logging
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager


from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import redis
from utils.mock_llm import ask

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

START_TIME = time.time()
# Trong Docker, hostname = container ID → biết request do container nào xử lý
INSTANCE_ID = os.getenv("INSTANCE_ID", f"instance-{socket.gethostname()[:12]}")

# ──────────────────────────────────────────────────────────
# Redis — nơi DUY NHẤT giữ state
#
# ❌ Anti-pattern (đã bỏ): fallback sang dict trong RAM khi không có Redis.
#    Mỗi instance có RAM riêng → session của user bị "chia mảnh" giữa các
#    instance và mất khi container restart.
# ✅ Không có Redis → /ready trả 503, /chat trả 503 (LB không route vào).
#    redis-py tự kết nối lại khi Redis lên, không cần restart app.
# ──────────────────────────────────────────────────────────
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_redis = redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2,
)

SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", 3600))
MAX_HISTORY = 20  # giữ tối đa 20 messages (10 turns)


def _history_key(session_id: str) -> str:
    return f"history:{session_id}"


# ──────────────────────────────────────────────────────────
# Session Storage (Redis list — stateless-compatible)
# ──────────────────────────────────────────────────────────

def append_to_history(session_id: str, role: str, content: str) -> None:
    """
    Thêm message vào history bằng RPUSH (atomic).

    Không đọc → sửa → ghi lại cả JSON như trước: khi 2 instance cùng xử lý
    một session, cách đó làm mất message (lost update). RPUSH + LTRIM + EXPIRE
    chạy trong một MULTI/EXEC transaction nên an toàn khi có nhiều instance.
    """
    message = json.dumps({
        "role": role,
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "served_by": INSTANCE_ID,
    })
    key = _history_key(session_id)
    pipe = _redis.pipeline(transaction=True)
    pipe.rpush(key, message)
    pipe.ltrim(key, -MAX_HISTORY, -1)
    pipe.expire(key, SESSION_TTL_SECONDS)
    pipe.execute()


def load_history(session_id: str) -> list[dict]:
    """Đọc history từ Redis — instance nào đọc cũng thấy cùng dữ liệu."""
    return [json.loads(m) for m in _redis.lrange(_history_key(session_id), 0, -1)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting instance {INSTANCE_ID} (storage: Redis at {REDIS_URL})")
    try:
        _redis.ping()
        logger.info("✅ Connected to Redis")
    except redis.RedisError as e:
        # Không fallback sang RAM — chỉ báo not-ready cho tới khi Redis lên
        logger.warning(f"⚠️  Redis not available yet: {e}")
    yield
    logger.info(f"Instance {INSTANCE_ID} shutting down")
    _redis.close()


app = FastAPI(
    title="Stateless Agent",
    version="4.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(redis.RedisError)
async def redis_unavailable(request, exc):
    """Redis down → 503 (nginx có proxy_next_upstream http_503), không crash 500."""
    from fastapi.responses import JSONResponse
    logger.error(f"Redis error: {exc}")
    return JSONResponse(status_code=503, content={"detail": "Session store unavailable"})


# ──────────────────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str
    session_id: str | None = None  # None = tạo session mới


# ──────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────

@app.post("/chat")
def chat(body: ChatRequest):
    """
    Multi-turn conversation với session management.

    Gửi session_id trong các request tiếp theo để tiếp tục cuộc trò chuyện.
    Agent có thể chạy trên bất kỳ instance nào — state trong Redis, không có
    biến global nào giữ dữ liệu của user.

    (def thay vì async def: mock LLM dùng time.sleep blocking → FastAPI chạy
    trong threadpool, không block event loop.)
    """
    # Tạo hoặc dùng session hiện có
    session_id = body.session_id or str(uuid.uuid4())

    # Thêm câu hỏi vào history (Redis)
    append_to_history(session_id, "user", body.question)

    # Đọc lại toàn bộ history từ Redis — đây là context gửi cho LLM thật.
    # (mock LLM chỉ dùng câu hỏi hiện tại)
    history = load_history(session_id)
    answer = ask(body.question)

    # Lưu response vào history (Redis)
    append_to_history(session_id, "assistant", answer)

    return {
        "session_id": session_id,
        "question": body.question,
        "answer": answer,
        "turn": sum(1 for m in history if m["role"] == "user"),
        "served_by": INSTANCE_ID,  # ← thấy rõ bất kỳ instance nào cũng serve được
        "storage": "redis",
    }


@app.get("/chat/{session_id}/history")
def get_history(session_id: str):
    """Xem conversation history của một session."""
    messages = load_history(session_id)
    if not messages:
        raise HTTPException(404, f"Session {session_id} not found or expired")
    return {
        "session_id": session_id,
        "messages": messages,
        "count": len(messages),
        "served_by": INSTANCE_ID,
    }


@app.delete("/chat/{session_id}")
def delete_session(session_id: str):
    """Xóa session (user logout)."""
    _redis.delete(_history_key(session_id))
    return {"deleted": session_id}


# ──────────────────────────────────────────────────────────
# Health / Metrics
# ──────────────────────────────────────────────────────────

def _redis_ok() -> bool:
    try:
        return bool(_redis.ping())
    except redis.RedisError:
        return False


@app.get("/health")
def health():
    """Liveness: process còn sống. Redis down → 'degraded' nhưng vẫn 200
    (restart container không sửa được Redis)."""
    redis_ok = _redis_ok()
    return {
        "status": "ok" if redis_ok else "degraded",
        "instance_id": INSTANCE_ID,
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "storage": "redis",
        "redis_connected": redis_ok,
    }


@app.get("/ready")
def ready():
    """Readiness: không có Redis thì không phục vụ được → 503."""
    if not _redis_ok():
        raise HTTPException(503, "Redis not available")
    return {"ready": True, "instance": INSTANCE_ID}


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
