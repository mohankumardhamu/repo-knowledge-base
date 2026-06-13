import sqlite3
import numpy as np
import os
from typing import List, Dict, Any, Tuple

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kb_store.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Repositories table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS repositories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT UNIQUE,
        status TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # 2. Files table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repo_id INTEGER,
        file_path TEXT,
        language TEXT,
        content TEXT,
        summary TEXT,
        token_count INTEGER,
        FOREIGN KEY (repo_id) REFERENCES repositories(id) ON DELETE CASCADE,
        UNIQUE(repo_id, file_path)
    )
    """)
    
    # 3. Code Elements table (classes, functions, methods, modules)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS code_elements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_id INTEGER,
        element_type TEXT, -- 'class', 'function', 'method', 'file_chunk'
        name TEXT,
        signature TEXT,
        content TEXT,
        start_line INTEGER,
        end_line INTEGER,
        FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
    )
    """)
    
    # 4. Dependencies table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dependencies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repo_id INTEGER,
        source_path TEXT,
        target_path TEXT,
        dependency_type TEXT, -- 'import', 'call'
        FOREIGN KEY (repo_id) REFERENCES repositories(id) ON DELETE CASCADE,
        UNIQUE(repo_id, source_path, target_path)
    )
    """)
    
    # 5. Embeddings table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS embeddings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_id INTEGER,
        element_id INTEGER, -- NULL if embedding is for the entire file summary
        vector BLOB,
        FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
        FOREIGN KEY (element_id) REFERENCES code_elements(id) ON DELETE CASCADE
    )
    """)
    
    conn.commit()
    conn.close()

def add_repository(path: str) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO repositories (path, status) VALUES (?, ?) ON CONFLICT(path) DO UPDATE SET status = ?",
            (path, "indexing", "indexing")
        )
        conn.commit()
        cursor.execute("SELECT id FROM repositories WHERE path = ?", (path,))
        repo_id = cursor.fetchone()[0]
        return repo_id
    finally:
        conn.close()

def update_repo_status(repo_id: int, status: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE repositories SET status = ? WHERE id = ?", (status, repo_id))
    conn.commit()
    conn.close()

def get_repositories() -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, path, status, created_at FROM repositories")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def clear_repo_data(repo_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM files WHERE repo_id = ?", (repo_id,))
    cursor.execute("DELETE FROM dependencies WHERE repo_id = ?", (repo_id,))
    conn.commit()
    conn.close()

def add_file(repo_id: int, file_path: str, language: str, content: str, summary: str, token_count: int) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO files (repo_id, file_path, language, content, summary, token_count)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(repo_id, file_path) DO UPDATE SET
             language=excluded.language,
             content=excluded.content,
             summary=excluded.summary,
             token_count=excluded.token_count""",
        (repo_id, file_path, language, content, summary, token_count)
    )
    conn.commit()
    cursor.execute("SELECT id FROM files WHERE repo_id = ? AND file_path = ?", (repo_id, file_path))
    file_id = cursor.fetchone()[0]
    conn.close()
    return file_id

def add_code_element(file_id: int, element_type: str, name: str, signature: str, content: str, start_line: int, end_line: int) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """INSERT INTO code_elements (file_id, element_type, name, signature, content, start_line, end_line)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (file_id, element_type, name, signature, content, start_line, end_line)
    )
    conn.commit()
    element_id = cursor.lastrowid
    conn.close()
    return element_id

def add_dependency(repo_id: int, source_path: str, target_path: str, dependency_type: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """INSERT INTO dependencies (repo_id, source_path, target_path, dependency_type)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(repo_id, source_path, target_path) DO NOTHING""",
            (repo_id, source_path, target_path, dependency_type)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()

def add_embedding(file_id: int, element_id: int, vector: List[float]):
    conn = get_db_connection()
    cursor = conn.cursor()
    # Serialize vector to raw bytes (float32)
    vector_bytes = np.array(vector, dtype=np.float32).tobytes()
    cursor.execute(
        "INSERT INTO embeddings (file_id, element_id, vector) VALUES (?, ?, ?)",
        (file_id, element_id, vector_bytes)
    )
    conn.commit()
    conn.close()

def search_similar_code(repo_id: int, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Performs cosine similarity search using numpy on the retrieved SQLite vectors.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Query all embeddings for files in this repository
    cursor.execute(
        """SELECT e.id, e.file_id, e.element_id, e.vector, f.file_path, f.language,
                  ce.element_type, ce.name, ce.signature, ce.content as element_content,
                  ce.start_line, ce.end_line, f.summary as file_summary, f.content as file_content
           FROM embeddings e
           JOIN files f ON e.file_id = f.id
           LEFT JOIN code_elements ce ON e.element_id = ce.id
           WHERE f.repo_id = ?""",
        (repo_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        return []
    
    # Unpack database vectors
    db_vectors = []
    metadata = []
    
    for row in rows:
        vector_bytes = row['vector']
        vec = np.frombuffer(vector_bytes, dtype=np.float32)
        db_vectors.append(vec)
        
        # If element_id is null, it represents a file summary embedding
        metadata.append({
            "file_id": row['file_id'],
            "element_id": row['element_id'],
            "file_path": row['file_path'],
            "language": row['language'],
            "element_type": row['element_type'] or "file_summary",
            "name": row['name'] or "file",
            "signature": row['signature'] or "",
            "content": row['element_content'] or row['file_summary'] or "",
            "start_line": row['start_line'],
            "end_line": row['end_line'],
            "file_content": row['file_content']
        })
        
    db_vectors = np.array(db_vectors)
    q_vec = np.array(query_vector, dtype=np.float32)
    
    # Cosine Similarity Calculation
    dot_product = np.dot(db_vectors, q_vec)
    db_norms = np.linalg.norm(db_vectors, axis=1)
    q_norm = np.linalg.norm(q_vec)
    
    # Prevent division by zero
    norms = db_norms * q_norm
    norms[norms == 0] = 1e-10
    
    similarities = dot_product / norms
    
    # Sort and return top_k
    sorted_indices = np.argsort(similarities)[::-1][:top_k]
    
    results = []
    for idx in sorted_indices:
        item = metadata[idx].copy()
        item["similarity"] = float(similarities[idx])
        results.append(item)
        
    return results

def get_repo_details(repo_id: int) -> Dict[str, Any]:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Fetch file structure
    cursor.execute("SELECT id, file_path, language, token_count, summary FROM files WHERE repo_id = ?", (repo_id,))
    files = [dict(row) for row in cursor.fetchall()]
    
    # Fetch dependencies
    cursor.execute("SELECT source_path, target_path, dependency_type FROM dependencies WHERE repo_id = ?", (repo_id,))
    deps = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return {
        "files": files,
        "dependencies": deps
    }

# Initialize database schema on load
init_db()
print("Database initialized successfully.")
