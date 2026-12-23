"""Hitung statistik sekali dengan aturan yang sama untuk JSON, PDF dan Excel."""

from datetime import date, datetime, time, timedelta
from io import BytesIO

from flask import request, send_file

from ..core.db import WIB, get_db
from ..core.errors import invalid


def period(column):
    clauses = []
    args = []
    start = request.args.get("from")
    end = request.args.get("to")
    try:
        for value, operator in ((start, ">="), (end, "<")):
            if value is None:
                continue
            day = date.fromisoformat(value)
            if day.isoformat() != value:
                invalid("Gunakan tanggal YYYY-MM-DD.")
            if operator == "<":
                day += timedelta(days=1)
            clauses.append(f"julianday({column}) {operator} julianday(?)")
            args.append(datetime.combine(day, time.min, WIB).isoformat())
    except (ValueError, OverflowError):
        invalid("Periksa rentang tanggal.")
    if start and end and start > end:
        invalid("Urutan tanggal salah.")
    return clauses, args


def statistics():
    clauses, args = period("t.created_at")
    where = " AND ".join(clauses) or "1"
    rows = get_db().execute(
        f"""
        SELECT t.status,t.current_priority,s.spm_minutes,
        (julianday(t.started_at)-julianday(t.created_at))*1440 AS wait,
        (julianday(t.completed_at)-julianday(t.created_at))*1440 AS elapsed,
        sum((julianday(a.ended_at)-julianday(a.started_at))*1440) AS work
        FROM tickets t JOIN services s ON t.service_id=s.service_id
        LEFT JOIN assignments a ON a.ticket_id=t.ticket_id
        WHERE {where} GROUP BY t.ticket_id""",
        args,
    )
    counts = dict.fromkeys(
        (
            "WAITING",
            "AI_PROCESSING",
            "AI_RESPONDED",
            "ESCALATED",
            "HUMAN_PROCESSING",
            "COMPLETED",
            "CANCELLED",
        ),
        0,
    )
    levels = dict.fromkeys(("HIGH", "MEDIUM", "LOW"), 0)
    waits, elapsed, work = [], [], []
    met = 0
    for row in rows:
        counts[row["status"]] += 1
        levels[row["current_priority"]] += 1
        if row["wait"] is not None:
            waits.append(row["wait"])
        if row["status"] == "COMPLETED":
            if row["elapsed"] is not None:
                elapsed.append(row["elapsed"])
            if row["work"] is not None:
                duration = round(row["work"], 5)
                work.append(duration)
                met += int(duration <= row["spm_minutes"])

    def average(samples):
        return round(sum(samples) / len(samples), 2) if samples else None

    total = sum(counts.values())
    return {
        "from": request.args.get("from"),
        "to": request.args.get("to"),
        "timezone": "Asia/Jakarta",
        "total": total,
        "active": total - counts["COMPLETED"] - counts["CANCELLED"],
        "by_status": counts,
        "by_priority": levels,
        "avg_wait_minutes": average(waits),
        "avg_work_minutes": average(work),
        "avg_close_minutes": average(elapsed),
        "spm_met": met,
        "spm_exceeded": len(work) - met,
        "spm_unknown": counts["COMPLETED"] - len(work),
    }


def report():
    fmt = request.args.get("format", "json")
    if fmt not in ("pdf", "xlsx", "json"):
        invalid("Format laporan tidak didukung.")
    result = statistics()
    if fmt == "json":
        return result
    rows = []
    for key, value in result.items():
        if isinstance(value, dict):
            rows.extend((f"{key}.{name}", count) for name, count in value.items())
        else:
            rows.append((key, value if value is not None else "-"))
    stream = BytesIO()
    if fmt == "xlsx":
        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        sheet.title = "Rekap QDEMIC"
        sheet.append(["Indikator", "Nilai"])
        for row in rows:
            sheet.append(row)
        sheet.column_dimensions["A"].width = 38
        sheet.column_dimensions["B"].width = 22
        sheet.freeze_panes = "A2"
        book.save(stream)
    else:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen.canvas import Canvas

        pdf = Canvas(stream, pagesize=A4)
        pdf.setTitle("Rekap layanan QDEMIC")
        pdf.setFillColorRGB(0.05, 0.2, 0.32)
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawString(48, 786, "QDEMIC   /   Rekap layanan")
        pdf.setFont("Helvetica", 10)
        pdf.drawString(
            48,
            760,
            "Tanggal pengajuan dalam WIB. Tanda - menunjukkan batas atau nilai yang belum tersedia.",
        )
        for i, (key, value) in enumerate(rows):
            y = 726 - 25 * i
            if i % 2 == 0:
                pdf.setFillColorRGB(0.93, 0.96, 0.97)
                pdf.rect(44, y - 7, 505, 24, fill=1, stroke=0)
            pdf.setFillColorRGB(0.05, 0.2, 0.32)
            pdf.drawString(54, y, key)
            pdf.drawRightString(538, y, str(value))
        pdf.save()
    stream.seek(0)
    return send_file(stream, as_attachment=True, download_name=f"qdemic.{fmt}")
