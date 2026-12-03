import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, setUnauthorizedHandler } from '../api/client'
import { AuthContext } from './AuthContextValue'

export function AuthProvider({ children }) {
  const [token, setToken] = useState(null)
  const [user, setUser] = useState(null)

  const clearSession = useCallback(() => {
    setToken(null)
    setUser(null)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(clearSession)
    return () => setUnauthorizedHandler(null)
  }, [clearSession])

  const establishSession = useCallback(async (email, password) => {
    const session = await api.login(email, password)
    const currentUser = await api.getMe(session.access_token)
    setToken(session.access_token)
    setUser(currentUser)
    return currentUser
  }, [])

  const login = useCallback(
    (email, password) => establishSession(email, password),
    [establishSession],
  )

  const register = useCallback(
    async (email, password) => {
      await api.register(email, password)
      return establishSession(email, password)
    },
    [establishSession],
  )

  const logout = useCallback(() => {
    clearSession()
  }, [clearSession])

  const value = useMemo(
    () => ({ token, user, login, register, logout }),
    [token, user, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
