import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Download, FileText, Minus, Plus, X } from 'lucide-react'
import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import worker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { request } from '../context/api'
import { IconButton, Notice, Spinner } from './ui'

GlobalWorkerOptions.workerSrc = worker

export default function PdfCitationDrawer({ source, close }) {
  const [doc, setDoc] = useState(null)
  const [page, setPage] = useState(source.page_number)
  const [zoom, setZoom] = useState(1)
  const [width, setWidth] = useState(0)
  const [error, setError] = useState('')
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(true)
  const canvas = useRef()
  const scroller = useRef()
  useEffect(() => {
    const escape = (e) => {
      if (e.key === 'Escape') close()
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [close])
  useEffect(() => {
    const controller = new AbortController()
    let task, objectURL
    async function load() {
      const path =
        '/student/pdf/' +
        encodeURIComponent(source.filename) +
        '?doc_id=' +
        encodeURIComponent(source.doc_id)
      const res = await request(path, { raw: true, signal: controller.signal })
      const blob = await res.blob()
      const bytes = await blob.arrayBuffer()
      if (controller.signal.aborted) return
      objectURL = URL.createObjectURL(blob)
      setUrl(objectURL)
      task = getDocument({ data: bytes, isEvalSupported: false })
      const pdf = await task.promise
      if (!controller.signal.aborted) setDoc(pdf)
    }
    load().catch((e) => {
      if (!controller.signal.aborted) setError(e.message)
    })
    const resize = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    resize.observe(scroller.current)
    return () => {
      resize.disconnect()
      controller.abort()
      task?.destroy()
      if (objectURL) URL.revokeObjectURL(objectURL)
    }
  }, [source.doc_id, source.filename])
  useEffect(() => {
    if (!doc || !width) return
    let cancelled = false,
      task
    setLoading(true)
    setError('')
    async function render() {
      const pdfPage = await doc.getPage(page)
      if (cancelled) return
      const natural = pdfPage.getViewport({ scale: 1 })
      const scale = (width / natural.width) * zoom
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      const view = pdfPage.getViewport({ scale: scale * ratio })
      const el = canvas.current
      el.width = view.width
      el.height = view.height
      el.style.width = view.width / ratio + 'px'
      el.style.height = view.height / ratio + 'px'
      scroller.current.scrollTo(0, 0)
      task = pdfPage.render({ canvas: el, viewport: view })
      await task.promise
      if (!cancelled) setLoading(false)
    }
    render().catch(() => {
      if (!cancelled) setError('Unable to display this page.')
    })
    return () => {
      cancelled = true
      task?.cancel()
    }
  }, [doc, page, width, zoom])
  return (
    <aside className="pdf-drawer" aria-label="Source document">
      <div className="pdf-heading">
        <FileText size={18} />
        <b className="truncate grow">{source.filename}</b>
        {url && (
          <a
            className="icon-btn"
            href={url}
            download={source.filename}
            title="Download PDF"
            aria-label="Download PDF"
          >
            <Download size={17} />
          </a>
        )}
        <IconButton label="Close PDF" onClick={close}>
          <X />
        </IconButton>
      </div>
      <div className="pdf-tools">
        <IconButton
          label="Previous page"
          disabled={!doc || page <= 1}
          onClick={() => setPage(page - 1)}
        >
          <ChevronLeft />
        </IconButton>
        <span>
          Page {page} / {doc?.numPages || '…'}
        </span>
        <IconButton
          label="Next page"
          disabled={!doc || page >= doc.numPages}
          onClick={() => setPage(page + 1)}
        >
          <ChevronRight />
        </IconButton>
        <div className="grow" />
        <IconButton label="Zoom out" disabled={zoom <= 0.75} onClick={() => setZoom(zoom - 0.25)}>
          <Minus size={16} />
        </IconButton>
        <button onClick={() => setZoom(1)} title="Fit to width">
          {Math.round(zoom * 100)}%
        </button>
        <IconButton label="Zoom in" disabled={zoom >= 2.5} onClick={() => setZoom(zoom + 0.25)}>
          <Plus size={16} />
        </IconButton>
      </div>
      <div ref={scroller} className="pdf-scroll">
        {error ? (
          <Notice error={error} />
        ) : (
          loading && (
            <div className="grid place-items-center my-8">
              <Spinner />
            </div>
          )
        )}
        <canvas ref={canvas} className={error || loading ? 'invisible' : ''} />
      </div>
      <button
        className="quote"
        title="Return to cited page"
        onClick={() => setPage(source.page_number)}
      >
        <span className="eyebrow">Cited passage · Page {source.page_number}</span>
        <span className="block line-clamp-3 mt-1">“{source.snippet}”</span>
      </button>
    </aside>
  )
}
