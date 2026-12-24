import { useEffect, useRef } from "react";

// Jangan menimpa draf, menumpuk request, atau me-refresh tab tersembunyi.
export function useLive(load, paused = false, period = 5000) {
  const latest = useRef(load);
  latest.current = load;
  useEffect(() => {
    if (paused) return;
    let running = false;
    async function refresh() {
      if (running || document.hidden || document.querySelector('[role="dialog"]')) return;
      running = true;
      try { await latest.current(); } finally { running = false; }
    }
    const timer = setInterval(refresh, period);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [paused, period]);
}
