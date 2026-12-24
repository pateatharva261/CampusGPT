import { useCallback, useEffect, useRef, useState } from 'react'
import { RefreshCw, Search } from 'lucide-react'
import { request, list } from '../context/api'
import { IconButton, Notice, Spinner, Crumb, Shell } from './ui'
export const match = (s, ...fields) => fields.join(' ').toLowerCase().includes(s.trim().toLowerCase())

export function Status({ children }) {
  return (
    <span className="badge">
      <i className={['active', 'approved'].includes(children) ? 'solid' : ''} />
      {children}
    </span>
  )
}

export function SearchBox({ value, set, label }) {
  return (
    <label className="search">
      <Search size={16} />
      <input
        aria-label={label}
        placeholder={label}
        type="search"
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  )
}

export function useDashboard(paths) {
  const [page, setPage] = useState('overview')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [refreshing, setRefreshing] = useState(false)
  const current = useRef()
  const reload = useCallback(async () => {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    setRefreshing(true)
    setError('')
    try {
      const entries = await Promise.all(
        Object.entries(paths).map(async ([name, path]) => [name, await list(path, controller.signal)]),
      )
      if (!controller.signal.aborted) setData(Object.fromEntries(entries))
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message)
    } finally {
      if (!controller.signal.aborted) setRefreshing(false)
    }
  }, [paths])
  useEffect(() => {
    reload()
    return () => current.current?.abort()
  }, [reload])
  async function update(path, body, message) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await request(path, { method: 'PATCH', body })
      setNotice(message)
      await reload()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  const go = (key) => {
    setPage(key)
    setNotice('')
    document.querySelector('.dash')?.scrollTo(0, 0)
  }

  return {
    page,
    data,
    setData,
    busy,
    error,
    notice,
    setNotice,
    setError,
    refreshing,
    reload,
    go,
    update,
  }
}

export function AdminLayout({ user, logout, nav, dashboard, stats, heading, actions, children }) {
  const { page, data, refreshing, reload, go, error, notice } = dashboard
  const overview = page === 'overview'
  const title = overview ? heading : nav[page][1]
  const sidebar = (
    <>
      {Object.entries(nav).map(([key, [Icon, label]]) => (
        <button
          className="nav-btn"
          aria-current={page === key ? 'page' : undefined}
          key={key}
          onClick={() => go(key)}
        >
          <Icon />
          {label}
        </button>
      ))}
    </>
  )
  return (
    <Shell
      user={user}
      logout={logout}
      sidebar={sidebar}
      top={
        <>
          <Crumb user={user} title={nav[page][1]} />
          <IconButton label="Refresh" onClick={reload} disabled={refreshing}>
            <RefreshCw size={16} className={refreshing ? 'animate-spin' : ''} />
          </IconButton>
        </>
      }
    >
      <div className="dash">
        <div className="dash-inner">
          <div className="page-title">
            <h1>{title}</h1>

            {actions}
          </div>
          <Notice error={error}>{notice}</Notice>
          {!data && refreshing && <Spinner />}
          {overview && data && (
            <div className="stats">
              {stats.map(([Icon, label, n, key]) => (
                <button key={label} onClick={() => go(key)}>
                  <Icon />
                  <span>{label}</span>
                  <strong>{n}</strong>
                </button>
              ))}
            </div>
          )}

          {children}
        </div>
      </div>
    </Shell>
  )
}
