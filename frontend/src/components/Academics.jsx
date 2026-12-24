import { useState } from 'react'
import { Archive, ArchiveRestore, Building2, CalendarDays, Pencil, Plus } from 'lucide-react'
import { request } from '../context/api'
import { Field, Modal, Notice, Spinner } from './ui'

const yearLabels = {
  FE: 'First year (FE)',
  SE: 'Second year (SE)',
  TE: 'Third year (TE)',
  BE: 'Final year (BE)',
}
function label(name, year) {
  if (year && Object.hasOwn(yearLabels, name)) return yearLabels[name]
  return name
}

export function AcademicSelect({ items, year = false, disabled, value = '', onChange }) {
  return (
    <label className="field">
      {year ? 'Academic year' : 'Department'}
      <span className="input-wrap">
        <select
          className="w-full min-w-0 h-full truncate bg-white"
          name={year ? 'academic_year' : 'department'}
          required
          disabled={disabled}
          {...(onChange
            ? { value, onChange: (e) => onChange(e.target.value) }
            : { defaultValue: value })}
        >
          <option value="" disabled>
            {year ? 'Select academic year' : 'Select department'}
          </option>
          {items
            .filter((item) => item.active || item.name === value)
            .map((item) => (
              <option key={item.id} value={item.name} disabled={!item.active}>
                {label(item.name, year)}
                {!item.active && ' (archived)'}
              </option>
            ))}
        </select>
      </span>
    </label>
  )
}

function NewItem({ year, path, close, reload }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e) {
    e.preventDefault()
    const name = new FormData(e.currentTarget).get('name')
    setBusy(true)
    try {
      await request(path, { body: { name } })
      close()
      await reload()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={year ? 'Add academic year' : 'Add department'} close={close} busy={busy}>
      <form className="grid gap-4" onSubmit={submit}>
        <Field
          label={year ? 'Academic year' : 'Department name'}
          name="name"
          required
          autoFocus
          maxLength={year ? 40 : 120}
          placeholder={year ? 'e.g. First year MSc' : 'e.g. Robotics'}
        />
        <Notice error={error} />
        <button className="btn primary" disabled={busy}>
          {busy && <Spinner />} Save
        </button>
      </form>
    </Modal>
  )
}

function Catalog({ items, year = false, reload }) {
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const path = '/admin/academics/' + (year ? 'academic-years' : 'departments')
  const Icon = year ? CalendarDays : Building2
  async function toggle(item) {
    setBusy(true)
    setError('')
    try {
      await request(path + '/' + item.id, { method: 'PATCH', body: { active: !item.active } })
      await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel">
      <div className="panel-title flex-wrap">
        <h2 className="flex items-center gap-2">
          <Icon size={18} />
          {year ? 'Academic years' : 'Departments'}
          <span className="count">{items.filter((item) => item.active).length}</span>
        </h2>
        <button className="btn small" disabled={busy} onClick={() => setAdding(true)}>
          <Plus />
          {year ? 'Add year' : 'Add department'}
        </button>
      </div>
      <Notice error={error} />
      {items.map((item) => (
        <div className="request-row justify-between" key={item.id}>
          <div className="wrap-anywhere text-sm font-medium">
            {label(item.name, year)}
            {!item.active && <small>Archived</small>}
          </div>
          {!year && item.name === 'General' ? (
            <span className="badge">Default</span>
          ) : (
            <button
              className="btn small shrink-0"
              aria-label={(item.active ? 'Archive ' : 'Restore ') + item.name}
              disabled={busy}
              onClick={() => toggle(item)}
            >
              {item.active ? <Archive /> : <ArchiveRestore />}
              {item.active ? 'Archive' : 'Restore'}
            </button>
          )}
        </div>
      ))}
      {adding && <NewItem year={year} path={path} close={() => setAdding(false)} reload={reload} />}
    </section>
  )
}

export function Academics({ departments, years, reload }) {
  return (
    <>
      <p className="muted text-sm">
        Archiving removes an option from new uploads and assignments. Existing student access and
        documents stay unchanged.
      </p>
      <div className="grid gap-5 xl:grid-cols-2 items-start">
        <Catalog items={departments} reload={reload} />
        <Catalog items={years} reload={reload} year />
      </div>
    </>
  )
}

export function AssignDepartment({ student, departments, reload }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function save(e) {
    e.preventDefault()
    setBusy(true)
    const department = new FormData(e.currentTarget).get('department')
    try {
      await request('/admin/students/' + student.student_id + '/department', {
        method: 'PATCH',
        body: { department },
      })
      setOpen(false)
      await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <button
        className="btn small"
        onClick={() => {
          setError('')
          setOpen(true)
        }}
      >
        <Pencil /> Change department
      </button>
      {open && (
        <Modal title="Change department" close={() => setOpen(false)} busy={busy}>
          <form className="grid gap-4" onSubmit={save}>
            <div className="text-sm wrap-anywhere">
              <b>{student.name}</b>
              <p className="muted">{student.email}</p>
            </div>
            <AcademicSelect items={departments} value={student.department} disabled={busy} />
            <p className="text-sm muted">
              Students can only open documents from their assigned department. Changing departments
              hides chats from the previous assignment.
            </p>
            <Notice error={error} />
            <button className="btn primary" disabled={busy}>
              {busy && <Spinner />} Save department
            </button>
          </form>
        </Modal>
      )}
    </>
  )
}
