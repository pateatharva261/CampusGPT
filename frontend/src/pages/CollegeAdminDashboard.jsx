import { useCallback, useEffect, useRef, useState } from 'react'
import {
  GraduationCap,
  LockKeyhole,
  Check,
  RefreshCw,
  FileText,
  Archive,
  ArchiveRestore,
  BookOpen,
  CircleHelp,
  CloudUpload,
  LayoutDashboard,
  Users,
} from 'lucide-react'
import { request } from '../context/api'
import { Notice, Spinner, Crumb, Empty, Shell } from '../components/ui'
import { AcademicSelect, Academics, AssignDepartment } from '../components/Academics'
import { AdminLayout, useDashboard, SearchBox, Status, match } from '../components/AdminLayout'
import IngestionStepper from '../components/IngestionStepper'

const adminNav = {
  overview: [LayoutDashboard, 'Overview'],
  documents: [FileText, 'Documents'],
  academics: [BookOpen, 'Departments & years'],
  questions: [CircleHelp, 'Unanswered queries'],
  students: [GraduationCap, 'Students'],
}
const activeJob = (d) => d && !['indexed', 'failed'].includes(d.stage)
const date = (value) =>
  new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const timestamp = (value) =>
  new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(value))

export function LockedDashboard({ user, logout, onProfile }) {
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const rejected = user.verification_status === 'REJECTED'
  const refresh = useCallback(
    async (signal) => {
      setRefreshing(true)
      try {
        const next = await request('/auth/me', { signal })
        if (!signal?.aborted) {
          setError('')
          onProfile(next)
        }
      } catch (e) {
        if (!signal?.aborted) setError(e.message)
      } finally {
        if (!signal?.aborted) setRefreshing(false)
      }
    },
    [onProfile],
  )
  useEffect(() => {
    if (rejected) return
    const controller = new AbortController()
    const timer = setInterval(() => {
      if (!document.hidden) refresh(controller.signal)
    }, 15000)
    return () => {
      controller.abort()
      clearInterval(timer)
    }
  }, [rejected, refresh])
  return (
    <Shell
      user={user}
      logout={logout}
      sidebar={
        <div className="nav-btn" aria-current="page">
          <LockKeyhole /> Application status
        </div>
      }
      top={<Crumb user={user} title="Application status" />}
    >
      <div className="dash">
        <div className="dash-inner">
          <div className="page-title">
            <h1>College overview</h1>
          </div>
          <section className="panel">
            <div className="panel-title">
              <h2 className="flex items-center gap-2">
                <LockKeyhole size={17} /> {rejected ? 'Application rejected' : 'Verification pending'}
              </h2>
              <button className="btn small" disabled={refreshing} onClick={() => refresh()}>
                {refreshing ? <Spinner /> : <RefreshCw />} Check status
              </button>
            </div>
            <div className="p-6 grid gap-4 text-sm">
              <div role="status" className="rounded-lg bg-zinc-50 border border-zinc-200 p-4">
                Your account is awaiting Super Admin verification. Document uploads will unlock once
                approved.
              </div>
              {rejected && (
                <div className="wrap-anywhere">
                  {user.rejection_reason && (
                    <p className="mb-2">
                      <b>Reason</b> {user.rejection_reason}
                    </p>
                  )}
                  <p>Review your details and sign out to submit a new application.</p>
                </div>
              )}
              <div className="wrap-anywhere">
                <b>{user.name}</b> / {user.designation}
                <p className="muted">{user.email}</p>
              </div>
              <div>
                {user.college.name} / {user.college.college_id}
                <p className="muted">Submitted {timestamp(user.created_at)} IST</p>
              </div>
              <Notice error={error} />
            </div>
          </section>
        </div>
      </div>
    </Shell>
  )
}
function Upload({ job, setJob, uploaded, departments, years, manage }) {
  const input = useRef()
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)
  const [department, setDepartment] = useState('')
  const [year, setYear] = useState('')
  const locked = busy || activeJob(job)
  const canUpload =
    !locked &&
    file &&
    departments.some((d) => d.active && d.name === department) &&
    years.some((y) => y.active && y.name === year)
  function select(pdf) {
    if (!pdf || locked) return
    setError('')
    setJob(null)
    setFile(null)
    if (!pdf.name.toLowerCase().endsWith('.pdf') || pdf.size > 25 * 1024 * 1024)
      return setError('Choose one PDF up to 25 MiB.')
    setFile(pdf)
  }
  async function submit(e) {
    e.preventDefault()
    if (!canUpload) return
    const data = new FormData(e.currentTarget)
    data.set('file', file)
    setBusy(true)
    setError('')
    try {
      const doc = await request('/documents/upload', { body: data })
      setJob(doc)
      setFile(null)
      setDepartment('')
      setYear('')
      uploaded()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel uploader">
      <div className="flex justify-between flex-wrap gap-2 items-center">
        <h2>Upload a document</h2>
        <button className="btn small" onClick={manage}>
          <BookOpen /> Manage departments &amp; years
        </button>
      </div>
      <form onSubmit={submit}>
        <input
          type="file"
          hidden
          accept=".pdf,application/pdf"
          ref={input}
          onChange={(e) => {
            select(e.target.files[0])
            e.target.value = ''
          }}
        />
        <button
          type="button"
          className={'drop ' + (drag ? 'drag' : '')}
          disabled={locked}
          onClick={() => input.current.click()}
          onDragOver={(e) => {
            e.preventDefault()
            setDrag(true)
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDrag(false)
            select(e.dataTransfer.files[0])
          }}
        >
          {file ? <FileText size={26} /> : <CloudUpload size={28} />}
          <span>
            {file ? (
              <b>{file.name}</b>
            ) : (
              <>
                Drop a PDF here or <u>browse files</u>
              </>
            )}
            <small>
              {file
                ? (file.size / 1024 / 1024).toFixed(2) + ' MiB · Click to replace'
                : 'Text-based PDF · Up to 25 MiB'}
            </small>
          </span>
        </button>
        <div className="upload-meta">
          <AcademicSelect
            items={departments}
            value={department}
            onChange={setDepartment}
            disabled={locked}
          />
          <AcademicSelect items={years} value={year} onChange={setYear} year disabled={locked} />
          <button className="btn primary" disabled={!canUpload}>
            {busy ? <Spinner /> : <CloudUpload />} Upload PDF
          </button>
        </div>
        <Notice error={error || job?.error} />
      </form>
      {job && job.stage !== 'failed' && <IngestionStepper job={job} />}
    </section>
  )
}

function Documents({ docs, toggle, busy }) {
  const [term, setTerm] = useState('')
  const [filter, setFilter] = useState('active')
  const rows = docs.filter(
    (d) => filter === d.status && match(term, d.filename, d.department, d.academic_year),
  )
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>Document library</h2>
        <SearchBox value={term} set={setTerm} label="Search documents" />
      </div>
      <div className="tabs">
        {['active', 'archived'].map((status) => (
          <button key={status} aria-pressed={filter === status} onClick={() => setFilter(status)}>
            {status} <span>{docs.filter((d) => d.status === status).length}</span>
          </button>
        ))}
      </div>
      {rows.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Department</th>
                <th>Year</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.doc_id}>
                  <td>
                    <div className="flex items-center gap-3">
                      <FileText size={19} />
                      <div>
                        <b>{d.filename}</b>
                        <small>{date(d.created_at)}</small>
                      </div>
                    </div>
                  </td>
                  <td>{d.department}</td>
                  <td>{d.academic_year}</td>
                  <td>
                    <Status>{d.stage === 'indexed' ? d.status : d.stage}</Status>
                  </td>
                  <td>
                    {d.stage === 'indexed' ? (
                      <button className="btn small" disabled={busy} onClick={() => toggle(d)}>
                        {d.status === 'active' ? (
                          <>
                            <Archive />
                            Archive
                          </>
                        ) : (
                          <>
                            <ArchiveRestore />
                            Restore
                          </>
                        )}
                      </button>
                    ) : d.stage === 'failed' ? (
                      'Upload again'
                    ) : (
                      'Processing'
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty icon={FileText} title={term ? 'No matching documents' : 'No ' + filter + ' documents'} />
      )}
    </section>
  )
}

function Questions({ questions }) {
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>
          Unanswered queries <span className="count">{questions.length}</span>
        </h2>
      </div>
      {questions.length ? (
        questions.map((q) => (
          <div className="request-row" key={q.query_id}>
            <CircleHelp size={18} />
            <span className="flex-1 wrap-anywhere">{q.question}</span>
            <span className="muted text-xs">
              {q.department || 'Unassigned'} · {date(q.created_at)}
            </span>
          </div>
        ))
      ) : (
        <div className="quiet">
          <Check /> No unanswered questions
        </div>
      )}
    </section>
  )
}

function Students({ students, departments, reload }) {
  const [term, setTerm] = useState('')
  const rows = students.filter((s) => match(term, s.name, s.email, s.department))
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>Students</h2>
        <SearchBox value={term} set={setTerm} label="Search students" />
      </div>
      {!rows.length && (
        <Empty icon={Users} title={term ? 'No matching students' : 'No institutional students yet'} />
      )}
      {rows.map((s) => (
        <div className="request-row" key={s.student_id}>
          <span className="avatar">{s.name[0]}</span>
          <div className="wrap-anywhere grow">
            <b>{s.name}</b>
            <p className="muted">{s.email}</p>
          </div>
          <span className="badge wrap-anywhere">{s.department}</span>
          <AssignDepartment student={s} departments={departments} reload={reload} />
        </div>
      ))}
    </section>
  )
}

const paths = {
  docs: '/admin/documents',
  questions: '/admin/unanswered-queries',
  students: '/college-admin/students',
  departments: '/admin/academics/departments',
  years: '/admin/academics/academic-years',
}

export default function CollegeAdminDashboard({ user, logout }) {
  const dashboard = useDashboard(paths)
  const { page, data, setData, busy, update, go, reload, setNotice, setError } = dashboard
  const overview = page === 'overview'
  const [job, setJob] = useState(null)
  useEffect(() => {
    if (!data) return
    setJob(
      (prev) =>
        data.docs.find(activeJob) ||
        data.docs.find((d) => d.doc_id === prev?.doc_id && d.status === 'active') ||
        null,
    )
  }, [data])
  useEffect(() => {
    if (!activeJob(job)) return
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const next = await request('/admin/status/' + job.doc_id)
        if (cancelled) return
        setJob(next)
        setData((prev) => ({
          ...prev,
          docs: prev.docs.map((d) => (d.doc_id === next.doc_id ? next : d)),
        }))
        if (!activeJob(next)) {
          const waiting = data.docs.find((d) => d.doc_id !== next.doc_id && activeJob(d))
          if (waiting) setJob(waiting)
        }
      } catch (err) {
        if (!cancelled) setError(err.message + ' Refresh to resume polling.')
      }
    }, 1200)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [job, data])

  const stats = !data
    ? []
    : [
        [
          FileText,
          'Active documents',
          data.docs.filter((d) => d.status === 'active' && d.stage === 'indexed').length,
          'documents',
        ],
        [Users, 'Students', data.students.length, 'students'],
        [CircleHelp, 'Unanswered queries', data.questions.length, 'questions'],
      ]

  return (
    <AdminLayout
      user={user}
      logout={logout}
      nav={adminNav}
      dashboard={dashboard}
      stats={stats}
      heading="College overview"
    >
      {data && (
        <>
          {(overview || page === 'documents') && (
            <>
              <Upload
                departments={data.departments}
                years={data.years}
                manage={() => go('academics')}
                job={job}
                setJob={setJob}
                uploaded={() => {
                  setNotice('')
                  reload()
                }}
              />
              <Documents
                docs={data.docs}
                busy={busy}
                toggle={(d) =>
                  update(
                    '/admin/documents/' + d.doc_id + '/status',
                    { status: d.status === 'active' ? 'archived' : 'active' },
                    d.status === 'active' ? 'Document archived.' : 'Document restored.',
                  )
                }
              />
            </>
          )}
          {(overview || page === 'questions') && <Questions questions={data.questions} />}
          {page === 'academics' && (
            <Academics departments={data.departments} years={data.years} reload={reload} />
          )}
          {page === 'students' && (
            <Students students={data.students} departments={data.departments} reload={reload} />
          )}
        </>
      )}
    </AdminLayout>
  )
}
