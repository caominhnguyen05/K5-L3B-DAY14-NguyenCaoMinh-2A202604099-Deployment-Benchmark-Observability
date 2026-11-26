"""
Test script: Chứng minh stateless agent hoạt động đúng khi scale.

Kịch bản:
1. Tạo session mới
2. Gửi 5 requests liên tiếp
3. Xem "served_by" — mỗi request có thể đến instance khác
4. Xem history — tất cả đều được lưu dù instance khác nhau

Thêm --kill (Exercise 5.5 trong CODE_LAB): sau request 3, `docker stop` một
instance vừa phục vụ session, gửi tiếp request 4–5 và kiểm tra history vẫn đủ.
Cuối cùng `docker start` lại instance đó.

Chạy sau khi docker compose up:
    python test_stateless.py
    python test_stateless.py --kill
"""
import sys
import json
import subprocess
import urllib.request
import urllib.error

# Console Windows (cp1252) không in được emoji / tiếng Việt
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_URL = "http://localhost:8080"
KILL = "--kill" in sys.argv
KILL_AFTER = 3
session_id = None


def post(path: str, data: dict) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE_URL}{path}", timeout=30) as resp:
        return json.loads(resp.read())


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], check=True, capture_output=True,
                          text=True).stdout.strip()


print("=" * 60)
print("Stateless Scaling Demo" + (" (kill one instance mid-session)" if KILL else ""))
print("=" * 60)

questions = [
    "What is Docker?",
    "Why do we need containers?",
    "What is Kubernetes?",
    "How does load balancing work?",
    "What is Redis used for?",
]

instances_seen = set()
killed_container = None

for i, question in enumerate(questions, 1):
    result = post("/chat", {
        "question": question,
        "session_id": session_id,
    })

    if session_id is None:
        session_id = result["session_id"]
        print(f"\nSession ID: {session_id}\n")

    instance = result.get("served_by", "unknown")
    instances_seen.add(instance)

    print(f"Request {i}: [{instance}] turn={result.get('turn')}")
    print(f"  Q: {question}")
    print(f"  A: {result['answer'][:80]}...")
    print()

    if KILL and i == KILL_AFTER:
        # INSTANCE_ID = "instance-<container id 12 ký tự>" → docker stop được
        killed_container = instance.removeprefix("instance-")
        print(f"💥 docker stop {killed_container}  (instance vừa phục vụ request {i})")
        docker("stop", "-t", "10", killed_container)
        print("   → instance đã tắt; RAM của nó (nếu có giữ state) mất theo\n")

print("-" * 60)
print(f"Total requests: {len(questions)}")
print(f"Instances used: {instances_seen}")
print(f"✅ All requests served despite different instances!" if len(instances_seen) > 1
      else "ℹ️  Only 1 instance (scale up với: docker compose up --scale agent=3)")

# Verify history is intact
print("\n--- Conversation History ---")
history = get(f"/chat/{session_id}/history")
print(f"Total messages: {history['count']} (đọc bởi {history.get('served_by')})")
for msg in history["messages"]:
    print(f"  [{msg['role']}] ({msg.get('served_by', '?')}): {msg['content'][:50]}...")

if killed_container:
    docker("start", killed_container)
    print(f"\n🔁 docker start {killed_container} (khôi phục instance)")

expected = 2 * len(questions)
if history["count"] != expected:
    print(f"\n❌ Expected {expected} messages, got {history['count']} — state bị mất!")
    sys.exit(1)

print(f"\n✅ Session history preserved across all instances via Redis! "
      f"({expected}/{expected} messages"
      + (", kể cả sau khi kill 1 instance)" if killed_container else ")"))
