from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests
import threading
from typing import List, Dict, Any, Optional

from database import add_repository, get_repositories, get_repo_details, search_similar_code, get_db_connection
from indexer import index_repository, get_ollama_embedding, OLLAMA_URL

app = FastAPI(title="Repository Knowledge Base API")

# Enable CORS for React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global dictionary to track progress
indexing_progress = {}

class IndexRequest(BaseModel):
    repo_path: str
    chat_model: str
    embed_model: str

class QueryRequest(BaseModel):
    repo_id: int
    chat_model: str
    embed_model: str
    query: str
    chat_history: Optional[List[Dict[str, str]]] = []

class RoadmapRequest(BaseModel):
    repo_id: int
    chat_model: str

def progress_update_callback(repo_id: int):
    def callback(current: int, total: int, current_file: str):
        indexing_progress[repo_id] = {
            "current": current,
            "total": total,
            "current_file": current_file,
            "percentage": int((current / total) * 100)
        }
    return callback

@app.get("/api/ollama/models")
def get_ollama_models():
    """
    Fetches the available local Ollama models.
    """
    try:
        resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        if resp.status_code == 200:
            models = resp.json().get("models", [])
            names = [m["name"] for m in models]
            return {"models": names}
    except Exception as e:
        pass
    
    # Fallback/warning list if Ollama is not running
    return {
        "models": [],
        "warning": "Ollama is not running on http://localhost:11434. Please start Ollama locally."
    }

@app.get("/api/repo/list")
def list_repos():
    return {"repositories": get_repositories()}

@app.post("/api/repo/index")
def index_repo(req: IndexRequest, background_tasks: BackgroundTasks):
    # Normalize path
    repo_path = req.repo_path.replace("\\", "/")
    
    # Insert repository record
    try:
        repo_id = add_repository(repo_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Database error: {str(e)}")
    
    # Initialize progress
    indexing_progress[repo_id] = {
        "current": 0,
        "total": 0,
        "current_file": "Initializing...",
        "percentage": 0
    }
    
    # Queue background indexing
    background_tasks.add_task(
        index_repository,
        repo_path=repo_path,
        repo_id=repo_id,
        chat_model=req.chat_model,
        embed_model=req.embed_model,
        progress_callback=progress_update_callback(repo_id)
    )
    
    return {"repo_id": repo_id, "status": "queued"}

@app.get("/api/repo/status/{repo_id}")
def get_status(repo_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT status, path FROM repositories WHERE id = ?", (repo_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        raise HTTPException(status_code=404, detail="Repository not found")
        
    status = row["status"]
    progress = indexing_progress.get(repo_id, {
        "current": 0,
        "total": 0,
        "current_file": "",
        "percentage": 100 if status == "completed" else 0
    })
    
    return {
        "repo_id": repo_id,
        "path": row["path"],
        "status": status,
        "progress": progress
    }

@app.post("/api/repo/query")
def query_knowledge_base(req: QueryRequest):
    # 1. Get query embedding
    query_vec = get_ollama_embedding(req.query, req.embed_model)
    
    # 2. Retrieve top matching files/code blocks
    matches = search_similar_code(req.repo_id, query_vec, top_k=5)
    
    if not matches:
        return {
            "answer": "No relevant files or code matches were found in this repository. Please make sure the repo is fully indexed.",
            "sources": []
        }
        
    # 3. Assemble prompt context
    context_str = ""
    for idx, match in enumerate(matches):
        context_str += f"\n--- Source [{idx+1}]: {match['file_path']} ({match['element_type']}: {match['name']}) ---\n"
        if match["element_type"] == "file_summary":
            context_str += f"File Summary:\n{match['content']}\n"
        else:
            context_str += f"Code Block:\n{match['content']}\n"
            
    # System prompt directing response behavior
    system_prompt = """You are an elite software onboarding assistant. Your job is to help new developers understand this repository.
Explain how the code works using the provided context sources.
Guidelines:
- Reference files by their names (e.g. `src/auth.py`).
- Provide concrete details based ONLY on the provided code blocks.
- If the sources don't contain the information needed, state that clearly rather than inventing code.
- Write readable, well-formatted markdown responses with clean syntax highlighting for code blocks.
"""
    
    # Format messages for Ollama chat API
    messages = [{"role": "system", "content": system_prompt}]
    
    # Add conversation history
    for chat in req.chat_history:
        messages.append({"role": chat["role"], "content": chat["content"]})
        
    messages.append({
        "role": "user",
        "content": f"Context Sources:\n{context_str}\n\nUser Question:\n{req.query}"
    })
    
    # 4. Call Ollama Chat
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": req.chat_model,
                "messages": messages,
                "stream": False
            },
            timeout=60
        )
        if resp.status_code == 200:
            answer = resp.json()["message"]["content"]
            # Clean sources list for output
            sources_out = []
            seen_files = set()
            for m in matches:
                if m["file_path"] not in seen_files:
                    sources_out.append({
                        "file_path": m["file_path"],
                        "language": m["language"],
                        "similarity": m["similarity"],
                        "summary": m["file_summary"]
                    })
                    seen_files.add(m["file_path"])
                    
            return {
                "answer": answer,
                "sources": sources_out
            }
        else:
            raise HTTPException(status_code=500, detail=f"Ollama returned error status: {resp.status_code}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to communicate with local Ollama: {str(e)}")

@app.get("/api/repo/map/{repo_id}")
def get_repo_map(repo_id: int):
    details = get_repo_details(repo_id)
    return details

@app.post("/api/repo/roadmap")
def generate_roadmap(req: RoadmapRequest):
    # 1. Fetch file summaries from database
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT file_path, language, summary FROM files WHERE repo_id = ?", (req.repo_id,))
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        raise HTTPException(status_code=400, detail="Repository is empty or not indexed.")
        
    # Compile files inventory
    inventory = ""
    for idx, row in enumerate(rows):
        inventory += f"- **{row['file_path']}** ({row['language']}): {row['summary']}\n"
        if len(inventory) > 6000: # Limit size to fit model input windows
            inventory += "... (truncated due to length)"
            break
            
    prompt = f"""You are a senior software architect creating an onboarding plan for a new joiner on this project.
Based on the list of files and summaries below, create a structured 5-Day Onboarding Roadmap to help them understand the codebase.
The roadmap should:
- Group files logically (e.g. Day 1: Entry Point & Core Config; Day 2: Models & Storage; Day 3: Controller Actions; Day 4: Utilities; Day 5: Testing & UI).
- Explain *why* they read these files in this order.
- Keep descriptions clear, structured, and easy to follow.

File Inventory:
{inventory}
"""

    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": req.chat_model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False
            },
            timeout=60
        )
        if resp.status_code == 200:
            return {"roadmap": resp.json()["message"]["content"]}
        else:
            raise HTTPException(status_code=500, detail=f"Ollama returned error: {resp.status_code}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ollama request failed: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
