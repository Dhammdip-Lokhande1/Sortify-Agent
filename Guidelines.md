# PRD & Build Guide — "Sortify" (Local Concierge Agent for Digital Hoarding)

**Track:** Concierge Agents
**Tagline:** *"Your Downloads folder, understood — not just sorted."*

---

## 1. Problem Statement (Restated)

Users accumulate hundreds of unorganized files (downloads, screenshots, code snippets, design assets, PDFs) in flat folders. Traditional sorting tools group by file extension or date — not by *what the file is actually for*. Cloud-based AI organizers require uploading personal data externally, which is a privacy non-starter. There is no local, private, context-aware agent that can look at a messy folder and say: "these 14 files belong to your 'Q3 Marketing Deck' project," without ever leaving the machine.

## 2. Vision

An **offline-first agent** that scans a target folder, reads file content (not just names/extensions), semantically clusters files by *project relevance and intent*, and proposes a folder structure — with a human-in-the-loop approval step before anything moves. Everything runs locally: no file content ever leaves the device.

## 3. Goals & Non-Goals

**Goals (for hackathon scope):**
- Ingest a real messy folder (100–500 mixed files: PDFs, images, code, docs, spreadsheets).
- Extract lightweight content signals from each file type.
- Generate embeddings locally and cluster files into semantically coherent groups.
- Assign each cluster a human-readable project name + short rationale (via local LLM).
- Present a clear before/after view and let the user approve/edit/reject the plan.
- Execute the move (or dry-run) with full undo capability.

**Non-Goals (explicitly out of scope for demo):**
- Real-time filesystem watching (nice stretch goal, not core).
- Multi-user / networked sync.
- Perfect accuracy on 100% of file types — cover the common 80%.
- Cloud fallback mode (defeats the pitch — don't build it, don't even offer it).

## 4. Target User & Core User Story

> "As a developer/designer/analyst, I have a Downloads folder with 300+ files from six different unrelated projects. I want an agent to look at everything, tell me which files belong together, and reorganize them into named folders — without uploading anything to the internet."

## 5. Why This Wins on the "Innovation Risk"

The graders flagged the real risk: "just another file sorter that groups by extension." The differentiator you must nail:

- **Content-aware, not name-aware.** Two files named `report.pdf` and `final_v2.pdf` should still cluster together if their *content* relates to the same project — and two files named identically should NOT cluster if content differs.
- **Intent explanation, not just grouping.** Every proposed folder should come with a one-line "why" (e.g., "These 6 files share references to 'Project Atlas' branding assets and a shared color palette JSON"). This rationale is the single most demo-able differentiator — practice showing it live.
- **Cross-modal reasoning.** A `.png` mockup, a `.figma`-exported `.svg`, and a `notes.md` file can belong to the same project even though they're different file types — prove this in the live demo with a deliberately mixed test folder.

---

## 6. System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                         Sortify Agent                        │
│                                                               │
│  ┌───────────┐   ┌──────────────┐   ┌─────────────────────┐  │
│  │  Scanner   │──▶│  Extractors   │──▶│   Embedding Engine   │  │
│  │ (walk dir) │   │ (per file type)│   │  (local, e.g. ONNX/  │  │
│  └───────────┘   └──────────────┘   │  sentence-transformers)│  │
│                                       └───────────┬──────────┘  │
│                                                   ▼             │
│                                       ┌─────────────────────┐  │
│                                       │  Clustering Engine   │  │
│                                       │ (HDBSCAN / cosine +  │  │
│                                       │  agglomerative)       │  │
│                                       └───────────┬──────────┘  │
│                                                   ▼             │
│                                       ┌─────────────────────┐  │
│                                       │  Local LLM Reasoner  │  │
│                                       │ (naming + rationale  │  │
│                                       │  + edge-case merge)   │  │
│                                       └───────────┬──────────┘  │
│                                                   ▼             │
│                                       ┌─────────────────────┐  │
│                                       │   Review UI (diff)   │  │
│                                       │  approve/edit/reject  │  │
│                                       └───────────┬──────────┘  │
│                                                   ▼             │
│                                       ┌─────────────────────┐  │
│                                       │  File Mover + Undo   │  │
│                                       │  (transactional log)  │  │
│                                       └─────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

All components run on-device. No network calls except optional local model downloads at setup time.

---

## 7. Component Breakdown

### 7.1 Scanner
- Recursively walks the target directory (user-selected, not the whole disk).
- Collects metadata: path, size, created/modified time, extension, mime type.
- Skips system/hidden files and anything above a configurable size cap (e.g., >200MB skipped or metadata-only).

### 7.2 Extractors (per file type — this is your "content understanding" layer)
| Type | Extraction method |
|---|---|
| `.txt / .md / .py / .js / code` | Read raw text, truncate to first N tokens |
| `.pdf` | Extract text via PDF text layer; fallback to first-page OCR if scanned |
| `.docx / .xlsx / .pptx` | Extract text/structure via python-docx / openpyxl / python-pptx |
| `.png / .jpg / .svg` | Local vision-capable embedding OR filename+EXIF+OCR-on-image-text as fallback |
| `.json / .yaml / config` | Parse structure, extract keys/values as text signal |
| Unknown/binary | Fallback to filename + folder-path + size heuristics only |

Output of this stage: a normalized `FileDocument` object per file — `{path, extracted_text_summary, file_type, metadata}`.

### 7.3 Embedding Engine
- Use a **local** sentence-embedding model (e.g., a small ONNX/sentence-transformers model bundled with the app — no API calls).
- Embed the extracted text summary (+ filename as weak signal) per file into a vector.
- Cache embeddings keyed by file hash so re-runs are fast and idempotent.

### 7.4 Clustering Engine
- Compute pairwise similarity (cosine) across embeddings.
- Use density-based clustering (HDBSCAN preferred over k-means since you don't know the number of projects ahead of time).
- Tune `min_cluster_size` and distance threshold; leave an explicit "miscellaneous / unclustered" bucket rather than forcing every file into a group — this honesty detail impresses judges more than forcing 100% coverage.

### 7.5 Local LLM Reasoner
- For each cluster, feed the local LLM: a sample of filenames + extracted text snippets from files in that cluster.
- Ask it to (a) propose a short project name, (b) write a one-sentence rationale, (c) flag any file in the cluster that looks like a poor fit (self-correction pass).
- This must run on a **local** model (e.g., via Ollama, llama.cpp, or a small on-device model) — this is your compliance/privacy story, don't compromise it with a cloud call here even "just for the demo."

### 7.6 Review UI
- Simple before/after tree view: left = current flat folder, right = proposed structure.
- Each proposed folder shows: name, rationale, file count, and a way to drag a file out if the agent got it wrong.
- Explicit "Approve All" / "Approve Selected" / "Cancel" — never auto-execute without confirmation.

### 7.7 File Mover + Undo
- Executes moves only after approval.
- Writes a transaction log (`sortify_undo.json`) mapping every moved file's old → new path.
- One-click "Undo last run" restores everything exactly.

---

## 8. Tech Stack Recommendation

| Layer | Suggestion | Why |
|---|---|---|
| Language | Python | Fast to prototype extractors + ML glue in a hackathon |
| Local LLM | Ollama (e.g., a small Llama/Qwen/Mistral variant) or llama.cpp | Easiest local inference story, no API key, runs offline |
| Embeddings | sentence-transformers (small model) or ONNX runtime equivalent | Lightweight, no cloud dependency |
| Clustering | scikit-learn / hdbscan package | Well-tested, fast to integrate |
| File parsing | python-docx, openpyxl, python-pptx, PyMuPDF (pdf) | Cover common enterprise + personal file types |
| UI | Simple local web app (Flask/FastAPI + a lightweight frontend) OR a desktop UI (Tauri/Electron) | Local web app is fastest to build and demo in a hackathon |
| Undo/logging | Plain JSON transaction log | Simple, auditable, easy to demo restoring files live |

*(Swap any of these for your team's strongest language/stack — the architecture matters more than the specific libraries.)*

---

## 9. Milestones / Build Order (for a ~24–36hr hackathon)

**Phase 0 — Setup (first 1–2 hrs)**
- Repo scaffold, local LLM running (`ollama pull <model>` and test a prompt), embedding model loading confirmed offline.
- Prepare a realistic messy test folder (curate 3–4 "fake projects" worth of mixed file types) — this is your demo data, build it early.

**Phase 1 — Core Pipeline (hrs 2–10)**
- Scanner + extractors for the top 4–5 file types.
- Embedding generation + caching.
- Clustering producing rough groups on your test folder (accuracy will be rough — that's fine).

**Phase 2 — Reasoning Layer (hrs 10–16)**
- Local LLM naming + rationale generation per cluster.
- Self-correction pass (flagging misfit files).

**Phase 3 — Review UI + Execution (hrs 16–24)**
- Before/after view, approve/edit flow.
- File mover with transactional undo log.
- End-to-end dry run on the test folder.

**Phase 4 — Polish + Demo Prep (remaining time)**
- Tune clustering thresholds against your actual test folder until results look convincing.
- Write and rehearse the demo script (see §11).
- Prepare 2–3 slides: problem, architecture diagram, privacy/local-only story, live demo, what's next.

---

## 10. Success Metrics (for your own evaluation, and to cite to judges)

- **% of files correctly clustered** into their intended "project" on your curated test folder (aim for a number you can honestly state, e.g., "87% correct on our 200-file benchmark folder").
- **Zero network calls** during the core pipeline — verifiable live by disconnecting Wi-Fi before the demo.
- **Time to process** a folder of N files (report this — judges like concrete performance numbers).
- **Undo works** — demonstrate reverting a run live, it builds trust fast.

---

## 11. Demo Script (practice this exact flow)

1. **Open with the pain**: show a real, ugly Downloads folder (300+ files, no structure).
2. **Disconnect from the internet** on stage — say explicitly "everything from here happens locally."
3. Run Sortify. While it processes, narrate the pipeline briefly (scan → extract → embed → cluster → reason).
4. Show the before/after review UI — highlight one cluster's **rationale** out loud ("notice it grouped these because...").
5. Show the cross-modal win: point out one cluster containing a mixed file type set (image + code + doc) grouped correctly by intent, not extension.
6. Approve and execute — show the folder now organized.
7. Show **undo** — revert it live in 2 seconds.
8. Close with the compliance/privacy angle: "No file content, no metadata, nothing left this machine."

---

## 12. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Clustering looks messy/random on stage | Curate and pre-test your demo folder extensively; don't rely on a folder you haven't tuned against |
| Local LLM is slow live | Pre-warm the model before demo starts; keep prompts short; consider caching a fallback run |
| Judges say "this is just a file sorter" | Lead every explanation with the *rationale* output and the cross-modal grouping — that's the proof of real understanding |
| Extraction fails on some file type | Graceful fallback to filename/metadata-only clustering rather than crashing |
| Time runs out before UI is polished | Build the pipeline as CLI first with JSON output; UI can be a thin layer added last — pipeline correctness matters more than UI polish |

---

## 13. Stretch Goals (only if core is done early)

- Watch folder for new files and auto-suggest incremental filing (not just one-time sort).
- Let the user "teach" the agent by correcting a grouping, and have it remember the correction for future runs (simple local preference memory, not full retraining).
- Support a second folder (e.g., Desktop + Downloads) and dedupe near-identical files across both.

---

## 14. One-Line Pitch (memorize this)

> "Sortify looks inside your messy folder the way a person would — not by file extension, but by what each file is actually *for* — and reorganizes it entirely on your machine, with full undo, and zero data ever leaving your device."