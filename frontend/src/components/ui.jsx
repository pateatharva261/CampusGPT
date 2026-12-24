import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Building2,
  Check,
  ChevronRight,
  LoaderCircle,
  LogOut,
  Menu,
  X,
} from 'lucide-react'

export const roles = { student: 'Student', college_admin: 'College admin', super_admin: 'Super admin' }

export function Brand() {
  return (
    <div className="brand">
      <img width="34" height="34" src="/mark.svg" alt="" />
      CampusGPT
    </div>
  )
}

export function Logo({ college, size = 38 }) {
  const [broken, setBroken] = useState('')
  const src = college?.logo_url
  return (
    <span className="college-logo" style={{ width: size, height: size }}>
      {src && src !== broken ? (
        <img alt="" src={src} referrerPolicy="no-referrer" onError={() => setBroken(src)} />
      ) : (
        <Building2 size={size / 2} />
      )}
    </span>
  )
}

export function Spinner() {
  return <LoaderCircle size={17} className="animate-spin" aria-label="Loading" />
}

export function Notice({ error, children }) {
  if (!error && !children) return null
  return (
    <div className="notice" role={error ? 'alert' : 'status'}>
      {error ? <AlertCircle size={17} /> : <Check size={17} />}
      <span>{error || children}</span>
    </div>
  )
}

export function IconButton({ label, children, ...props }) {
  return (
    <button type="button" title={label} aria-label={label} className="icon-btn" {...props}>
      {children}
    </button>
  )
}

export function Modal({ title, children, close, busy }) {
  const ref = useRef()
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) close()
      }}
      aria-label={title}
      className="modal"
    >
      <div className="flex items-center justify-between mb-5">
        <h2>{title}</h2>
        <IconButton label="Close" onClick={close} disabled={busy}>
          <X />
        </IconButton>
      </div>
      {children}
    </dialog>
  )
}

export function Field({ label, icon: Icon, children, ...props }) {
  return (
    <label className="field">
      {label}
      <span className="input-wrap">
        {Icon && <Icon size={18} />}
        <input {...props} />
        {children}
      </span>
    </label>
  )
}

export function Shell({ user, logout, sidebar, top, children }) {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    function escape(e) {
      if (e.key === 'Escape') setOpen(false)
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [])
  return (
    <div className="workspace">
      {open && <button className="shade" aria-label="Dismiss menu" onClick={() => setOpen(false)} />}
      <aside className={'sidebar ' + (open ? 'open' : '')}>
        <div className="side-head">
          <Brand />
          <div className="mobile">
            <IconButton label="Close menu" onClick={() => setOpen(false)}>
              <X />
            </IconButton>
          </div>
        </div>
        {user.college && user.role !== 'student' && (
          <div className="flex items-center gap-3 px-2 pb-5">
            <Logo college={user.college} />
            <div className="min-w-0">
              <div className="text-sm font-semibold wrap-anywhere">{user.college.name}</div>
              <div className="muted text-xs mt-1">{user.college.college_id}</div>
            </div>
          </div>
        )}
        <nav
          className="flex flex-col flex-1 min-h-0 overflow-auto gap-1"
          onClick={(e) => {
            if (e.target.closest('button')) setOpen(false)
          }}
        >
          {sidebar}
        </nav>
        <div className="side-user">
          <span className="avatar">{(user.name || user.email).slice(0, 1).toUpperCase()}</span>
          <div className="overflow-hidden">
            <div className="truncate text-sm font-medium" title={user.email}>
              {user.name || user.email}
            </div>
            <div className="muted text-xs">{roles[user.role]}</div>
          </div>
          <IconButton label="Sign out" onClick={logout}>
            <LogOut size={17} />
          </IconButton>
        </div>
      </aside>
      <main className="workspace-main">
        <header className="topbar">
          <div className="mobile">
            <IconButton label="Open menu" onClick={() => setOpen(true)}>
              <Menu />
            </IconButton>
          </div>
          {top}
        </header>
        {children}
      </main>
    </div>
  )
}

export function Crumb({ user, title }) {
  return (
    <div className="flex items-center gap-2 text-sm">
      <span className="muted">{roles[user.role]}</span>
      <ChevronRight size={14} />
      <span className="font-medium">{title}</span>
    </div>
  )
}

export function Empty({ icon: Icon, title, children }) {
  return (
    <div className="empty">
      <Icon size={26} />
      <b>{title}</b>
      {children && <p>{children}</p>}
    </div>
  )
}
