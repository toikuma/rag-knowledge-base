import { useCallback, useEffect, useState } from 'react'
import DocumentList from './components/DocumentList.jsx'
import Chat from './components/Chat.jsx'
import PdfViewer from './components/PdfViewer.jsx'
import { deleteDocument, getDocuments, uploadDocument } from './api.js'

export default function App() {
  const [documents, setDocuments] = useState([])
  const [selectedDocIds, setSelectedDocIds] = useState([])
  const [refreshError, setRefreshError] = useState('')
  const [viewer, setViewer] = useState(null)

  const loadDocuments = useCallback(async () => {
    try {
      const result = await getDocuments()
      setDocuments(result)
      setSelectedDocIds((current) => current.filter((docId) => (
        result.some((document) => document.doc_id === docId && document.status === 'ready')
      )))
      setRefreshError('')
    } catch (error) {
      setRefreshError(error.message || '文档列表加载失败')
    }
  }, [])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments])

  function handleToggle(docId) {
    setSelectedDocIds((current) => (
      current.includes(docId)
        ? current.filter((id) => id !== docId)
        : [...current, docId]
    ))
  }

  async function handleUpload(file) {
    await uploadDocument(file)
    await loadDocuments()
  }

  async function handleDelete(docId) {
    await deleteDocument(docId)
    setDocuments((current) => current.filter((document) => document.doc_id !== docId))
    setSelectedDocIds((current) => current.filter((id) => id !== docId))
    if (viewer?.docId === docId) setViewer(null)
  }

  const handleCitationClick = useCallback((citation) => {
    setViewer({
      docId: citation.doc_id,
      highlight: {
        page_idx: citation.page_idx,
        bboxes: citation.bboxes || [],
        text: citation.text || ''
      }
    })
  }, [])

  return (
    <div className="app-shell">
      <DocumentList
        documents={documents}
        selectedDocIds={selectedDocIds}
        onToggle={handleToggle}
        onUpload={handleUpload}
        onDelete={handleDelete}
        onRefresh={loadDocuments}
        refreshError={refreshError}
      />
      <Chat selectedDocIds={selectedDocIds} onCitationClick={handleCitationClick} />
      <PdfViewer
        docId={viewer?.docId || null}
        highlight={viewer?.highlight || null}
        onClose={() => setViewer(null)}
      />
    </div>
  )
}
