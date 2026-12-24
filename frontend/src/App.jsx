import { useEffect, useState } from "react";
import { PortalProvider, usePortal } from "./contracts/PortalContext";
import { parseHash, roleHomeRoute } from "./utils/format";
import { StateNotice } from "./components/ui/Primitives";
import AuthPage from "./pages/auth/AuthPage";
import ApplicantPortal from "./pages/applicant/ApplicantPortal";
import OfficerPortal from "./pages/officer/OfficerPortal";
import AdminPortal from "./pages/admin/AdminPortal";

function RouterView() {
  const { user, loading, navigate } = usePortal();
  const [hash, setHash] = useState(window.location.hash);

  useEffect(() => {
    const onHash = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const { route, id } = parseHash(hash);

  if (loading) {
    return (
      <main className="content" style={{ maxWidth: 420, margin: "18vh auto" }}>
        <StateNotice title="Memuat QDEMIC..." message="Memeriksa sesi akun Anda." />
      </main>
    );
  }

  if (!user) {
    if (route === "lupa-sandi") return <AuthPage mode="forgot" />;
    if (route === "" ) return <AuthPage mode="landing" />;
    return <AuthPage mode="login" />;
  }

  if (route === "" || route === "login" || route === "lupa-sandi") {
    const home = roleHomeRoute(user.role_code);
    if (route !== home) {
      setTimeout(() => navigate(home), 0);
    }
  }

  if (user.role_code === "ADMIN") {
    return <AdminPortal route={route} />;
  }
  if (user.role_code === "OFFICER") {
    return <OfficerPortal route={route} ticketId={id} />;
  }
  return <ApplicantPortal route={route} ticketId={id} />;
}

export default function App({ adapter }) {
  return (
    <PortalProvider adapter={adapter}>
      <RouterView />
    </PortalProvider>
  );
}
