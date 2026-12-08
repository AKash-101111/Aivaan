# Aivaan

**Discover. Learn. Explore.**

Aivaan is a full-stack AI knowledge assistant built with React, TypeScript, Tailwind CSS, FastAPI, Supabase, and the official Google GenAI SDK (`google-genai`). Users can ask questions on any subject, receive structured Markdown responses with syntax-highlighted code, manage their conversation history, and configure their own Google Gemini API key directly from the application settings (Bring Your Own Key — BYOK).

---

## Features

- **Authentication**: Email/password sign-up & login, Google OAuth, forgot/reset password, session persistence, and automatic profile creation via Supabase Auth.
- **Conversational AI**: Multi-turn context-aware chat powered by Google Gemini cloud models, Markdown & GitHub Flavored Markdown rendering, syntax-highlighted code blocks with copy buttons, copy response, regenerate, and retry.
- **Bring Your Own Key (BYOK)**: Users configure, test, update, and remove their own Gemini API key from **Settings → API Integration** without editing code, `.env` files, or redeploying.
- **Security**: Backend-only Gemini calls, Fernet symmetric encryption for stored API keys, masked key display (`••••••••ABCD`), Supabase Row Level Security (RLS), JWT verification on every protected endpoint, per-user ownership checks, and XSS-safe Markdown rendering.
- **Quota & Error Handling**: Dedicated inline error cards for `429 — Resource exhausted` quota limits with one-click **Update API key** and **Retry** actions that never duplicate user messages.
- **Themes & Preferences**: Light, Dark, and System themes, preferred response language, and persistent vs. temporary chat history toggle.

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | React 18, Vite, TypeScript, Tailwind CSS, React Router, Lucide React, React Markdown, `remark-gfm`, `rehype-highlight`, Supabase JS SDK |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic, `google-genai`, Supabase Python SDK, `cryptography` (Fernet), `python-dotenv` |
| **Database & Auth** | Supabase PostgreSQL, Supabase Auth (Email/Password + Google OAuth), Row Level Security |
| **Deployment** | Vercel (Frontend), Render (Backend), Supabase (Database & Auth), GitHub |

---

## System Architecture

```mermaid
flowchart LR
    U[User Browser] -->|HTTPS| V[React Frontend - Vercel]
    V -->|Auth & Session| SA[Supabase Auth]
    V -->|REST API + JWT| R[FastAPI Backend - Render]
    R -->|Verify JWT| SA
    R -->|SQL / Service Role| DB[(Supabase PostgreSQL)]
    R -->|Decrypt User Key + Generate| G[Google Gemini API]
```

### Communication Flow
1. **Authentication**: The React frontend authenticates users directly with **Supabase Auth** (Email/Password or Google OAuth) and receives a JWT access token.
2. **Protected Requests**: Every API request from the frontend to FastAPI includes `Authorization: Bearer <access_token>`.
3. **Authorization**: FastAPI verifies the JWT with Supabase Auth, extracts the authenticated `user_id`, and enforces ownership on all database operations.
4. **AI Generation**: FastAPI loads the user's encrypted Gemini API key from `api_settings`, decrypts it in memory using `API_KEY_ENCRYPTION_SECRET`, and calls the **Google Gemini API** via `google-genai`.

---

## Database ER Diagram

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "1:1"
    AUTH_USERS ||--o| API_SETTINGS : "1:0..1"
    AUTH_USERS ||--o{ CHAT_SESSIONS : "1:N"
    CHAT_SESSIONS ||--o{ MESSAGES : "1:N"

    PROFILES {
        uuid id PK
        text full_name
        text avatar_url
        text theme
        text preferred_language
        boolean chat_history_enabled
        timestamptz created_at
        timestamptz updated_at
    }

    API_SETTINGS {
        uuid id PK
        uuid user_id UK
        text provider
        text encrypted_api_key
        text key_last_four
        text selected_model
        timestamptz created_at
        timestamptz updated_at
    }

    CHAT_SESSIONS {
        uuid id PK
        uuid user_id FK
        text title
        timestamptz created_at
        timestamptz updated_at
    }

    MESSAGES {
        uuid id PK
        uuid session_id FK
        text role
        text content
        text model
        text status
        timestamptz created_at
    }
```

---

## Project Folder Structure

```text
aivaan/
├── frontend/
│   ├── public/
│   │   └── logo.svg
│   ├── src/
│   │   ├── components/
│   │   │   ├── auth/
│   │   │   ├── chat/
│   │   │   ├── layout/
│   │   │   ├── settings/
│   │   │   └── ui/
│   │   ├── context/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── types/
│   │   ├── utils/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── index.css
│   ├── .env.example
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   └── vercel.json
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── dependencies/
│   │   ├── routers/
│   │   ├── schemas/
│   │   └── services/
│   ├── tests/
│   ├── main.py
│   ├── requirements.txt
│   └── .env.example
├── database/
│   └── schema.sql
├── .gitignore
├── README.md
└── render.yaml
```

---

## Prerequisites

- **Node.js** 18+ and **npm**
- **Python** 3.11+
- **Git**
- A **Supabase** account
- A **Google Gemini API key** from [Google AI Studio](https://aistudio.google.com/apikey) (entered in the app's Settings page after signing in)

---

## Supabase & Google OAuth Setup

### 1. Create a Supabase Project
1. Go to [supabase.com](https://supabase.com) and create a new project.
2. Open **Project Settings → API** and copy:
   - **Project URL** (`SUPABASE_URL` / `VITE_SUPABASE_URL`)
   - **Publishable / Anon Key** (`VITE_SUPABASE_PUBLISHABLE_KEY`)
   - **Secret / Service Role Key** (`SUPABASE_SECRET_KEY` — backend only, never expose to frontend)

### 2. Execute the Database Schema
1. Open **SQL Editor** in your Supabase dashboard.
2. Copy the contents of [`database/schema.sql`](database/schema.sql) and run it.
3. Verify that `profiles`, `api_settings`, `chat_sessions`, and `messages` tables are created with Row Level Security enabled.

### 3. Configure Email Authentication & Redirect URLs
1. Go to **Authentication → Providers → Email** and ensure Email provider is enabled.
2. Go to **Authentication → URL Configuration**:
   - **Site URL**: `http://localhost:5173` (update to your Vercel URL in production, or add both in Redirect URLs).
   - **Redirect URLs**: Add:
     - `http://localhost:5173/auth/callback`
     - `http://localhost:5173/reset-password`
     - `https://your-vercel-app.vercel.app/auth/callback`
     - `https://your-vercel-app.vercel.app/reset-password`

### 4. Configure Google OAuth
1. In **Google Cloud Console**, create an OAuth 2.0 Client ID (Web application).
2. Add the Supabase callback URL (`https://<your-project-ref>.supabase.co/auth/v1/callback`) as an Authorized Redirect URI.
3. In **Supabase → Authentication → Providers → Google**, enable Google and paste your Google Client ID and Client Secret.

---

## Environment Variables Setup

### Generate Encryption Key
Run this command in your terminal to generate a valid Fernet encryption key for `API_KEY_ENCRYPTION_SECRET`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Backend (`backend/.env`)
Copy `backend/.env.example` to `backend/.env` and fill in your values:

```env
SUPABASE_URL=your_supabase_project_url
SUPABASE_SECRET_KEY=your_supabase_secret_key
API_KEY_ENCRYPTION_SECRET=your_fernet_encryption_key
FRONTEND_URL=http://localhost:5173
APP_ENV=development
```

> **Note:** `GEMINI_API_KEY` is intentionally **not** required in `backend/.env` because each user configures their own Gemini API key in **Settings → API Integration**.

### Frontend (`frontend/.env`)
Copy `frontend/.env.example` to `frontend/.env` and fill in your values:

```env
VITE_API_URL=http://localhost:8000
VITE_SUPABASE_URL=your_supabase_project_url
VITE_SUPABASE_PUBLISHABLE_KEY=your_supabase_publishable_key
```

---

## Local Development Setup (Windows)

Start the **backend** first, then the **frontend**.

### 1. Start the FastAPI Backend

**PowerShell:**
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

**Command Prompt (CMD):**
```cmd
cd backend
python -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

- Backend URL: `http://localhost:8000`
- Swagger API Docs: `http://localhost:8000/docs`

### 2. Start the React Frontend
Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

- Frontend URL: `http://localhost:5173`

### 3. Configure Your Gemini API Key in the App
1. Open `http://localhost:5173` and sign up or sign in.
2. Click **Settings** in the bottom-left sidebar and open **API Integration**.
3. Paste your Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
4. Click **Test connection** to validate the key and load available Gemini models.
5. Choose a model (e.g., `Gemini 2.5 Flash`) and click **Save & Apply**.

---

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Root service status |
| `GET` | `/health` | Health check for Render |
| `GET` | `/api/profile` | Get authenticated user profile |
| `PATCH` | `/api/profile` | Update name, theme, language, or history preference |
| `GET` | `/api/settings` | Get masked API key status & selected model |
| `POST` | `/api/settings/test` | Validate a Gemini API key and list supported models |
| `PUT` | `/api/settings/api-key` | Encrypt and save API key and/or model selection |
| `DELETE` | `/api/settings/api-key` | Remove saved API key |
| `GET` | `/api/settings/models` | List supported Gemini models |
| `GET` | `/api/chats` | List user's chat sessions |
| `POST` | `/api/chats` | Create a new chat session |
| `GET` | `/api/chats/{chat_id}` | Get a specific chat session |
| `PATCH` | `/api/chats/{chat_id}` | Rename a chat session |
| `DELETE` | `/api/chats/{chat_id}` | Delete a chat session and its messages |
| `GET` | `/api/chats/{chat_id}/messages` | List messages in a chat session |
| `POST` | `/api/chats/{chat_id}/messages` | Send a message and generate Gemini response |
| `POST` | `/api/chats/{chat_id}/messages/{message_id}/retry` | Retry a failed assistant message without duplicating user prompt |
| `POST` | `/api/chats/{chat_id}/messages/{message_id}/regenerate` | Regenerate an assistant response |

---

## Deployment Guide

### 1. Upload to GitHub
```bash
git init
git add .
git commit -m "Initial commit: Aivaan full-stack application"
git branch -M main
git remote add origin https://github.com/<your-username>/aivaan.git
git push -u origin main
```

### 2. Deploy Backend to Render
1. In Render, create a **New Web Service** connected to your GitHub repo (or use `render.yaml`).
2. Settings:
   - **Root Directory**: `backend`
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`
3. Add Environment Variables:
   - `SUPABASE_URL`
   - `SUPABASE_SECRET_KEY`
   - `API_KEY_ENCRYPTION_SECRET` (same stable Fernet key)
   - `FRONTEND_URL` (`https://your-vercel-app.vercel.app`)
   - `APP_ENV` (`production`)

### 3. Deploy Frontend to Vercel
1. In Vercel, import your GitHub repository.
2. Settings:
   - **Framework Preset**: `Vite`
   - **Root Directory**: `frontend`
   - **Install Command**: `npm install`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
3. Add Environment Variables:
   - `VITE_API_URL` (`https://your-backend.onrender.com`)
   - `VITE_SUPABASE_URL`
   - `VITE_SUPABASE_PUBLISHABLE_KEY`
4. After deployment, update `FRONTEND_URL` on Render and Redirect URLs in Supabase Auth to match your live Vercel domain.

---

## Troubleshooting & Quota Errors

- **429 — Resource exhausted (`API limit reached`)**: Your Gemini API key has hit its rate or daily quota limit. Wait for quota reset or click **Update API key** in the error card to enter a key from a different Google Cloud project, then click **Retry**. Note that keys under the same Google Cloud project may share quotas.
- **CORS Error in Production**: Ensure `FRONTEND_URL` in Render matches your exact Vercel origin (e.g., `https://aivaan.vercel.app`, no trailing slash).
- **Render Cold Starts**: Free-tier Render services sleep after inactivity; the first request after idle may take 30–50 seconds.

---

## Security Considerations

- Never commit `.env` files or expose `SUPABASE_SECRET_KEY` / `API_KEY_ENCRYPTION_SECRET` to the frontend.
- `api_settings` has client access revoked via RLS so encrypted keys are only readable by the backend.
- AI responses are rendered without raw HTML execution (`react-markdown` without `rehype-raw`) to prevent XSS.
- **Known Limitation**: Per-user rate limiting in `backend/app/core/security.py` uses an in-memory sliding window per process; multi-worker or multi-instance production deployments should use Redis-backed rate limiting.

---

## Testing Checklist

- [ ] Backend unit & API tests pass (`pytest` in `backend/`)
- [ ] Frontend TypeScript & production build pass (`npm run build` in `frontend/`)
- [ ] Email signup/login and Google OAuth redirect work with your Supabase project
- [ ] Gemini API key test, save, and chat generation work with your Gemini key
