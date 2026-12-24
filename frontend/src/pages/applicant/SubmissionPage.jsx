import { useMemo, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import { PRIORITY_LABELS, priorityTone, STATUS_LABELS, statusTone } from "../../utils/format";
import { Icons } from "../../components/ui/Icons";
import { Badge, ConfirmModal, SuccessModal } from "../../components/ui/Primitives";

export default function SubmissionPage({
  services = [],
  activeTickets = [],
  quotaLimit = 3,
  onBack,
  onCreated,
}) {
  const { adapter } = usePortal();
  const [category, setCategory] = useState("");
  const [serviceId, setServiceId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [formValues, setFormValues] = useState({});
  const [files, setFiles] = useState([]);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);

  const groups = useMemo(() => {
    const map = {};
    for (const s of services) {
      const cat = s.category_name || `Kategori #${s.category_id}`;
      if (!map[cat]) map[cat] = [];
      map[cat].push(s);
    }
    return map;
  }, [services]);

  const selected = useMemo(
    () => services.find((s) => String(s.service_id) === serviceId) || null,
    [services, serviceId]
  );

  const quotaFull = activeTickets.length >= quotaLimit;
  const duplicateService =
    selected && activeTickets.some((t) => t.service_id === selected.service_id);

  function validate() {
    const errs = {};
    if (!category) errs.category = "Pilih kategori pelayanan.";
    if (!selected) errs.serviceId = "Pilih jenis pelayanan.";
    if (!description.trim()) errs.description = "Deskripsi permasalahan wajib diisi.";

    for (const field of selected?.form_schema || []) {
      if (field.type === "file") {
        if (field.required && files.length === 0) {
          errs[field.key] = `${field.label} wajib dilampirkan.`;
        }
        continue;
      }
      const val = formValues[field.key];
      if (field.required && (val === undefined || val === "" || (Array.isArray(val) && !val.length))) {
        errs[field.key] = `${field.label} wajib diisi.`;
      } else if (field.pattern && typeof val === "string" && val.trim()) {
        try {
          if (!new RegExp(`^(?:${field.pattern})$`).test(val.trim())) {
            errs[field.key] = `Format ${field.label} tidak sesuai.`;
          }
        } catch {
          /* Abaikan regex skema tidak valid; server akan memvalidasi ulang. */
        }
      }
    }
    setFieldErrors(errs);
    if (Object.keys(errs).length) {
      setError("Lengkapi kolom yang wajib diisi sebelum mengirim.");
      return false;
    }
    setError("");
    return true;
  }

  function handlePreSubmit(e) {
    e.preventDefault();
    if (quotaFull) {
      setError(`Anda sudah memiliki ${quotaLimit} tiket aktif. Selesaikan atau batalkan tiket terlebih dahulu.`);
      return;
    }
    if (duplicateService) {
      setError("Layanan ini masih memiliki tiket aktif.");
      return;
    }
    if (!validate()) return;
    setConfirmOpen(true);
  }

  async function handleConfirmSubmit() {
    setBusy(true);
    setError("");
    try {
      const formData = {};
      for (const field of selected?.form_schema || []) {
        if (field.type === "file") continue;
        const val = formValues[field.key];
        if (val === undefined || val === "") continue;
        if (field.type === "integer" || field.type === "number") formData[field.key] = Number(val);
        else if (field.type === "checkbox" || field.type === "boolean") formData[field.key] = Boolean(val);
        else formData[field.key] = val;
      }
      const fullDesc = title.trim() ? `${title.trim()}\n${description.trim()}` : description.trim();
      const result = await adapter.createTicket(
        { service_id: selected.service_id, description: fullDesc, form_data: formData },
        files
      );
      setConfirmOpen(false);
      setCreated({ ...result, serviceName: selected.name });
    } catch (err) {
      setConfirmOpen(false);
      setError(err.message || "Gagal mengirim pengajuan.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <div className="page-head">
        <div>
          <button type="button" className="btn outline sm" onClick={onBack} style={{ marginBottom: 10 }}>
            ← Kembali
          </button>
          <h1>Buat Pengajuan</h1>
          <p className="muted">
            Maks. {quotaLimit} tiket aktif • Prioritas ditentukan otomatis • Layanan yang sama tidak bisa diajukan dua kali selagi aktif.
          </p>
        </div>
      </div>

      {quotaFull && (
        <div className="alert warn" role="alert">
          Anda sudah memiliki {quotaLimit} tiket aktif. Kuota akan kembali setelah tiket diselesaikan atau dibatalkan.
        </div>
      )}
      {duplicateService && (
        <div className="alert warn" role="alert">
          Layanan ini masih memiliki tiket aktif.
        </div>
      )}

      <form className="card form-stack" onSubmit={handlePreSubmit} noValidate>
        <h2>Informasi Pengajuan</h2>
        {error && <div className="alert error" role="alert">{error}</div>}

        <div className="form-group">
          <label htmlFor="sub-cat">Kategori Pelayanan *</label>
          <select
            id="sub-cat"
            className={`field-input ${fieldErrors.category ? "invalid" : ""}`}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setServiceId("");
              setFormValues({});
              setFieldErrors({});
            }}
          >
            <option value="">Pilih Kategori Pelayanan</option>
            {Object.keys(groups).map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
          {fieldErrors.category && <div className="field-error">{fieldErrors.category}</div>}
        </div>

        <div className="form-group">
          <label htmlFor="sub-svc">Jenis Pelayanan *</label>
          <select
            id="sub-svc"
            className={`field-input ${fieldErrors.serviceId ? "invalid" : ""}`}
            value={serviceId}
            disabled={!category}
            onChange={(e) => {
              setServiceId(e.target.value);
              setFormValues({});
              setFieldErrors({});
              setError("");
            }}
          >
            <option value="">{category ? "Pilih Jenis Pelayanan" : "Pilih kategori terlebih dahulu"}</option>
            {(groups[category] || []).map((s) => (
              <option key={s.service_id} value={String(s.service_id)}>{s.name}</option>
            ))}
          </select>
          {fieldErrors.serviceId && <div className="field-error">{fieldErrors.serviceId}</div>}
        </div>

        {(selected?.form_schema || [])
          .filter((f) => f.type !== "file")
          .map((f) => {
            const val = formValues[f.key] ?? "";
            const fid = `schema-${f.key}`;
            return (
              <div key={f.key} className="form-group">
                <label htmlFor={fid}>
                  {f.label}
                  {f.required ? " *" : ""}
                </label>
                {f.type === "select" ? (
                  <select
                    id={fid}
                    className={`field-input ${fieldErrors[f.key] ? "invalid" : ""}`}
                    value={val}
                    onChange={(e) => setFormValues((p) => ({ ...p, [f.key]: e.target.value }))}
                  >
                    <option value="">Pilih {f.label}</option>
                    {(f.options || []).map((opt) => <option key={opt} value={opt}>{opt}</option>)}
                  </select>
                ) : f.type === "radio" ? (
                  <div className="radio-row">
                    {(f.options || []).map((opt) => (
                      <label key={opt}>
                        <input
                          type="radio"
                          name={f.key}
                          checked={val === opt}
                          onChange={() => setFormValues((p) => ({ ...p, [f.key]: opt }))}
                        />
                        {opt}
                      </label>
                    ))}
                  </div>
                ) : f.type === "textarea" ? (
                  <textarea
                    id={fid}
                    className={`field-input ${fieldErrors[f.key] ? "invalid" : ""}`}
                    value={val}
                    onChange={(e) => setFormValues((p) => ({ ...p, [f.key]: e.target.value }))}
                  />
                ) : f.type === "checkbox" || f.type === "boolean" ? (
                  <label style={{ display: "inline-flex", gap: 8, alignItems: "center", fontWeight: 500 }}>
                    <input
                      id={fid}
                      type="checkbox"
                      checked={Boolean(val)}
                      onChange={(e) => setFormValues((p) => ({ ...p, [f.key]: e.target.checked }))}
                    />
                    Ya
                  </label>
                ) : (
                  <input
                    id={fid}
                    type={f.type === "integer" || f.type === "number" ? "number" : f.type === "date" ? "date" : f.type === "email" ? "email" : "text"}
                    className={`field-input ${fieldErrors[f.key] ? "invalid" : ""}`}
                    placeholder={`Masukkan ${f.label}`}
                    value={val}
                    min={f.min}
                    onChange={(e) => setFormValues((p) => ({ ...p, [f.key]: e.target.value }))}
                  />
                )}
                {fieldErrors[f.key] && <div className="field-error">{fieldErrors[f.key]}</div>}
              </div>
            );
          })}

        <div className="form-group">
          <label htmlFor="sub-title">Judul Pengajuan</label>
          <input
            id="sub-title"
            className="field-input"
            placeholder="Tulis judul singkat (opsional)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>

        <div className="form-group">
          <label htmlFor="sub-desc">Deskripsi Permasalahan *</label>
          <textarea
            id="sub-desc"
            className={`field-input ${fieldErrors.description ? "invalid" : ""}`}
            placeholder="Jelaskan permasalahan atau kebutuhan layanan Anda"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          {fieldErrors.description && <div className="field-error">{fieldErrors.description}</div>}
        </div>

        <div className="form-group">
          <label htmlFor="sub-file">Lampiran (opsional)</label>
          <div className="upload-box">
            <Icons.Upload size={22} />
            <strong>Unggah Dokumen</strong>
            <small className="muted">PDF, JPG, atau PNG</small>
            <input
              id="sub-file"
              type="file"
              multiple
              accept=".pdf,.jpg,.jpeg,.png"
              onChange={(e) => setFiles((prev) => [...prev, ...Array.from(e.target.files || [])])}
            />
          </div>
          {files.length > 0 && (
            <div className="row-wrap" style={{ marginTop: 6 }}>
              {files.map((f, idx) => (
                <span key={`${f.name}-${idx}`} className="file-chip">
                  {f.name}
                  <button
                    type="button"
                    aria-label={`Hapus ${f.name}`}
                    onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="row-wrap">
          <button type="button" className="btn outline" onClick={onBack}>Batal</button>
          <button type="submit" className="btn primary" disabled={busy || quotaFull || Boolean(duplicateService)}>
            Kirim Pengajuan
          </button>
        </div>
      </form>

      {confirmOpen && (
        <ConfirmModal
          title="Kirim pengajuan?"
          message="Pastikan data sudah benar. Prioritas tiket akan ditentukan otomatis oleh sistem."
          confirmLabel="Kirim"
          cancelLabel="Periksa lagi"
          busy={busy}
          onConfirm={handleConfirmSubmit}
          onCancel={() => setConfirmOpen(false)}
        />
      )}

      {created && (
        <SuccessModal
          title="Pengajuan Berhasil!"
          message="Pengajuan Anda berhasil dikirim, berikut detail pengajuan Anda:"
          actionLabel="Lihat detail tiket"
          onAction={() => onCreated?.(created)}
        >
          <div className="muted">Nomor Tiket</div>
          <div className="big-number" style={{ margin: "6px 0 12px" }}>{created.ticket_number}</div>
          <dl className="detail-kv">
            <dt>Jenis Layanan</dt><dd>{created.serviceName}</dd>
            <dt>Status</dt><dd><Badge tone={statusTone(created.status)}>{STATUS_LABELS[created.status] || created.status}</Badge></dd>
            <dt>Prioritas</dt><dd><Badge tone={priorityTone(created.current_priority)}>Prioritas {PRIORITY_LABELS[created.current_priority] || created.current_priority}</Badge></dd>
          </dl>
        </SuccessModal>
      )}
    </div>
  );
}
