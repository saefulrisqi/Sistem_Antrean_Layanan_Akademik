import replies from "../service_templates/template_jawaban.json" with { type: "json" };
import requirements from "../service_templates/persyaratan_layanan.json" with { type: "json" };

const templates = new Map();
for (const item of replies) {
  const id = item.id_layanan;
  const req = requirements.find(r => r.id_layanan === id);
  if (!req || item.perlu_petugas || !/^L[MD]\d{3}$/.test(id)) continue;
  const service = (id.startsWith("LM") ? 100 : 200) + Number(id.slice(2));
  const guide = id === "LM001" ? item.respons.replace(/^[^.]+\. /, "") : item.respons;
  templates.set(service, [guide, [...req.persyaratan, ...req.dokumen].join(" ")]);
}

const answers = new Map();
const fail = status => new Response(null, { status });

export default {
  async fetch(request, env) {
    if (request.method !== "POST" || new URL(request.url).pathname !== "/answer") return fail(404);
    if (!env.GEMINI_API_KEY) return fail(503);
    if (Number(request.headers.get("content-length") ?? Infinity) > 256) return fail(413);
    const data = await request.json().catch(() => null);
    if (!data || Object.keys(data).length !== 2 || !templates.has(data.service)
        || !["panduan", "persyaratan"].includes(data.intent)) return fail(400);
    // Only catalogue keys are accepted, so the cache is bounded.
    const key = data.service + ":" + data.intent;
    const cached = answers.get(key);
    if (cached && cached.expires > Date.now()) return Response.json({answer: cached.answer});
    const [guide, required] = templates.get(data.service);
    const text = [
      "Jawab dalam bahasa Indonesia secara ramah dan ringkas. Dahulukan " + data.intent + ".",
      "Pertahankan semua istilah dan syarat berikut. Jangan tambahkan fakta, angka atau kontak.",
      "Panduan: " + guide, "Persyaratan: " + required
    ].join("\n");
    try {
      const response = await fetch("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent", {
        method: "POST", redirect: "manual", signal: AbortSignal.timeout?.(25000),
        headers: {"x-goog-api-key": env.GEMINI_API_KEY.trim(), "Content-Type": "application/json"},
        body: JSON.stringify({ contents: [{ parts: [{text}] }] })
      });
      if (!response.ok) {
        const { error } = await response.json().catch(() => ({}));
        const reason = error?.details?.[0]?.reason;
        const code = /location is not supported/i.test(error?.message || "") ? "REGION" :
          ["API_KEY_INVALID","API_KEY_SERVICE_BLOCKED","API_KEY_IP_ADDRESS_BLOCKED"].includes(reason) ? reason : "UPSTREAM";
        return Response.json({code, status: response.status}, {status: response.status === 429 ? 429 : 502});
      }
      const result = await response.json();
      const answer = result.candidates?.[0]?.content?.parts?.filter(p => !p.thought).map(p => p.text).join("").trim();
      if (!answer || answer.length > 10000) return Response.json({code: "EMPTY"}, {status: 502});
      answers.set(key, {answer, expires: Date.now() + 3600000});
      return Response.json({answer}, {headers: {"Cache-Control":"no-store"}});
    } catch (err) {
      return Response.json({code: err.name}, {status:502});
    }
  }
};
