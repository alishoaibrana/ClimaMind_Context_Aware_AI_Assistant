# 🌍 ClimaMind — RAG AI Chatbot with Voice & Document Search

A full-stack, context-aware Retrieval-Augmented Generation (RAG) AI assistant built with **FastAPI**, **LangChain**, **Groq LLMs**, **FAISS**, and **React (Vite + Tailwind CSS)**.

Features real-time document search, Google OAuth 2.0 multi-user authentication, voice-to-text input with **Whisper Large v3 Turbo**, and persistent chat history storage using SQLite locally and PostgreSQL in production.

---

## ✨ Features

- 🧠 **Context-Aware RAG Pipeline**: Powered by LangChain, Groq LLM, and FAISS vector embeddings with history-aware query reformulation.
- 📄 **Multi-Format Document Ingestion**: Upload PDF, DOCX, TXT, XLSX, and CSV documents to index and chat with custom files dynamically.
- 🎙️ **Voice Speech-to-Text**: Real-time microphone audio recording with instant transcription powered by **Groq Whisper Large v3 Turbo**.
- 🔐 **Google OAuth 2.0 Authentication**: Secure sign-in with JWT token exchange and user-isolated data.
- 💾 **Persistent Storage**: Chat sessions, message history, and user metadata are stored locally in SQLite and can be backed by PostgreSQL in production.
- 🎨 **Modern Sleek UI**: Built with React, Tailwind CSS, Lucide icons, glassmorphism, and responsive design.

---

## 🏗️ Architecture

```
RAG-Chatbot-LangChain/
├── backend/
│   ├── main.py               # FastAPI application & API endpoints
│   ├── auth.py               # Google OAuth & JWT authentication
│   ├── models.py             # SQLAlchemy models (User, ChatSession, ChatMessage)
│   ├── database.py           # SQLite (local) / PostgreSQL (production) database engine & session factory
│   ├── document_loader.py    # Multi-format document parser & splitter
│   ├── config.py             # App configuration & environment loader
│   ├── .env.example          # Environment variables template
│   └── requirements.txt      # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── components/       # UI Components (ChatPanel, Sidebar, MessageInput, EmptyState)
│   │   ├── context/          # React Auth Context
│   │   ├── pages/            # Login & OAuth callback handlers
│   │   └── services/         # Axios API client
│   ├── package.json          # Node dependencies
│   └── tailwind.config.js    # Styling configuration
└── knowledge_base.txt        # Default global warming knowledge base
```

---

## 🚀 Quick Start

### Deployment (Render + Vercel)

#### Backend on Render
Use the project root as the Render Root Directory (leave it blank if the repo root is the service root).

```bash
# Build Command
pip install -r backend/requirements.txt

# Start Command
uvicorn backend.main:app --host 0.0.0.0 --port $PORT
```

Why this is correct:
- `backend/main.py` already bootstraps the backend directory into `sys.path`, so `from config import ...` works reliably.
- The app is started from the repo root with `backend.main:app`, which matches the existing code and allows Render to run it correctly.

#### Frontend on Vercel
Use the `frontend` folder as the Vercel project root.

```bash
# Build Command
npm install && npm run build

# Output Directory
dist
```

Add this environment variable in Vercel:

```bash
VITE_API_URL=https://your-render-backend-url.onrender.com
```

#### Neon Postgres
Set your backend env var as:

```bash
DATABASE_URL=postgresql+psycopg2://<user>:<password>@<host>/<db>?sslmode=require
```

Do not create a separate PostgreSQL database on Render for this project; use Neon Postgres and point `DATABASE_URL` to that connection string.

### 1. Backend Setup (Local Development)

```bash
# Navigate to project root
# Create and activate virtual environment
python -m venv chatbotenv
chatbotenv\Scripts\activate       # On Windows
# source chatbotenv/bin/activate  # On macOS/Linux

# Install dependencies
pip install -r backend/requirements.txt

# Configure environment variables
cp backend/.env.example backend/.env
# Open backend/.env and add your GROQ_API_KEY and Google OAuth credentials

# Start backend server
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend Setup (Local Development)

```bash
# In a second terminal:
cd frontend

# Install Node dependencies
npm install

# Start Vite dev server
npm run dev
```

### 3. Open Application
Open [http://localhost:5173](http://localhost:5173) in your browser.

---

## 🔑 Environment Configuration (`backend/.env`)

| Variable | Description |
| :--- | :--- |
| `GROQ_API_KEY` | Your Groq API key (for LLM and Whisper STT) |
| `GOOGLE_CLIENT_ID` | Google Cloud Console OAuth Client ID |
| `GOOGLE_CLIENT_SECRET`| Google Cloud Console OAuth Client Secret |
| `GOOGLE_REDIRECT_URI` | Production callback URL such as `https://your-render-backend.onrender.com/auth/google/callback` |
| `JWT_SECRET` | Secret key for signing user JWT tokens |
| `SESSION_SECRET_KEY` | Secret key for Starlette session middleware |
| `FRONTEND_URL` | Production frontend URL such as `https://your-app.vercel.app` |
| `DATABASE_URL` | Neon Postgres connection URL (`postgresql+psycopg2://...?sslmode=require`) |
| `ALLOWED_ORIGINS` | Comma-separated production origins such as `https://your-app.vercel.app` |

---

## 🛡️ License
MIT License.
