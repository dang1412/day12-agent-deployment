# Day 12 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found
1. **API key hardcode trong code** — `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL` chứa password plain-text; nếu push lên GitHub là lộ ngay.
2. **Không có config management** — `DEBUG`, `MAX_TOKENS` được viết thẳng vào code, không đọc từ environment variables.
3. **Dùng `print` thay vì proper logging** — kể cả print ra secret (`OPENAI_API_KEY`) trong log, không có log level hay structured format.
4. **Không có health check endpoint** — platform (Railway/Render/K8s) không thể biết app có đang sống hay không để restart khi crash.
5. **Port cứng & bind localhost** — `host="localhost"` không chạy được trong container; `port=8000` cứng, không đọc `PORT` env var mà cloud platform inject vào.
6. **`reload=True` trong production** — chế độ debug reload chỉ dùng cho dev, lãng phí tài nguyên và tiềm ẩn rủi ro trên production.

### Exercise 1.3: Comparison table
| Feature | Develop (`basic/app.py`) | Production (`advanced/app.py`) | Why Important? |
|---------|--------------------------|--------------------------------|----------------|
| Config  | Hardcode trực tiếp trong code (`OPENAI_API_KEY = "sk-..."`) | Đọc từ env vars qua `config.py` (dataclass `Settings`) | Tránh lộ secret, dễ thay đổi giữa môi trường |
| Logging | `print(f"[DEBUG] ...")` kể cả in ra secret | Structured JSON logging với `logging` module, log level linh hoạt | Dễ parse trong log aggregator (Datadog, Loki), không lộ secret |
| Health check | Không có | `/health` (liveness) và `/ready` (readiness) | Cloud platform dùng để biết khi nào cần restart hoặc route traffic |
| Host binding | `host="localhost"` | `host="0.0.0.0"` (đọc từ `HOST` env) | `localhost` chỉ chạy được trên máy local, trong container phải bind `0.0.0.0` |
| Port | Hardcode `port=8000` | Đọc từ `PORT` env var (`int(os.getenv("PORT", "8000"))`) | Railway/Render/Cloud Run inject `PORT` tự động |
| Lifecycle | Không có | `lifespan` context manager (startup + graceful shutdown) | Đảm bảo đóng kết nối DB/model sạch sẽ khi scale down |
| CORS | Không có | Middleware chỉ cho phép origins từ config | Bảo mật API, tránh bị gọi từ domain không mong muốn |

## Part 2: Docker

### Exercise 2.1: Dockerfile questions (develop — single-stage)
1. **Base image:** `python:3.11` — full Python distribution (~1 GB), bao gồm mọi tool nhưng nặng.
2. **Working directory:** `/app`
3. **Tại sao copy `requirements.txt` trước rồi mới copy code?** — Tận dụng Docker layer cache: nếu code thay đổi nhưng dependencies không đổi, Docker skip bước `pip install` → build nhanh hơn.
4. **CMD:** `["python", "app.py"]` — khởi chạy app khi container start.

### Exercise 2.2: Dockerfile questions (production — multi-stage)
1. **Stage 1 (builder):** `python:3.11-slim` — cài `gcc`, `libpq-dev` rồi `pip install --user` toàn bộ dependencies vào `/root/.local`.
2. **Stage 2 (runtime):** `python:3.11-slim` — chỉ copy `/root/.local` từ builder và source code; **không** mang theo build tools → image nhỏ hơn và sạch hơn.
3. **Non-root user:** Tạo `appuser` và chạy với user đó — security best practice, giảm attack surface nếu container bị compromise.
4. **Lợi ích multi-stage:** Image cuối không chứa `gcc`, `pip`, build cache → nhỏ hơn đáng kể, giảm thời gian pull và bề mặt tấn công.

### Exercise 2.3: Image size comparison
- Develop (`python:3.11` single-stage): **~1.1 GB**
- Production (`python:3.11-slim` multi-stage): **~200–250 MB**
- Difference: **~75–80% nhỏ hơn**

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment
- URL: https://lab12-agent-production-4620.up.railway.app/health
- Screenshot: 

![Railway Deployment](deploy-railway.png)

## Part 4: API Security

### Exercise 4.1-4.3: Test results

**Lấy token (Exercise 4.1 — Authentication):**
```bash
# Lấy JWT token
curl -X POST http://localhost:8000/auth/token \
     -H "Content-Type: application/json" \
     -d '{"username": "student", "password": "demo123"}'
# → {"access_token": "<jwt>", "token_type": "bearer", "role": "user"}

# Gọi /ask với token hợp lệ → 200 OK
curl -H "Authorization: Bearer <jwt>" \
     -X POST http://localhost:8000/ask \
     -H "Content-Type: application/json" \
     -d '{"question": "what is docker?"}'
# → {"answer": "..."}

# Gọi không có token → 401 Unauthorized
curl -X POST http://localhost:8000/ask \
     -H "Content-Type: application/json" \
     -d '{"question": "hack me"}'
# → {"detail": "Authentication required. Include: Authorization: Bearer <token>"}
```

**Rate limiting (Exercise 4.2):**
```bash
# Gửi 11 requests liên tiếp với cùng token (limit: 10 req/phút cho user)
for i in $(seq 1 11); do
  curl -s -o /dev/null -w "%{http_code}\n" \
       -H "Authorization: Bearer <jwt>" \
       -X POST http://localhost:8000/ask \
       -H "Content-Type: application/json" \
       -d '{"question": "test"}'
done
# Request 1–10: 200
# Request 11:   429 Too Many Requests
# Header: X-RateLimit-Limit: 10, X-RateLimit-Remaining: 0
```

**Role-based access (Exercise 4.3):**
```bash
# student (role=user) gọi admin endpoint → 403 Forbidden
curl -H "Authorization: Bearer <student_jwt>" \
     http://localhost:8000/admin/stats
# → {"detail": "Admin access required"}

# teacher (role=admin) → 200 OK
curl -H "Authorization: Bearer <teacher_jwt>" \
     http://localhost:8000/admin/stats
# → {"total_requests": ..., "users": [...]}
```

### Exercise 4.4: Cost guard implementation

**Cách tiếp cận (file `cost_guard.py`):**

- **Đếm token per user per ngày**: Mỗi request ghi lại `input_tokens` và `output_tokens` vào `UsageRecord` (key = `user_id + ngày`). Ngày mới tự động reset counter.
- **Tính chi phí**: Dùng giá thực tế GPT-4o-mini — `$0.15/1M input tokens` và `$0.60/1M output tokens`.
- **Hai tầng giới hạn**:
  - `daily_budget_usd = $1.0` per user/ngày
  - `global_daily_budget_usd = $10.0` tổng toàn hệ thống/ngày
- **Cảnh báo sớm**: Khi dùng ≥ 80% budget → log warning (không block), giúp ops team phát hiện trước khi hết tiền.
- **Block khi vượt budget**: Raise `HTTP 429` với message rõ ràng, kèm thông tin chi phí đã dùng.
- **Lưu ý production**: Hiện dùng in-memory dict → cần thay bằng Redis để hoạt động đúng khi scale nhiều instance.

## Part 5: Scaling & Reliability

### Exercise 5.1-5.5: Implementation notes

**Exercise 5.1 — Vấn đề stateful agent khi scale:**

Nếu session/conversation history lưu trong memory của từng instance, khi scale lên nhiều instance (hoặc instance restart), request tiếp theo của cùng user có thể đến instance khác → mất toàn bộ context. Đây là vấn đề cốt lõi của stateful architecture.

**Exercise 5.2 — Giải pháp Stateless + Redis:**

Mọi session được lưu ngoài instance vào **Redis** với TTL 1 giờ:
```python
# Lưu session
redis.setex(f"session:{session_id}", 3600, json.dumps(data))

# Load session (bất kỳ instance nào cũng đọc được)
data = redis.get(f"session:{session_id}")
```
Instance chỉ là compute, không giữ state → có thể scale lên/xuống tự do.

**Exercise 5.3 — Docker Compose scaling:**

```bash
docker compose up --scale agent=3
```
Kiến trúc: **Nginx (load balancer)** → **3 Agent instances** → **Redis**
- Nginx dùng round-robin phân phối request
- Tất cả instances kết nối chung một Redis
- `served_by` trong response cho thấy mỗi request đến instance khác nhau nhưng history vẫn liên tục

**Exercise 5.4 — Test kết quả stateless:**

```
Session ID: abc123...

Request 1: [instance-a1b2c3]  Q: What is Docker?
Request 2: [instance-d4e5f6]  Q: Why do we need containers?
Request 3: [instance-a1b2c3]  Q: What is Kubernetes?
...
Instances used: {'instance-a1b2c3', 'instance-d4e5f6', 'instance-g7h8i9'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
[user]: What is Docker?...
[assistant]: Docker is a containerization platform...
```

**Exercise 5.5 — Health check & restart policy:**

```yaml
healthcheck:
  test: ["CMD", "python", "-c",
         "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
  interval: 15s
  timeout: 5s
  retries: 3
restart: unless-stopped
```
Khi một instance crash, Docker tự restart. Nginx ngừng route traffic đến instance unhealthy dựa trên health check → zero downtime với ít nhất 2 instances còn sống.