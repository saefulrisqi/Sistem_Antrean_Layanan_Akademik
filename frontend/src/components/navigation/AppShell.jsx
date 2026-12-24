import { useEffect, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import { ROLE_LABELS } from "../../utils/format";
import { Icons } from "../ui/Icons";
import { Avatar, ConfirmModal } from "../ui/Primitives";

export default function AppShell({
  title,
  menu,
  activeKey,
  onNavigate,
  notificationRoute,
  profileRoute,
  hideBell = false,
  showSidebarLogout = false,
  children,
}) {
  const { user, unreadCount, logout } = usePortal();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  useEffect(() => {
    const close = (e) => {
      if (!e.target.closest?.(".topbar-right")) setMenuOpen(false);
    };
    window.addEventListener("click", close);
    return () => window.removeEventListener("click", close);
  }, []);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      setLoggingOut(false);
      setConfirmLogout(false);
    }
  }

  return (
    <div className="layout">
      <div
        className={`sidebar-backdrop ${sidebarOpen ? "open" : ""}`}
        onClick={() => setSidebarOpen(false)}
      />
      <aside className={`sidebar ${sidebarOpen ? "open" : ""}`} aria-label="Menu navigasi">
        <div className="brand">
          <img src="/qdemic-icon.png" alt="Logo QDEMIC" />
          <span>QDEMIC</span>
          <button
            type="button"
            className="sidebar-close"
            aria-label="Tutup menu"
            onClick={() => setSidebarOpen(false)}
          >
            ×
          </button>
        </div>
        <nav>
          {menu.map((item) => {
            const Icon = item.icon;
            return (
              <a
                key={item.key}
                href={`#${item.route}`}
                className={activeKey === item.key ? "active" : ""}
                onClick={(e) => {
                  e.preventDefault();
                  setSidebarOpen(false);
                  onNavigate(item.route);
                }}
              >
                {Icon && <Icon size={17} />}
                <span>{item.label}</span>
              </a>
            );
          })}
          {showSidebarLogout && (
            <button
              type="button"
              onClick={() => {
                setSidebarOpen(false);
                setConfirmLogout(true);
              }}
            >
              <Icons.Logout size={17} />
              <span>Logout</span>
            </button>
          )}
        </nav>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="hamburger"
              aria-label="Buka menu navigasi"
              onClick={() => setSidebarOpen(true)}
            >
              <Icons.Menu size={18} />
            </button>
            <strong className="topbar-title">{title}</strong>
          </div>

          <div className="topbar-right">
            {!hideBell && notificationRoute && (
              <button
                type="button"
                className="icon-btn"
                aria-label="Notifikasi"
                onClick={() => onNavigate(notificationRoute)}
              >
                <Icons.Bell size={19} />
                {unreadCount > 0 && <span className="unread-dot" aria-label={`${unreadCount} belum dibaca`} />}
              </button>
            )}
            <button
              type="button"
              className="profile-trigger"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              <Avatar name={user?.display_name || user?.login_id || "U"} />
              <span className="profile-name">{user?.display_name || user?.login_id || "Pengguna"}</span>
            </button>
            {menuOpen && (
              <div className="profile-menu" role="menu">
                <div className="profile-menu-head">
                  <strong>{user?.display_name || "-"}</strong>
                  <small>{ROLE_LABELS[user?.role_code] || user?.role_code || "-"}</small>
                  <small>ID: {user?.login_id || "-"}</small>
                  {user?.program_code && <small>Program studi: {user.program_code}</small>}
                </div>
                {profileRoute && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMenuOpen(false);
                      onNavigate(profileRoute);
                    }}
                  >
                    <span>Profil & Kata Sandi</span>
                  </button>
                )}
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    setConfirmLogout(true);
                  }}
                >
                  <span>Log out</span>
                  <span aria-hidden="true">→</span>
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="content">{children}</main>
        <footer className="footer">© 2026 QDEMIC. All Rights Reserved.</footer>
      </div>

      {confirmLogout && (
        <ConfirmModal
          title="Anda Yakin Ingin Keluar?"
          message="Kegiatan Anda akan tersimpan. Anda akan kembali ke halaman login."
          confirmLabel="Ya"
          cancelLabel="Tidak"
          busy={loggingOut}
          onConfirm={handleLogout}
          onCancel={() => setConfirmLogout(false)}
        />
      )}
    </div>
  );
}
