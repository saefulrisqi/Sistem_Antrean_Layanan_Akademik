import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiAdapter } from "./apiAdapter";
import { roleHomeRoute } from "../utils/format";

const PortalContext = createContext(null);

export function PortalProvider({ adapter = apiAdapter, children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [unreadCount, setUnreadCount] = useState(0);
  const [toasts, setToasts] = useState([]);

  const notify = useCallback((message, tone = "info", action = null) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev, { id, message, tone, action }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const navigate = useCallback((hash) => {
    window.location.hash = hash.replace(/^#/, "");
  }, []);

  const refreshUnread = useCallback(async () => {
    try {
      const items = await adapter.notifications(true);
      setUnreadCount(items.length);
    } catch {
      setUnreadCount(0);
    }
  }, [adapter]);

  const refreshUser = useCallback(async () => {
    const me = await adapter.me();
    setUser(me);
    return me;
  }, [adapter]);

  useEffect(() => {
    let alive = true;
    adapter
      .me()
      .then((me) => {
        if (!alive) return;
        setUser(me);
        if (me) refreshUnread();
      })
      .catch(() => {
        if (alive) setUser(null);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [adapter, refreshUnread]);

  const login = useCallback(
    async (loginId, password) => {
      const logged = await adapter.login(String(loginId || "").trim(), password);
      const me = await adapter.me().catch(() => logged);
      setUser(me);
      await refreshUnread();
      navigate(roleHomeRoute(me.role_code));
      return me;
    },
    [adapter, navigate, refreshUnread]
  );

  const logout = useCallback(async () => {
    try {
      await adapter.logout();
    } finally {
      setUser(null);
      setUnreadCount(0);
      navigate("login");
    }
  }, [adapter, navigate]);

  return (
    <PortalContext.Provider
      value={{
        adapter,
        user,
        loading,
        unreadCount,
        refreshUnread,
        refreshUser,
        login,
        logout,
        navigate,
        notify,
      }}
    >
      {children}
      {toasts.length > 0 && (
        <div className="toast-stack" role="status" aria-live="polite">
          {toasts.map((t) => (
            <div key={t.id} className={`toast ${t.tone}`}>
              <span>{t.message}</span>
              {t.action && (
                <button
                  type="button"
                  className="toast-link"
                  onClick={() => {
                    t.action.onClick();
                    setToasts((prev) => prev.filter((x) => x.id !== t.id));
                  }}
                >
                  {t.action.label}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </PortalContext.Provider>
  );
}

export function usePortal() {
  const ctx = useContext(PortalContext);
  if (!ctx) throw new Error("usePortal harus dipakai di dalam PortalProvider.");
  return ctx;
}
