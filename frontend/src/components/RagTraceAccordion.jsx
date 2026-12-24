import { useState } from 'react'
import { Check, FileText, Layers, ChevronDown } from 'lucide-react'
import { Spinner } from './ui'
export default function RagTraceAccordion({ turn, openPdf }) {
  const [open, setOpen] = useState(!!turn.pending)
  const count = turn.sources_found
  const cited = turn.sources?.length ?? 0
  const current = turn.pending ? ['embedding', 'retrieving', 'generating'].indexOf(turn.step) : 3
  const steps = [
    'Embed question',
    count == null ? 'Search college documents' : 'Passages retrieved · ' + count,
    turn.pending
      ? 'Check supporting evidence'
      : cited
        ? 'Pages cited · ' + cited
        : 'No supporting citation found',
  ]
  return (
    <div className="process">
      <button aria-expanded={open} onClick={() => setOpen(!open)}>
        {turn.pending ? <Spinner /> : <Layers size={15} />}Retrieval Process
        <ChevronDown size={14} className={open ? 'rotate-180' : ''} />
      </button>
      {open && (
        <ol>
          {steps.map((label, i) => (
            <li key={i} className={current >= i ? 'reached' : ''}>
              {i < current && (i !== 2 || cited > 0) ? (
                <Check size={14} />
              ) : (
                <span className="step-dot" />
              )}
              {label}
            </li>
          ))}
          {cited > 0 && (
            <li className="flex-wrap">
              {turn.sources.map((source, index) => (
                <button key={index} type="button" onClick={() => openPdf(source)}>
                  <FileText size={14} />
                  {cited === 1 ? 'Open source' : 'Open source ' + (index + 1)}
                </button>
              ))}
            </li>
          )}
        </ol>
      )}
    </div>
  )
}
