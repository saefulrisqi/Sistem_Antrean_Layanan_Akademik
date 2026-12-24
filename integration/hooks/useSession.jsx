import {createContext, useContext, useEffect, useState} from "react"
import {authService} from "../services/endpoints"

const SessionContext = createContext(null)

export function SessionProvider({children}) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [authError, setAuthError] = useState("")

  useEffect(() => {
    authService.me()
      .then((me) => { setUser(me); setAuthError("") })
      .catch((err) => {
        setUser(null)
        if (err.code && err.code !== "AUTH_REQUIRED") setAuthError(err.message)
      })
      .finally(() => setLoading(false))
  }, [])

  async function login(loginId, password) {
    setAuthError("")
    const logged = await authService.login(String(loginId || "").trim(), password)
    setUser(logged)
    return logged
  }

  async function logout() {
    try {
      await authService.logout()
    } finally {
      setUser(null)
      window.location.hash = "login"
    }
  }

  async function refreshUser() {
    const me = await authService.me()
    setUser(me)
    return me
  }

  return (
    <SessionContext.Provider value={{user, loading, authError, setAuthError, login, logout, refreshUser}}>
      {children}
    </SessionContext.Provider>
  )
}

export function useSession() {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error("useSession harus berada di dalam SessionProvider")
  return ctx
}
