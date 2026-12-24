import { useEffect, useState } from 'react'
import { GraduationCap } from 'lucide-react'
import { request } from '../context/api'

export function registerStudent(body) {
  return request('/auth/student/register', { body })
}

export default function RegisterStudent({ email, value, onChange, busy }) {
  const [options, setOptions] = useState([])
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const domain = email
    .trim()
    .toLowerCase()
    .match(/^[^\s@]+@([^\s@]+\.[^\s@]+)$/)?.[1]

  useEffect(() => {
    if (!domain) return
    const controller = new AbortController()
    const { signal } = controller
    setError('')
    const timer = setTimeout(async () => {
      try {
        const colleges = await request('/auth/colleges?domain=' + encodeURIComponent(domain), {
          signal,
        })
        const id = colleges[0]?.college_id
        if (!id) throw new Error('Use the email address issued by your college.')
        const names = await request(
          '/colleges/' + encodeURIComponent(id) + '/departments?exclude_general=true',
          { signal },
        )
        if (signal.aborted) return
        const allowed = names.filter(
          (name) =>
            !/^(general|all departments|all years)$/.test(
              name.normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase(),
            ),
        )
        setOptions(allowed)
        if (!allowed.length) setError('No departments are available. Contact your college admin.')
      } catch (err) {
        if (!signal.aborted) setError(err.message)
      }
    }, 300)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [domain, attempt])

  return (
    <div className="grid gap-1.5">
      <label className="field">
        Department
        <span className="input-wrap">
          <GraduationCap size={18} />
          <select
            className="w-full min-w-0 h-full truncate"
            name="department"
            required
            disabled={busy || !options.length}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            aria-describedby="department-status"
          >
            <option disabled value="">
              Select your department
            </option>
            {options.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </span>
      </label>
      <div id="department-status" className="text-xs muted empty:hidden" aria-live="polite">
        {error ? (
          <>
            {error}{' '}
            <button type="button" className="underline" onClick={() => setAttempt((n) => n + 1)}>
              Retry
            </button>
          </>
        ) : !domain ? (
          'Enter your email to load departments.'
        ) : !options.length ? (
          'Loading departments...'
        ) : null}
      </div>
    </div>
  )
}
