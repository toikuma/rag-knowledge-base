async function request(path, options = {}) {
  const response = await fetch(path, options)
  if (!response.ok) {
    let message = `请求失败（${response.status}）`
    try {
      const data = await response.json()
      message = data.detail || data.message || message
    } catch {
      const text = await response.text()
      if (text) message = text
    }
    throw new Error(message)
  }
  if (response.status === 204) return null
  return response.json()
}

export function getDocuments() {
  return request('/api/documents')
}

export function uploadDocument(file, parser) {
  const formData = new FormData()
  formData.append('file', file)
  if (parser) formData.append('parser', parser)
  return request('/api/documents', {
    method: 'POST',
    body: formData
  })
}

export function deleteDocument(docId) {
  return request(`/api/documents/${encodeURIComponent(docId)}`, {
    method: 'DELETE'
  })
}

export function sendChat(question, docIds) {
  return request('/api/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      question,
      doc_ids: docIds.length ? docIds : null
    })
  })
}
