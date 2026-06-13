import os
import re
import requests
import pathspec
from typing import List, Dict, Any, Tuple
from database import add_file, add_code_element, add_dependency, add_embedding, clear_repo_data, update_repo_status

OLLAMA_URL = "http://localhost:11434"

# Common code file extensions to scan
SUPPORTED_EXTENSIONS = {
    '.py', '.js', '.jsx', '.ts', '.tsx', '.go', '.java', '.cpp', '.c', 
    '.h', '.hpp', '.cs', '.rb', '.php', '.rs', '.kt', '.swift', '.html', 
    '.css', '.md', '.json', '.yaml', '.yml', '.sql', '.sh'
}

def load_gitignore(repo_path: str) -> pathspec.PathSpec:
    """
    Loads .gitignore from repository and returns a pathspec matcher.
    """
    gitignore_path = os.path.join(repo_path, ".gitignore")
    patterns = []
    
    # Always ignore common build and system directories
    default_ignores = [
        "node_modules/", ".git/", "__pycache__/", "venv/", "env/", 
        ".env*", "dist/", "build/", "*.db", "*.sqlite3", ".idea/", ".vscode/"
    ]
    patterns.extend(default_ignores)
    
    if os.path.exists(gitignore_path):
        try:
            with open(gitignore_path, 'r', encoding='utf-8', errors='ignore') as f:
                patterns.extend(f.read().splitlines())
        except Exception as e:
            print(f"Error reading gitignore: {e}")
            
    return pathspec.PathSpec.from_lines('gitwildmatch', patterns)

def is_binary(file_path: str) -> bool:
    """
    Checks if a file is binary by searching for null bytes.
    """
    try:
        with open(file_path, 'rb') as f:
            chunk = f.read(1024)
            if b'\x00' in chunk:
                return True
    except Exception:
        return True
    return False

def extract_code_elements_generic(content: str, language: str) -> List[Dict[str, Any]]:
    """
    Extracts logical chunks, classes, and functions from the code using regex.
    Provides a language-agnostic fallback.
    """
    elements = []
    lines = content.splitlines()
    
    # 1. Specialized extraction rules for common languages
    if language in {'python'}:
        # Match python class and function definitions
        class_regex = re.compile(r'^\s*class\s+([a-zA-Z0-9_]+)(?:\(([^)]*)\))?\s*:', re.MULTILINE)
        def_regex = re.compile(r'^\s*def\s+([a-zA-Z0-9_]+)\s*\(([^)]*)\)(?:\s*->\s*[^:]+)?\s*:', re.MULTILINE)
        
        # Parse classes
        for match in class_regex.finditer(content):
            name = match.group(1)
            sig = match.group(0).strip()
            start_pos = match.start()
            start_line = content[:start_pos].count('\n') + 1
            elements.append({
                "type": "class",
                "name": name,
                "signature": sig,
                "start_line": start_line,
                "content": ""  # Filled in chunking step
            })
            
        # Parse functions
        for match in def_regex.finditer(content):
            name = match.group(1)
            sig = match.group(0).strip()
            start_pos = match.start()
            start_line = content[:start_pos].count('\n') + 1
            # Distinguish class methods from top-level functions based on indent
            line_text = lines[start_line - 1]
            elem_type = "method" if line_text.startswith('    ') or line_text.startswith('\t') else "function"
            elements.append({
                "type": elem_type,
                "name": name,
                "signature": sig,
                "start_line": start_line,
                "content": ""
            })
            
    elif language in {'javascript', 'typescript', 'typescriptreact', 'javascriptreact'}:
        # Match class and function/method structures in JS/TS
        class_regex = re.compile(r'^\s*(?:export\s+)?class\s+([a-zA-Z0-9_]+)', re.MULTILINE)
        func_regex = re.compile(r'^\s*(?:export\s+)?(?:async\s+)?function\s+([a-zA-Z0-9_]+)\s*\(([^)]*)\)', re.MULTILINE)
        arrow_func_regex = re.compile(r'^\s*(?:const|let|var)\s+([a-zA-Z0-9_]+)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>', re.MULTILINE)
        
        for match in class_regex.finditer(content):
            elements.append({
                "type": "class",
                "name": match.group(1),
                "signature": match.group(0).strip(),
                "start_line": content[:match.start()].count('\n') + 1,
                "content": ""
            })
            
        for match in func_regex.finditer(content):
            elements.append({
                "type": "function",
                "name": match.group(1),
                "signature": match.group(0).strip(),
                "start_line": content[:match.start()].count('\n') + 1,
                "content": ""
            })

        for match in arrow_func_regex.finditer(content):
            elements.append({
                "type": "function",
                "name": match.group(1),
                "signature": match.group(0).strip(),
                "start_line": content[:match.start()].count('\n') + 1,
                "content": ""
            })

    # Sort elements by start line
    elements.sort(key=lambda x: x["start_line"])
    
    # 2. Fill content for elements by scanning until the next element start
    for i, elem in enumerate(elements):
        start_idx = elem["start_line"] - 1
        end_idx = elements[i+1]["start_line"] - 1 if i + 1 < len(elements) else len(lines)
        elem["end_line"] = end_idx
        elem["content"] = "\n".join(lines[start_idx:end_idx])
        
    # 3. Create generic text chunks for files without elements, or very large files
    # This ensures everything gets indexed.
    chunk_size = 50  # lines
    overlap = 10
    
    # If we found no structures, or the file is large, we slice it into chunks
    if not elements or len(lines) > 100:
        for idx in range(0, len(lines), chunk_size - overlap):
            start = idx
            end = min(idx + chunk_size, len(lines))
            chunk_content = "\n".join(lines[start:end])
            
            # Skip empty chunks
            if not chunk_content.strip():
                continue
                
            elements.append({
                "type": "file_chunk",
                "name": f"lines_{start+1}_{end}",
                "signature": f"Lines {start+1} to {end}",
                "start_line": start + 1,
                "end_line": end,
                "content": chunk_content
            })
            
            if end >= len(lines):
                break
                
    return elements

def extract_dependencies(content: str, file_path: str, repo_files: List[str]) -> List[Tuple[str, str]]:
    """
    Parses file imports and checks if they link to other files in the repo.
    """
    deps = []
    # Search for import-like statements
    import_patterns = [
        # Python: import X, from X import Y
        re.compile(r'^\s*import\s+([a-zA-Z0-9_\.]+)', re.MULTILINE),
        re.compile(r'^\s*from\s+([a-zA-Z0-9_\.]+)\s+import', re.MULTILINE),
        # JS/TS: import ... from 'X', require('X')
        re.compile(r'import\s+.*?\s+from\s+[\'"]([^\'"]+)[\'"]'),
        re.compile(r'require\s*\(\s*[\'"]([^\'"]+)[\'"]\s*\)'),
        # Go: import "X" or import (...)
        re.compile(r'import\s+[\'"]([^\'"]+)[\'"]')
    ]
    
    file_dir = os.path.dirname(file_path)
    
    for pattern in import_patterns:
        for match in pattern.finditer(content):
            imported = match.group(1)
            
            # Check relative imports (e.g. ./utils, ../config)
            if imported.startswith('.'):
                normalized = os.path.normpath(os.path.join(file_dir, imported))
                # Search for files matching this relative path (with various extensions)
                for rf in repo_files:
                    rf_no_ext = os.path.splitext(rf)[0]
                    if rf == normalized or rf_no_ext == normalized or rf_no_ext.endswith(normalized.replace('\\', '/')):
                        deps.append((file_path, rf))
                        break
            else:
                # Check absolute-like imports (e.g. subfolder/module)
                # Try matching end paths or package folders
                import_parts = imported.replace('.', '/').split('/')
                for rf in repo_files:
                    rf_parts = rf.split(os.sep)
                    # Simple heuristic: if the import matches path suffix
                    if len(import_parts) > 0 and import_parts[-1] in rf_parts:
                        deps.append((file_path, rf))
                        break
    return list(set(deps))

def get_ollama_embedding(text: str, embed_model: str) -> List[float]:
    """
    Calls local Ollama API to get vector embedding.
    """
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": embed_model, "prompt": text},
            timeout=15
        )
        if resp.status_code == 200:
            return resp.json()["embedding"]
        else:
            print(f"Ollama embedding error: {resp.status_code} - {resp.text}")
    except Exception as e:
        print(f"Failed to connect to Ollama for embedding: {e}")
    # Return zero-vector fallback
    return [0.0] * 384  # nomic-embed-text/all-minilm usually have 384 or 768 dims

def get_file_summary(file_path: str, content: str, chat_model: str) -> str:
    """
    Asks Ollama model to generate a 2-3 sentence summary of the file.
    """
    prompt = f"""Summarize the purpose of the following file in 2-3 concise sentences. Focus on what it exports/defines and its primary responsibility. Do not include markdown formatting or details about dependencies.

File: {file_path}

Content:
{content[:2000]} -- (truncated if too long)"""

    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": chat_model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False
            },
            timeout=30
        )
        if resp.status_code == 200:
            return resp.json()["message"]["content"].strip()
    except Exception as e:
        print(f"Failed to connect to Ollama for summary: {e}")
    return "Summary unavailable."

def index_repository(repo_path: str, repo_id: int, chat_model: str, embed_model: str, progress_callback=None):
    """
    Main pipeline to crawl, parse, summarize, and embed a repository.
    """
    try:
        update_repo_status(repo_id, "indexing")
        clear_repo_data(repo_id)
        
        repo_path = os.path.abspath(repo_path)
        spec = load_gitignore(repo_path)
        
        # 1. Walk directory and collect file list
        all_files = []
        for root, dirs, files in os.walk(repo_path):
            # Prune directories matching gitignore
            rel_dir = os.path.relpath(root, repo_path)
            if rel_dir != ".":
                if spec.match_file(rel_dir + "/"):
                    dirs[:] = [] # Skip traversing this directory
                    continue
                    
            for file in files:
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, repo_path)
                
                # Check gitignore
                if spec.match_file(rel_path):
                    continue
                    
                # Check extension and binary
                ext = os.path.splitext(file)[1].lower()
                if ext in SUPPORTED_EXTENSIONS and not is_binary(full_path):
                    all_files.append((full_path, rel_path, ext))
                    
        total_files = len(all_files)
        if total_files == 0:
            print("No indexable files found.")
            update_repo_status(repo_id, "completed")
            return
            
        print(f"Found {total_files} files to index in {repo_path}")
        
        # Store list of relative paths for dependency matching
        rel_file_paths = [f[1] for f in all_files]
        
        # 2. Process files
        for idx, (full_path, rel_path, ext) in enumerate(all_files):
            if progress_callback:
                progress_callback(idx + 1, total_files, rel_path)
                
            print(f"[{idx+1}/{total_files}] Processing {rel_path}...")
            
            # Detect language string
            lang = ext[1:] if ext.startswith('.') else 'text'
            if lang in {'js', 'jsx'}: lang = 'javascript'
            elif lang in {'ts', 'tsx'}: lang = 'typescript'
            elif lang == 'py': lang = 'python'
            
            try:
                with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
            except Exception as e:
                print(f"Skipping {rel_path}: {e}")
                continue
                
            # Compute token count estimate
            token_count = len(content) // 4
            
            # Generate file summary (only if model is available)
            summary = get_file_summary(rel_path, content, chat_model)
            
            # Add to files table
            file_id = add_file(repo_id, rel_path, lang, content, summary, token_count)
            
            # Extract dependencies
            deps = extract_dependencies(content, rel_path, rel_file_paths)
            for src, dest in deps:
                add_dependency(repo_id, src, dest, "import")
                
            # Add file summary embedding
            file_summary_vec = get_ollama_embedding(f"File summary of {rel_path}: {summary}", embed_model)
            add_embedding(file_id, None, file_summary_vec)
            
            # Parse code elements/chunks
            elements = extract_code_elements_generic(content, lang)
            for elem in elements:
                # Save code element
                elem_id = add_code_element(
                    file_id=file_id,
                    element_type=elem["type"],
                    name=elem["name"],
                    signature=elem["signature"],
                    content=elem["content"],
                    start_line=elem["start_line"],
                    end_line=elem["end_line"]
                )
                
                # Generate embedding for element signature and content
                embed_text = f"File: {rel_path}\nType: {elem['type']}\nName: {elem['name']}\nSignature: {elem['signature']}\nContent:\n{elem['content']}"
                elem_vec = get_ollama_embedding(embed_text, embed_model)
                add_embedding(file_id, elem_id, elem_vec)
                
        update_repo_status(repo_id, "completed")
        print("Indexing completed successfully!")
        
    except Exception as e:
        print(f"Error indexing repository: {e}")
        update_repo_status(repo_id, f"failed: {str(e)}")
