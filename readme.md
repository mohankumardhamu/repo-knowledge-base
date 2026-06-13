# Repository Knowledge Base (RKB) Onboarding System

An interactive, high-fidelity, local-first web application designed to help new joiners query, visual map, and learn any code repository using local **Ollama** LLMs.

---

## 🚀 Key Features

* **Local-First & Secure**: Runs completely on your local machine. No code files are sent to external APIs.
* **Smart Code Indexing**: Multi-language code crawler that respects `.gitignore` rules and slices codebases logically (by class and function signatures) using standard regex parsing.
* **Zero-Dependency Vector Store**: SQLite-backed storage leveraging Python's `numpy` matrix calculations for fast, reliable cosine similarity search on Windows.
* **Interactive Code Chat**: Q&A assistant loaded with repository context, collapsible source references, and inline code inspector overlays.
* **Visual Dependency Graph**: A visual map showing file import hierarchies and caller-callee flows.
* **Curriculum Generator**: Compiles custom Day 1 to Day 5 onboarding roadmaps.

---

## 🛠️ Architecture

```
                                  +-------------------+
                                  |    Web Browser    |
                                  |  (React/Vite UI)  |
                                  +---------+---------+
                                            |
                                    HTTP / WebSockets
                                            |
                                            v
                                  +---------+---------+
                                  |  FastAPI Backend  |
                                  +----+----+----+----+
                                       |    |    |
                +----------------------+    |    +----------------------+
                |                           |                           |
                v                           v                           v
      +---------+---------+       +---------+---------+       +---------+---------+
      |  Local SQLite DB  |       |   Ollama LLM      |       |  Target Git Repo  |
      |   (numpy-vec)     |       | (nomic-embed/etc) |       | (Code crawler)    |
      +-------------------+       +-------------------+       +-------------------+
```

---

## 📋 Prerequisites

1. **Ollama**: Download and install [Ollama](https://ollama.com/) locally.
2. **Models**: Fetch the recommended embedding and chat models:
   ```bash
   ollama pull nomic-embed-text
   ollama pull qwen2.5-coder:7b     # Or llama3, mistral, phi3
   ```
3. **Python**: Python 3.8+ installed and added to your System PATH.
4. **Node.js**: Node.js 18+ installed on your system.

---

## ⚙️ Running the Application

### 1. Launch the FastAPI Backend
```bash
# Navigate to the backend directory
cd backend

# Create/Activate virtual environment
python -m venv venv
venv\Scripts\activate   # On Windows
source venv/bin/activate # On Unix/macOS

# Install dependencies
pip install -r requirements.txt

# Start FastAPI server
python main.py
```
*The backend API will run on `http://localhost:8000`.*

### 2. Launch the React Frontend
```bash
# Navigate to the frontend directory
cd frontend

# Install package dependencies
npm install

# Start Vite dev server
npm run dev
```
*The dashboard will be active on `http://localhost:3000`.*

---

## 🧭 Test Drive Guide

1. Open your browser and go to `http://localhost:3000`.
2. Under **Workspace Setup**, specify the path to the included test repository:
   `<project_directory_path>/mock-repo`
3. Select your Ollama chat model and start ingestion.
4. Once completed, explore the workspace tabs:
   * **Dashboard**: Key codebase stats and language percentages.
   * **AI Code Chat**: Ask questions like *"Explain how AuthManager logs in users"* and inspect source files.
   * **Visual Code Map**: Select file nodes to reveal direct import flows.
   * **Onboarding Guide**: Generate a custom step-by-step reading curriculum.