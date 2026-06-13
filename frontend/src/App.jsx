import React, { useState, useEffect, useRef } from 'react'
import { 
  FolderOpen, 
  MessageSquare, 
  Compass, 
  GraduationCap, 
  Play, 
  RefreshCw, 
  Send, 
  CheckCircle, 
  AlertTriangle, 
  FileCode, 
  Layers, 
  Info,
  ExternalLink,
  ChevronRight,
  BookOpen
} from 'lucide-react'

export default function App() {
  const [activeTab, setActiveTab] = useState('setup')
  const [repos, setRepos] = useState([])
  const [selectedRepo, setSelectedRepo] = useState(null)
  
  // Setup Form State
  const [repoPath, setRepoPath] = useState('')
  const [chatModel, setChatModel] = useState('')
  const [embedModel, setEmbedModel] = useState('nomic-embed-text')
  const [availableModels, setAvailableModels] = useState([])
  const [modelsLoading, setModelsLoading] = useState(false)
  const [warningMessage, setWarningMessage] = useState('')
  
  // Indexing State
  const [indexingRepoId, setIndexingRepoId] = useState(null)
  const [indexingStatus, setIndexingStatus] = useState(null)
  const [progress, setProgress] = useState(null)
  
  // Dashboard & Code Map data
  const [repoDetails, setRepoDetails] = useState({ files: [], dependencies: [] })
  
  // Chat state
  const [chatHistory, setChatHistory] = useState([])
  const [chatInput, setChatInput] = useState('')
  const [chatLoading, setChatLoading] = useState(false)
  const [chatSources, setChatSources] = useState([])
  const [viewerFile, setViewerFile] = useState(null) // { path, content }
  
  // Roadmap state
  const [roadmapContent, setRoadmapContent] = useState('')
  const [roadmapLoading, setRoadmapLoading] = useState(false)
  
  // Active Code Map Node selection
  const [selectedMapFile, setSelectedMapFile] = useState(null)

  const chatEndRef = useRef(null)

  // Fetch Ollama models and indexed repos on mount
  useEffect(() => {
    fetchModels()
    fetchRepos()
  }, [])

  // Auto-scroll chat to bottom
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatHistory, chatLoading])

  // Poll indexing progress if active
  useEffect(() => {
    let interval
    if (indexingRepoId) {
      interval = setInterval(async () => {
        try {
          const res = await fetch(`http://localhost:8000/api/repo/status/${indexingRepoId}`)
          if (res.ok) {
            const data = await res.json()
            setIndexingStatus(data.status)
            setProgress(data.progress)
            
            if (data.status === 'completed') {
              setIndexingRepoId(null)
              fetchRepos()
              // Select the newly indexed repo
              const selected = repos.find(r => r.id === indexingRepoId) || { id: indexingRepoId, path: data.path }
              setSelectedRepo(selected)
              fetchRepoData(indexingRepoId)
              setActiveTab('dashboard')
            } else if (data.status.startsWith('failed')) {
              setIndexingRepoId(null)
            }
          }
        } catch (e) {
          console.error("Polling error:", e)
        }
      }, 1500)
    }
    return () => clearInterval(interval)
  }, [indexingRepoId, repos])

  const fetchModels = async () => {
    setModelsLoading(true)
    try {
      const res = await fetch('http://localhost:8000/api/ollama/models')
      if (res.ok) {
        const data = await res.json()
        setAvailableModels(data.models)
        if (data.models.length > 0) {
          // Select default chat model if found
          const defaults = ['qwen2.5-coder', 'llama3', 'mistral', 'phi3']
          const found = data.models.find(m => defaults.some(d => m.toLowerCase().includes(d)))
          setChatModel(found || data.models[0])
        }
        if (data.warning) {
          setWarningMessage(data.warning)
        } else {
          setWarningMessage('')
        }
      }
    } catch (e) {
      setWarningMessage('Could not connect to FastAPI backend. Make sure FastAPI server is running on port 8000.')
    } finally {
      setModelsLoading(false)
    }
  }

  const fetchRepos = async () => {
    try {
      const res = await fetch('http://localhost:8000/api/repo/list')
      if (res.ok) {
        const data = await res.json()
        setRepos(data.repositories)
      }
    } catch (e) {
      console.error(e)
    }
  }

  const fetchRepoData = async (repoId) => {
    try {
      const res = await fetch(`http://localhost:8000/api/repo/map/${repoId}`)
      if (res.ok) {
        const data = await res.json()
        setRepoDetails(data)
      }
    } catch (e) {
      console.error(e)
    }
  }

  const handleStartIndexing = async (e) => {
    e.preventDefault()
    if (!repoPath || !chatModel) return

    setIndexingStatus('starting')
    try {
      const res = await fetch('http://localhost:8000/api/repo/index', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          repo_path: repoPath,
          chat_model: chatModel,
          embed_model: embedModel
        })
      })

      if (res.ok) {
        const data = await res.json()
        setIndexingRepoId(data.repo_id)
        setIndexingStatus('indexing')
      } else {
        const error = await res.json()
        alert(`Failed: ${error.detail}`)
        setIndexingStatus(null)
      }
    } catch (e) {
      alert("Failed to connect to backend server.")
      setIndexingStatus(null)
    }
  }

  const handleSelectRepo = (repo) => {
    setSelectedRepo(repo)
    fetchRepoData(repo.id)
    setChatHistory([])
    setChatSources([])
    setRoadmapContent('')
    setActiveTab('dashboard')
  }

  const handleSendChat = async (e) => {
    e.preventDefault()
    if (!chatInput.trim() || chatLoading || !selectedRepo) return

    const userMessage = chatInput
    setChatHistory(prev => [...prev, { role: 'user', content: userMessage }])
    setChatInput('')
    setChatLoading(true)

    try {
      const res = await fetch('http://localhost:8000/api/repo/query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          repo_id: selectedRepo.id,
          chat_model: chatModel,
          embed_model: embedModel,
          query: userMessage,
          chat_history: chatHistory
        })
      })

      if (res.ok) {
        const data = await res.json()
        setChatHistory(prev => [...prev, { role: 'assistant', content: data.answer }])
        setChatSources(data.sources)
      } else {
        setChatHistory(prev => [...prev, { role: 'assistant', content: '⚠️ Error: Failed to generate response from model.' }])
      }
    } catch (e) {
      setChatHistory(prev => [...prev, { role: 'assistant', content: '⚠️ Error: Connection to backend failed.' }])
    } finally {
      setChatLoading(false)
    }
  }

  const handleGenerateRoadmap = async () => {
    if (!selectedRepo || roadmapLoading) return
    setRoadmapLoading(true)
    try {
      const res = await fetch('http://localhost:8000/api/repo/roadmap', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          repo_id: selectedRepo.id,
          chat_model: chatModel
        })
      })

      if (res.ok) {
        const data = await res.json()
        setRoadmapContent(data.roadmap)
      } else {
        alert("Failed to generate onboarding roadmap.")
      }
    } catch (e) {
      alert("Error contacting backend server.")
    } finally {
      setRoadmapLoading(false)
    }
  }

  const handleViewFile = (filePath) => {
    const file = repoDetails.files.find(f => f.file_path === filePath)
    if (file) {
      setViewerFile({
        path: filePath,
        content: file.content || '// Content empty'
      })
    } else {
      // Fetch details from backend if file content was not in state
      alert(`Could not open file: ${filePath}`)
    }
  }

  // Count files by language
  const languageStats = repoDetails.files.reduce((acc, f) => {
    acc[f.language] = (acc[f.language] || 0) + 1
    return acc;
  }, {})

  return (
    <div className="app-container">
      {/* Sidebar Section */}
      <div className="sidebar">
        <div className="logo-section">
          <span className="logo-icon">🧠</span>
          <h1 className="logo-text">KnowledgeBase</h1>
        </div>

        <div className="nav-menu">
          <button 
            className={`nav-item ${activeTab === 'setup' ? 'active' : ''}`}
            onClick={() => setActiveTab('setup')}
          >
            <Layers size={18} /> Workspace Setup
          </button>
          
          <button 
            className={`nav-item ${activeTab === 'dashboard' ? 'active' : ''}`}
            disabled={!selectedRepo}
            onClick={() => setActiveTab('dashboard')}
          >
            <FileCode size={18} /> Repo Dashboard
          </button>

          <button 
            className={`nav-item ${activeTab === 'chat' ? 'active' : ''}`}
            disabled={!selectedRepo}
            onClick={() => setActiveTab('chat')}
          >
            <MessageSquare size={18} /> AI Code Chat
          </button>

          <button 
            className={`nav-item ${activeTab === 'codemap' ? 'active' : ''}`}
            disabled={!selectedRepo}
            onClick={() => setActiveTab('codemap')}
          >
            <Compass size={18} /> Visual Code Map
          </button>

          <button 
            className={`nav-item ${activeTab === 'roadmap' ? 'active' : ''}`}
            disabled={!selectedRepo}
            onClick={() => setActiveTab('roadmap')}
          >
            <GraduationCap size={18} /> Onboarding Guide
          </button>
        </div>

        <div className="sidebar-footer">
          {selectedRepo && (
            <div className="repo-badge" title={selectedRepo.path}>
              Active: {selectedRepo.path.split('/').pop()}
            </div>
          )}
          <button className="nav-item" onClick={fetchModels} style={{ padding: '8px' }}>
            <RefreshCw size={14} className={modelsLoading ? 'spin' : ''} /> Refresh Models
          </button>
        </div>
      </div>

      {/* Main Panel Section */}
      <div className="main-content">
        
        {/* Connection Warnings */}
        {warningMessage && (
          <div className="glass-panel" style={{ borderColor: '#ef4444', marginBottom: '24px', display: 'flex', gap: '16px', alignItems: 'center', background: 'rgba(239, 68, 68, 0.05)' }}>
            <AlertTriangle color="#ef4444" size={24} />
            <div>
              <h4 style={{ color: '#ef4444' }}>Ollama / Service Warning</h4>
              <p style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>{warningMessage}</p>
            </div>
          </div>
        )}

        {/* Tab 1: Setup */}
        {activeTab === 'setup' && (
          <div>
            <div className="page-header">
              <h2 className="page-title">Workspace Configuration</h2>
              <p className="page-subtitle">Configure your local workspace repository and select an Ollama local model to build your repository knowledge graph.</p>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr', gap: '30px' }}>
              <div className="glass-panel">
                <h3 style={{ marginBottom: '20px', fontFamily: 'var(--font-heading)' }}>Index a New Repository</h3>
                
                <form onSubmit={handleStartIndexing}>
                  <div className="form-group">
                    <label className="form-label">Local Repository Path</label>
                    <input 
                      type="text" 
                      className="form-input" 
                      placeholder="e.g. C:/Projects/my-project"
                      value={repoPath}
                      onChange={(e) => setRepoPath(e.target.value)}
                      disabled={indexingStatus === 'indexing'}
                    />
                  </div>

                  <div className="form-group">
                    <label className="form-label">Chat & Summary Model (Ollama)</label>
                    <select 
                      className="form-select"
                      value={chatModel}
                      onChange={(e) => setChatModel(e.target.value)}
                      disabled={indexingStatus === 'indexing' || availableModels.length === 0}
                    >
                      {availableModels.length === 0 ? (
                        <option>No models found - Start Ollama</option>
                      ) : (
                        availableModels.map(m => <option key={m} value={m}>{m}</option>)
                      )}
                    </select>
                  </div>

                  <div className="form-group">
                    <label className="form-label">Embedding Model (Ollama)</label>
                    <select 
                      className="form-select"
                      value={embedModel}
                      onChange={(e) => setEmbedModel(e.target.value)}
                      disabled={indexingStatus === 'indexing' || availableModels.length === 0}
                    >
                      <option value="nomic-embed-text">nomic-embed-text (Recommended)</option>
                      {availableModels.filter(m => m !== 'nomic-embed-text').map(m => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                    </select>
                  </div>

                  <button 
                    type="submit" 
                    className="btn btn-primary" 
                    style={{ width: '100%', marginTop: '10px' }}
                    disabled={indexingStatus === 'indexing' || !repoPath || availableModels.length === 0}
                  >
                    <Play size={16} /> {indexingStatus === 'indexing' ? 'Indexing codebase...' : 'Start Knowledge Ingestion'}
                  </button>
                </form>

                {indexingStatus && (
                  <div className="progress-container">
                    <div className="progress-info">
                      <span>Status: {indexingStatus}</span>
                      <span>{progress ? `${progress.percentage}%` : '0%'}</span>
                    </div>
                    <div className="progress-track">
                      <div className="progress-fill" style={{ width: progress ? `${progress.percentage}%` : '0%' }}></div>
                    </div>
                    {progress && progress.current_file && (
                      <div>
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '4px' }}>Processing file:</div>
                        <div className="current-file">{progress.current_file}</div>
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '4px', textAlign: 'right' }}>
                          Processed {progress.current} of {progress.total} files
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="glass-panel">
                <h3 style={{ marginBottom: '20px', fontFamily: 'var(--font-heading)' }}>Indexed Repositories</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  {repos.length === 0 ? (
                    <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>No repositories indexed yet. Enter a path above to scan your first codebase.</p>
                  ) : (
                    repos.map(r => (
                      <div 
                        key={r.id} 
                        className={`source-card ${selectedRepo?.id === r.id ? 'active' : ''}`}
                        onClick={() => handleSelectRepo(r)}
                        style={{ 
                          borderColor: selectedRepo?.id === r.id ? 'var(--color-primary)' : 'var(--panel-border)',
                          background: selectedRepo?.id === r.id ? 'rgba(157, 78, 221, 0.05)' : 'rgba(255, 255, 255, 0.01)'
                        }}
                      >
                        <div style={{ display: 'flex', justifySelf: 'space-between', alignItems: 'center', width: '100%' }}>
                          <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-main)' }}>
                            {r.path.split('/').pop()}
                          </span>
                          <span style={{ fontSize: '0.75rem', color: r.status === 'completed' ? 'var(--color-secondary)' : '#e0aaff', marginLeft: 'auto' }}>
                            {r.status}
                          </span>
                        </div>
                        <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', wordBreak: 'break-all', marginTop: '6px' }}>{r.path}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: Dashboard */}
        {activeTab === 'dashboard' && selectedRepo && (
          <div>
            <div className="page-header">
              <h2 className="page-title">{selectedRepo.path.split('/').pop()} Dashboard</h2>
              <p className="page-subtitle">{selectedRepo.path}</p>
            </div>

            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-val">{repoDetails.files.length}</div>
                <div className="stat-lbl">Indexable Files</div>
              </div>
              <div className="stat-card">
                <div className="stat-val">
                  {repoDetails.files.reduce((sum, f) => sum + (f.token_count || 0), 0).toLocaleString()}
                </div>
                <div className="stat-lbl">Estimated Token Count</div>
              </div>
              <div className="stat-card">
                <div className="stat-val">{Object.keys(languageStats).length}</div>
                <div className="stat-lbl">Languages Detected</div>
              </div>
              <div className="stat-card">
                <div className="stat-val">{repoDetails.dependencies.length}</div>
                <div className="stat-lbl">Import Relations</div>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr', gap: '30px', marginTop: '20px' }}>
              {/* File List */}
              <div className="glass-panel" style={{ maxHeight: '500px', overflowY: 'auto' }}>
                <h3 style={{ marginBottom: '20px', fontFamily: 'var(--font-heading)' }}>Files Repository Index</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {repoDetails.files.map(f => (
                    <div 
                      key={f.id}
                      className="source-card" 
                      onClick={() => handleViewFile(f.file_path)}
                      style={{ padding: '12px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
                    >
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', maxWidth: '80%' }}>
                        <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem', color: 'var(--text-main)' }}>{f.file_path}</span>
                        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{f.summary}</span>
                      </div>
                      <span style={{ fontSize: '0.75rem', background: 'rgba(255, 255, 255, 0.08)', padding: '4px 8px', borderRadius: '4px', textTransform: 'uppercase' }}>
                        {f.language}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Language Breakdown */}
              <div className="glass-panel">
                <h3 style={{ marginBottom: '20px', fontFamily: 'var(--font-heading)' }}>Language Composition</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                  {Object.entries(languageStats).map(([lang, count]) => {
                    const pct = Math.round((count / repoDetails.files.length) * 100)
                    return (
                      <div key={lang}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.9rem', marginBottom: '6px' }}>
                          <span style={{ textTransform: 'capitalize', fontWeight: 500 }}>{lang}</span>
                          <span style={{ color: 'var(--text-muted)' }}>{count} file(s) ({pct}%)</span>
                        </div>
                        <div className="progress-track" style={{ height: '6px' }}>
                          <div 
                            className="progress-fill" 
                            style={{ 
                              width: `${pct}%`, 
                              background: lang === 'python' ? '#4584b6' : lang === 'typescript' ? '#3178c6' : lang === 'javascript' ? '#f1e05a' : 'var(--color-primary)'
                            }}
                          ></div>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 3: Chat */}
        {activeTab === 'chat' && selectedRepo && (
          <div className="chat-container">
            <div className="chat-messages-panel">
              <div className="chat-history">
                {chatHistory.length === 0 ? (
                  <div style={{ textAlign: 'center', margin: 'auto', maxWidth: '450px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
                    <span style={{ fontSize: '3rem' }}>🤖</span>
                    <h3 style={{ fontFamily: 'var(--font-heading)' }}>Chat with repository</h3>
                    <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', lineHeight: 1.5 }}>
                      Ask questions about this codebase. The AI will look up relevant classes, functions, and import graphs to formulate exact answers.
                    </p>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', justifyContent: 'center', marginTop: '12px' }}>
                      <button className="nav-item active" style={{ fontSize: '0.8rem', padding: '6px 12px' }} onClick={() => setChatInput("Where is the entry point of the app?")}>
                        "Where is the entry point?"
                      </button>
                      <button className="nav-item active" style={{ fontSize: '0.8rem', padding: '6px 12px' }} onClick={() => setChatInput("What external dependencies are used?")}>
                        "What dependencies are used?"
                      </button>
                      <button className="nav-item active" style={{ fontSize: '0.8rem', padding: '6px 12px' }} onClick={() => setChatInput("Explain how the database models are structured")}>
                        "Explain database models"
                      </button>
                    </div>
                  </div>
                ) : (
                  chatHistory.map((chat, idx) => (
                    <div key={idx} className={`chat-bubble ${chat.role}`}>
                      <div style={{ fontWeight: 600, fontSize: '0.8rem', marginBottom: '4px', textTransform: 'uppercase', color: chat.role === 'user' ? '#d4af37' : 'var(--color-secondary)' }}>
                        {chat.role === 'user' ? 'Developer' : 'RKB Agent'}
                      </div>
                      <div style={{ whiteSpace: 'pre-wrap' }}>
                        {chat.content}
                      </div>
                    </div>
                  ))
                )}
                
                {chatLoading && (
                  <div className="chat-bubble assistant" style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    <div className="loader-spinner" style={{ width: '20px', height: '20px', margin: 0 }}></div>
                    <span style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Searching codebase & thinking...</span>
                  </div>
                )}
                <div ref={chatEndRef} />
              </div>

              <form onSubmit={handleSendChat} className="chat-input-area">
                <textarea 
                  className="chat-textarea" 
                  placeholder="Ask a question about the code... (e.g. How does authentication work?)"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      handleSendChat(e)
                    }
                  }}
                  disabled={chatLoading}
                />
                <button type="submit" className="btn btn-primary" style={{ padding: '0 24px' }} disabled={chatLoading || !chatInput.trim()}>
                  <Send size={18} />
                </button>
              </form>
            </div>

            {/* Chat Sidebar for Sources */}
            <div className="chat-sidebar">
              <div className="sidebar-header">
                🔍 Retrieval References ({chatSources.length})
              </div>
              <div className="sources-list">
                {chatSources.length === 0 ? (
                  <div style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '40px 0', fontSize: '0.9rem' }}>
                    Reference sources will appear here after you ask a question.
                  </div>
                ) : (
                  chatSources.map((source, idx) => (
                    <div key={idx} className="source-card" onClick={() => handleViewFile(source.file_path)}>
                      <div className="source-card-header">
                        <span className="source-path">{source.file_path}</span>
                        <span className="source-sim">{(source.similarity * 100).toFixed(0)}% match</span>
                      </div>
                      <p className="source-summary">{source.summary}</p>
                      <div style={{ marginTop: '8px', fontSize: '0.75rem', color: 'var(--color-secondary)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                        <ExternalLink size={10} /> View full code
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* Tab 4: Code Map */}
        {activeTab === 'codemap' && selectedRepo && (
          <div>
            <div className="page-header">
              <h2 className="page-title">Interactive Code Map</h2>
              <p className="page-subtitle">Inspect code dependency flows and imports across your workspace.</p>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 0.8fr', gap: '30px' }}>
              {/* Visual Connections Panel */}
              <div className="glass-panel" style={{ height: 'calc(100vh - 220px)', overflowY: 'auto' }}>
                <h3 style={{ marginBottom: '20px', fontFamily: 'var(--font-heading)' }}>Dependency Connections</h3>
                
                {repoDetails.dependencies.length === 0 ? (
                  <div className="map-placeholder">
                    <Info size={32} color="var(--text-muted)" />
                    <p>No code import connections extracted. Code maps work best for JavaScript/TypeScript and Python.</p>
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                    {repoDetails.files.map(file => {
                      // Find connections
                      const imports = repoDetails.dependencies.filter(d => d.source_path === file.file_path)
                      const importedBy = repoDetails.dependencies.filter(d => d.target_path === file.file_path)
                      
                      if (imports.length === 0 && importedBy.length === 0) return null

                      return (
                        <div 
                          key={file.id} 
                          className="source-card"
                          onClick={() => setSelectedMapFile(selectedMapFile === file.file_path ? null : file.file_path)}
                          style={{ 
                            borderColor: selectedMapFile === file.file_path ? 'var(--color-secondary)' : 'var(--panel-border)',
                            background: selectedMapFile === file.file_path ? 'rgba(0, 245, 212, 0.03)' : 'rgba(255, 255, 255, 0.01)'
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem', fontWeight: 600 }}>{file.file_path}</span>
                            <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                              Imports: {imports.length} | Imported By: {importedBy.length}
                            </span>
                          </div>

                          {selectedMapFile === file.file_path && (
                            <div style={{ marginTop: '14px', borderTop: '1px solid rgba(255, 255, 255, 0.06)', paddingTop: '10px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
                              
                              {imports.length > 0 && (
                                <div>
                                  <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--color-primary)', marginBottom: '4px' }}>Imports files:</div>
                                  <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', paddingLeft: '8px' }}>
                                    {imports.map((dep, dIdx) => (
                                      <div key={dIdx} className="nav-item active" style={{ fontSize: '0.75rem', padding: '4px 8px', fontFamily: 'var(--font-mono)', cursor: 'pointer' }} onClick={(e) => { e.stopPropagation(); handleViewFile(dep.target_path) }}>
                                        {dep.target_path}
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}

                              {importedBy.length > 0 && (
                                <div>
                                  <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--color-secondary)', marginBottom: '4px' }}>Imported by:</div>
                                  <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', paddingLeft: '8px' }}>
                                    {importedBy.map((dep, dIdx) => (
                                      <div key={dIdx} className="nav-item active" style={{ fontSize: '0.75rem', padding: '4px 8px', fontFamily: 'var(--font-mono)', borderColor: 'rgba(0, 245, 212, 0.15)', background: 'rgba(0, 245, 212, 0.05)', color: 'var(--color-secondary)', cursor: 'pointer' }} onClick={(e) => { e.stopPropagation(); handleViewFile(dep.source_path) }}>
                                        {dep.source_path}
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}
                              
                              <button className="btn btn-secondary" style={{ padding: '6px 12px', fontSize: '0.8rem', alignSelf: 'flex-start' }} onClick={(e) => { e.stopPropagation(); handleViewFile(file.file_path) }}>
                                Inspect Code
                              </button>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>

              {/* Architecture Context Sidebar */}
              <div className="glass-panel">
                <h3 style={{ marginBottom: '20px', fontFamily: 'var(--font-heading)' }}>Map Overview</h3>
                <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', lineHeight: 1.5, marginBottom: '20px' }}>
                  The map extracts internal import pathways. Click on any file card to reveal its direct dependencies and caller references, or inspect full code segments instantly.
                </p>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', background: 'rgba(255,255,255,0.02)', padding: '12px', borderRadius: '8px' }}>
                    <div style={{ width: '12px', height: '12px', background: 'var(--color-primary)', borderRadius: '50%' }}></div>
                    <span style={{ fontSize: '0.85rem' }}>Outward Imports (Modules read by this file)</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', background: 'rgba(255,255,255,0.02)', padding: '12px', borderRadius: '8px' }}>
                    <div style={{ width: '12px', height: '12px', background: 'var(--color-secondary)', borderRadius: '50%' }}></div>
                    <span style={{ fontSize: '0.85rem' }}>Inward Callers (Modules consuming this file)</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 5: Roadmap */}
        {activeTab === 'roadmap' && selectedRepo && (
          <div>
            <div className="page-header">
              <h2 className="page-title">Onboarding Roadmap</h2>
              <p className="page-subtitle">Get a structured onboarding guide generated specifically for this repository's architecture.</p>
            </div>

            {roadmapLoading ? (
              <div className="glass-panel" style={{ textAlign: 'center', padding: '60px 0' }}>
                <div className="loader-spinner" style={{ marginBottom: '20px' }}></div>
                <h3>Structuring onboarding curriculum...</h3>
                <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginTop: '8px' }}>The LLM is inspecting all repository file summaries to create a structured onboarding path.</p>
              </div>
            ) : roadmapContent ? (
              <div className="roadmap-container">
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '24px', alignItems: 'center' }}>
                  <h3 style={{ fontFamily: 'var(--font-heading)', color: 'var(--color-secondary)', display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <BookOpen size={20} /> 5-Day Onboarding Plan
                  </h3>
                  <button className="btn btn-secondary" style={{ padding: '8px 16px', fontSize: '0.85rem' }} onClick={handleGenerateRoadmap}>
                    <RefreshCw size={12} /> Re-Generate Guide
                  </button>
                </div>
                <div style={{ whiteSpace: 'pre-wrap' }}>
                  {roadmapContent}
                </div>
              </div>
            ) : (
              <div className="glass-panel" style={{ textAlign: 'center', padding: '60px 0' }}>
                <span style={{ fontSize: '3rem', marginBottom: '16px', display: 'block' }}>🧭</span>
                <h3 style={{ fontFamily: 'var(--font-heading)', marginBottom: '8px' }}>Generate Onboarding Roadmap</h3>
                <p style={{ color: 'var(--text-muted)', fontSize: '0.95rem', maxWidth: '500px', margin: '0 auto 24px auto', lineHeight: 1.5 }}>
                  Analyze file functions, modules, and directories to structure a custom day-by-day reading curriculum for new team joiners.
                </p>
                <button className="btn btn-primary" onClick={handleGenerateRoadmap}>
                  Create Guided Roadmap
                </button>
              </div>
            )}
          </div>
        )}

      </div>

      {/* Code Inspector Overlay Modal */}
      {viewerFile && (
        <div className="file-viewer-modal" onClick={() => setViewerFile(null)}>
          <div className="file-viewer-content" onClick={(e) => e.stopPropagation()}>
            <div className="file-viewer-header">
              <span className="file-viewer-path">{viewerFile.path}</span>
              <button className="close-btn" onClick={() => setViewerFile(null)}>&times;</button>
            </div>
            <div className="file-viewer-body">
              <pre className="code-display">
                {viewerFile.content}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
