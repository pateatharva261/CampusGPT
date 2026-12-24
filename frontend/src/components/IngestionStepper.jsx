import { Check } from 'lucide-react'
import { Spinner } from './ui'
const stageNames = ['extracting', 'chunking', 'embedding', 'indexed']

export default function IngestionStepper({ job }) {
  return (
    <div className="job" aria-live="polite">
      <div className="truncate mb-3 font-medium">
        {job.filename} {job.stage === 'indexed' && '· Ready for chat'}
      </div>
      <ol className="stepper">
        {stageNames.map((name, i) => {
          const n = stageNames.indexOf(job.stage)
          const done = i < n || n === 3
          return (
            <li key={name} className={i <= n ? 'reached' : ''}>
              <span>{done ? <Check size={14} /> : i === n ? <Spinner /> : i + 1}</span>
              {name}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
