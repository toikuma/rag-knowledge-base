import React, { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { sendChat } from '../api.js'

function CitationBadge({ citation, onCitationClick }) {
  return (
    <sup className="citation-sup">
      <button
        type="button"
        className="citation-badge"
        title={`${citation.filename} · 第 ${citation.page_idx + 1} 页`}
        onClick={() => onCitationClick(citation)}
      >
        {citation.id}
      </button>
    </sup>
  )
}

function renderText(value, citations, onCitationClick) {
  return value.split(/\[(\d+)\]/g).map((part, index) => {
    if (index % 2 === 0) return part
    const citation = citations.find((item) => item.id === Number(part))
    if (!citation) return `[${part}]`
    return (
      <CitationBadge
        key={`citation-${part}-${index}`}
        citation={citation}
        onCitationClick={onCitationClick}
      />
    )
  })
}

function renderNodes(nodes, citations, onCitationClick) {
  return React.Children.map(nodes, (node) => {
    if (typeof node === 'string') {
      return renderText(node, citations, onCitationClick)
    }
    if (React.isValidElement(node) && node.props.children) {
      return React.cloneElement(
        node,
        {},
        renderNodes(node.props.children, citations, onCitationClick)
      )
    }
    return node
  })
}

function MarkdownAnswer({ answer, citations, onCitationClick }) {
  const wrap = (Tag) =>
    function MarkdownNode({ children }) {
      return <Tag>{renderNodes(children, citations, onCitationClick)}</Tag>
    }

  return (
    <div className="markdown-content">
      <ReactMarkdown
        components={{
          p: wrap('p'),
          li: wrap('li'),
          h1: wrap('h1'),
          h2: wrap('h2'),
          h3: wrap('h3'),
          h4: wrap('h4'),
          h5: wrap('h5'),
          h6: wrap('h6'),
          blockquote: wrap('blockquote'),
          td: wrap('td'),
          th: wrap('th')
        }}
      >
        {answer}
      </ReactMarkdown>
    </div>
  )
}

function CitationCards({ citations, onCitationClick }) {
  if (!citations.length) return null
  return (
    <div className="citation-list">
      <div className="citation-list-title">参考来源 · {citations.length}</div>
      {citations.map((citation) => (
        <button
          className="citation-card"
          type="button"
          key={`${citation.id}-${citation.chunk_id}`}
          onClick={() => onCitationClick(citation)}
        >
          <span className="citation-card-number">{citation.id}</span>
          <span className="citation-card-body">
            <span className="citation-card-meta">
              <span className="citation-filename">{citation.filename}</span>
              <span>第 {citation.page_idx + 1} 页</span>
            </span>
            <span className="citation-card-text">
              {citation.text.slice(0, 80)}
              {citation.text.length > 80 ? '…' : ''}
            </span>
          </span>
          <span className="citation-card-arrow">›</span>
        </button>
      ))}
    </div>
  )
}

export default function Chat({ selectedDocIds, onCitationClick }) {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const messageIdRef = useRef(0)
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  async function handleSubmit(event) {
    event.preventDefault()
    const value = question.trim()
    if (!value || loading) return

    const userMessage = {
      id: ++messageIdRef.current,
      role: 'user',
      content: value
    }
    setMessages((current) => [...current, userMessage])
    setQuestion('')
    setLoading(true)

    try {
      const result = await sendChat(value, selectedDocIds)
      setMessages((current) => [
        ...current,
        {
          id: ++messageIdRef.current,
          role: 'assistant',
          content: result.answer,
          citations: result.citations || []
        }
      ])
    } catch (error) {
      setMessages((current) => [
        ...current,
        {
          id: ++messageIdRef.current,
          role: 'assistant',
          content: error.message || '问答请求失败，请稍后重试。',
          citations: [],
          isError: true
        }
      ])
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="chat-panel">
      <header className="chat-header">
        <div>
          <h2>知识库问答</h2>
          <p>基于文档内容回答，点击引用查看原文</p>
        </div>
        <span className="scope-badge">
          {selectedDocIds.length ? `已选 ${selectedDocIds.length} 篇` : '全部文档'}
        </span>
      </header>

      <div className="message-scroll">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <div className="chat-empty-icon">✦</div>
            <h3>向你的知识库提问</h3>
            <p>上传 PDF，然后询问文档中的任何内容</p>
            <div className="question-hints">
              <span>总结这篇文档的核心观点</span>
              <span>文档中有哪些关键数据？</span>
            </div>
          </div>
        ) : (
          <div className="message-list">
            {messages.map((message) => (
              <div className={`message-row message-${message.role}`} key={message.id}>
                {message.role === 'assistant' && <div className="assistant-avatar">AI</div>}
                <div className="message-content">
                  <div className={`message-bubble${message.isError ? ' message-error' : ''}`}>
                    {message.role === 'assistant' ? (
                      <MarkdownAnswer
                        answer={message.content}
                        citations={message.citations}
                        onCitationClick={onCitationClick}
                      />
                    ) : (
                      message.content
                    )}
                  </div>
                  {message.role === 'assistant' && (
                    <CitationCards
                      citations={message.citations}
                      onCitationClick={onCitationClick}
                    />
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="message-row message-assistant">
                <div className="assistant-avatar">AI</div>
                <div className="message-bubble loading-bubble">
                  <span className="thinking-dot" />
                  <span className="thinking-dot" />
                  <span className="thinking-dot" />
                  <span>正在检索与思考</span>
                </div>
              </div>
            )}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="chat-composer-wrap">
        <form className="chat-composer" onSubmit={handleSubmit}>
          <input
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="输入你的问题…"
            aria-label="问题"
          />
          <button type="submit" disabled={!question.trim() || loading}>
            <span>发送</span>
            <span className="send-arrow">↑</span>
          </button>
        </form>
        <p>回答由 AI 生成，请结合引用来源核对</p>
      </div>
    </main>
  )
}
