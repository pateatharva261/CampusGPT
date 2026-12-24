import { useEffect, useState } from 'react'
import {
  ArrowRight,
  Building2,
  Eye,
  EyeOff,
  GraduationCap,
  LockKeyhole,
  Mail,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import { request, setToken } from '../context/api'
import { Brand, Field, IconButton, Notice, roles, Spinner } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import RegisterStudent, { registerStudent } from './RegisterStudent'
import RegisterAdmin, { registerAdmin } from './RegisterAdmin'

const roleIcons = { student: GraduationCap, college_admin: Building2, super_admin: ShieldCheck }

export default function Login() {
  const { signedIn, expired } = useAuth()
  const [register, setRegister] = useState(location.hash === '#register')
  const [role, setRole] = useState('student')
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState(expired ? 'Your session ended. Please sign in again.' : '')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [email, setEmail] = useState('')
  const [department, setDepartment] = useState('')
  const studentSignup = register && role === 'student'
  useEffect(() => {
    function navigate() {
      const signup = location.hash === '#register'
      setDepartment('')
      setRegister(signup)
      if (signup) setRole((r) => (r === 'super_admin' ? 'student' : r))
      setError('')
      setVisible(false)
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])
  async function submit(e) {
    e.preventDefault()
    if (busy) return
    const body = Object.fromEntries(new FormData(e.currentTarget))
    if (studentSignup && (!department || body.department !== department)) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (register) {
        if (role === 'student') await registerStudent(body)
        else await registerAdmin(body)
        setNotice(
          role === 'student'
            ? 'Account created. Sign in with your email.'
            : 'Application received. Sign in to track verification.',
        )
        location.hash = 'login'
      } else {
        const result = await request('/auth/login', { body: { ...body, role } })
        setToken(result.access_token)
        await signedIn()
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  const adminSignup = register && role === 'college_admin'
  return (
    <div className={'auth ' + (register ? 'signup' : 'login')}>
      <div className="hero">
        <Brand />
        <div className="tagline">
          <h1>
            Your campus,
            <br />
            <em>one question away.</em>
          </h1>
          <p>
            Get answers straight from your college’s official documents, with sources you can check.
          </p>
        </div>
        <img className="campus" src="/campus.png" alt="" />
      </div>
      <main className="auth-main">
        <div className="auth-box">
          <h1>{register ? 'Create an account' : 'Welcome back'}</h1>
          <p className="subtitle">
            {register
              ? adminSignup
                ? 'Use your college email to request admin access.'
                : 'Use your college email to join the right campus.'
              : 'Sign in to your CampusGPT account.'}
          </p>
          <div className="segments" role="group" aria-label="Account type">
            {Object.keys(roles)
              .filter((id) => !register || id !== 'super_admin')
              .map((id) => {
                const Icon = roleIcons[id]
                return (
                  <button
                    key={id}
                    type="button"
                    disabled={busy}
                    aria-pressed={role === id}
                    onClick={() => {
                      if (id !== role) setDepartment('')
                      setRole(id)
                      setError('')
                      setNotice('')
                    }}
                  >
                    <Icon size={17} />
                    {roles[id]}
                  </button>
                )
              })}
          </div>
          <form key={String(register) + role} className="auth-form" onSubmit={submit}>
            {register && (
              <Field
                label="Full name"
                name="name"
                placeholder="Your full name"
                required
                maxLength={150}
                icon={UserRound}
                autoComplete="name"
              />
            )}
            {adminSignup && <RegisterAdmin />}
            <Field
              label={adminSignup ? 'College email' : 'Email address'}
              icon={Mail}
              name="email"
              type="email"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value)
                setDepartment('')
              }}
              required
              autoComplete="email"
              placeholder={role === 'super_admin' ? 'you@example.com' : 'you@college.edu'}
            />
            {studentSignup && (
              <RegisterStudent
                key={email}
                email={email}
                value={department}
                onChange={setDepartment}
                busy={busy}
              />
            )}
            <Field
              label="Password"
              name="password"
              icon={LockKeyhole}
              type={visible ? 'text' : 'password'}
              placeholder={register ? 'At least 8 characters' : 'Enter your password'}
              required
              minLength={8}
              maxLength={256}
              autoComplete={register ? 'new-password' : 'current-password'}
            >
              <IconButton
                label={visible ? 'Hide password' : 'Show password'}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={18} /> : <Eye size={18} />}
              </IconButton>
            </Field>
            <Notice error={error}>{notice}</Notice>
            <button className="btn primary submit" disabled={busy || (studentSignup && !department)}>
              {busy ? (
                <Spinner />
              ) : (
                <>
                  {adminSignup ? 'Request admin access' : register ? 'Create account' : 'Sign in'}
                  <ArrowRight size={18} />
                </>
              )}
            </button>
          </form>
          <p className="alternate">
            {register ? 'Already have an account?' : 'Don’t have an account?'}{' '}
            <a
              onClick={(e) => {
                if (busy) e.preventDefault()
                setNotice('')
              }}
              href={register ? '#login' : '#register'}
            >
              {register ? 'Sign in' : 'Create account'}
            </a>
          </p>
        </div>
      </main>
    </div>
  )
}
