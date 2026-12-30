# AI Web Search & Retrieval

Full-stack AI research platform combining real-time web search (**Tavily**), webpage extraction (**Crawl4AI** / BeautifulSoup), multi-format document processing (**PDF, DOCX, TXT, CSV, Markdown, HTML**), semantic vector retrieval (**ChromaDB** + **Gemini Embeddings**), grounded answer synthesis with SSE streaming (**Google Gemini `google-genai` SDK**), and user isolation (**Firebase Auth, Firestore & Storage**).

---

## Architecture

```mermaid
flowchart LR
    U["User Browser (Landing / Login / Workspace)"] --> FE["Frontend (Vercel)"]
    FE -- "HTTPS + Bearer Token / SSE" --> API["FastAPI Backend (Render)"]
    API --> T["Tavily Search API"]
    API --> C["Crawl4AI / Safe HTML Extractor"]
    API --> G["Google Gemini API & Embeddings"]
    API --> V["ChromaDB (Persistent Disk / Managed)"]
    API --> FB["Firebase Admin (Auth / Firestore / Storage)"]
```

---

## Local Setup

### Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Populate GEMINI_API_KEY, TAVILY_API_KEY, and Firebase settings in backend/.env
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/health`

### Frontend
```powershell
python -m http.server 8080 --bind 127.0.0.1
```

- Landing page: `http://127.0.0.1:8080/`
- Login page: `http://127.0.0.1:8080/login.html`
- Workspace: `http://127.0.0.1:8080/app.html`

### Run Automated Tests
```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'; python -m pytest backend/tests -v
```

---

## Complete API Reference

| Group | Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- | --- |
| Health | `GET` | `/api/health` | Public | Service status & integration flags |
| AI | `POST` | `/api/ai/generate` | Public | Direct Gemini text generation |
| AI | `POST` | `/api/ai/chat` | Public | Multi-turn contextual Gemini chat |
| Search | `POST` | `/api/search` | Public | Tavily search + grounded Gemini answer |
| Chat | `POST` | `/api/chat` | Public | Contextual chat response |
| Chat | `POST` | `/api/chat/stream` | Public | Server-Sent Events (SSE) token streaming |
| Research | `POST` | `/api/research/url` | Bearer | Validate, crawl, chunk, embed & index URL |
| Research | `GET` | `/api/research/history` | Bearer | List user's research sessions |
| Research | `GET` | `/api/research/{session_id}` | Bearer | Session metadata & status |
| Research | `POST` | `/api/research/ask` | Bearer | RAG QA over indexed URL session |
| Research | `DELETE` | `/api/research/{session_id}` | Bearer | Delete session metadata + vectors |
| Documents | `POST` | `/api/documents/upload` | Bearer | Upload, extract, embed & index document |
| Documents | `GET` | `/api/documents` | Bearer | List user's indexed documents |
| Documents | `GET` | `/api/documents/{document_id}` | Bearer | Document metadata & status |
| Documents | `POST` | `/api/documents/{document_id}/ask` | Bearer | Page-level RAG QA over document |
| Documents | `DELETE` | `/api/documents/{document_id}` | Bearer | Delete document + vectors |
| Documents | `POST` | `/api/documents/{document_id}/reprocess` | Bearer | Re-extract & re-index document |
| Library | `GET` | `/api/library` | Bearer | List user's library files |
| Library | `GET` | `/api/library/{file_id}` | Bearer | Single library file metadata |
| Library | `DELETE` | `/api/library/{file_id}` | Bearer | Delete file metadata + vectors |
| Retrieval | `POST` | `/api/retrieval/query` | Bearer | Direct user-isolated semantic search |
| Profile | `GET` | `/api/profile` | Bearer | Get/sync user profile |
| Profile | `PATCH` | `/api/profile` | Bearer | Update `fullName`, `phoneNumber`, `profileImageUrl` |
| Profile | `DELETE` | `/api/profile/avatar` | Bearer | Remove profile avatar reference |
| Chats | `GET` | `/api/chats` | Bearer | Paginated, searchable, pinned-first chat list |
| Chats | `POST` | `/api/chats` | Bearer | Create persistent chat |
| Chats | `GET` | `/api/chats/{chat_id}` | Bearer | Get chat & messages (owner only) |
| Chats | `PATCH` | `/api/chats/{chat_id}` | Bearer | Rename / pin / unpin / change mode |
| Chats | `DELETE` | `/api/chats/{chat_id}` | Bearer | Delete chat & messages |
| Chats | `POST` | `/api/chats/{chat_id}/messages` | Bearer | Append user/assistant message (auto-title) |

---

## Production Deployment Steps (Manual Account Actions Required)

### 1. Firebase (`ai-web-serach`)
1. Install Firebase CLI (`npm i -g firebase-tools`) and run `firebase login`.
2. Deploy security rules: `firebase deploy --only firestore:rules,storage` (uses `firebase.json`, `firestore.rules`, `storage.rules`).
3. Enable **Email/Password** and **Google** sign-in providers in Firebase Console → Authentication → Sign-in method.
4. Add your deployed Vercel domain to **Authorized domains**.

### 2. Backend – Render (`render.yaml`)
1. Push repository to GitHub (confirm `.env` and `firebase-config.js` remain gitignored).
2. In Render Dashboard → **New Blueprint** → select repo (reads `render.yaml`).
3. Mount persistent disk at `/var/data/chroma` (already declared in `render.yaml` so vectors survive restarts).
4. Set secret environment variables in Render Dashboard: `FRONTEND_URL`, `GEMINI_API_KEY` (rotated), `TAVILY_API_KEY` (rotated), `FIREBASE_PROJECT_ID`, `FIREBASE_CREDENTIALS_PATH`.
5. Verify `https://<your-render-service>.onrender.com/api/health` returns `200 OK`.

### 3. Frontend – Vercel (`vercel.json`)
1. Import GitHub repo in Vercel (reads `vercel.json` for clean URLs, rewrites, and security headers).
2. Set `window.API_BASE_URL` (or `VITE_API_BASE_URL` if migrated to Vite) to your deployed Render `/api` URL.
3. Never place `GEMINI_API_KEY`, `TAVILY_API_KEY`, or Firebase Admin credentials in frontend environment variables.

---

## Production Security Checklist
- [x] `GEMINI_API_KEY` & `TAVILY_API_KEY` strictly server-side in gitignored `backend/.env`
- [x] Zero hardcoded secrets in tracked source files or deploy manifests
- [x] SSRF URL validation (blocks localhost, private/loopback/link-local IPs, revalidates redirects)
- [x] File extension, MIME type, magic-byte signature, and size validation
- [x] Mandatory `user_id` ownership filtering on every vector query, chat, library, and session endpoint
- [x] `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` headers & sliding-window rate limiter
- [x] Default-deny `firestore.rules` & `storage.rules`
- [ ] **Manual action required:** Rotate plaintext API keys before public deployment
- [ ] **Manual action required:** Deploy to Firebase, Render, and Vercel with your accounts
