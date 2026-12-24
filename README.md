# CampusGPT: AI Knowledge Assistant for College Students

CampusGPT is a multi-college AI assistant that answers student questions directly from their college's official PDF documents—with exact page citations and zero guesswork.

---

## 1. Problem Statement

College students regularly need quick, accurate answers about **exam rules, attendance requirements, syllabi, placement policies, and official notices**. In most colleges, finding these answers is frustrating:

- **Scattered documents:** Rules live across dozens of PDFs, portals, notice boards, and WhatsApp groups.
- **Manual searching:** Students have to scroll through long handbooks just to check one deadline or rule.
- **Outdated circulars:** Old policy PDFs stay in circulation and confuse students with expired rules.

General-purpose AI chatbots (like ChatGPT) cannot solve this reliably. They do not have access to a specific college's private circulars, so they either refuse to answer or **guess (hallucinate)** wrong rules.

---

## 2. Solution & What This Project Achieves

CampusGPT solves this with a **multi-college Retrieval-Augmented Generation (RAG)** platform. Instead of relying on memory, the AI searches only a college's official, active PDFs before writing an answer.

- **Multi-College Support (Multi-Tenant Isolation):** A single CampusGPT deployment serves multiple colleges (such as **MITAOE, COEP, PICT, and VIT**). Every record and document chunk is strictly tagged and filtered by `college_id` and `department`, keeping each college's documents completely private.
- **Role-Based Workflow:**
  - **Super Admin:** Registers verified colleges, automatically fetches official logos from college websites, and reviews/verifies College Admin requests.
  - **Verified College Admin:** Manages departments and academic years, uploads official PDFs, archives outdated circulars so they stop appearing in search, and tracks unanswered student questions.
  - **Students:** Sign up using their official college email ID (for example, `name@mitaoe.ac.in`), automatically connect to their college's knowledge base, and ask questions in a real-time chat interface.
- **Zero Hallucination & Proof:** Every answer is generated strictly from active uploaded PDFs and includes the **exact source document name and page number** (which students can open in an inline PDF viewer). If the documents do not contain enough evidence, CampusGPT clearly says so instead of making up an answer.

---

## 3. Tech Stack

| Layer | Technologies Used |
| --- | --- |
| **Frontend** | React.js (Vite + Tailwind CSS, Black & White Monochrome UI, PDF.js citation viewer) |
| **Backend** | Python + FastAPI (REST APIs, Argon2 + JWT Auth, Server-Sent Events streaming) |
| **AI & RAG Pipeline** | LangChain, PyMuPDF (`fitz`), Jina Embeddings (`jina-embeddings-v3`), Groq API (`gpt-oss-120b`) |
| **Database** | MongoDB Atlas (`super_admins`, `colleges`, `college_admins`, `students`, `documents`, `chat_sessions`, `departments`, `academic_years`, `unanswered_queries`) & ChromaDB (Vector Database) |
| **Deployment** | Vercel (Frontend) & Render (Backend) |

---

## 4. Architecture Diagram

### Ingestion Flow (Onboarding & PDF Indexing)

```text
+-------------------------------------------------------------------------+
|                            INGESTION FLOW                               |
+-------------------------------------------------------------------------+

  [ Super Admin ]
        |
        | 1. Register college (college_id, domains, website)
        |    + auto-fetch official logo + approve College Admin
        v
  [ Verified College Admin ]
        |
        | 2. Upload official PDF (department + academic_year)
        v
  [ FastAPI Background Worker ]
        |
        | 3. Extract text (PyMuPDF) -> Split into chunks (LangChain)
        v
  [ Embeddings API (Jina) ]
        |
        | 4. Convert text chunks into vector embeddings
        v
  [ Vector DB (ChromaDB) ] <----------> [ MongoDB Atlas ]
    Tagged with:                          Stores document metadata,
    college_id, department,               status ("active" / "archived"),
    doc_id, filename, page_number         and indexing stage
```

### Query Flow (Student Question to Verified Answer)

```text
+-------------------------------------------------------------------------+
|                              QUERY FLOW                                 |
+-------------------------------------------------------------------------+

  [ Student ]
        |
        | 1. Sign up / Login with official college email (e.g. @mitaoe.ac.in)
        |    -> Automatically matched to verified college_id & department
        | 2. Ask a question (streamed over Server-Sent Events)
        v
  [ FastAPI Backend ]
        |
        | 3. Look up active, indexed doc_ids in MongoDB
        |    (filtered by college_id, department, status = "active")
        v
  [ Vector DB (ChromaDB) ]
        |
        | 4. Embed question & search ONLY active chunks matching
        |    college_id + department + active doc_ids (cosine >= 0.35)
        v
  [ Groq LLM ]
        |
        | 5. Generate answer strictly from retrieved PDF excerpts
        |    (or abstain if evidence is missing)
        v
  [ Student Chat UI ]
        |
        +--> Grounded Answer + Retrieval Steps + Inline PDF Page Citations
```

---

## 5. Project Structure

```text
CampusGPT/
├── .gitignore
├── README.md
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── auth.py               # Login, student/admin signup, domain routing
│   │   │   ├── college_admin.py      # PDF uploads, archive/restore, academics, reports
│   │   │   ├── student.py            # Streaming RAG chat (SSE), chat history, PDF viewer API
│   │   │   └── super_admin.py        # College onboarding, logo fetch, admin approvals
│   │   ├── core/
│   │   │   ├── academic_catalog.py   # Default departments, academic years, normalization
│   │   │   ├── config.py             # Environment variable loader and path helpers
│   │   │   ├── database.py           # MongoDB (Motor) connection and indexes
│   │   │   ├── models.py             # Pydantic request and response schemas
│   │   │   ├── security.py           # Argon2 password hashing, JWT tokens, role guards
│   │   │   └── tenant_schema.py      # MongoDB schema validators and views
│   │   ├── rag/
│   │   │   ├── ingestion.py          # PyMuPDF extraction, chunking, embeddings, ChromaDB sync
│   │   │   └── retriever.py          # Scoped vector search, table recovery, Groq citations
│   │   └── main.py                   # FastAPI app entrypoint, CORS, routers
│   ├── tests/
│   │   ├── browser.py                # End-to-end browser test runner
│   │   ├── test_academics.py         # Department & academic year isolation tests
│   │   ├── test_archive_retrieval.py # Multi-PDF archiving & active_doc_ids regression tests
│   │   ├── test_backend.py           # Auth, RBAC, and college registry tests
│   │   ├── test_college_admin.py     # Upload pipeline and visibility tests
│   │   ├── test_config.py            # Config and CORS tests
│   │   ├── test_onboarding.py        # Admin onboarding and verification tests
│   │   ├── test_registry.py          # College domain routing and seed tests
│   │   └── test_student.py           # Student chat, citations, and PDF isolation tests
│   ├── .env.example                  # Sample backend environment variables
│   ├── Procfile                      # Render production start command
│   ├── pune_colleges.json            # Seed dataset of Pune colleges
│   ├── requirements.txt              # Python dependencies
│   └── seed_colleges.py              # CLI script to seed colleges and default catalogs
└── frontend/
    ├── public/
    │   ├── campus.png                # Landing page illustration
    │   └── mark.svg                  # CampusGPT brand icon
    ├── src/
    │   ├── components/
    │   │   ├── Academics.jsx         # Manage departments and academic years
    │   │   ├── AdminLayout.jsx       # Shared sidebar, stats, and search layout
    │   │   ├── IngestionStepper.jsx  # Live PDF upload progress stepper
    │   │   ├── PdfCitationDrawer.jsx # Inline PDF viewer for cited pages
    │   │   ├── RagTraceAccordion.jsx # Expandable retrieval process steps
    │   │   └── ui.jsx                # Reusable monochrome UI primitives
    │   ├── context/
    │   │   ├── AuthContext.jsx       # Auth state and session handling
    │   │   └── api.js                # Fetch wrapper and SSE streaming client
    │   ├── pages/
    │   │   ├── CollegeAdminDashboard.jsx # Upload, archive/restore, students, unanswered queries
    │   │   ├── Login.jsx             # Role-based sign in and registration switch
    │   │   ├── RegisterAdmin.jsx     # College admin application form
    │   │   ├── RegisterStudent.jsx   # Student signup with auto-detected college departments
    │   │   ├── StudentChat.jsx       # Student Q&A workspace and chat history
    │   │   └── SuperAdminDashboard.jsx # College registry and admin approval queue
    │   ├── App.jsx                   # Role-based screen router
    │   ├── index.css                 # Monochrome design system styles
    │   └── main.jsx                  # React entrypoint
    ├── tests/
    │   └── browser.mjs               # Playwright UI end-to-end suite
    ├── .env.example                  # Sample frontend environment variables
    ├── index.html                    # HTML shell
    ├── package.json                  # Frontend scripts and dependencies
    ├── tailwind.config.js            # Tailwind theme configuration
    ├── vercel.json                   # Vercel SPA routing config
    └── vite.config.js                # Vite build and local API proxy config
```

---

## 6. Commands to Run the Project Locally

Make sure you have **Python 3.11–3.13**, **Node.js 20.19+ (or 22.12+)**, and a running **MongoDB** database (local or MongoDB Atlas).

### Step 1: Clone the repository

```bash
git clone https://github.com/pateatharva261/CampusGPT.git
cd CampusGPT
```

### Step 2: Configure environment variables

Create `backend/.env` from the template:

```bash
cp backend/.env.example backend/.env
```

Open `backend/.env` and fill in your credentials (generate a random JWT secret with `python -c "import secrets; print(secrets.token_hex(32))"`):

```dotenv
MONGODB_URL=mongodb+srv://<user>:<password>@<cluster>/CampusGpt
JWT_SECRET_KEY=<your-64-char-random-secret>
GROQ_API_KEY=<your-groq-api-key>
EMBEDDING_API_KEY=<your-jina-api-key>
```

Create `frontend/.env.local` so the Vite dev server proxies `/api` calls to FastAPI locally:

```bash
cp frontend/.env.example frontend/.env.local
```

Ensure `frontend/.env.local` contains:

```dotenv
CAMPUS_API=http://127.0.0.1:8000
VITE_API_URL=
```

### Step 3: Set up and run the Backend

Open **Terminal 1**:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

Install dependencies and start the FastAPI server:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

*(First-time setup only — run these once inside `backend/` to initialize indexes, seed the sample colleges, and create your Super Admin account:)*

```bash
python -m app.core.database
python -m seed_colleges --apply
python -m app.api.super_admin admin@example.edu
```

The backend API will run at `http://127.0.0.1:8000` (Swagger docs at `http://127.0.0.1:8000/docs`).

### Step 4: Set up and run the Frontend

Open **Terminal 2**:

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (usually `http://localhost:5173`) in your browser.

---

## 7. Live Deployment Links

- **Frontend (Live Web App):** [https://campus-gpt-three.vercel.app](https://campus-gpt-three.vercel.app)
- **Backend (Live API Docs):** [https://campusgpt-api-awlx.onrender.com/docs](https://campusgpt-api-awlx.onrender.com/docs)
