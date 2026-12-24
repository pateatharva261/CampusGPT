import { createContext, useContext, useEffect, useState } from 'react'
import { getToken, request, setToken } from './api'
const AuthContext = createContext(null)
export function useAuth() {
  return useContext(AuthContext)
}

export function AuthProvider({ children }) {
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(Boolean(getToken()))
  const [expired, setExpired] = useState(false)
  function logout(expired = false) {
    setToken(null)
    setProfile(null)
    setExpired(expired)
    location.hash = 'login'
  }
  async function load() {
    try {
      const user = await request('/auth/me')
      setProfile(user)
      history.replaceState(null, '', location.pathname)
    } catch (e) {
      setToken(null)
      throw e
    }
  }
  useEffect(() => {
    const expire = () => logout(true)
    window.addEventListener('signed-out', expire)
    if (getToken())
      load()
        .catch(expire)
        .finally(() => setLoading(false))
    return () => window.removeEventListener('signed-out', expire)
  }, [])

  return (
    <AuthContext.Provider value={{ profile, setProfile, loading, expired, signedIn: load, logout }}>
      {children}
    </AuthContext.Provider>
  )
}
