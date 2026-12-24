import { useEffect, useState } from 'react'
import { request, list } from '../context/api'
import { Field } from '../components/ui'
export function registerAdmin(body) {
  return request('/auth/college-admin/register', { body })
}

export default function RegisterAdmin() {
  const [colleges, setColleges] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    list('/auth/colleges', controller.signal)
      .then(setColleges)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message)
      })
    return () => controller.abort()
  }, [attempt])
  return (
    <>
      <label className="field">
        College
        <span className="input-wrap">
          <select name="college_id" required defaultValue="" className="w-full min-w-0 h-full truncate">
            <option disabled value="">
              {error
                ? 'Colleges unavailable'
                : !colleges
                  ? 'Loading colleges...'
                  : colleges.length
                    ? 'Select your college'
                    : 'No registered colleges'}
            </option>
            {colleges?.map((c) => (
              <option key={c.college_id} value={c.college_id}>
                {c.college_id} / {c.short_name ? c.short_name + ' / ' : ''}
                {c.name}
              </option>
            ))}
          </select>
        </span>
      </label>
      {error && (
        <div role="alert" className="text-sm">
          {error}{' '}
          <button type="button" className="underline" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field
          label="Designation"
          name="designation"
          required
          maxLength={150}
          placeholder="Registrar"
          autoComplete="organization-title"
        />
        <Field
          label="Employee ID"
          name="employee_id"
          required
          maxLength={64}
          placeholder="Staff ID"
          autoComplete="off"
        />
      </div>
    </>
  )
}
