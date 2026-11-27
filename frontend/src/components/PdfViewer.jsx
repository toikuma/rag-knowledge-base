import { useCallback, useEffect, useRef, useState } from 'react'
import * as pdfjsLib from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl

function normalizeText(value) {
  return (value || '').replace(/\s+/g, '').toLowerCase()
}

function longestCommonSubstringLength(first, second) {
  if (!first || !second) return 0
  let previous = new Array(second.length + 1).fill(0)
  let longest = 0
  for (let firstIndex = 1; firstIndex <= first.length; firstIndex += 1) {
    const current = new Array(second.length + 1).fill(0)
    for (let secondIndex = 1; secondIndex <= second.length; secondIndex += 1) {
      if (first[firstIndex - 1] === second[secondIndex - 1]) {
        current[secondIndex] = previous[secondIndex - 1] + 1
        longest = Math.max(longest, current[secondIndex])
      }
    }
    previous = current
  }
  return longest
}

function clearHighlights(pageElement, textLayerElement, highlightLayerElement) {
  if (highlightLayerElement) highlightLayerElement.replaceChildren()
  if (textLayerElement) {
    textLayerElement.querySelectorAll('.text-highlight').forEach((span) => {
      span.classList.remove('text-highlight')
    })
  }
  if (pageElement) pageElement.classList.remove('has-highlight')
}

function PdfPage({ pdfDoc, pageNumber, scale, highlight, registerPage, onNavigate }) {
  const pageRef = useRef(null)
  const canvasRef = useRef(null)
  const textLayerRef = useRef(null)
  const highlightLayerRef = useRef(null)
  const [rendered, setRendered] = useState(false)
  const [pageError, setPageError] = useState('')

  const setPageElement = useCallback(
    (element) => {
      pageRef.current = element
      registerPage(pageNumber, element)
    },
    [pageNumber, registerPage]
  )

  useEffect(() => {
    let cancelled = false
    let renderTask
    let textLayer

    async function renderPage() {
      setRendered(false)
      setPageError('')
      clearHighlights(pageRef.current, textLayerRef.current, highlightLayerRef.current)
      try {
        const page = await pdfDoc.getPage(pageNumber)
        if (cancelled) return
        const viewport = page.getViewport({ scale })
        const canvas = canvasRef.current
        const pageElement = pageRef.current
        const textLayerElement = textLayerRef.current
        const outputScale = window.devicePixelRatio || 1
        const canvasContext = canvas.getContext('2d', { alpha: false })

        pageElement.style.width = `${viewport.width}px`
        pageElement.style.height = `${viewport.height}px`
        canvas.width = Math.floor(viewport.width * outputScale)
        canvas.height = Math.floor(viewport.height * outputScale)
        canvas.style.width = `${viewport.width}px`
        canvas.style.height = `${viewport.height}px`
        textLayerElement.replaceChildren()
        textLayerElement.style.setProperty('--scale-factor', scale)
        textLayerElement.style.setProperty('--total-scale-factor', scale)

        const renderParameters = { canvasContext, viewport }
        if (outputScale !== 1) {
          renderParameters.transform = [outputScale, 0, 0, outputScale, 0, 0]
        }
        renderTask = page.render(renderParameters)
        await renderTask.promise
        if (cancelled) return

        textLayer = new pdfjsLib.TextLayer({
          textContentSource: await page.getTextContent(),
          container: textLayerElement,
          viewport
        })
        await textLayer.render()
        if (!cancelled) setRendered(true)
      } catch (error) {
        if (!cancelled && error?.name !== 'RenderingCancelled') {
          setPageError('页面渲染失败')
        }
      }
    }

    renderPage()
    return () => {
      cancelled = true
      renderTask?.cancel()
      textLayer?.cancel()
    }
  }, [pdfDoc, pageNumber, scale])

  useEffect(() => {
    const pageElement = pageRef.current
    const textLayerElement = textLayerRef.current
    const highlightLayerElement = highlightLayerRef.current
    clearHighlights(pageElement, textLayerElement, highlightLayerElement)
    if (!rendered || !highlight) return

    const bboxes = Array.isArray(highlight.bboxes) ? highlight.bboxes : []
    if (bboxes.length) {
      const pageWidth = pageElement.clientWidth
      const pageHeight = pageElement.clientHeight
      let firstBox
      bboxes.forEach((bbox) => {
        if (!Array.isArray(bbox) || bbox.length < 4) return
        const [x0, y0, x1, y1] = bbox
        const box = document.createElement('div')
        box.className = 'bbox-highlight'
        box.style.left = `${x0 * pageWidth}px`
        box.style.top = `${y0 * pageHeight}px`
        box.style.width = `${Math.max(0, (x1 - x0) * pageWidth)}px`
        box.style.height = `${Math.max(0, (y1 - y0) * pageHeight)}px`
        highlightLayerElement.appendChild(box)
        if (!firstBox) firstBox = box
      })
      pageElement.classList.add('has-highlight')
      onNavigate(pageNumber)
      if (firstBox) {
        window.requestAnimationFrame(() => {
          firstBox.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'center' })
        })
      }
    } else if (highlight.text) {
      const target = normalizeText(highlight.text)
      if (target) {
        const spans = textLayerElement.querySelectorAll('span')
        spans.forEach((span) => {
          const source = normalizeText(span.textContent)
          if (!source) return
          const contains = target.includes(source) || source.includes(target)
          const commonLength = longestCommonSubstringLength(source, target)
          const similarity = commonLength / Math.max(source.length, target.length)
          if (contains || similarity > 0.5) span.classList.add('text-highlight')
        })
        const firstMatch = textLayerElement.querySelector('.text-highlight')
        if (firstMatch) {
          pageElement.classList.add('has-highlight')
          onNavigate(pageNumber)
          window.requestAnimationFrame(() => {
            firstMatch.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'center' })
          })
        }
      }
    }

    return () => {
      clearHighlights(pageElement, textLayerElement, highlightLayerElement)
    }
  }, [highlight, rendered, onNavigate, pageNumber])

  return (
    <section className="pdf-page" ref={setPageElement} data-page-number={pageNumber}>
      <canvas ref={canvasRef} />
      <div className="textLayer" ref={textLayerRef} />
      <div className="highlight-layer" ref={highlightLayerRef} />
      {!rendered && !pageError && <div className="page-loading">正在渲染第 {pageNumber} 页…</div>}
      {pageError && <div className="page-loading page-error">{pageError}</div>}
      <span className="page-number-label">{pageNumber}</span>
    </section>
  )
}

export default function PdfViewer({ docId, highlight, onClose }) {
  const scrollRef = useRef(null)
  const pagesRef = useRef(new Map())
  const [pdfDoc, setPdfDoc] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [numPages, setNumPages] = useState(0)
  const [currentPage, setCurrentPage] = useState(1)
  const [zoom, setZoom] = useState(1)
  const [firstPageWidth, setFirstPageWidth] = useState(0)
  const [availableWidth, setAvailableWidth] = useState(0)

  useEffect(() => {
    let cancelled = false
    let loadingTask

    async function loadPdf() {
      setPdfDoc(null)
      setNumPages(0)
      setCurrentPage(1)
      setZoom(1)
      setFirstPageWidth(0)
      setError('')
      pagesRef.current.clear()
      if (!docId) {
        setLoading(false)
        return
      }

      setLoading(true)
      const fallbackUrl = `/api/documents/${encodeURIComponent(docId)}/file`
      let source = fallbackUrl
      try {
        const response = await fetch(`/api/documents/${encodeURIComponent(docId)}/url`)
        if (response.ok) source = (await response.json()).url || fallbackUrl
      } catch (urlError) {
        source = fallbackUrl
      }
      try {
        loadingTask = pdfjsLib.getDocument(source)
        const document = await loadingTask.promise
        if (cancelled) {
          document.destroy()
          return
        }
        const firstPage = await document.getPage(1)
        if (cancelled) {
          document.destroy()
          return
        }
        setFirstPageWidth(firstPage.getViewport({ scale: 1 }).width)
        setNumPages(document.numPages)
        setPdfDoc(document)
        setLoading(false)
      } catch (loadError) {
        if (source !== fallbackUrl) {
          try {
            loadingTask = pdfjsLib.getDocument(fallbackUrl)
            const document = await loadingTask.promise
            if (cancelled) {
              document.destroy()
              return
            }
            const firstPage = await document.getPage(1)
            if (cancelled) {
              document.destroy()
              return
            }
            setFirstPageWidth(firstPage.getViewport({ scale: 1 }).width)
            setNumPages(document.numPages)
            setPdfDoc(document)
            setLoading(false)
            return
          } catch (fallbackError) {
            loadError = fallbackError
          }
        }
        if (!cancelled) {
          setError(loadError.message || 'PDF 加载失败')
          setLoading(false)
        }
      }
    }

    loadPdf()
    return () => {
      cancelled = true
      loadingTask?.destroy()
    }
  }, [docId])

  useEffect(() => {
    if (!docId || !scrollRef.current) return
    const element = scrollRef.current
    const updateWidth = () => setAvailableWidth(element.clientWidth)
    updateWidth()
    const observer = new ResizeObserver(updateWidth)
    observer.observe(element)
    return () => observer.disconnect()
  }, [docId])

  const registerPage = useCallback((pageNumber, element) => {
    if (element) pagesRef.current.set(pageNumber, element)
    else pagesRef.current.delete(pageNumber)
  }, [])

  function handleScroll() {
    const scrollElement = scrollRef.current
    if (!scrollElement) return
    const threshold = scrollElement.scrollTop + scrollElement.clientHeight * 0.35
    let visiblePage = 1
    pagesRef.current.forEach((element, pageNumber) => {
      if (element.offsetTop <= threshold) visiblePage = pageNumber
    })
    setCurrentPage(visiblePage)
  }

  const fitScale =
    firstPageWidth && availableWidth ? Math.max(0.2, (availableWidth - 32) / firstPageWidth) : 1
  const scale = fitScale * zoom

  if (!docId) {
    return (
      <aside className="pdf-panel pdf-placeholder">
        <div className="pdf-placeholder-icon">PDF</div>
        <h2>原文预览</h2>
        <p>
          点击回答中的引用编号或来源卡片
          <br />
          在这里查看 PDF 原文与高亮位置
        </p>
      </aside>
    )
  }

  return (
    <aside className="pdf-panel">
      <header className="pdf-toolbar">
        <div className="pdf-toolbar-title">
          <span className="pdf-file-badge">PDF</span>
          <span>原文预览</span>
        </div>
        <div className="pdf-toolbar-controls">
          <span className="pdf-page-count">
            {currentPage} / {numPages || '–'}
          </span>
          <button
            type="button"
            title="缩小"
            aria-label="缩小"
            disabled={!pdfDoc || zoom <= 0.5}
            onClick={() => setZoom((value) => Math.max(0.5, value - 0.2))}
          >
            −
          </button>
          <span className="zoom-value">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            title="放大"
            aria-label="放大"
            disabled={!pdfDoc || zoom >= 3}
            onClick={() => setZoom((value) => Math.min(3, value + 0.2))}
          >
            +
          </button>
          <span className="toolbar-divider" />
          <button type="button" title="关闭" aria-label="关闭 PDF" onClick={onClose}>
            ×
          </button>
        </div>
      </header>

      <div className="pdf-scroll" ref={scrollRef} onScroll={handleScroll}>
        {(loading || error) && (
          <div className="pdf-state">
            {loading && (
              <>
                <span className="large-spinner" />
                <p>正在加载 PDF…</p>
              </>
            )}
            {error && (
              <>
                <div className="pdf-state-error">!</div>
                <p>{error}</p>
              </>
            )}
          </div>
        )}
        {pdfDoc && (
          <div className="pdf-pages">
            {Array.from({ length: numPages }, (_, index) => {
              const pageNumber = index + 1
              return (
                <PdfPage
                  key={pageNumber}
                  pdfDoc={pdfDoc}
                  pageNumber={pageNumber}
                  scale={scale}
                  highlight={highlight?.page_idx === index ? highlight : null}
                  registerPage={registerPage}
                  onNavigate={setCurrentPage}
                />
              )
            })}
          </div>
        )}
      </div>
    </aside>
  )
}
