import { useCallback, useEffect, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import { agentTone, formatTimeWib, PRIORITY_WEIGHT } from "../../utils/format";
import { Badge, StateNotice } from "../../components/ui/Primitives";

const NODE_POS = [
  { x: 50, y: 12 },
  { x: 25, y: 98 },
  { x: 75, y: 98 },
  { x: 12.5, y: 184 },
  { x: 37.5, y: 184 },
  { x: 62.5, y: 184 },
  { x: 87.5, y: 184 },
];

const EDGES = [
  [0, 1],
  [0, 2],
  [1, 3],
  [1, 4],
  [2, 5],
  [2, 6],
];

const PRIO_SORT = { HIGH: 0, MEDIUM: 1, LOW: 2 };

export default function VisualisasiPage({ onBack }) {
  const { adapter } = usePortal();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [queue, setQueue] = useState(null);
  const [sim, setSim] = useState(null);
  const [agents, setAgents] = useState([]);
  const [stageIdx, setStageIdx] = useState(0);

  const load = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      const [q, a, s] = await Promise.all([
        adapter.adminQueue(),
        adapter.adminAgents(),
        adapter.adminSimulate({ max_concurrency: 3, enable_aging: true }).catch(() => null),
      ]);
      setQueue(q);
      setAgents(a);
      setSim(s);
    } catch (err) {
      setError(err.message || "Gagal memuat visualisasi algoritma.");
    } finally {
      setLoading(false);
    }
  }, [adapter]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <StateNotice title="Memuat visualisasi algoritma..." message="Mengambil snapshot antrean dan simulasi backend." />;
  if (error) return <StateNotice tone="error" message={error} action={<button type="button" className="btn outline sm" onClick={load}>Coba lagi</button>} />;

  const activeQueue = queue?.ordered_queue || [];
  const pqRecords = [...(sim?.priority_queue?.records || [])].sort(
    (a, b) => (PRIO_SORT[a.final_priority || a.initial_priority] ?? 9) - (PRIO_SORT[b.final_priority || b.initial_priority] ?? 9)
  );
  const fifoRecords = sim?.fifo?.records || [];

  const stages = activeQueue.length
    ? [
        {
          label: "Antrean Aktif Database (Binary Min-Heap)",
          button: "↺ Muat ulang",
          order: activeQueue.map((t) => t.ticket_number).join(" → "),
          items: activeQueue.map((t) => ({
            id: t.ticket_number,
            masuk: formatTimeWib(t.queue_entered_at),
            tunggu: t.estimated_wait != null ? `${t.estimated_wait} mnt` : "-",
            init: t.initial_priority,
            curr: t.current_priority,
          })),
          trace: (queue?.aging_events || []).map((e) => JSON.stringify(e)),
        },
      ]
    : [
        {
          label: "Simulasi Priority Queue (Binary Min-Heap)",
          button: "▶ Bandingkan FIFO",
          order: (sim?.priority_queue?.service_order || []).join(" → "),
          items: pqRecords.map((r) => ({
            id: r.ticket_number,
            masuk: formatTimeWib(r.arrival_time),
            tunggu: `${r.wait_minutes ?? 0} mnt`,
            init: r.initial_priority,
            curr: r.final_priority || r.initial_priority,
          })),
          trace: (sim?.priority_queue?.promotions || []).map(
            (p) => `Aging: ${p.ticket_number || p.ticket_id} naik ke ${p.new_priority || p.to_priority || "-"}`
          ),
        },
        {
          label: "Simulasi FIFO (LinkedQueue)",
          button: "↺ Ulangi simulasi",
          order: (sim?.fifo?.service_order || []).join(" → "),
          items: fifoRecords.map((r) => ({
            id: r.ticket_number,
            masuk: formatTimeWib(r.arrival_time),
            tunggu: `${r.wait_minutes ?? 0} mnt`,
            init: r.initial_priority,
            curr: r.initial_priority,
          })),
          trace: ["Mode pembanding FIFO: dilayani berurutan sesuai waktu masuk tanpa prioritas."],
        },
      ];

  const current = stages[stageIdx % stages.length];
  const prev = stages[Math.max((stageIdx % stages.length) - 1, 0)];
  const heapNodes = current.items.slice(0, 7);

  return (
    <div>
      <div className="page-head">
        <div>
          <button type="button" className="btn outline sm" onClick={onBack} style={{ marginBottom: 10 }}>
            ← Kembali ke Antrean
          </button>
          <h1>Visualisasi Algoritma</h1>
          <p className="muted">{current.label}</p>
        </div>
        <button
          type="button"
          className="btn primary"
          onClick={() => (stages.length === 1 ? load() : setStageIdx((n) => (n + 1) % stages.length))}
        >
          {current.button}
        </button>
      </div>

      <div className="grid-3">
        {[
          ["Tinggi", "HIGH"],
          ["Sedang", "MEDIUM"],
          ["Rendah", "LOW"],
        ].map(([label, prio]) => {
          const items = current.items.filter((x) => x.curr === prio);
          return (
            <section key={prio} className="card">
              <h3>Antrean {label}</h3>
              {items.length ? (
                items.map((x) => <p key={x.id}>{x.id} • masuk {x.masuk}</p>)
              ) : (
                <p className="muted">Antrean kosong</p>
              )}
            </section>
          );
        })}
      </div>

      <div className="grid-detail section-gap">
        <section className="card">
          <h3>Binary Heap (akar dilayani lebih dulu)</h3>
          {heapNodes.length === 0 ? (
            <p className="muted">Belum ada data tiket atau simulasi.</p>
          ) : (
            <div className="heap-svg-wrap">
              <div className="heap-tree">
                <svg className="heap-lines" viewBox="0 0 100 270" preserveAspectRatio="none" aria-hidden="true">
                  {EDGES.filter(([a, b]) => a < heapNodes.length && b < heapNodes.length).map(([a, b]) => (
                    <line
                      key={`${a}-${b}`}
                      x1={NODE_POS[a].x}
                      y1={NODE_POS[a].y + 52}
                      x2={NODE_POS[b].x}
                      y2={NODE_POS[b].y}
                      stroke="#9ab4d2"
                      strokeWidth="0.45"
                    />
                  ))}
                </svg>
                {heapNodes.map((item, i) => {
                  const moved = prev.items[i] && prev.items[i].id !== item.id;
                  return (
                    <div
                      key={item.id}
                      className={`heap-node ${i === 0 ? "root" : ""} ${moved ? "moved" : ""}`}
                      style={{ left: `${NODE_POS[i].x}%`, top: `${NODE_POS[i].y}px` }}
                    >
                      <b>[{i}] {item.id} • {item.curr} ({PRIORITY_WEIGHT[item.curr] ?? "-"})</b>
                      <small>masuk {item.masuk} • tunggu {item.tunggu}</small>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
          <p style={{ marginTop: 8 }}><strong>Urutan pelayanan:</strong> {current.order || "-"}</p>
          <p className="muted" style={{ margin: 0 }}>
            Array: [{current.items.map((x) => x.id).join(", ")}] • garis oranye = node berpindah
          </p>
        </section>

        <section className="card">
          <h3>Aturan Aging</h3>
          <p>LOW → MEDIUM: 3 jam operasional</p>
          <p>LOW → HIGH: 6 jam operasional</p>
          <p>MEDIUM → HIGH: 3 jam operasional</p>
          <p>HIGH tetap HIGH</p>
          <p className="muted" style={{ marginTop: 10 }}>
            Urutan: bobot lebih besar dulu, lalu waktu masuk lebih awal (FIFO). Jam tutup dan hari libur tidak menambah aging.
          </p>
        </section>
      </div>

      <section className="card table-card section-gap">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Tiket</th>
                <th>Masuk</th>
                <th>Tunggu</th>
                <th>Prioritas awal</th>
                <th>Prioritas kini</th>
                <th>Indeks array (sebelum → sesudah)</th>
              </tr>
            </thead>
            <tbody>
              {current.items.length === 0 ? (
                <tr><td colSpan={6} className="muted">Tidak ada data.</td></tr>
              ) : (
                current.items.map((x, idx) => {
                  const prevIdx = prev.items.findIndex((p) => p.id === x.id);
                  return (
                    <tr key={x.id}>
                      <td><strong>{x.id}</strong></td>
                      <td>{x.masuk}</td>
                      <td>{x.tunggu}</td>
                      <td>{x.init} ({PRIORITY_WEIGHT[x.init] ?? "-"})</td>
                      <td>{x.curr} ({PRIORITY_WEIGHT[x.curr] ?? "-"})</td>
                      <td>{stageIdx > 0 && prevIdx >= 0 ? `${prevIdx} → ` : ""}{idx}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card section-gap">
        <h3>Multi-Server: {agents.length} Agen AI</h3>
        <div className="agent-grid">
          {agents.map((a) => (
            <div key={a.agent_id} className="agent-mini">
              <b>{a.code} {a.home_priority}</b>
              <Badge tone={agentTone(a.status)} dot>{a.status}</Badge>
            </div>
          ))}
        </div>
      </section>

      <div className="grid-2 section-gap">
        <section className="card">
          <h3>FIFO vs Priority Queue</h3>
          {sim ? (
            <>
              <div className="kv-line"><span>Rata-rata tunggu FIFO</span><strong>{sim.fifo?.average_wait_minutes ?? "-"} menit</strong></div>
              <div className="kv-line"><span>Rata-rata tunggu Priority Queue</span><strong>{sim.priority_queue?.average_wait_minutes ?? "-"} menit</strong></div>
              <div className="kv-line"><span>Jumlah promosi aging</span><strong>{sim.priority_queue?.promotions_count ?? 0}</strong></div>
            </>
          ) : (
            <p className="muted">Simulasi backend belum tersedia.</p>
          )}
        </section>

        <section className="card">
          <h3>Langkah Eksekusi</h3>
          {current.trace.length ? (
            current.trace.slice(0, 6).map((line, i) => <p key={i} className="muted">{line}</p>)
          ) : (
            <p className="muted">Belum ada peristiwa aging pada snapshot ini.</p>
          )}
        </section>
      </div>
    </div>
  );
}
