# CampusGPT Multi-Tenant

CampusGPT lets students ask questions about their college's official documents. A super admin maintains the college registry and approves staff. Verified college admins manage departments, academic years and PDFs. Students register with an institutional email and a required academic department. The API uses their current college and department to limit chat, history and PDF access.

[Local setup](#local-setup) | [Render](#deploy-the-api-on-render) | [Vercel](#deploy-the-frontend-on-vercel) | [GitHub push guide](#publish-to-github-without-replacing-history)

## Project structure

```text
CampusGPT/
|-- .gitignore
|-- README.md
|-- backend/
|   |-- app/
|   |   |-- api/
|   |   |   |-- auth.py
|   |   |   |-- super_admin.py
|   |   |   |-- college_admin.py
|   |   |   `-- student.py
|   |   |-- core/              # Config, MongoDB, security and schemas
|   |   |-- rag/               # Ingestion and retrieval
|   |   `-- main.py
|   |-- tests/
|   |-- .env.example
|   |-- Procfile
|   |-- requirements.txt
|   |-- pune_colleges.json
|   `-- seed_colleges.py
`-- frontend/
    |-- public/
    |-- src/
    |   |-- components/
    |   |-- context/
    |   |-- pages/
    |   |-- App.jsx
    |   |-- index.css
    |   `-- main.jsx
    |-- tests/
    |-- .env.example
    |-- index.html
    |-- package.json
    |-- package-lock.json
    |-- postcss.config.js
    |-- tailwind.config.js
    |-- vercel.json
    `-- vite.config.js
```

## Architecture

| Location | Responsibility |
| --- | --- |
| [backend/app/api](backend/app/api) | FastAPI routes for registration, approval, document ingestion and student chat over server-sent events |
| [backend/app/core](backend/app/core) | Configuration, Pydantic schemas, Motor, MongoDB indexes and validators, Argon2 passwords and JWT role checks |
| [backend/app/rag](backend/app/rag) | PyMuPDF extraction, LangChain splitting, local MiniLM embeddings, Chroma similarity search and Groq generation |
| [frontend/src/pages](frontend/src/pages) | Login, student and faculty registration, role dashboards and chat |
| [frontend/src/components](frontend/src/components) | Shared UI, upload progress, retrieval details and PDF viewer |
| [frontend/src/context](frontend/src/context) | React auth state, API requests and the streaming client |

The browser uses the public API origin on Vercel. For local development, Vite can proxy same-origin `/api/*` requests to FastAPI. MongoDB stores accounts, tenant metadata, upload state and chat history. Uploaded PDFs and the vector index use separate local storage. Only authorized, active chunks that pass the relevance threshold can supply evidence for generation. Groq receives the student's question and selected excerpts. The API validates evidence IDs and builds page citations locally.

## Local setup

Use Python 3.11–3.13, Node.js 22.12+ and npm. Start a local MongoDB instance or provision a MongoDB Atlas database. Have a [Groq API key](https://console.groq.com/keys) available. Allow network access for the first download of `sentence-transformers/all-MiniLM-L6-v2`, or pre-cache the model. Open two terminals at the repository root.

### 1. Install the backend

In the first terminal run the following commands in PowerShell.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

On macOS or Linux use the following commands.

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

### 2. Configure private settings

Edit `backend/.env` using [the blank template](backend/.env.example). Generate a new JWT secret with `python -c "import secrets; print(secrets.token_hex(32))"` and keep it private. Preserve an existing secret if active sessions must stay valid.

| Key | Value |
| --- | --- |
| `MONGO_URI` | Local example `mongodb://127.0.0.1:27017/CampusGpt` or an Atlas URI with an encoded password and database name. Defaults to database `CampusGpt` if omitted from the URI. |
| `JWT_SECRET_KEY` | A private, randomly generated value of at least 32 bytes. |
| `GROQ_API_KEY` | Server-side key for answer generation. |
| `GROQ_MODEL` | Defaults to `openai/gpt-oss-120b`. The default model falls back to `openai/gpt-oss-20b` only for a missing or retired model. |
| `CHROMA_PERSIST_DIR` | Defaults to `./chroma_db`. |
| `UPLOAD_DIR` | Defaults to `./uploads`. |
| `CORS_ORIGINS` | Exact browser origins for direct API access, separated by commas. Blank disables cross-origin access. The local proxy works with this blank. |

All relative storage paths resolve from `backend/`. Process variables take precedence over file settings. Existing deployments can use `MONGODB_URL`, `JWT_SECRET` and `LLM_API_KEY` as aliases for the first three settings. Configure one name per pair. Never put these values in browser code or variables prefixed with `VITE_`.

### 3. Initialize MongoDB and start FastAPI

Run these from `backend/` with the virtual environment active. The seed command without flags previews changes. Review the [registry](backend/pune_colleges.json) and verify institutional domains before applying it. Use a dedicated development database for a first run.

```sh
python -m app.core.database
python -m seed_colleges
python -m seed_colleges --apply
python -m app.api.super_admin owner@example.edu
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Replace the example email with yours. The account command prompts for a password and only needs to run once per new super admin. Skip seeding and account creation for an already configured database. Open [API docs](http://127.0.0.1:8000/docs) to check the running service.

The seed installs collection validators, updates supported legacy records and creates catalogs. Back up existing data and stop writers before a migration. Use `--pair-only` for MITAOE and PCCOE. The separate `--onboarding` option targets five colleges and creates sample pending applications for vacant slots. Keep sample accounts in development. Both options need `--apply` to write changes.

### 4. Start the frontend

In the second terminal, open `frontend/`. Copy [frontend/.env.example](frontend/.env.example) to `frontend/.env.local` if it does not already exist. For local development, use these values in the private file.

```dotenv
CAMPUS_API=http://127.0.0.1:8000
VITE_API_URL=
```

`CAMPUS_API` is the dev and preview proxy target. A non-empty `VITE_API_URL` sends browser requests directly to that API instead. From the repository root, start the frontend with the following commands.

```sh
cd frontend
npm install
npm run dev
```

Visit [CampusGPT](http://localhost:5173) or the address Vite prints. Set the `CAMPUS_API` process variable before launching Vite to use a different backend. For reproducible builds use `npm ci` with the committed lockfile, then `npm run build`. Serve the files in `frontend/dist/` or use `npm run preview` for a local check.

### 5. Try a complete workflow

1. Sign in as super admin and verify the target college's code and email domains.
2. Register a college admin using a matching staff email, designation and employee ID. Review the pending request as super admin. Approve only after confirming the staff member's identity.
3. Sign in as the verified admin. Select an active department and academic year, upload a text-based PDF and wait for **Indexed**.
4. Register a student in the same department and ask a question covered by the PDF. Open **Retrieval Process** and choose **Open source** to check the page. The answer and clipboard text omit source labels.

## Verification

Run the following from `backend/` with the Python environment active. Tests require a local MongoDB on port 27017, use disposable databases and storage, exercise real MiniLM embeddings, and mock answer generation. The browser suite also needs a built frontend and Chrome or `BROWSER_CHANNEL=msedge`.

```sh
python -m unittest discover -v
python -m tests.browser
```

From `frontend/`, run `npm run format:check` and `npm run build`. Browser screenshots are saved in the ignored `frontend/.qa/` directory.

For standalone RAG diagnostics, run `python -m app.rag.retriever --help` from `backend/`. Use a separate `CHROMA_PERSIST_DIR` for manual imports. Only admin uploads with authorized MongoDB records are eligible for student search.

## Deploy the API on Render

1. Create a [Render web service for FastAPI](https://render.com/docs/deploy-fastapi) from the GitHub repository. Select branch `main`, Python runtime and [Root Directory](https://render.com/docs/monorepo-support) `backend`. Commands run inside that directory.
2. Use build command `python -m pip install -r requirements.txt`. Set the start command to the command in [Procfile](backend/Procfile) after the process name. Set the health check path to `/health`. Render provides the port.

   ```sh
   uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```

3. Configure `MONGO_URI`, `JWT_SECRET_KEY` and `GROQ_API_KEY` as private environment variables. Grant the service network access to the target Atlas database. The service creates indexes and a view at startup. Match the [Python version](https://render.com/docs/python-version) to your tested environment. This project was tested locally with Python 3.13.
4. **Use persistent storage for PDFs and vectors.** Attach a [Render persistent disk](https://render.com/docs/disks) to a paid service at `/var/data`. Configure the following paths. The default filesystem is ephemeral and a free service cannot retain this data across redeploys.

   ```dotenv
   UPLOAD_DIR=/var/data/uploads
   CHROMA_PERSIST_DIR=/var/data/chroma_db
   HF_HOME=/var/data/huggingface
   ```

   Use one service instance and one worker. Allow enough RAM for PyTorch, MiniLM and Chroma, and expect the first embedding request to download model files. A fresh disk starts empty. To reuse an existing college database, transfer the corresponding uploads and index together through a private migration while writers are stopped. Never publish student data or document stores in Git.
5. Set `CORS_ORIGINS` to the exact frontend origin, for example `https://your-project.vercel.app`. If you don't know it yet, deploy the API with CORS disabled, then update this setting after Vercel assigns the domain. Use a comma-separated allowlist for multiple frontends. Exclude paths and wildcard origins.
6. Deploy and check `https://your-service.onrender.com/health` for `{"status":"ok"}`. This checks the API process after startup. Test a real authorized upload and question to verify the model and storage. For a new database only, run the reviewed seeding and super admin commands from local setup once, outside the build and start commands.

## Deploy the frontend on Vercel

1. Import the same GitHub repository with production branch `main`. Select the [Vite preset](https://vercel.com/docs/frameworks/frontend/vite) and set Root Directory to `frontend`. Use `npm ci`, `npm run build` and output directory `dist`.
2. Set `VITE_API_URL` to the Render HTTPS origin, for example `https://your-service.onrender.com`. Leave `CAMPUS_API` unset on Vercel. The API client adds `/api` once for registration, uploads, streaming queries and authenticated PDF downloads. [Vite embeds public variables at build time](https://vite.dev/guide/env-and-mode), so rebuild after changing the API origin. Keep every secret on the backend.
3. Deploy. [vercel.json](frontend/vercel.json) provides the SPA fallback for navigation and page refreshes. The browser calls Render directly. Update `CORS_ORIGINS` on Render to include the actual Vercel origin. Add a preview origin only if it should have API access.
4. Open the deployed site in a new tab. Refresh a registration URL, check that domain lookup returns JSON, sign in and confirm a student can open an authorized PDF. If the browser reports CORS errors, compare its exact origin with the Render allowlist. If API requests return HTML, check the Vercel build's `VITE_API_URL`.

## Operational limits

- For self-hosting behind one origin, leave `VITE_API_URL` empty and forward `/api/` to FastAPI with the prefix intact. Disable proxy buffering on streaming queries and allow multipart uploads up to the 25 MiB file limit plus overhead.
- Back up MongoDB, uploads and Chroma together. In-process background jobs do not resume automatically after restarts. Multiple instances require coordinated storage and a durable task queue.
- **Student mailbox verification is not implemented.** Domain routing alone cannot prove email ownership. Add institutional SSO or email verification before exposing confidential documents. Review the data-sharing policy before sending excerpts to Groq.

## Publish to GitHub without replacing history

Target repository [pateatharva261/CampusGPT](https://github.com/pateatharva261/CampusGPT), branch `main`. The repository is public. Rotate any exposed credentials, check the file list, and use Git Credential Manager when prompted. Keep tokens out of remote URLs.

### A. Connect a new source folder

Run this PowerShell block from the project root **only if you extracted the ZIP without Git metadata**. The prepared working folder already tracks `origin/main`, so continue with B there. This bootstrap checks for the original README-only commit before using it as the local base. A mixed reset here initializes the index while preserving the files on disk. Never use this block in a repository with local history. See [Git reset modes](https://git-scm.com/docs/git-reset).

```powershell
if (Test-Path .git) { throw "Existing repository. Use section B." }
git init -b main
if ($LASTEXITCODE -ne 0) { throw "Git initialization failed" }
git remote add origin https://github.com/pateatharva261/CampusGPT.git
if ($LASTEXITCODE -ne 0) { throw "Check origin" }
git fetch origin main
if ($LASTEXITCODE -ne 0) { throw "Fetch failed" }
if ((git rev-parse origin/main) -ne '30894d411c3bd08a17769ffa0fc04db723215be2') {
    throw "GitHub has changed. Clone main separately and compare files before copying your edits."
}
git reset --mixed origin/main
if ($LASTEXITCODE -ne 0) { throw "Could not base local main on origin/main" }
git branch --set-upstream-to=origin/main main
```

### B. Review and stage the project

Run from the directory containing `backend` and `frontend`. On Windows, if Git reports dubious ownership for this specific sandbox-created repository, first verify you trust this folder. To trust only this directory for the current PowerShell session, use the following block. It does not change global Git settings.

```powershell
$slot = [int]$env:GIT_CONFIG_COUNT
[Environment]::SetEnvironmentVariable("GIT_CONFIG_KEY_$slot", "safe.directory", "Process")
[Environment]::SetEnvironmentVariable("GIT_CONFIG_VALUE_$slot", (Get-Location).Path.Replace('\','/'), "Process")
$env:GIT_CONFIG_COUNT = [string]($slot + 1)
```

```powershell
git status --short --branch
git remote -v
if ((git branch --show-current) -ne 'main') { throw "Expected main" }
$url = 'https://github.com/pateatharva261/CampusGPT.git'
if ((git remote get-url origin) -ne $url -or (git remote get-url --push origin) -ne $url) { throw "Check origin" }
git check-ignore -v .env backend/.env frontend/.env frontend/.env.local backend/mitaoe_students.json backend/key.pem backend/uploads/a.pdf backend/chroma_db/a.sqlite3 venv/ .venv/ backend/venv/ frontend/node_modules/ frontend/dist/ frontend/build/
git add -- .gitignore README.md backend frontend
if ($LASTEXITCODE -ne 0) { throw "Staging failed" }
git status --short
git diff --cached --stat
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw "Review staged changes" }
$unsafe = git ls-files | Select-String '(^|/)(\.env(?!\.example$)(\..*)?$|mitaoe_students\.json$|\.venv/|venv/|env/|__pycache__/|node_modules/|chroma_db/|\.chroma/|uploads/|dist/|build/)|\.(pem|key|sqlite3|pdf|pyc)$'
if ($LASTEXITCODE -ne 0 -or $unsafe) { $unsafe; throw "Stop and review the Git file list" }
```

Confirm both `.env.example` files are present and inspect the staged changes. [Git ignore rules](https://docs.github.com/en/get-started/git-basics/ignoring-files) cannot remove a previously tracked credential. Stop and rotate it if you find one.

### C. Commit, synchronize and push

Run these commands after reviewing B. If your branch is already committed and up to date locally, skip the commit step. [Git pull with rebase](https://git-scm.com/docs/git-pull) replays your unpublished work on top of the current remote tip.

```powershell
git commit -m "Prepare CampusGPT backend and frontend for Render and Vercel"
if ($LASTEXITCODE -ne 0) { throw "Commit failed" }
git pull --rebase origin main
if ($LASTEXITCODE -ne 0) { throw "Resolve the rebase before pushing" }
git merge-base --is-ancestor origin/main HEAD
if ($LASTEXITCODE -ne 0) { throw "Remote main is not an ancestor of HEAD" }
git log --oneline --graph --decorate -5
git push --dry-run origin main
if ($LASTEXITCODE -ne 0) { throw "Check permissions and remote changes" }
git push -u origin main
if ($LASTEXITCODE -ne 0) { throw "Push failed. Fetch and review main." }
git status -sb
```

If a rebase stops, review `git status`, combine both versions of each conflicting file, stage the resolved paths with `git add -- README.md` or the relevant paths, then run `git rebase --continue`. To cancel, use `git rebase --abort`. Resume at the ancestry check only after the rebase finishes. Never force-push this branch. If GitHub requires review, push a feature branch and open a pull request into `main`.

## API reference

### Try the workflow in [Swagger UI](http://127.0.0.1:8000/docs)

1. Call `POST /api/auth/login` with `email`, `password`, and `role` set to
   `super_admin`, `college_admin`, or `student`. Paste the returned
   `access_token` into **Authorize**. Tokens last one hour. Use the super
   admin account for college creation and application review.
2. To add a college manually, call `POST /api/super-admin/colleges`. The example
   below is already present if you ran the seed.

   ```json
   {
     "college_id": "06146",
     "name": "MIT Academy of Engineering",
     "short_name": "MITAOE",
     "allowed_email_domains": ["mitaoe.ac.in", "mitaoe.edu.in"],
     "official_website": "https://mitaoe.ac.in"
   }
   ```

   The backend requests the website host's icon from Google, stores a PNG
   when available and otherwise looks for a public logo URL in the site HTML.
   The dashboard shows a placeholder if both methods fail.
3. Select a college from `GET /api/auth/colleges`. Call
   `POST /api/auth/college-admin/register` with `full_name`, institutional
   `email`, `college_id`, `designation`, `employee_id` and `password`.
   The domain must match the selected college. The applicant can log in
   immediately to see their verification status at `GET /api/auth/me`.
4. As super admin, review `GET /api/super-admin/requests` and call
   `PATCH /api/super-admin/requests/{request_id}` with
   `{"action": "APPROVE"}` or
   `{"action": "REJECT", "rejection_reason": "Confirm your staff number."}`.
   The reason is optional and visible to the applicant. Verify employment
   independently before approving. Pending and rejected applicants receive
   HTTP 403 on uploads and all other college management routes. An open
   pending dashboard checks for approval every 15 seconds while visible.
5. Look up the college using `GET /api/auth/colleges?domain=mitaoe.ac.in`.
   Load active academic departments with
   `GET /api/colleges/06146/departments?exclude_general=true`.
   Call `POST /api/auth/student/register` with `name`, `email`, `password`
   and the required `department`. Missing, reserved, archived and unknown
   departments return HTTP 400. A student using `sara@mitaoe.ac.in` gets the college ID
   `06146`. Both `pccoepune.org` and `pccoepune.com` route to `06175`.
   Only exact email domains registered to verified colleges are accepted.
   Existing sessions are checked against the current domain list on each request.

## Departments and academic years

Run `python -m seed_colleges --apply` to upgrade existing registrations, create
college-specific catalogs, and install the student and catalog validators.
New colleges also get their own catalogs. Department names are stable keys
for document and vector metadata. Active entries can be archived and restored.
Archiving a catalog entry stops new uploads and assignments to that entry.
Use the document archive control to remove a PDF from search.

1. Open **Departments & years** to manage the college's options. Defaults
   include Computer Engineering, IT, ENTC, Mechanical, Civil, AIML, Data
   Science and General. Years start with FE, SE, TE and BE.
2. Under **Students**, select **Change department** to assign a student.
   New students select an active academic department during signup.
   Existing General assignments remain unchanged. Each student can only
   access documents in their current department. The JWT
   includes the college ID and department at login. Authorization reads the
   live assignment on every request, so changes take effect immediately.
   Student signup, profile and chat responses omit the routing fields. JWT
   claims are readable by the token holder. A department change hides prior
   department sessions. Legacy sessions without a scope stay hidden.
3. Choose both an active department and an active academic year on each
   PDF upload. Both labels and the college ID are stored in MongoDB and
   Chroma. Retrieval spans years within the student's assigned department.

Verified college admins can list and create entries using GET and POST on
`/api/admin/academics/departments` and `/api/admin/academics/academic-years`.
POST accepts `{"name":"Robotics"}`. PATCH the same path with `/{id}` appended
and `{"active":false}` to archive or `{"active":true}` to restore. PATCH
`/api/admin/students/{student_id}/department` with `{"department":"AIML"}`
to assign an active department. These calls always use the admin's college.

## College admin API

Sign in at `POST /api/auth/login` with the `college_admin` role. Use the returned
bearer token for all admin routes. The API checks the admin's current approval
and college in MongoDB on every request. It never takes the college from the
upload form or URL.

| Request | Usage |
| --- | --- |
| `POST /api/documents/upload` | Submit multipart fields `file` (PDF up to 25 MiB), required `department` and required `academic_year`. Save the `doc_id` from the HTTP 202 response. |
| `GET /api/admin/status/{doc_id}` | Poll every 1–2 seconds. The `stage` progresses through `extracting`, `chunking`, `embedding` and `indexed`. Stop on `indexed` or `failed`. Check `chunk_count` or `error` respectively. |
| `PATCH /api/admin/documents/{doc_id}/status` | Send JSON `{"status":"archived"}` or `{"status":"active"}` for an indexed document. The API updates Chroma metadata and MongoDB. It returns 409 during ingestion and 503 if synchronization fails. |
| `GET /api/college-admin/students` | List verified students in the signed-in admin's college with their institutional email, name, department and identifiers. |
| `GET /api/admin/unanswered-queries` | List this college's questions that lacked supporting evidence. Student chat logs the question, college, department and timestamp. |

The student list includes every student whose email domain exactly matches the
verified college's current domain list. The same rule applies to department
changes, sign-in and existing sessions. A separate student verification flag
is unnecessary. Domain matching alone cannot establish mailbox ownership.

Both lists return the newest records first and support `offset` and `limit`
(default 50, maximum 100). Another college's document ID returns 404.

Uploads are saved under `uploads/{college_id}/{doc_id}.pdf` under the backend directory.
The original filename is preserved in MongoDB and Chroma for citations.
Uploading the same filename twice creates two independent documents. Archive
an obsolete copy to exclude it from searches. Archiving keeps the PDF on disk.

Use a single API worker with persistent local storage for `uploads/` and
`chroma_db/`. MongoDB holds the document records, not the files or vectors.
FastAPI background tasks run in the API process. Interrupted tasks do not
automatically resume after a restart. Upload the affected file again if needed.

## Student API

Send a student bearer token from `POST /api/auth/login` with all three requests.
The service derives student identity and college from the authenticated account.

### Ask a question

Use an HTTP client that supports streaming POST responses, such as browser
`fetch`. The following PowerShell example uses a student JWT in `$token`.

```powershell
'{"question":"When does registration close?"}' |
  curl.exe -N -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@-" http://127.0.0.1:8000/api/student/query
```

`POST /api/student/query` returns `text/event-stream`. Each event consists of a
`data:` JSON line followed by a blank line. An example stream follows.

```text
data: {"step":"embedding"}

data: {"step":"retrieving","sources_found":1}

data: {"step":"generating"}

data: {"step":"final","answer":"March 12. [guide.pdf, p. 2]","sources":[{"filename":"guide.pdf","page_number":2,"snippet":"March 12","doc_id":"672aab000000000000000001"}],"session_id":"672aab000000000000000002"}

```

Send only `question` and optionally `session_id`. Client-provided college,
department and year filters are rejected. Chroma applies the college, department
and active status before ranking. MongoDB verifies metadata again before Groq
receives text. PDF reads enforce the same exact department match.
The count is the number of eligible chunks among the top three at cosine
similarity 0.35 or higher. Student sources must be active, indexed admin
uploads. The API checks the original authorized PDF for tables that overlap
each hit, including tables split across chunks in existing indexes. When the
layout can be recovered, small tables are formatted with column labels.
The number of passages retrieved can differ from the number of pages cited.
If no passages qualify, the service skips Groq. Both empty searches and
answers without valid evidence are logged for the college as unanswered
questions. A terminal `error` event
indicates a service failure after streaming started.

### History and citations

- Omit `session_id` to start a session. Send the returned ID in subsequent
  query bodies to append turns. Each question is retrieved independently.
- `GET /api/student/sessions?offset=0&limit=20` returns the signed-in student's
  sessions, newest first. Each includes `messages` with questions, answers,
  timestamps and citations.
- `GET /api/student/pdf/{filename}?doc_id={doc_id}` returns the original PDF inline.
  URL-encode the filename and use the citation's document ID to disambiguate
  identical names. Append `#page=2` to select a page in a PDF viewer. Archived,
  missing, other departments' and other colleges' files return 404.
