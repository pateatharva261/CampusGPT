import { useEffect, useRef, useState, lazy, Suspense } from 'react'
import { ArrowUp, Clipboard, ClipboardCheck, MessageSquare, Plus, Search, Square } from 'lucide-react'
import { list, streamAnswer } from '../context/api'
import { IconButton, Notice, Spinner, Logo, Shell } from '../components/ui'
import RagTraceAccordion from '../components/RagTraceAccordion'

const PdfCitationDrawer = lazy(() => import('../components/PdfCitationDrawer'))
function Turn({ turn, openPdf, retry }) {
  const [copied, setCopied] = useState(false)
  const [copyError, setCopyError] = useState(false)
  // Strip only the labels generated from this turn's verified sources.
  const answer = (turn.sources ?? []).reduce(
    (text, source) => text.replaceAll(` [${source.filename}, p. ${source.page_number}]`, ''),
    turn.answer ?? '',
  )
  async function copy() {
    try {
      await navigator.clipboard.writeText(answer)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      setCopyError(true)
    }
  }
  return (
    <article className="turn">
      <div className="bubble">{turn.question}</div>
      <div className="reply">
        <img className="reply-mark" src="/mark.svg" width={26} height={26} alt="CampusGPT" />
        <div className="min-w-0">
          {turn.error ? (
            <>
              <Notice error={turn.error} />
              <button className="btn small mt-3" onClick={retry}>
                Try again
              </button>
            </>
          ) : (
            <RagTraceAccordion turn={turn} openPdf={openPdf} />
          )}
          {answer && (
            <>
              <p className="answer">{answer}</p>
              <div className="flex items-center gap-2 mt-2 muted">
                <IconButton label={copied ? 'Copied' : 'Copy answer'} onClick={copy}>
                  {copied ? <ClipboardCheck size={15} /> : <Clipboard size={15} />}
                </IconButton>
                {copyError && <span className="text-xs">Select the text to copy it.</span>}
              </div>
            </>
          )}
        </div>
      </div>
    </article>
  )
}

export default function StudentChat({ user, logout }) {
  const [history, setHistory] = useState([])
  const [session, setSession] = useState(null)
  const [turns, setTurns] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [source, setSource] = useState(null)
  const [term, setTerm] = useState('')
  const controller = useRef()
  const bottom = useRef()
  const input = useRef()
  useEffect(() => {
    const init = new AbortController()
    list('/student/sessions', init.signal)
      .then((rows) =>
        setHistory((prev) => [
          ...prev,
          ...rows.filter((row) => !prev.some((s) => s.session_id === row.session_id)),
        ]),
      )
      .catch((err) => {
        if (!init.signal.aborted) setError(err.message)
      })
    return () => {
      init.abort()
      controller.current?.abort()
    }
  }, [])
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [turns])
  useEffect(() => {
    const el = input.current
    el.style.height = 'auto'
    el.style.height = Math.min(145, el.scrollHeight) + 'px'
  }, [text])

  function switchChat(row) {
    if (busy) return
    setSession(row?.session_id || null)
    setTurns(row?.messages || [])
    setSource(null)
    setText('')
    input.current.focus()
  }
  async function send(value) {
    const question = value.trim()
    if (!question || busy) return
    setText('')
    setBusy(true)
    setError('')
    const before = turns.filter((t) => !t.error)
    const body = {
      question,
      session_id: session,
    }
    let turn = { ...body, pending: true, step: 'embedding' }
    setTurns([...before, turn])
    controller.current = new AbortController()
    try {
      const res = await streamAnswer(body, controller.current.signal, (event) => {
        turn = { ...turn, step: event.step, sources_found: event.sources_found ?? turn.sources_found }
        setTurns([...before, turn])
      })
      const id = res.session_id
      const messages = [...before, { ...turn, ...res, pending: false }]
      setSession(id)
      setTurns(messages)
      setHistory((rows) => [{ session_id: id, messages }, ...rows.filter((r) => r.session_id !== id)])
    } catch (err) {
      if (controller.current.signal.aborted) {
        setTurns(before)
        setText(question)
      } else setTurns([...before, { question, error: err.message }])
    } finally {
      setBusy(false)
    }
  }
  const rows = history.filter((row) =>
    row.messages.some((m) => m.question.toLowerCase().includes(term.trim().toLowerCase())),
  )
  const sidebar = (
    <>
      <button className="btn primary mb-4" disabled={busy} onClick={() => switchChat(null)}>
        <Plus />
        New chat
      </button>
      <label className="search">
        <Search size={16} />
        <input
          type="search"
          placeholder="Search chats"
          aria-label="Search chats"
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
      </label>
      <div className="eyebrow mt-5 mb-2 px-2">Recent chats</div>
      {rows.map((row) => (
        <button
          className="nav-btn"
          key={row.session_id}
          disabled={busy}
          aria-current={session === row.session_id ? 'page' : undefined}
          onClick={() => switchChat(row)}
        >
          <MessageSquare />
          <span className="truncate">{row.messages[0].question}</span>
        </button>
      ))}
      {!rows.length && (
        <p className="muted text-xs px-2">
          {term ? 'No matching chats' : 'Your chats will appear here.'}
        </p>
      )}
    </>
  )
  const top = (
    <>
      <div className="chat-title flex gap-2 items-center text-sm font-semibold">
        <Logo college={user.college} size={32} />
        <span className="truncate">{user.college?.name || 'CampusGPT'}</span>
      </div>
    </>
  )
  return (
    <Shell user={user} logout={logout} sidebar={sidebar} top={top}>
      <div className="chat-layout">
        <div className="chat-column">
          <div className="chat-scroll">
            <div className={'chat-inner ' + (!turns.length ? 'start' : '')}>
              <Notice error={error} />
              {!turns.length && (
                <div className="welcome">
                  <img src="/mark.svg" width={46} height={46} alt="" />
                  <h1 className="wrap-anywhere">How can I help, {user.name.trim().split(/\s+/)[0]}?</h1>
                </div>
              )}
              {turns.map((turn, i) => (
                <Turn
                  key={(session || 'new') + '-' + i}
                  turn={turn}
                  openPdf={setSource}
                  retry={() => send(turn.question)}
                />
              ))}
              <div ref={bottom} />
            </div>
          </div>
          <div className="chat-footer">
            <form
              className="composer"
              onSubmit={(e) => {
                e.preventDefault()
                send(text)
              }}
            >
              <textarea
                ref={input}
                rows="1"
                maxLength={2000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Ask CampusGPT…"
                aria-label="Ask CampusGPT"
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    send(text)
                  }
                }}
              />
              {busy ? (
                <button
                  type="button"
                  className="send"
                  aria-label="Stop response"
                  onClick={() => controller.current.abort()}
                >
                  <Square size={14} fill="currentColor" />
                </button>
              ) : (
                <button
                  type="submit"
                  className="send"
                  disabled={!text.trim()}
                  aria-label="Send question"
                >
                  <ArrowUp size={21} />
                </button>
              )}
            </form>
          </div>
        </div>
        {source && (
          <Suspense fallback={<Spinner />}>
            <PdfCitationDrawer
              key={source.doc_id + ':' + source.page_number}
              source={source}
              close={() => setSource(null)}
            />
          </Suspense>
        )}
      </div>
    </Shell>
  )
}
