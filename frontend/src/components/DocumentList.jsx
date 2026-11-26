import { useEffect, useRef, useState } from 'react'

const STATUS_LABELS = {
  processing: '解析中',
  ready: '就绪',
  error: '失败'
}

export default function DocumentList({
  documents,
  selectedDocIds,
  onToggle,
  onUpload,
  onDelete,
  onRefresh,
  refreshError
}) {
  const fileInputRef = useRef(null)
  const [uploading, setUploading] = useState(false)
  const [deletingId, setDeletingId] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!documents.some((document) => document.status === 'processing')) return
    const timer = window.setInterval(() => {
      onRefresh()
    }, 3000)
    return () => window.clearInterval(timer)
  }, [documents, onRefresh])

  async function handleFileChange(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setUploading(true)
    setError('')
    try {
      await onUpload(file)
    } catch (uploadError) {
      setError(uploadError.message || '上传失败')
    } finally {
      setUploading(false)
    }
  }

  async function handleDelete(docId) {
    setDeletingId(docId)
    setError('')
    try {
      await onDelete(docId)
    } catch (deleteError) {
      setError(deleteError.message || '删除失败')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <aside className="document-panel">
      <div className="brand">
        <div className="brand-mark">R</div>
        <div>
          <h1>RAG 知识库</h1>
          <p>文档智能问答</p>
        </div>
      </div>

      <button
        className="upload-button"
        type="button"
        disabled={uploading}
        onClick={() => fileInputRef.current?.click()}
      >
        <span className="upload-plus">+</span>
        {uploading ? '正在上传…' : '上传 PDF'}
      </button>
      <input
        ref={fileInputRef}
        className="visually-hidden"
        type="file"
        accept="application/pdf,.pdf"
        onChange={handleFileChange}
      />

      <div className="document-section-heading">
        <span>我的文档</span>
        <span className="document-count">{documents.length}</span>
      </div>

      {(error || refreshError) && (
        <div className="panel-error">{error || refreshError}</div>
      )}

      <div className="document-list">
        {documents.length === 0 ? (
          <div className="document-empty">
            <div className="empty-file-icon">PDF</div>
            <p>还没有文档</p>
            <span>上传 PDF 后开始提问</span>
          </div>
        ) : (
          documents.map((document) => (
            <article className="document-item" key={document.doc_id}>
              <div className="document-item-top">
                <label className="document-check" title={document.filename}>
                  <input
                    type="checkbox"
                    checked={selectedDocIds.includes(document.doc_id)}
                    disabled={document.status !== 'ready'}
                    onChange={() => onToggle(document.doc_id)}
                  />
                  <span className="document-name">{document.filename}</span>
                </label>
                <button
                  className="delete-button"
                  type="button"
                  aria-label={`删除 ${document.filename}`}
                  title="删除文档"
                  disabled={deletingId === document.doc_id}
                  onClick={() => handleDelete(document.doc_id)}
                >
                  {deletingId === document.doc_id ? '…' : '×'}
                </button>
              </div>
              <div className="document-meta">
                <span className={`status-badge status-${document.status}`}>
                  {document.status === 'processing' && <span className="mini-spinner" />}
                  {STATUS_LABELS[document.status] || document.status}
                </span>
                {document.status === 'ready' && (
                  <span>{document.chunk_count ?? 0} 个片段</span>
                )}
                {document.status === 'processing' && <span>自动刷新</span>}
              </div>
              {document.status === 'error' && document.error && (
                <p className="document-error" title={document.error}>{document.error}</p>
              )}
            </article>
          ))
        )}
      </div>

      <div className="document-panel-footer">勾选文档可限定问答范围</div>
    </aside>
  )
}
