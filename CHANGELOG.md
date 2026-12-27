# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Agent mode no longer crashes with `NameError` when a reasoning model spends its whole token budget during a tool-calling round; the retry now keeps the tools.
- Replayed chat history stays within its 24,000-character budget even after a very long reply. An oversized newest message is trimmed to its most recent text behind a marker; stored history is untouched.
- The backend reports its real version (0.7.1) in `/openapi.json` and `/health` instead of 0.3.0, and a test keeps it in step with the macOS app and this changelog.

- Distinguish unavailable macOS update checks and missing releases from a confirmed current version.

- Detect agent backup restore conflicts before overwriting newer independent edits. Record original/completed-edit fingerprints, return HTTP 409 with an explicit force option, and preserve destinations on failed staged restores. Preserve chained undo after identical-content agent writes without trusting recreated destinations. Legacy existing-file restores require force; symlink paths are refused.

- Serialize agent backup manifest updates and atomically publish complete manifests before pruning old snapshots. Failed writes preserve previous backups and report a safe failure result.
- Enforce SQLite session foreign keys on every connection so chat messages cannot outlive a deleted conversation. Concurrent deletion returns a missing-session error instead of creating orphan messages; existing history is preserved.

### Changed

- Add a native XCTest target and Mac CI coverage for update versions, model recommendations, checkout selection, and backend response decoding.

- Migrate the MCP server and marketplace to Python SDK v2, preserving existing tool names and schemas, stateless HTTP endpoints, and preview-only AWS planning.
- MCP HTTP requests now use SDK v2's default 4 MiB body limit; larger requests receive HTTP 413. Stdio is unaffected.
- Refresh `ROADMAP.md` to distinguish shipped work from upcoming work and link planned items to their open issues.

### 🔒 Security
- **The local API now checks the `Host` header**, not just the client address, so a web page using DNS rebinding (a hostname that later resolves to `127.0.0.1`) can no longer drive it. Before this, such a page could turn the agent sandbox off. Only `localhost`, `127.0.0.1` and `[::1]` are accepted unless `ALLOW_REMOTE_CLIENTS` is set.
- **Agent commands now run inside an OS sandbox** (macOS Seatbelt, Linux bubblewrap). Before this, allowlisted programs such as `python3`, `node`, `make` and test runners executed project code with your full permissions. Now they can write only inside the workspace they run in. `.git/hooks` and `.git/config` stay read-only, credentials, keychains and browser data are unreadable, and the network is off by default, including OmniDev's own loopback API. If no sandbox is available, commands are refused instead of running unsandboxed.
- **Code Gen preview cannot reach this Mac or the local network.** All network loads are blocked except HTTPS to a short allowlist of public CDNs (jsDelivr, unpkg, cdnjs, Tailwind, esm.sh, Google Fonts). Matching host spellings could not stop a hostname that resolves to loopback, but an allowlist can. The page cannot navigate away from itself, and if the filter cannot load the preview does not run. CI checks this against a real WKWebView, using a hostname that resolves to loopback.

### ✨ Added
- **Settings → Sandbox**: see whether commands are sandboxed, turn network access on, auto-approve sandboxed commands inside a workspace, or turn the sandbox off (with confirmation).
- The approval sheet states how each command is confined, and Chat shows a sandbox badge in agent mode.
- `GET`/`POST /api/agent/sandbox`, and a `sandbox` field on the agent `agent` and `approval_required` events.
- Commands that would be refused are rejected before any approval prompt.
- CI runs the real sandbox on macOS (including an offline `swift build`) and on Linux.

### 🛠 Developer experience
- Ruff lint (`make lint`, CI job), line coverage in CI with a 70% floor (`make coverage`), and a full test run now fails if any API endpoint has no test.
- `.editorconfig`, an optional pre-commit config, a devcontainer for backend work on any OS, and weekly Dependabot updates for GitHub Actions.
- `script/build_and_run.sh` moved to `scripts/macos/build-and-run.sh`; the 2026-08 security review moved to `docs/security/`.

## [0.7.1] - 2026-07-25

### 🔒 Security
- **The agent can no longer destroy anything without an explicit yes.** There is no delete tool, and the shell can no longer stand in for one: `rm`, `rmdir`, `unlink`, `shred`, `srm`, `trash`, `truncate` and `dd` are refused by name with an explanation. Commands that remove work are blocked even where the base command is allowed, so `git stash`, `git clean`, `git reset --hard`, `npm ci` and `make clean` all fail, as does any argument containing `--delete`, `--force`, `-rf` or `--prune`.
- **Overwriting an existing file is now treated as destruction** and asks for approval even inside a trusted workspace, because replacing a file's contents loses what was there. Creating a new file stays friction free. The approval sheet names how many lines are about to be overwritten.
- **Every mutation is snapshotted first.** Before any write or edit, the file is copied to `~/.omnidev/agent-backups` (mode `0600`, capped by count and age) and can be restored by id. New endpoints: `GET /api/agent/backups` and `POST /api/agent/backups/{id}/restore`.
- The agent's system prompt now states the no-delete rule, so the model asks the user rather than hunting for a workaround.

### 🐛 Fixed
- **Reasoning models could silently return an empty answer.** Gemma 4 spends part of the token budget on a hidden `thinking` field, and Ollama's `num_predict` caps thinking plus content together, so a modest budget could be consumed entirely by reasoning and return `""` with `done_reason: "length"` and no error. Measured on gemma4:12b: at `num_predict=60` the model produced 157 thinking tokens and no answer, while the same prompt at 200 answered correctly. Starved calls are now retried once with real headroom, and a persistently starved call raises a clear error instead of returning an empty string. This affected every non-streaming caller: codegen, vision, DevOps planning and structured generation.

### ✨ Added
- **README demo GIFs**, generated from real captured runs rather than hand-written, plus the generator at `docs/probes/make_demo_gif.py` so they can be regenerated when the numbers change.

## [0.7.0] - 2026-07-25

### ✨ Added
- **Screenshots and images are searchable.** Every indexed image is OCR'd on device with the macOS Vision framework: no model download, no cloud, no Tesseract. Measured at 42 ms per image warm, so it runs on everything rather than being opt-in. Scanned PDFs reuse the same path, rasterised page by page with Quartz when the text layer is empty.
- **Whole-Mac coverage**: one-click "Add My Usual Folders" registers Desktop, Documents and Downloads, and the screenshots folder is read from your actual macOS setting rather than assumed to be `~/Desktop`. New formats: Office (docx, pptx, xlsx), iWork (pages, key, numbers), email (eml), and more code extensions.
- **Ask about one specific file**, with no indexing at all: `POST /api/knowledge/ask-file` and the MCP tool `ask_file` extract just the relevant parts of any readable file, including images and PDFs. Nothing is stored.
- **Hybrid retrieval**: BM25 keyword ranking (SQLite FTS5) fused with dense similarity via reciprocal rank fusion, so exact tokens like an error code or an invoice number are findable. Search also accepts filters for kind, date range and path prefix.
- **Your index** panel showing excerpt counts, how many came from images, on-disk size and where it lives, plus a one-click **Delete My Index**.

### 🔒 Security
- **Non-overridable safety denylist**, checked before any file is opened, and it wins over an explicitly added folder: adding `~` still never indexes `~/.ssh`. Covers `~/Library`, SSH and GPG and AWS and Kubernetes credentials, keychains, browser profiles, password-manager vaults, plus patterns like `.env*`, `*.pem`, `*.key`, `id_rsa*`, `*.kdbx`, `.netrc`, `.npmrc` and shell histories.
- **User exclusions** in Settings (comma-separated folders or globs) applied on top of the built-in list.
- The index holds plaintext excerpts, so it is now created `0600` and excluded from Time Machine, and the app says plainly what is stored and where.

### 🐛 Fixed
- **iCloud-evicted files no longer hang indexing, ever.** A file evicted to iCloud is present in directory listings but blocks `open()` indefinitely at 0% CPU when the file provider is unhealthy. `~/Desktop` and `~/Documents` are exactly the folders this release invites you to add, and 34 such files exist on the developer's own Desktop. Detection uses `st_flags & SF_DATALESS`, which `stat()` answers without materialising the file. Evicted files are skipped and reported, never silently dropped, and `brctl download` is never called implicitly.
- Every extraction now runs under a hard wall clock, so a stalled network volume or dead external disk degrades to one skipped file instead of a stuck job.
- Indexing refuses to start below a free-disk floor and yields while chat or an agent is generating.

### 🎨 Changed
- Search no longer holds chunk text in memory. The resident matrix is ids and vectors only, and text is fetched for the final top-k after ranking. The cache also appends instead of rebuilding, so adding files no longer reloads everything already resident.
- **sqlite-vec was evaluated and rejected.** Apple's system Python has no `enable_load_extension` at all (verified on `/usr/bin/python3` 3.9.6), so an extension-based vector store would fail to open on many Macs. FTS5 is compiled into every Python's SQLite, so the boring float32-plus-numpy path stays.
- Coverage is reported honestly: sources show what was skipped and why, in a sentence you can act on ("Skipped 34 stored in iCloud (download them in Finder to include them)").

### ✅ Verified
Live, offline, reproducible via `docs/probes/`: a screenshot whose text exists only inside the image ranked first for a question about it (score 0.82) while a decoy document ranked lower; an exact-token query found the invoice number through the keyword path; a planted `.env` and `id_rsa` inside the indexed folder never reached the index; the index file was `0600`. Separately, indexing the real `~/Desktop` with its 34 evicted files completed in 6.6 seconds with zero hangs. Backend suite: 311 tests.

## [0.6.5] - 2026-07-14

### ✨ Added
- **Agent mode**: a Chat toggle turns a prompt into a plan/act/observe loop that reads files, edits them, runs verification commands and reports back. Steps, tool calls and results stream into the transcript as they happen. Runs on the local model by default and automatically uses Gemini instead when a key is set.
- **Agent workspaces**: folders you designate in Settings → Agent. Inside a workspace the agent reads and edits freely; anywhere else every single action stops and asks. `~/OmniDev/projects` is trusted automatically.
- **Approval sheet**: out-of-workspace actions and every shell command surface a native prompt showing the exact command or the exact edit, with Allow Once, Always Allow (for the rest of that task) and Deny. Nothing is approved by default: if the prompt goes unanswered the action is denied.
- **Agent tools**: `read_file`, `list_dir`, `write_file`, `edit_file`, `run_command` and `search_knowledge`, plus every enabled MCP marketplace server when the Tools toggle is on.
- New `/api/agent/*` endpoints: `stream` (NDJSON run), `approvals/{id}`, and workspace CRUD.

### 🔒 Security
- `run_command` is an argv allowlist, never a shell string: git (read plus add/commit only), pytest, python3, node, npm/pnpm/yarn test or run, swift build/test, make, ruff, mypy, tsc. `push`, `remote`, `reset`, `clean`, `config` and `--hard` are refused outright, so the agent can never rewrite history or reach a remote.
- Workspaces must live inside your home folder and can never be `$HOME` itself, `~/Library` or OmniDev's own data directory. Symlinks are resolved before the containment check, so a link inside a workspace cannot be used to escape it.
- Writes through symlinks are refused, and the current git HEAD is recorded and reported before the first mutation so there is always a way back. The agent never creates a commit of its own.
- The loop is capped at 15 steps and stops when the client disconnects.

### 🎨 Changed
- `edit_file` uses exact snippet replacement rather than unified diffs, and a failed match echoes back the closest text in the file. Small local models correct themselves from that; they rarely get diff hunk headers right.

### ✅ Verified
Live acceptance run on `gemma4:12b`, fully offline, reproducible via `docs/probes/live_agent.py`: given a planted failing test, the agent ran `list_dir`, read both files, applied the correct one-character fix with `edit_file`, asked permission for the shell command and ran `pytest` to confirm. 146 seconds, 5 tool calls, 1 approval, and an independent pytest run confirmed the fix. Backend suite: 279 tests.

## [0.6.0] - 2026-07-13

### ✨ Added
- **Knowledge (local RAG)**: register any folder (notes, docs or a whole repo) plus the built-in chat history, and OmniDev chunks it, embeds it locally with `mxbai-embed-large` via Ollama (Gemini embeddings when keyed) and stores vectors in `~/.omnidev/omnidev.db`. New `/api/knowledge/*` endpoints (sources CRUD, background indexing with progress, search), incremental re-indexing (only changed files re-embed), light `.gitignore` support, PDF/HTML/Markdown extraction and a single-flight embedding queue so chat latency stays protected.
- **Knowledge page** in the app: add and remove folders via the native folder picker, watch indexing progress, re-index and search the index directly. If the embedding model is missing, a one-click download fixes it and re-runs indexing.
- **Grounded chat**: a Knowledge toggle in Chat sends `use_knowledge` to `/api/chat/stream`; answers are grounded in retrieved excerpts and the cited files render in the transcript.
- **MCP tools**: `search_knowledge`, `list_knowledge_sources` and `index_folder`, so Claude Code and any MCP client inherit the local index, fully offline.
- **DMG packaging**: releases now attach `OmniDev-vX.Y.Z.dmg` with the standard drag-to-Applications layout, alongside the zip.

### 🎨 Changed
- Chat's `POST /api/chat/stream` accepts `use_knowledge` and emits a `{"knowledge": {"cited_files": [...]}}` event before deltas.
- New backend deps: `numpy` (vector search) and `pypdf` (PDF extraction).

### ✨ Added
- **MCP marketplace**, give the local model tools. A curated catalog (Filesystem, Fetch, Memory, Time, Git, Sequential Thinking) installs MCP servers that Gemma 4 can call from chat via a new Tools toggle; every tool call and result renders in the transcript. Safety by construction: only catalog entries can be installed (no arbitrary commands via API or UI), path params must be directories inside `$HOME`, server processes get a minimal environment (PATH/HOME only, backend credentials are never leaked), results are truncated before re-entering context, and tool rounds are bounded. New endpoints under `/api/mcp/*`; native "MCP Marketplace" page in the app.
- **Conversation memory**, chat is session-backed (SQLite in `~/.omnidev`), so "now add auth" works. `POST /api/chat/stream` accepts `session_id` (returned as the stream's first event) plus session list/history/delete endpoints; the native Chat gets a New Chat button and remembers the thread.
- **Land in repo**, `POST /api/git/land` writes a generated project under `~/OmniDev/projects/<slug>` and commits it. Scoped by construction: strict slug names, the codegen file sanitizer re-runs on every file, git runs with no shell, no hooks, a minimal env, and no remotes, nothing is ever pushed. The native Code Gen page gains a "Land in Repo" action that reveals the repo in Finder.
- **Fully native macOS app**, every module page is now SwiftUI: DevOps Agent (plan preview + in-app destructive confirmation), Code Gen (file browser, refine loop, isolated `WKWebView` HTML preview, save-to-folder), Web Scraper (all extract modes incl. screenshot/PDF + bounded crawl), Vision Lab (file picker, 10 MB cap), and Cloud Storage (buckets/objects, upload, presigned download, confirmed delete). The webview bridge is gone and the app no longer needs Node, it supervises only the FastAPI engine (`OMNIDEV_SKIP_FRONTEND=1`); Next.js remains the web dev stack and marketing site. The web `LogoMark` is now the terminal-window mark, matching the app icon.
- **Native macOS surfaces**, the cockpit ("Command Center": engine status, local model manager with one-click pull, module launcher) and streaming chat are now native SwiftUI, talking to the local engine via URLSession NDJSON streaming; module pages remain in the webview bridge. New first-run onboarding window checks the engine → Ollama → default model and pulls `gemma4:e4b` with live progress, zero terminal use. Plus: a menu-bar extra (engine status, active model, quick actions), a Settings window (AI provider, read-only DevOps mode, ports, applied to the sidecars via environment on restart), a GitHub-releases update check, and a proper app icon rendered from the LogoMark (dock icon works even under `swift run`; the old multi-color logo PNG is replaced).
- **MCP server**, `python -m app.mcp` (or `make mcp`) exposes the local engine to Claude Code, Claude Desktop, Cursor, and any MCP client over stdio: `local_llm` (delegate generation to the free on-device Gemma 4), `local_vision`, `scrape_url`/`crawl_site`, `generate_project`/`refine_project`, `aws_plan`, and `list_models`/`pull_model`. The server is a thin localhost bridge to the FastAPI backend; codegen output is returned as data (never written or executed) and `aws_plan` is preview-only. A cwd-independent `backend/mcp_server.py` launcher backs the one-line `claude mcp add omnidev` registration.
- **`POST /api/devops/plan`**, plan preview for a natural-language AWS command that never dispatches boto3 (not even read-only calls). Backs the MCP `aws_plan` tool; execution and destructive-action approval stay in the OmniDev UI.
- **Web Scraper, deepened**, new `markdown` (dependency-free HTML→Markdown) and `article` (readability main-content) extract modes; `metadata` now returns Open Graph, Twitter cards, JSON-LD, canonical, favicon, language, and word count; and a new `POST /api/scraper/crawl` performs a bounded, same-domain shallow crawl (every discovered URL is SSRF-validated). The scraper page gains a Scrape/Crawl switch, all output modes, demo URLs, and rich per-mode result rendering.
- **Code Gen, deepened**, more first-class frameworks (Astro, Remix, SolidJS, SvelteKit, Django, Flask, Go, static HTML), a new `POST /api/codegen/refine` to iterate on a generated project ("add auth", "convert to TypeScript") through the same path/secret validation, and a detected entry file. The page gains a file tree, per-file viewer/copy, a refine box, and keeps the sandboxed preview.
- **DevOps Agent, deepened**, nine new read-only AWS actions (ECS, ELBv2, Route53, CloudFront, S3 bucket config, SNS, SQS, ECR, STS caller identity); the boto3 plan is enriched with `read_only`, a human `impact` string, and an `estimated_scope`; a deterministic in-process throttle bounds destructive calls. The page renders the enriched plan with impact and service badges.
- **Streaming chat**, `POST /api/chat/stream` streams the answer token by token (Ollama or Gemini) as NDJSON, and the cockpit's "Ask OmniDev anything" bar renders it live with a blinking caret. Watch the model think instead of waiting for a full response.

### 🎨 Changed
- **Cockpit UI**, setup progress is now derived from real signals (backend health, provider/model, model readiness) instead of a hardcoded count; the module launcher links to each tool; mock demo data is clearly labeled "Example".
- **Landing page**, sharper hero, a "How it works" flow, deeper module and trust sections, honest fact chips (100% offline · no account/key/bill · MIT · Gemma 4), and reveal-on-scroll motion.
- **Local model manager**, `GET /api/models` reports provider status (which default text/vision models are installed) plus a curated recommended list, and `POST /api/models/pull` streams `ollama pull` progress as NDJSON. The cockpit surfaces a first-run banner and one-click pull so a new user reaches a working offline setup without a terminal.
- **SSRF guard**, the Web Scraper and Site Preview now validate every target URL and refuse loopback, private, link-local, reserved, and cloud-metadata addresses (`169.254.169.254`, `localhost`, `10/8`, …); the scraper proxy parameter is validated too. Injected page JavaScript may no longer use network primitives (`fetch`/`XMLHttpRequest`/`WebSocket`/…), closing an SSRF bypass through the page context, and the Vision endpoint caps uploads at 10 MB.
- Project trust & contributor infrastructure: GitHub Actions CI (backend pytest, frontend typecheck/build, macOS swift build), `SECURITY.md`, issue/PR templates, a `Makefile` one-command bootstrap, and `ROADMAP.md`.

### 🗑️ Removed
- **Stale files**, `render.yaml` and the Render sections of `docs/DEPLOYMENT.md` (hosting the backend publicly contradicts the local-first non-goals and would expose the scraper and AWS credentials), `backend/CREDENTIALS.md` (pre-Ollama, Gemini-required era; superseded by the README Configuration section), and a personal grant-application draft that didn't belong in the repo.

### 🔧 Fixed
- **License mismatch**, `LICENSE` now matches the MIT declared in the README badge/footer (was Apache 2.0 text).
- **Version drift**, backend, frontend, and tests now report `0.3.0` (was hardcoded `0.1.0`).
- `backend/README.md` updated to describe the dual-provider (Ollama + Gemini) layer instead of Gemini-only.

## [0.3.0], 2026-07-03

### ✨ Added
- **Ollama provider**, every AI-backed module (DevOps Agent, Code Gen, Vision Lab) can now run fully offline against a local Ollama server. New settings: `AI_PROVIDER` (`auto`/`gemini`/`ollama`), `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_VISION_MODEL`. `auto` uses Gemini when a key is set and falls back to Ollama otherwise. Default model is `gemma4:e4b`, Google's edge model (AI Edge Gallery) covering text, structured output, and vision in one ~9.6GB download.
- Provider-agnostic AI layer (`ai_service.py`) with structured-output support on both providers and typed `AIConfigurationError`/`AIResponseError` handling; `/health` now reports the active provider and model.
- Provider-layer test suite (mocked Ollama transport, provider selection, schema conversion).

### 🎨 Changed
- README and docs repositioned around the native macOS app with offline-first AI.
- Landing page rebuilt as a dark, premium product page: privacy-first hero with a real cockpit screenshot, module bento, Gemma 4 offline section, and GitHub Releases download CTA. Replaces the old glassmorphism landing and its div-built fake app preview.

### 🗑️ Removed
- Stale `frontend/public/downloads/OmniDev-macOS.zip` build artifact and local `dist/` output (the path is now gitignored; packages attach to GitHub Releases).

---

## [0.2.0], 2026-02-15

### ✨ Added
- **Stitch Design System**, Full frontend redesign with Space Grotesk typography, glassmorphism panels, custom scrollbars, and indigo accent palette
- **Comprehensive documentation**, CONTRIBUTING.md, CODE_OF_CONDUCT.md, ARCHITECTURE.md, API.md, DEPLOYMENT.md, DESIGN.md
- **Git repository** initialized with proper `.gitignore` and MIT License
- Custom CSS range slider and input-glass utilities
- Syntax highlighting classes for code blocks

### 🎨 Changed
- Typography upgraded from Inter to **Space Grotesk** (matching Stitch designs)
- Gradient text updated to purple-to-indigo (`#a78bfa → #6567f1`)
- Added `glass-panel`, `glass-nav`, `input-glass`, `glow` CSS utilities

---

## [0.1.0], 2026-01-13

### ✨ Added
- **DevOps Agent**, Natural language AWS infrastructure management via OpenAI + boto3
- **Web Scraper**, Playwright-powered stealth scraping with Cloudflare bypass, text/HTML/screenshot extraction
- **Vision Lab**, Image analysis and OCR powered by OpenAI GPT-4.1 Vision
- **Cloud Storage**, S3 bucket browser with upload, download, list, and delete operations
- **Location Services**, IP geolocation, forward/reverse geocoding via IPInfo + Nominatim
- **Premium landing page**, Hero, features grid, code demo, testimonials, pricing, FAQ, comparison
- **Feature pages**, Dedicated dashboard for each service with response display
- Backend: FastAPI with Pydantic, async Playwright browser pool, CORS middleware
- Frontend: Next.js 16 + React 19 with Framer Motion animations
- Reusable `FeatureLayout` component for consistent navigation across feature pages

### 🔧 Fixed
- Correct client IP extraction from `X-Forwarded-For` headers for location detection
- Manual location setting with browser `localStorage` persistence
