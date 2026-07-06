# Sortify ⚡

**A privacy-first multi-agent file organization assistant that understands what your files are about—not just their extensions.**

Sortify is an offline-first concierge agent system that scans a messy folder, parses file content (including PDFs, text documents, code, images, and spreadsheets), generates local semantic embeddings, and clusters related files together based on project intent. A team of local agents names the folders, critics the quality, and runs safety validations, allowing you to preview and approve the results before anything moves—with full transactional undo support.

---

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688?logo=fastapi&logoColor=white)
![Google ADK](https://img.shields.io/badge/Google%20ADK-Orchestrated-blueviolet)
![MCP Server](https://img.shields.io/badge/MCP-FastMCP-blue)
![Ollama](https://img.shields.io/badge/Ollama-Offline%20AI-orange)
![Local AI](https://img.shields.io/badge/AI-100%25%20On--Device-green)
![Privacy First](https://img.shields.io/badge/Privacy-100%25%20Local-success)
![Tests Passing](https://img.shields.io/badge/Tests-21%20Passed-green?logo=pytest)

---

## 📸 Project Preview

![Sortify Landing & Analysis Dashboard](docs/images/sortify-hero.png)

> [!NOTE]
> If you are setting up the project locally for the first time and need to capture screenshots for placeholders, please follow the guidelines in [docs/images/README.md](docs/images/README.md).

---

## 2. The Problem

Traditional file organizers classify files by their extension, creation date, or simple filename prefixes. In reality, files of different formats often belong to the same project. 

### ❌ Traditional Folder Sorter
Organizing by extensions scatters related project files across disconnected folders:
```
Downloads/
├── carbon_ledger.csv      ──▶ CSV/
├── offset_allocations.json──▶ JSON/
├── sustainability_goals.md ──▶ Markdown/
├── sales_report_q2.csv    ──▶ CSV/
└── promotions_tracker.json──▶ JSON/
```

###  Sortify's Context-Aware Approach
Sortify reads the actual content inside each file, groups them by project topic/intent, and creates clear, cohesive workspaces:
```
EcoTrack/ (Sustainability Project)
├── carbon_ledger.csv
├── offset_allocations.json
└── sustainability_goals.md

ShopPulse/ (Retail Sales Analytics)
├── sales_report_q2.csv
└── promotions_tracker.json
```

---

## 3. Visual Demo / Before and After

Here is the step-by-step user experience when executing Sortify:

| Step | State | Visual Representation |
| :---: | :--- | :--- |
| **1** | **Messy Flat Input** | ![Messy Folder](docs/images/01-messy-folder.png)<br>*A flat folder of mixed code, documents, and spreadsheets with generic names.* |
| **2** | **Agent Collaboration** | ![Agent Progress Analysis](docs/images/02-agent-analysis.png)<br>*Multi-agent progress pipeline runs locally (Scan, Cluster, Critic, Plan, Audit).* |
| **3** | **Interactive Review** | ![Review Proposed Organization](docs/images/03-review-plan.png)<br>*Detailed Before vs After card preview showing rationales, warnings, and controls.* |
| **4** | **Reorganized Success** | ![Success Reorganized Result](docs/images/04-organized-result.png)<br>*Folders created, files moved cleanly, and transaction ID registered.* |
| **5** | **One-Click Rollback** | ![Undo Demonstration](docs/images/05-undo-result.png)<br>*Clicking "Undo" reads the transaction log and safely restores the initial messy layout.* |

---

## 4. How It Works

Sortify orchestrates a structured multi-agent pipeline using the **Google ADK Framework** and local inference.

```mermaid
graph TD
    A[User Selects Folder] --> B[Scanner walks folder & extracts content]
    B --> C[Embedding Engine generates vector representations]
    C --> D[Clustering Engine groups by cosine similarity]
    D --> E[Context Analyst Agent analyzes cluster evidence]
    E --> F[Critic Agent reviews coherence & flags misfit files]
    F --> G[Planner Agent names folders & writes rationales]
    G --> H[Safety Guardian Agent validates sandbox & traversal boundaries]
    H --> I[Human Review Dashboard / Before vs After Diff]
    I -- Edit / Approve --> J[Executor Agent requests MCP Write Tools]
    J --> K[MCP Filesystem moves files transactionally]
    K --> L[Transaction Log written to disk]
    L -- User clicks Undo --> M[Rollback restores files & cleans empty dirs]
```

### Pipeline Details
1. **Extraction & Embeddings**: Files are recursively scanned. Content extractors convert PDFs, Word, Excel, PowerPoint, images (OCR), and configuration files into token summaries. Embeddings are generated locally using the cached `all-MiniLM-L6-v2` transformer model.
2. **Deterministic Clustering**: High-dimensional vectors are clustered using HDBSCAN (with a scikit-learn Agglomerative Clustering fallback) to find natural project groupings.
3. **Agent Review Loop**: The Specialist agents audit the clusters, generate titles/explanations using local LLMs (via Ollama), check paths, and produce an integrity hash.
4. **Controlled Execution**: Once approved, file movements are executed through the FastMCP server boundary, ensuring strict root sandboxing.

---

## 5. Meet the Agent Team

Sortify utilizes five specialized Google ADK Agents alongside a secure execution boundary to implement least-privilege folder organization.

| Agent | Responsibility | Access Level | Can Access | Cannot Do |
| :--- | :--- | :---: | :--- | :--- |
| **Organizer Agent** | Main coordinator and entry point. Decides workflow order and collects outputs. | **Read-Only** | ADK Sub-agents, UI callback stream. | Perform file scans, write or move files. |
| **Context Analyst Agent** | Analyzes content and semantic relationships inside clusters. | **Read-Only** | `scan_directory`, `extract_file_content`, `generate_embeddings`. | Rename files, modify configurations. |
| **Critic Agent** | Reviews cluster composition, flags weak folders or misfit outlier files. | **No System Access** | LLM prompt context, cluster metadata. | Call MCP tools, access the local filesystem. |
| **Planner Agent** | Proposes sanitized Title Case folder names and writes explanation rationales. | **Read-Only** | `sanitize_folder_name`, `simulate_move_plan`. | Execute plans, modify files, write logs. |
| **Safety Guardian Agent** | Verifies root directories, prevents directory traversal escapes. | **Read-Only** | `validate_root_path`, `check_protected_path`, `validate_move_plan`. | Move files, create directories, access internet. |
| **Executor Agent** *(Write Layer)* | Receives approved plan ID, recalculates hash, and executes moves. | **Controlled Write** | `execute_approved_plan`, `rollback_transaction`, `shutil.move`. | Bypass approval, modify files outside root. |

---

## 6. Why Multi-Agent Instead of One Chatbot?

Putting all files and prompts into a single chat window (or single LLM call) is inefficient, expensive, and insecure:
* **Context Overload**: Scanning hundreds of files exceeds token context lengths and degrades reasoning accuracy.
* **Separation of Concerns**: An agent named "Planner" should not also validate security. By isolating duties, the **Safety Guardian** can reject a plan generated by the Planner if it violates directory traversal constraints.
* **Independent Criticism**: The **Critic Agent** acts as an independent auditor, reviewing proposals with strict instructions to look for anomalies, which mitigates LLM confirmation bias.
* **Least Privilege**: Reasoning agents are blocked from mutating the disk. Only the deterministic **Executor Agent** (behind the MCP barrier) can commit filesystem changes, and only after explicit human approval.

---

## 7. MCP Server Architecture

File modifications are strictly controlled using a custom **FastMCP** server. Agents do not have direct access to Python's `os.rename` or `shutil.move` operations; instead, they interface with deterministic tools across a secure boundary.

```mermaid
graph TD
    subgraph "Reasoning Layer (ADK)"
        A[Organizer Agent]
        B[Planner / Safety Agents]
    end
    
    subgraph "MCP Tool Boundary"
        C{FastMCP Server}
    end
    
    subgraph "Controlled Capability Tools"
        D[Read-Only Tools]
        E[Semantic Analysis]
        F[Safety Validation]
        G[Controlled Execution]
    end
    
    subgraph "Local OS Filesystem"
        H[Sandboxed Root Directory]
        I[Transaction Logs & Backups]
    end

    A & B -->|Call Tool| C
    C --> D & E & F & G
    D & E & F -->|Read / Validate| H
    G -->|Atomic Write| H
    G -->|Undo Records| I
```

> **Design Principle**: *Agents reason. Tools calculate. MCP controls capabilities. Humans approve.*

### Available MCP Tools (from [mcp_server.py](file:///c:/Users/Dhammdip%20Lokhande/Desktop/Sortify%20Agent/backend/mcp_server.py))

<details>
<summary>📂 Read-Only Tools</summary>

* `scan_directory`: Recursively list files and metadata within a sandboxed path.
* `get_file_metadata`: Retrieve stats, size, modifications, and extensions of a file.
* `extract_file_content`: Read text summaries, document scripts, and PDF details safely.
* `calculate_file_hash`: Calculate SHA-256 hashes of files to support embedding caching.
* `mcp_check_ollama_status`: Query local Ollama service availability.
</details>

<details>
<summary>🧠 Semantic Analysis Tools</summary>

* `analyze_semantic_clusters`: Run local embedding pipelines and density clustering.
</details>

<details>
<summary>🛡️ Planning & Safety Tools</summary>

* `validate_root_path`: Confirm a path is nested safely inside the allowlisted root.
* `check_protected_path`: Block access to `.git`, `.venv`, and system folders.
* `validate_move_plan`: Inspect proposed source and destination arrays for circular loops or traversal escapes.
* `check_path_collision`: Check if a target filename exists and calculate unique indexed alternatives.
* `sanitize_folder_name`: Clean illegal characters (`<`, `>`, `:`, `"`, `/`, `\`) from proposed directories.
* `simulate_move_plan`: Perform a non-destructive dry-run of a file movement plan.
</details>

<details>
<summary>↩️ Controlled Execution & Undo Tools</summary>

* `execute_approved_plan`: Execute atomic movements for approved plan IDs and write undo transaction records.
* `rollback_transaction`: Roll back an execution transaction using its timestamp suffix.
* `undo_transaction`: Safely restore files to their initial paths using a specified JSON undo log.
</details>

---

## 8. Privacy and Security

Sortify implements defense-in-depth safety boundaries to ensure security when organizing your local system:

* **🔒 100% Local Processing**: No content, token, or filename ever leaves your computer. The system is designed to work completely offline (you can test this by disconnecting your internet).
* **🧠 Local Embeddings & LLM**: Embeddings are computed locally using a lightweight cached model. LLM naming and critic passes run on your machine using Ollama.
* **📁 Root Sandboxing & Path Normalization**: All file paths are fully resolved and normalized. Operations targeting directories outside the designated root folder are instantly rejected.
* **🛡️ Protected Directory Blocks**: Sortify blocks execution against sensitive directories, including `.git`, `.venv`, `node_modules`, `__pycache__`, and system folders.
* **🔐 Plan Integrity Hashes**: Every generated plan receives a unique ID and a SHA-256 integrity hash of its proposed move operations. The Executor Agent rejects execution if a plan has been altered after approval.
* **🧪 Dry-Run Simulations**: You can simulate the file movement structure without writing any files to disk, letting you verify destination outputs safely.
* **↩️ Transactional Undo Logs**: If a move operations fail halfway, Sortify rolls back already moved files. A complete log of every transaction is kept, letting you undo changes.

---

## 9. Technology Stack

Sortify's local stack consists of the following components:

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Orchestration** | Google ADK Framework | Manages agents, reasoning cycles, and callback reporting |
| **Interface API** | FastAPI / Uvicorn | Serves backend API and streams Server-Sent Events (SSE) progress |
| **Capabilities Control** | FastMCP (Model Context Protocol) | Sandboxes filesystem access and enforces tool boundaries |
| **Local LLM Runtime** | Ollama | Runs local model inference (e.g. `qwen2:0.5b` or `llama3.2`) |
| **Embeddings** | Hugging Face `sentence-transformers` | Generates local semantic vectors using `all-MiniLM-L6-v2` |
| **Clustering** | HDBSCAN / Scikit-Learn | Density-based cosine similarity clustering (Agglomerative fallback) |
| **Document Parsers** | PyMuPDF (PDF), python-docx, openpyxl, python-pptx | Extracts content text from common business documents |
| **OCR Support** | Pytesseract | Extracts text from images and mockups when standard text is missing |
| **Frontend UI** | Vanilla HTML5 / CSS3 / JavaScript | Provides a dashboard, progress displays, and diff previews |
| **Testing** | Pytest / TestClient | Automated test runner verifying boundaries, rollbacks, and integrations |

---

## 10. Demo Dataset

A messy test dataset of **22 files** is located in `demo_folder/` to demonstrate Sortify's ability to cluster files by project intent instead of file extension:

### Ground-Truth Mapping

| File Name | Extension | Project (Context) | Intended Semantic Grouping |
| :--- | :---: | :--- | :--- |
| `carbon_ledger.csv` | `.csv` | **EcoTrack** | Carbon footprint ledger data |
| `offset_allocations.json` | `.json` | **EcoTrack** | Sustainability offset details |
| `sustainability_goals.md` | `.md` | **EcoTrack** | Carbon reduction policies |
| `emission_calculator.py` | `.py` | **EcoTrack** | Code computing green electricity metrics |
| `compliance_parameters.yaml`| `.yaml` | **EcoTrack** | Environmental regulatory compliance parameters |
| `queue_rules.yaml` | `.yaml` | **MediQueue** | Clinic waiting times and SLA parameters |
| `scheduling_logic.py` | `.py` | **MediQueue** | Patient-doctor assignment code |
| `appointment_slots.csv` | `.csv` | **MediQueue** | Clinical booking schedule |
| `triage_protocol.txt` | `.txt` | **MediQueue** | Patient screening priority guidelines |
| `clinic_config.json` | `.json` | **MediQueue** | Clinic room system configurations |
| `revision_tracker.json` | `.json` | **StudySync** | Exam revision schedule and trackers |
| `exam_prep_syllabus.md` | `.md` | **StudySync** | Subject list for student revisions |
| `learning_scheduler.py` | `.py` | **StudySync** | Spaced-repetition study repetition logic |
| `flashcard_data.csv` | `.csv` | **StudySync** | Terminology flashcards |
| `revision_schedule.yaml` | `.yaml` | **StudySync** | Study timetable calendar |
| `sales_report_q2.csv` | `.csv` | **ShopPulse** | Sales metrics and SKU inventory spreadsheets |
| `inventory_rules.yaml` | `.yaml` | **ShopPulse** | Stock replenishment reorder parameters |
| `forecasting_engine.py` | `.py` | **ShopPulse** | Retail customer demand forecasting code |
| `promotions_tracker.json` | `.json` | **ShopPulse** | Campaign clearance discounts tracker |
| `business_strategy.txt` | `.txt` | **ShopPulse** | Profitability and inventory management notes |
| `tracker_configuration.yaml`| `.yaml` | **Outlier (Ambiguous)**| Placed in `Miscellaneous` due to generic logging context |
| `performance_analysis.txt` | `.txt` | **Outlier (Ambiguous)**| Placed in `Miscellaneous` due to generic system performance context |

---

## 11. Implemented Features

* **Semantic Analysis**: Content-based clustering of mixed document formats.
* **Ollama Offline Fallback**: Falls back to heuristic folder naming and Critic passes if Ollama is offline.
* **HDBSCAN Clustering**: Identifies project groups organically without pre-defining the number of folders.
* **Critic Auditor**: Flags misfit files that violate folder themes.
* **Human-in-the-loop Controls**: Rename folders, exclude files, and skip clusters before execution.
* **Sandboxed Execution**: Enforces path parameters to protect core OS folders.
* **Dry-Run Mode**: Visualizes simulated folder layouts without writing changes.
* **Reversible Transactions**: One-click restore button rolls back file changes using JSON logs.
* **System Diagnostics**: Built-in `doctor` command checks environment dependencies.

---

## 12. Quick Start

### ⚡ Automatic Launch (Windows)
Double-click the launcher script at the root:
```cmd
run.bat
```
This automatically sets up a virtual environment, installs dependencies, pulls configs, starts the FastAPI server, and launches the dashboard in your web browser.

### 🛠️ Manual Installation (Cross-Platform)

**1. Clone the repository**
```bash
git clone https://github.com/YOUR_USERNAME/Sortify-Agent.git
cd "Sortify Agent"
```

**2. Setup Virtual Environment**
```bash
python -m venv .venv
# Activate on Windows:
.venv\Scripts\activate
# Activate on macOS/Linux:
source .venv/bin/activate
```

**3. Install Dependencies**
```bash
pip install -r requirements.txt
```

**4. Start Local LLM (Ollama)**
Ensure [Ollama](https://ollama.com) is installed and active on your system, then pull a local model:
```bash
ollama pull qwen2:0.5b
# or: ollama pull llama3.2
```

**5. Start the Server**
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 --reload
```
Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in your web browser.

---

## 13. CLI Usage

Sortify includes a CLI tool for developer automation and environment diagnostics:

```bash
# Run system checks (checks Python version, model caches, Ollama status, and permissions)
python -m backend.cli doctor

# Scan directory contents and print metadata
python -m backend.cli scan demo_folder

# Run the 5-agent pipeline on a folder and print the proposed organization proposal
python -m backend.cli analyze demo_folder

# Retrieve raw MovePlan details from storage by ID
python -m backend.cli plan <plan_id>

# Run a safe dry-run simulation of a plan
python -m backend.cli dry-run <plan_id>

# Approve and execute file movements
python -m backend.cli execute <plan_id>

# Roll back an organization run by plan ID or JSON undo path
python -m backend.cli undo <transaction_id_or_log_path>
```

---

## 14. Testing

Sortify has a comprehensive suite of unit and integration tests verifying security parameters, multi-agent coordinations, and file rollbacks.

Run the test suite:
```bash
python -m pytest
```

### Verified Test Output
```
============================= test session starts =============================
platform win32 -- Python 3.13.5, pytest-9.1.1, pluggy-1.6.0
collected 21 items

tests\test_agents_orchestrator.py ...                                    [ 14%]
tests\test_cli.py ...                                                    [ 28%]
tests\test_execution_rollback.py .....                                   [ 52%]
tests\test_integration.py ...                                            [ 66%]
tests\test_security_boundaries.py .......                                [100%]

======================= 21 passed, 5 warnings in 32.70s =======================
```

* **Security Boundaries Tested**: Path traversal attacks (`../`), absolute paths outside root, symlink escapes, and application source code modification attempts.
* **Integrity Checked**: Safety of transactional rollbacks, dry-run simulations, and filename collision resolutions.

---

## 15. Project Structure

```
Sortify Agent/
├── backend/
│   ├── main.py                # FastAPI server endpoints
│   ├── agents_orchestrator.py  # Google ADK agent configurations & workflow pipeline
│   ├── cli.py                 # CLI interface and diagnostics (sortify doctor)
│   ├── scanner.py             # File scanner and metadata collector
│   ├── extractors.py          # Content parsers (PDF, Docx, Excel, PPT, Image OCR)
│   ├── embeddings.py          # Local SentenceTransformer embeddings & cached hashes
│   ├── clustering.py          # HDBSCAN clustering engine
│   ├── llm_reasoner.py        # Ollama interface and heuristic rules
│   ├── file_mover.py          # Move executions & undo rollbacks
│   └── models.py              # Pydantic schemas representing agent message models
├── frontend/
│   ├── index.html             # User interface dashboard
│   ├── style.css              # Premium dark theme stylesheet
│   └── app.js                 # Frontend API integration & Event Stream (SSE) listener
├── tests/
│   ├── test_agents_orchestrator.py
│   ├── test_cli.py
│   ├── test_execution_rollback.py
│   ├── test_integration.py
│   └── test_security_boundaries.py
├── demo_folder/               # 22-file messy test dataset
├── plans_storage/             # Local plan files (gitignored)
└── undo_logs/                 # Local transactional rollback logs (gitignored)
```

---

## 16. Capstone Concepts Demonstrated

Sortify highlights several core engineering principles designed for capstone evaluation:

| Concept | Implementation in Sortify |
| :--- | :--- |
| **Google ADK Multi-Agent System** | Coordinates five specialized agents (Organizer, Analyst, Critic, Planner, Guardian) with strict validation loops and structured Pydantic communication formats. |
| **FastMCP Server Boundary** | Standardizes tool definitions, decouples capability logic from agent execution, and controls filesystem permissions. |
| **Security & Path Sandboxing** | Prevents system modification via path resolution, directory traversal checks, protected paths, and plan integrity hashes. |
| **Robust Offline Operation** | Features fallback heuristic naming if Ollama is offline, Agglomerative clustering if HDBSCAN fails, and metadata signals if content extraction fails. |
| **Transactional File Operations** | Prevents data loss by rolling back moved files if a failure occurs mid-transaction, coupled with complete undo logs. |

---

## 17. Limitations

* **Model Dependency**: Folder name and rationale quality depend on the size of the installed Ollama model (e.g. `llama3.2` provides better naming coherence than `qwen2:0.5b`).
* **First-Run Download**: The embedding model is cached locally, but the initial launch requires internet access to download `all-MiniLM-L6-v2` (~90MB).
* **System OCR dependency**: Image OCR requires a local installation of the Tesseract OCR engine on the host system.

---

## 18. Future Scope

* **Folder Watching**: Add background file watchers to organize newly added files dynamically.
* **Interactive Corrections**: Let users drag-and-drop files in the dashboard preview to teach the model organization preferences.
* **Preference Memory**: Persist folder naming and classification rules in a local database to speed up future runs.

---

## 19. Project Story

Traditional file organizers ask:
> **“What type of file is this?”**

Sortify asks:
> **“What project or purpose does this file belong to?”**

By transitioning from extension-based sorting to semantic, context-aware analysis, Sortify helps developers, designers, and researchers organize their workspaces. Using local vector representations, density clustering, and specialized multi-agent coordination, it provides automated structure while keeping data private and giving the user final control over their files.

---

## 20. Final Callout

**Sortify turns a messy folder into a meaningful project structure—locally, safely, and with the user in control.**

* **Run locally**: Double-click `run.bat` or run `python -m backend.cli doctor` to get started.
* **Explore**: Review `demo_folder/` to see the dataset structure.
* **License**: This project is licensed under the MIT License.
#   S o r t i f y - A g e n t  
 #   S o r t i f y  
 #   S o r t i f y - A g e n t  
 