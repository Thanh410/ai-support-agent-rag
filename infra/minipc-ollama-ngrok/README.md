# Mini PC 24/7 Local AI Gateway (Ollama + NGINX Bearer Auth + ngrok Static Domain)

Bộ cấu hình này đưa **Ollama** trên Mini PC Windows (64GB RAM) ra Internet an toàn 24/7 qua **ngrok Free Static Domain** (miễn phí, không cần mua tên miền) và bọc **NGINX Bearer Auth** (chỉ mở `/api/chat`, `/api/embeddings`, `/api/tags`; chặn toàn bộ `/api/pull`, `/api/delete`, `/api/create`).

## 4 bước cài đặt trên Mini PC

### Bước 1: Cấu hình Windows chạy 24/7 & tải model
Mở PowerShell (Run as Administrator) trên Mini PC:
```powershell
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0

[Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:11434", "Machine")
[Environment]::SetEnvironmentVariable("OLLAMA_KEEP_ALIVE", "24h", "Machine")
[Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL", "2", "Machine")
```
Khởi động lại Ollama rồi tải 2 model tối ưu cho 64GB RAM:
```powershell
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

### Bước 2: Lấy ngrok Free Static Domain (miễn phí 100%)
1. Đăng nhập https://dashboard.ngrok.com
2. Copy **Authtoken** tại mục *Your Authtoken*.
3. Vào mục **Domains → New Domain** để claim miễn phí 1 domain cố định (dạng `xxx.ngrok-free.app`).

### Bước 3: Điền `.env` và chạy 24/7 bằng Docker
Copy file `.env.example` thành `.env`, điền `NGROK_AUTHTOKEN`, `NGROK_STATIC_DOMAIN`, và đặt `OLLAMA_API_KEY` ngẫu nhiên dài >= 32 ký tự, sau đó chạy:
```powershell
docker compose up -d
```

### Bước 4: Test xác thực từ bất kỳ máy nào
- Không có key (phải trả `401 Unauthorized`):
  ```powershell
  curl.exe -i -H "ngrok-skip-browser-warning: true" "https://<NGROK_STATIC_DOMAIN>/api/tags"
  ```
- Có đúng key (phải trả `200 OK` kèm danh sách model):
  ```powershell
  curl.exe -H "ngrok-skip-browser-warning: true" -H "Authorization: Bearer <OLLAMA_API_KEY>" "https://<NGROK_STATIC_DOMAIN>/api/tags"
  ```

### Bước 5: Nối vào Vercel Live Demo (`ai-support-agent-rag-api`)
Gửi cho Orchestrator (hoặc tự điền trong Vercel Project Settings → Environment Variables):
- `LLM_PROVIDER=ollama`
- `OLLAMA_BASE_URL=https://<NGROK_STATIC_DOMAIN>`
- `OLLAMA_API_KEY=<OLLAMA_API_KEY>`
- `OLLAMA_MODEL=qwen2.5:7b`
- `OLLAMA_EMBEDDING_MODEL=nomic-embed-text`
- `OLLAMA_TIMEOUT_SECONDS=45`
