import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App.jsx";

async function boot() {
  let adapter;
  // Fixture pengembangan hanya aktif pada mode DEV (?fixture=1) dan otomatis terbuang saat build produksi.
  if (import.meta.env.DEV && window.location.search.includes("fixture=")) {
    const mod = await import("./dev/devFixture.js");
    const role = new URLSearchParams(window.location.search).get("role") || "STUDENT";
    const empty = window.location.search.includes("empty=1");
    adapter = mod.createDevAdapter(role, empty);
  }
  createRoot(document.getElementById("root")).render(
    <StrictMode>
      <App adapter={adapter} />
    </StrictMode>
  );
}

boot();
