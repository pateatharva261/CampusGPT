import { useEffect, useState } from 'react'
import {
  Building2,
  ShieldCheck,
  Check,
  X,
  Plus,
  ArrowUpRight,
  LayoutDashboard,
  UserCheck,
} from 'lucide-react'
import { request } from '../context/api'
import { Field, Notice, Spinner, Empty, Logo, Modal } from '../components/ui'
import { AdminLayout, useDashboard, SearchBox, Status, match } from '../components/AdminLayout'
const superNav = {
  overview: [LayoutDashboard, 'Overview'],
  colleges: [Building2, 'Colleges'],
  requests: [UserCheck, 'Admin requests'],
}
const timestamp = (value) =>
  new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(value))

export function ApprovalQueue({ pending, review, busy }) {
  const [rejecting, setRejecting] = useState(null)
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>
          Pending admin requests <span className="count">{pending.length}</span>
        </h2>
      </div>
      {!pending.length ? (
        <div className="quiet">
          <ShieldCheck /> No pending requests
        </div>
      ) : (
        <div className="table-wrap">
          <table className="review-table">
            <thead>
              <tr>
                <th>Applicant</th>
                <th>Designation</th>
                <th>College</th>
                <th>Submitted (IST)</th>
                <th>Decision</th>
              </tr>
            </thead>
            <tbody>
              {pending.map((a) => (
                <tr key={a.request_id}>
                  <td>
                    <b>{a.name}</b> {a.is_sample && <span className="badge">Sample</span>}
                    <small>{a.email}</small>
                  </td>
                  <td>
                    {a.designation}
                    <small>{a.employee_id}</small>
                  </td>
                  <td>
                    {a.college_name}
                    <small>{a.college_id}</small>
                  </td>
                  <td>{timestamp(a.created_at)}</td>
                  <td>
                    <div className="flex gap-2">
                      <button className="btn small" disabled={busy} onClick={() => setRejecting(a)}>
                        <X /> Reject
                      </button>
                      <button
                        className="btn small primary"
                        disabled={busy}
                        onClick={() => review(a, true)}
                      >
                        <Check /> Approve
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rejecting && (
        <Modal title="Reject application" close={() => setRejecting(null)} busy={busy}>
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              const reason = new FormData(e.currentTarget).get('reason').trim()
              review(rejecting, false, reason)
              setRejecting(null)
            }}
          >
            <p className="text-sm wrap-anywhere">
              Reject {rejecting.name}'s request for {rejecting.college_name}? The applicant can see your
              reason.
            </p>
            <label className="field">
              Rejection reason
              <textarea
                name="reason"
                className="rounded-lg p-3 border border-zinc-200 text-sm"
                rows={3}
                maxLength={500}
                placeholder="Explain what the applicant should correct."
              />
            </label>
            <div className="flex justify-end gap-2">
              <button type="button" className="btn" onClick={() => setRejecting(null)}>
                Cancel
              </button>
              <button className="btn primary">Confirm rejection</button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  )
}

function NewCollege({ close, added }) {
  const [url, setUrl] = useState('')
  const [preview, setPreview] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let site
    try {
      site = new URL(url)
    } catch {
      setPreview({})
      return
    }
    if (!['https:', 'http:'].includes(site.protocol) || !site.host.includes('.')) {
      setPreview({})
      return
    }
    const controller = new AbortController()
    setPreview({ fetching: true })
    const timer = setTimeout(() => {
      request('/super-admin/logo', { body: { website_url: url }, signal: controller.signal })
        .then((data) => setPreview({ ...data, done: true }))
        .catch((e) => {
          if (!controller.signal.aborted) setPreview({ done: true })
        })
    }, 700)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [url])
  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = Object.fromEntries(new FormData(e.currentTarget))
      body.allowed_email_domains = body.allowed_email_domains.split(',').map((domain) => domain.trim())
      const data = await request('/super-admin/colleges', { body })
      added(data.name + ' added.')
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title="Add college" close={close} busy={busy}>
      <form className="grid gap-4" onSubmit={submit}>
        <Field
          label="College name"
          name="name"
          required
          maxLength={150}
          placeholder="College or university name"
        />
        <Field
          label="DTE or AISHE code"
          name="college_id"
          required
          maxLength={8}
          pattern="[0-9]{5}|[CUS]-[0-9]{3,6}"
          title="Enter a code such as 06146 or C-41431"
          placeholder="06146 or C-41431"
        />
        <Field
          label="Allowed email domains (comma-separated)"
          name="allowed_email_domains"
          required
          placeholder="mitaoe.ac.in, mitaoe.edu.in"
        />
        <Field
          label="College website"
          name="official_website"
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          required
          placeholder="https://college.edu"
        />
        <div className="logo-preview">
          <Logo college={preview} size={46} />
          <div>
            <b>Official logo</b>
            <p className="muted text-xs mt-1" aria-live="polite">
              {preview.fetching
                ? 'Looking for a logo…'
                : preview.logo_url
                  ? 'College icon found.'
                  : preview.done
                    ? 'No logo found. A building icon will be used.'
                    : 'Detected from the college website address.'}
            </p>
          </div>
        </div>
        <Notice error={error} />
        <button className="btn primary" disabled={busy}>
          {busy ? <Spinner /> : <Plus />} Add college
        </button>
      </form>
    </Modal>
  )
}

function Registry({ colleges, pending, review, busy, page }) {
  const [term, setTerm] = useState('')
  const rows = colleges.filter((c) =>
    match(
      term,
      c.name,
      c.college_id,
      c.short_name,
      c.cet_code,
      c.location,
      c.allowed_email_domains,
      c.official_domain,
      c.admin?.name,
      c.admin?.email,
    ),
  )
  return (
    <>
      {page !== 'colleges' && <ApprovalQueue pending={pending} review={review} busy={busy} />}
      {page !== 'requests' && (
        <section className="panel">
          <div className="panel-title">
            <h2>Colleges & admins</h2>
            <SearchBox value={term} set={setTerm} label="Search colleges" />
          </div>
          {rows.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>College</th>
                    <th>Email domains</th>
                    <th>Administrator</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((c) => (
                    <tr key={c.college_id}>
                      <td>
                        <div className="flex items-center gap-3">
                          <Logo college={c} />
                          <div>
                            <b>{c.name}</b>
                            <small>
                              {[c.short_name, c.college_id, c.cet_code && 'CET ' + c.cet_code]
                                .filter(Boolean)
                                .join(' / ')}
                            </small>
                          </div>
                        </div>
                      </td>
                      <td>
                        <a
                          href={c.official_website || c.website_url}
                          rel="noreferrer"
                          target="_blank"
                          className="inline-flex items-center gap-1 hover:underline"
                        >
                          <span>
                            {(c.allowed_email_domains || [c.official_domain]).map((domain) => (
                              <span key={domain} className="block">
                                {domain}
                              </span>
                            ))}
                          </span>
                          <ArrowUpRight size={13} />
                        </a>
                      </td>
                      <td>
                        {c.admin ? (
                          <>
                            <b>{c.admin.name}</b>{' '}
                            {c.admin.is_sample && <span className="badge">Sample</span>}
                            <small>{c.admin.email}</small>
                          </>
                        ) : (
                          'Unassigned'
                        )}
                      </td>
                      <td>
                        <Status>{c.admin?.status || 'no admin'}</Status>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon={Building2} title={term ? 'No matching colleges' : 'No colleges yet'}>
              {!term && 'Add your first college to start receiving admin requests.'}
            </Empty>
          )}
        </section>
      )}
    </>
  )
}

const paths = { colleges: '/super-admin/colleges', pending: '/super-admin/requests' }

export default function SuperAdminDashboard({ user, logout }) {
  const [show, setShow] = useState(false)
  const dashboard = useDashboard(paths)
  const { page, data, busy, update, go, reload, setNotice } = dashboard
  const stats = !data
    ? []
    : [
        [Building2, 'Colleges', data.colleges.length, 'colleges'],
        [
          ShieldCheck,
          'Verified admins',
          data.colleges.filter((c) => c.admin?.status === 'approved').length,
          'colleges',
        ],
        [UserCheck, 'Pending requests', data.pending.length, 'requests'],
      ]

  return (
    <AdminLayout
      user={user}
      logout={logout}
      nav={superNav}
      dashboard={dashboard}
      stats={stats}
      heading="Platform overview"
      actions={
        <button className="btn primary" onClick={() => setShow(true)}>
          <Plus />
          Add college
        </button>
      }
    >
      {data && (
        <Registry
          {...data}
          page={page}
          busy={busy}
          review={(a, yes, reason) =>
            update(
              '/super-admin/requests/' + a.request_id,
              { action: yes ? 'APPROVE' : 'REJECT', rejection_reason: reason || undefined },
              a.name + (yes ? ' verified.' : ' rejected.'),
            )
          }
        />
      )}
      {show && (
        <NewCollege
          close={() => setShow(false)}
          added={(message) => {
            setShow(false)
            go('colleges')
            reload()
            setNotice(message)
          }}
        />
      )}
    </AdminLayout>
  )
}
