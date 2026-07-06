# Screenshot Capture Plan for Sortify README

This directory serves as the repository for all visual assets utilized in the main `README.md`. Because Sortify is a local-first application, use the following checklist to capture and save the required images so that the README visualizes the app correctly on GitHub.

## 📋 Screenshot Guidelines

Keep screenshot dimensions clean (e.g., standard browser window or neat desktop crops) and use a high-contrast dark mode dashboard theme.

---

### 1. `sortify-hero.png`
* **App State:** The Sortify Landing Page.
* **Instruction:** Open `http://localhost:8765/`. Ensure the Ollama status indicates **Online** and the active model is displayed (e.g., `qwen2:0.5b`). Capture the main hero banner and folder selection card.
* **Suggested Crop:** Clear crop of the header and main inputs (width 1200px).
* **Location in README:** Header section.

---

### 2. `01-messy-folder.png`
* **App State:** The flat `demo_folder` on your OS file explorer (Windows File Explorer or macOS Finder).
* **Instruction:** Open `demo_folder/` before running Sortify. Set the view style to Details or List, sorting by name. Verify that the 22 files are flat in the root directory (no subfolders).
* **Suggested Crop:** Window crop displaying files such as `carbon_ledger.csv`, `scheduling_logic.py`, `sales_report_q2.csv`, and `tracker_configuration.yaml` side-by-side.
* **Location in README:** Section 3 (Visual Demo).

---

### 3. `02-agent-analysis.png`
* **App State:** Active scanning and progress step bar.
* **Instruction:** Input the path to `demo_folder` and click **Start Analysis**. Capture the UI immediately during the progress steps showing:
  * *Scanning files*
  * *Understanding content*
  * *Finding semantic relationships*
  * *Critic reviewing clusters*
  * *Building organization plan*
  * *Running safety checks*
* **Suggested Crop:** Centered crop focusing on the multi-agent progress bars.
* **Location in README:** Section 3 (Visual Demo).

---

### 4. `03-review-plan.png`
* **App State:** "Before vs After" Organization Preview.
* **Instruction:** Capture the interface once the progress steps complete. The review screen should show:
  * Proposed folders (e.g., `Study`, `Appointment Slots`, `CarbonLedgerReport`, `Tracker Rules Revision Case`)
  * One-sentence rationales and confidence indicators
  * The **Skip**, **Rename**, and **Remove** controls
  * The Critic Agent warnings or Misfit flags (such as `tracker_configuration.yaml` inside Miscellaneous)
* **Suggested Crop:** Broad dashboard view (width 1400px).
* **Location in README:** Section 3 (Visual Demo).

---

### 5. `04-organized-result.png`
* **App State:** Success Screen.
* **Instruction:** Click **Approve and Organize** and let the Executor Agent complete the file moves. Capture the success screen containing:
  * Files moved and folders created statistics
  * Transaction ID / Timestamp
  * The active **Undo** button
* **Suggested Crop:** Crop centered around the success statistics card.
* **Location in README:** Section 3 (Visual Demo).

---

### 6. `05-undo-result.png`
* **App State:** Reverted explorer view or successful Undo status.
* **Instruction:** Click the **Undo** button. Capture the toast/banner indicating transaction rollback success and show that the files are back in their flat state.
* **Suggested Crop:** Crop showing the success toast or the flat explorer view.
* **Location in README:** Section 3 (Visual Demo).
