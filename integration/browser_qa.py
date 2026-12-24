"""QA Chrome pada server loopback. Semua akun dan berkas menggunakan data latihan."""
import json
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from collections import Counter

os.environ.update(AI_MODE="demo", AI_PROVIDER="demo", GEMINI_API_KEY="", ROUTER_API_KEY="",
                  AI_API_KEY="", QDEMIC_GEMINI="0", QDEMIC_9ROUTER="0")
from playwright.sync_api import sync_playwright, expect
from flask import request
from werkzeug.serving import make_server
from portal import make_app, tick, WIB

OUT = Path(__file__).parent / "docs" / "bukti"
OUT.mkdir(exist_ok=True)
logging.getLogger("werkzeug").setLevel(logging.ERROR)
password = secrets.token_urlsafe(16)
calls, issues, failures = Counter(), [], []
shots, visited = [], []
expect.set_options(timeout=6500)


def button(page, label):
    return page.get_by_role("button", name=label, exact=True).first


def see(page, value):
    expect(page.get_by_text(value, exact=False).first).to_be_visible()


def shot(page, name):
    page.wait_for_timeout(230)
    page.screenshot(path=OUT / (name + ".png"), full_page=True, animations="disabled")
    shots.append(name)
    print("OK", name, flush=True)


def action(page, button_or_name, end, method="POST", status=200):
    button_obj = button(page, button_or_name) if isinstance(button_or_name, str) else button_or_name
    with page.expect_response(lambda r: urlsplit(r.url).path.endswith(end) and r.request.method == method) as res:
        button_obj.click()
    r = res.value
    assert r.status == status, (end, r.status, r.text()[:280])
    if status != 204:
        return r.json()


def goto(page, route):
    page.goto(base + "/#" + route)
    page.wait_for_timeout(300)
    visited.append(route.split("/")[0])


def capture(response):
    url = urlsplit(response.url)
    if not url.path.startswith("/api/"):
        return
    key = f"{response.request.method} {url.path} {response.status}"
    calls[key] += 1
    if response.status >= 400 and (url.path, response.status) not in [
        ("/api/v1/me", 401), ("/api/v1/session", 401)
    ]:
        failures.append(key)


def login(browser, ident, bad=False):
    ctx = browser.new_context(viewport={"width": 1366, "height": 800}, locale="id-ID")
    ctx.set_default_timeout(6500)
    ctx.on("response", capture)
    ctx.on("requestfailed", lambda req: issues.append(req.failure + " " + urlsplit(req.url).path))
    page = ctx.new_page()
    page.on("pageerror", lambda e: issues.append(str(e)[:160]))
    page.on("console", lambda m: issues.append(m.text[:160]) if m.type == "error" and
            not ("401" in m.text and "resource" in m.text) else None)
    goto(page, "login")
    if bad:
        button(page, "Lupa kata sandi?").click()
        page.fill("#reset-email", "MHS001")
        page.locator("form:has(#reset-email) button[type=submit]").click()
        see(page, "Hubungi Administrator")
        button(page, "← Kembali ke login").click()
        button(page, "Masuk").click()
        see(page, "Kata sandi wajib diisi")
        page.fill("#login-id", ident)
        page.fill("#login-password", secrets.token_urlsafe(12))
        result = action(page, "Masuk", "/session", status=401)
        assert result["error"]["code"] == "INVALID_CREDENTIALS"
        shot(page, "01-login-ditolak")
        page.locator('input[type=checkbox]').check()
    page.fill("#login-id", ident)
    page.fill("#login-password", password)
    user = action(page, "Masuk", "/session")
    role = {"MHS": "STUDENT", "DSN": "LECTURER", "ADM": "ADMIN", "PTG": "OFFICER"}[ident[:3]]
    assert user["role_code"] == role
    page.wait_for_selector("aside")
    cookie = next(c for c in ctx.cookies() if c["name"] == "qdemic_session")
    assert cookie["httpOnly"] and (cookie["expires"] > 0) == bad
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(700)
    page.reload()
    page.wait_for_selector("aside")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(350)
    assert ctx.request.get(base + "/api/v1/me").json()["login_id"] == ident
    return page


def submit(p, sid, desc, attachment=False):
    goto(p, "pengajuan")
    category = scalar("select c.name from categories c join services s using(category_id) where service_id=?", sid)
    p.select_option("#sub-cat", label=category)
    p.select_option("#sub-svc", str(sid))
    p.fill("#sub-desc", desc)
    if attachment:
        p.fill("#schema-nim", "abc")
        button(p, "Kirim Pengajuan").click()
        see(p, "Format NIM tidak sesuai")
        p.set_input_files("#sub-file", str(Path(__file__).parent / "site/qdemic-icon.png"))
    for field in json.loads(scalar("select form_schema from services where service_id=?", sid)):
        if field["type"] != "file":
            value = "5" if field["type"] == "integer" else (
                "231001" if field["key"] in ("nim", "nidn") else "Dokumen latihan akademik")
            p.fill("#schema-" + field["key"], value)
    button(p, "Kirim Pengajuan").click()
    item = action(p, "Kirim", "/tickets", status=201)
    tid = item["ticket_id"]
    assert scalar("select description from tickets where ticket_id=?", tid) == desc
    assert item["status"] == "WAITING"
    button(p, "Lihat detail tiket").click()
    button(p, "Edit pengajuan").wait_for()
    return tid


def now_open():
    d = datetime.now(WIB)
    while d.isoweekday() > 5 or d.hour >= 16 or d.hour < 8:
        d = (d + timedelta(days=1)).replace(hour=9)
    return d


def sql(query, *args):
    with sqlite3.connect(home / "portal.sqlite3") as conn:
        result = conn.execute(query, args).fetchall()
    conn.close()
    return result


def scalar(query, *args):
    return sql(query, *args)[0][0]


def state(tid):
    return scalar("select status from tickets where ticket_id=?", tid)


def active(p):
    return p.request.get(base + "/api/v1/me").json()["active_count"]


def chat(p, text):
    p.fill("#chat-reply", text)
    data = action(p, p.locator("form:has(#chat-reply) button[type=submit]"), "/messages", status=201)
    assert data["body"] == text
    see(p, text)


def flow(browser):
    s = login(browser, "MHS001", bad=True)
    goto(s, "admin-pengguna")
    assert s.request.get(base + "/api/v1/admin/users").status == 403
    assert not s.get_by_text("+ Tambah Pengguna").count()
    tid = submit(s, 108, "Apa syarat konsultasi tugas akhir?", True)
    shot(s, "02-mahasiswa-menunggu")
    with s.expect_download() as download:
        s.locator('a[href*="/attachments/"]').first.click()
    assert Path(download.value.path()).read_bytes() == (Path(__file__).parent / "site/qdemic-icon.png").read_bytes()
    with s.expect_response(lambda r: r.url.endswith("/attachments") and r.request.method == "POST") as added:
        s.set_input_files("#add-att", str(Path(__file__).parent / "site/qdemic-icon.png"))
    assert added.value.status == 201 and scalar("select count(*) from attachments") == 2
    see(s, "Lampiran #2")
    before = scalar("select entry_seq from queues where ticket_id=?", tid)
    button(s, "Edit pengajuan").click()
    s.fill("#edit-desc", "Apa persyaratan konsultasi tugas akhir?")
    action(s, "Simpan", f"/tickets/{tid}", "PATCH")
    assert scalar("select entry_seq from queues where ticket_id=?", tid) > before
    d = login(browser, "DSN001")
    assert d.request.get(base + f"/api/v1/tickets/{tid}").status in (403, 404)
    assert d.request.get(base + "/api/v1/attachments/1").status in (403, 404)
    d1 = submit(d, 203, "Apa syarat konsultasi beban mengajar?")
    shot(d, "03-dosen")
    button(d, "Batalkan tiket").click()
    action(d, "Ya, batalkan", "/cancel")
    assert state(d1) == "CANCELLED" and active(d) == 0
    d2 = submit(d, 203, "Apa syarat konsultasi beban mengajar?")
    a = login(browser, "ADM001")
    goto(a, "admin-antrean")
    a.locator("tbody tr").first.get_by_text("Detail").first.click()
    button(a, "Ubah prioritas").click()
    a.locator('[role="dialog"] select').first.select_option("LOW")
    res = action(a, "Simpan", "/priority")
    assert scalar("select current_priority from tickets where ticket_id=?", res["ticket_id"]) == "LOW"
    button(a, "Lihat Visualisasi Algoritma →").click()
    a.wait_for_url("**/#admin-visualisasi")
    see(a, "Antrean aktif")
    shot(a, "04-sebelum-aging")
    button(a, "Proyeksi +180 menit").click()
    see(a, "Proyeksi tanpa pelayanan")
    shot(a, "05-aging-180")
    button(a, "Proyeksi +360 menit").click()
    shot(a, "06-aging-360")
    assert scalar("select current_priority from tickets where ticket_id=?", res["ticket_id"]) == "LOW"
    batch = tick(app, now_open())
    assert set(batch["claimed_ticket_ids"]) == {tid, d2}, batch
    assert state(tid) == state(d2) == "AI_RESPONDED" and active(s) == active(d) == 1
    for p in (s, d):
        button(p, "Masalah selesai").wait_for(timeout=10000)
        see(p, "Persyaratan layanan")
    shot(s, "07-jawaban-lokal")
    action(d, "Masalah selesai", "/resolve")
    assert active(d) == 0 and state(d2) == "COMPLETED"
    button(s, "Minta bantuan petugas").click()
    s.fill("#esc-reason", "Mohon cek berkas latihan")
    action(s, "Teruskan ke petugas", "/escalate")
    assert state(tid) == "ESCALATED" and active(s) == 1
    tick(app, now_open())
    officer = scalar("select login_id from assignments join users on user_id=officer_id where ticket_id=? and ended_at is null", tid)
    o = login(browser, officer)
    assert len(o.request.get(base + "/api/v1/agents").json()["items"]) == 7
    goto(o, "petugas-antrean")
    button(o, "Ambil").wait_for()
    shot(o, "08-penawaran")
    button(o, "Ambil").click()
    action(o, o.locator('[role="dialog"] button').filter(has_text="Ambil tiket"), "/accept")
    assert state(tid) == "HUMAN_PROCESSING"
    goto(o, f"petugas-tiket/{tid}")
    chat(o, "Apakah data ini benar?")
    s.locator("#chat-reply").wait_for(timeout=11000)
    chat(s, "Ya, sesuai dokumen.")
    see(o, "Ya, sesuai dokumen.")
    shot(o, "09-percakapan")
    button(o, "Transfer ke petugas lain").click()
    target = o.locator("#tf-officer option").nth(1)
    peer_id = int(target.get_attribute("value"))
    peer = scalar("select login_id from users where user_id=?", peer_id)
    o.select_option("#tf-officer", str(peer_id))
    o.fill("#tf-reason", "Verifikasi lanjutan")
    shot(o, "10-transfer")
    action(o, "Transfer", "/transfer")
    assert o.request.get(base + f"/api/v1/tickets/{tid}").status in (403, 404)
    assert o.request.get(base + "/api/v1/attachments/1").status in (403, 404)
    n = login(browser, peer)
    goto(n, f"petugas-tiket/{tid}")
    chat(n, "Berkas sudah saya periksa.")
    button(n, "Selesaikan tiket").click()
    n.fill("#complete-summary", "Berkas sesuai panduan.")
    action(n, "Konfirmasi Selesai", "/complete")
    assert state(tid) == "COMPLETED" and active(s) == 0
    button(s, "Berikan umpan balik").wait_for(timeout=12000)
    button(s, "Berikan umpan balik").click()
    s.fill("#rate-comment", "Terima kasih")
    action(s, "Kirim", "/rating", "PUT")
    assert scalar("select score from ratings where ticket_id=?",tid) == 5
    shot(s, "11-penilaian")
    button(s, "Buka kembali tiket").click()
    s.fill("#reopen-reason", "Memerlukan bantuan tambahan")
    action(s, "Buka kembali", "/reopen")
    assert active(s) == 1
    see(s, "Tiket dibuka kembali dan diteruskan ke petugas.")
    goto(s, "notifikasi")
    with s.expect_response(lambda r: "/notifications/" in r.url and r.request.method == "PATCH") as marked:
        s.locator(".note-card.unread").first.click()
    assert marked.value.ok and scalar("select count(*) from notifications where read_at is not null") >= 1
    admin_flow(a)
    navigation(s, d, o, a)
    quota_and_revocation(s, n, a)


def quota_and_revocation(s, n, a):
    def submit_raw(sid, form):
        token = s.request.get(base + "/api/v1/csrf").json()["csrf_token"]
        return s.request.post(base + "/api/v1/tickets", headers={"X-CSRF-Token": token},
                              data={"description":"Uji kuota", "service_id":sid, "form_data":form})
    assert active(s) == 1
    docs = {"nim":"1234", "keperluan":"Latihan"}
    assert submit_raw(102, docs).status == 201
    dup = submit_raw(102, docs)
    assert dup.status == 409 and dup.json()["error"]["code"] == "DUPLICATE_SERVICE"
    assert submit_raw(101, {"nim":"1234","semester":4,"mata_kuliah":"Latihan"}).status == 201
    assert active(s) == 3
    assert submit_raw(106, {"nim":"1234", "mata_kuliah":"Latihan","jenis_kendala":"Uji","deskripsi":"Uji"}).status == 409
    s.set_viewport_size({"width":1366,"height":800})
    goto(s, "pengajuan")
    s.select_option("#sub-cat", label="Akademik dan Perkuliahan")
    s.select_option("#sub-svc", "108")
    expect(button(s, "Kirim Pengajuan")).to_be_disabled()
    shot(s, "16-kuota")
    goto(a, "admin-petugas")
    button(a, "+ Tambah Petugas").click()
    dialog = a.get_by_role("dialog")
    for index, value in enumerate(("Petugas Uji", "PTG880", "LAIN", secrets.token_urlsafe(12))):
        dialog.locator("input").nth(index).fill(value)
    extra = action(a, "Simpan", "/users", status=201)
    assert extra["role_code"] == "OFFICER"
    uid = n.request.get(base + "/api/v1/me").json()["user_id"]
    name = scalar("select login_id from users where user_id=?", uid)
    a.locator("tbody tr").filter(has_text=name).first.get_by_text("Nonaktifkan", exact=True).click()
    action(a, a.get_by_role("dialog").get_by_text("Nonaktifkan", exact=True), "/users/" + str(uid), "PATCH")
    assert n.request.get(base + "/api/v1/me").status == 401
    n.wait_for_load_state("networkidle")
    n.reload()
    n.wait_for_selector("#login-id")
    assert scalar("select is_active from users where user_id=?", uid) == 0


def admin_flow(a):
    modal = a.get_by_role("dialog")
    goto(a, "admin-pengguna")
    button(a, "+ Tambah Pengguna").click()
    for index, value in enumerate(("Akun Latihan", "DEMO880", "DEMO", secrets.token_urlsafe(12))):
        modal.locator("input").nth(index).fill(value)
    acc = action(a, "Simpan", "/users", status=201)
    row = a.locator("tbody tr").filter(has_text="DEMO880").first
    row.get_by_text("Ubah", exact=True).click()
    modal.locator("input").first.fill("Akun Latihan Dua")
    user_url = "/users/" + str(acc["user_id"])
    action(a, "Simpan perubahan", user_url, "PATCH")
    see(a, "Akun Latihan Dua")
    row.get_by_text("Nonaktifkan", exact=True).click()
    action(a, modal.get_by_text("Nonaktifkan", exact=True), user_url, "PATCH")
    assert scalar("select is_active from users where login_id='DEMO880'") == 0
    row.get_by_text("Aktifkan", exact=True).click()
    action(a, modal.get_by_text("Aktifkan", exact=True), user_url, "PATCH")
    assert scalar("select is_active from users where login_id='DEMO880'") == 1
    shot(a, "12-pengguna")
    goto(a, "admin-agen")
    button(a, "+ Tambah Agen").click()
    modal.locator("input").first.fill("R-3")
    agent = action(a, "Simpan", "/agents", status=201)
    row = a.locator("tbody tr").filter(has_text="R-3").first
    row.get_by_text("Nonaktifkan", exact=True).click()
    action(a, modal.get_by_text("Nonaktifkan", exact=True), "/agents/" + str(agent["agent_id"]), "PATCH")
    assert scalar("select enabled from ai_agents where code='R-3'") == 0
    row.get_by_text("Aktifkan", exact=True).click()
    action(a, modal.get_by_text("Aktifkan", exact=True), "/agents/" + str(agent["agent_id"]), "PATCH")
    row.get_by_text("Detail", exact=True).click()
    with a.expect_response(lambda r: r.request.method == "PATCH" and "/admin/agents/" in r.url) as change:
        a.select_option("#agent-status-sel", "INACTIVE")
    assert change.value.ok and scalar("select enabled from ai_agents where code='R-3'") == 0
    goto(a, "admin-knowledge")
    button(a, "+ Tambah Entri").click()
    modal.locator("select").first.select_option("108")
    modal.locator("input").first.fill("Panduan uji")
    modal.locator("input").nth(1).fill("DEMO-108")
    modal.locator("textarea").first.fill("Konsultasi tugas akhir")
    modal.locator("textarea").nth(1).fill("Panduan satu")
    kb = action(a, "Simpan", "/knowledge-base", status=201)
    row = a.locator("tbody tr").filter(has_text="DEMO-108").first
    row.get_by_text("Ubah", exact=True).click()
    modal.locator("textarea").nth(1).fill("Panduan dua")
    action(a, "Simpan perubahan", "/knowledge-base/" + str(kb["kb_id"]), "PATCH")
    assert sql("select revision,is_active from knowledge_base where source_ref='DEMO-108' order by revision") == [(1,0),(2,1)]
    latest = scalar("select kb_id from knowledge_base where source_ref='DEMO-108' and revision=2")
    a.locator("tbody tr").filter(has_text="DEMO-108").get_by_text("Nonaktifkan", exact=True).click()
    action(a, modal.get_by_text("Nonaktifkan", exact=True), "/knowledge-base/" + str(latest), "PATCH")
    assert scalar("select sum(is_active) from knowledge_base where source_ref='DEMO-108'") == 0
    goto(a, "admin-pengaturan")
    button(a, "+ Tambah Kategori").click()
    modal.locator("input").first.fill("Kategori Uji")
    cat = action(a, "Simpan", "/categories", status=201)
    row = a.locator("tbody tr").filter(has_text="Kategori Uji").first
    row.get_by_text("Ubah", exact=True).click()
    modal.locator("input").first.fill("Kategori Coba")
    action(a, "Simpan", "/categories/" + str(cat["category_id"]), "PATCH")
    see(a, "Kategori Coba")
    row = a.locator("tbody tr").filter(has_text="Kategori Coba").first
    row.get_by_text("Ubah", exact=True).click()
    button(a, "+ Tambah layanan").click()
    for label, value in [("Nama layanan", "Layanan Uji"), ("Kesulitan", "SEDANG"),
                         ("Indikator keberhasilan", "Penyelesaian"), ("SPM (menit)", "10")]:
        modal.get_by_label(label, exact=True).fill(value)
    service = action(a, "Simpan layanan", "/services", status=201)
    row.get_by_text("Ubah", exact=True).click()
    button(a, "Ubah layanan").click()
    modal.get_by_label("Nama layanan").fill("Layanan Revisi")
    modal.get_by_role("checkbox", name="Aktif", exact=True).uncheck()
    action(a, "Simpan layanan", "/services/" + str(service["service_id"]), "PATCH")
    assert scalar("select is_active from services where name='Layanan Revisi'") == 0
    button(a, "Prioritas").click()
    button(a, "Operasional").click()
    button(a, "+ Tambah Hari Libur").click()
    modal.locator("input[type=date]").fill("2035-06-01")
    day = action(a, "Simpan", "/operational-hours", status=201)
    see(a, "2035-06-01")
    a.locator("tbody tr").filter(has_text="2035-06-01").get_by_text("Ubah", exact=True).click()
    modal.get_by_role("radio", name="Buka").check()
    action(a, "Simpan", "/operational-hours/" + str(day["schedule_id"]), "PATCH")
    assert scalar("select is_closed from operational_hours where specific_date='2035-06-01'") == 0
    button(a, "Sistem").click()
    button(a, "Ubah").click()
    modal.locator("input[type=number]").fill("3")
    action(a, "Simpan", "/settings", "PATCH")
    assert int(scalar("select setting_value from settings where setting_key='ai_max_concurrency'")) == 3
    goto(a, "admin-laporan")
    today = datetime.now(WIB).date().isoformat()
    for label in ("Tanggal mulai", "Tanggal akhir"):
        with a.expect_response(lambda r: "/reports?" in r.url and today in r.url) as info:
            a.get_by_label(label).fill(today)
        assert info.value.json()["total"] == scalar("select count(*) from tickets")
    for name, signature in [("PDF", b"%PDF"), ("Excel", b"PK")]:
        href = a.get_by_role("link", name=name, exact=True).first.get_attribute("href")
        assert ("from=" + today) in href and ("to=" + today) in href
        assert a.request.get(base + href).body().startswith(signature)
    shot(a, "13-laporan")
    goto(a, "admin-log")
    button(a, "Detail").click()
    see(a, "Detail aktivitas")
    shot(a, "14-log")
    button(a, "Tutup").click()


def navigation(s, d, o, a):
    for p, prefix, routes in [(s, "", "dashboard pengajuan tiket antrean riwayat notifikasi profil"),
                              (d, "", "dashboard pengajuan tiket antrean riwayat notifikasi profil"),
                              (o, "petugas-", "dashboard antrean ditangani riwayat notifikasi profil"),
                              (a, "admin-", "dashboard pengguna petugas agen antrean visualisasi knowledge laporan log pengaturan profil")]:
        for name in routes.split():
            goto(p, prefix + name)
            p.locator("h1, .page-title, .topbar").first.wait_for()
            assert not p.locator(".alert.error").count(), (name, p.locator(".alert.error").all_inner_texts())
    s.set_viewport_size({"width": 390, "height": 844})
    s.get_by_label("Buka menu navigasi").click()
    shot(s, "15-mobile")
    assert s.evaluate("document.documentElement.scrollWidth <= innerWidth")
    new_password = secrets.token_urlsafe(14)
    d.fill("#old-pw", password)
    d.fill("#new-pw", new_password)
    d.fill("#confirm-pw", new_password)
    action(d, "Simpan Kata Sandi", "/me/password", "PATCH", 204)
    d.locator(".profile-trigger").click()
    d.get_by_role("menuitem", name="Log out").click()
    action(d, "Ya", "/session", "DELETE", 204)
    d.wait_for_selector("#login-id")
    assert d.request.get(base + "/api/v1/me").status == 401


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="qdemic-qa-") as folder, sync_playwright() as pw:
        home = Path(folder)
        app = make_app(home, password)
        methods = {"GET", "POST", "PATCH", "PUT", "DELETE"}
        routes = {(method, rule.rule) for rule in app.url_map.iter_rules()
                  if rule.rule.startswith("/api/v1/") for method in methods & rule.methods}
        covered = set()
        lock = threading.Lock()

        @app.after_request
        def record_http(response):
            if request.url_rule and 200 <= response.status_code < 300:
                with lock:
                    covered.add((request.method, request.url_rule.rule))
            return response

        server = make_server("127.0.0.1", 0, app, threaded=True)
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            flow(browser)
            assert not issues and not failures, (issues, failures)
            assert not sql("pragma foreign_key_check") and scalar("pragma integrity_check") == "ok"
            assert len(routes) == 54 and not routes - covered, routes - covered
            report = dict(chrome=browser.version,
                          successful_routes=[m+" "+r for m,r in sorted(routes & covered)],
                          requests=dict(sorted(calls.items())), screenshots=shots,
                          routes=sorted(set(visited)), console_or_network=issues, unexpected_http=failures)
            (OUT / "browser.json").write_text(json.dumps(report, indent=2), encoding="utf8")
            print("OK", sum(calls.values()), "respons API", len(shots), "screenshot")
        except Exception:
            for ctx in browser.contexts:
                for p in ctx.pages:
                    if not p.is_closed():
                        print(p.url.split("#")[-1], p.locator("body").inner_text(timeout=1200)[-430:])
            print(issues, failures, flush=True)
            raise
        finally:
            browser.close()
            server.shutdown()
            thread.join()
            server.server_close()
