from __future__ import annotations

from datetime import date, datetime, timedelta
from io import BytesIO
from urllib.parse import urlencode

from flask import send_file, request, session
from flask_login import current_user, login_required
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.pdfgen import canvas

from app.models.reports_model import (
    build_monthly_trends,
    compute_report_stats,
    enrich_logs_with_status,
    get_activity_logs,
    get_ai_insights,
    get_daily_goal,
)

GREEN = colors.HexColor("#00c896")
DARK = colors.HexColor("#1a1f2e")
RED = colors.HexColor("#ef4444")
YELLOW = colors.HexColor("#f59e0b")
BLUE = colors.HexColor("#3b82f6")
LIGHT = colors.HexColor("#f8fafc")
GRAY = colors.HexColor("#94a3b8")

ALLOWED_RANGES = {7, 30, 90}


class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(self._pageNumber, total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_num: int, total_pages: int):
        self.saveState()
        self.setStrokeColor(GREEN)
        self.setLineWidth(1)
        self.line(20 * mm, 16 * mm, A4[0] - 20 * mm, 16 * mm)
        self.setFillColor(GRAY)
        self.setFont("Helvetica", 9)
        self.drawString(20 * mm, 10 * mm, "EcoTrack · Empowering Sustainability")
        self.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {page_num} of {total_pages}")
        self.restoreState()


def _safe_int(value: str | None, default: int) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default


def _resolve_date_range() -> tuple[date, date]:
    today = date.today()
    from_raw = (request.args.get("from") or "").strip()
    to_raw = (request.args.get("to") or "").strip()

    if from_raw and to_raw:
        try:
            start_date = datetime.strptime(from_raw, "%Y-%m-%d").date()
            end_date = datetime.strptime(to_raw, "%Y-%m-%d").date()
            if start_date > end_date:
                start_date, end_date = end_date, start_date
            return start_date, end_date
        except ValueError:
            pass

    selected_range = _safe_int(request.args.get("range"), 30)
    if selected_range not in ALLOWED_RANGES:
        selected_range = 30

    end_date = today
    start_date = today - timedelta(days=selected_range - 1)
    return start_date, end_date


def _fmt_date(value: date | datetime) -> str:
    value_date = value.date() if isinstance(value, datetime) else value
    return value_date.strftime("%b %d, %Y")


def _coerce_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today()


def _status_title(status: str) -> str:
    return {"over": "Over", "near": "Near", "under": "Under"}.get(status, "Under")


def _risk_color(risk_color: str):
    return {"green": GREEN, "yellow": YELLOW, "red": RED}.get(risk_color, GREEN)


def _draw_cover_header(c: canvas.Canvas, _doc):
    c.saveState()
    page_width, page_height = A4
    c.setFillColor(GREEN)
    c.rect(0, page_height - 42 * mm, page_width, 42 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 22)
    title = "EcoTrack - Carbon Footprint Report"
    c.drawCentredString(page_width / 2, page_height - 25 * mm, title)
    c.restoreState()


@login_required
def export_pdf():
    user_id = int(current_user.id)
    start_date, end_date = _resolve_date_range()

    logs = get_activity_logs(user_id, start_date, end_date)
    daily_limit = get_daily_goal(user_id)
    insights = get_ai_insights(user_id, limit=8)
    stats = compute_report_stats(logs, daily_limit, start_date, end_date)
    enriched_logs = enrich_logs_with_status(logs, daily_limit)
    monthly_trends = build_monthly_trends(logs, daily_limit)

    username = (
        session.get("username")
        or session.get("user_name")
        or getattr(current_user, "username", None)
        or getattr(current_user, "name", None)
        or "user"
    )
    full_name = (
        getattr(current_user, "display_name", None)
        or getattr(current_user, "name", None)
        or username
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=48 * mm,
        bottomMargin=22 * mm,
    )

    styles = getSampleStyleSheet()
    body_style = ParagraphStyle(
        "EcoBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        textColor=DARK,
        leading=14,
    )
    heading_style = ParagraphStyle(
        "EcoHeading",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=14,
        textColor=GREEN,
        spaceAfter=8,
    )
    sub_style = ParagraphStyle(
        "EcoSub",
        parent=body_style,
        textColor=GRAY,
        fontSize=9,
    )

    story = []
    today = date.today()

    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(f"Generated for: <b>{full_name}</b>", body_style))
    story.append(Paragraph(f"Date Range: <b>{_fmt_date(start_date)} to {_fmt_date(end_date)}</b>", body_style))
    story.append(Paragraph(f"Generated on: <b>{_fmt_date(today)}</b>", body_style))
    story.append(Spacer(1, 8 * mm))

    risk_bg = _risk_color(stats["risk_color"])
    risk_table = Table([[f"RISK LEVEL: {stats['risk_badge']}" ]], colWidths=[doc.width])
    risk_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), risk_bg),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(risk_table)
    story.append(Spacer(1, 8 * mm))

    peak_day = stats["peak_day"]
    best_day = stats["best_day"]
    summary_data = [
        ["Metric", "Value"],
        ["Total CO2", f"{stats['total_co2']:.2f} kg"],
        ["Daily Average", f"{stats['daily_avg']:.2f} kg"],
        ["Peak Day", f"{_fmt_date(peak_day['date'])} · {peak_day['co2']:.2f} kg"],
        ["Best Day", f"{_fmt_date(best_day['date'])} · {best_day['co2']:.2f} kg"],
        ["Days on Target", f"{stats['days_on_target']} / {stats['total_days']}"],
        ["Daily Goal", f"<= {daily_limit:.2f} kg"],
    ]
    summary_table = Table(summary_data, colWidths=[doc.width * 0.36, doc.width * 0.64])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREEN),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 8 * mm))

    breakdown_data = [["Source", "CO2 (kg)", "% of Total"]]
    for category in ("transport", "electricity", "food", "other"):
        values = stats["breakdown"][category]
        breakdown_data.append([category.capitalize(), f"{values['kg']:.2f}", f"{values['pct']:.2f}%"])

    breakdown_table = Table(breakdown_data, colWidths=[doc.width * 0.4, doc.width * 0.3, doc.width * 0.3])
    breakdown_style = [
        ("BACKGROUND", (0, 0), (-1, 0), GREEN),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
    ]
    row_colors = [GREEN, BLUE, YELLOW, RED]
    for idx, color in enumerate(row_colors, start=1):
        breakdown_style.append(("TEXTCOLOR", (0, idx), (0, idx), color))
        breakdown_style.append(("FONTNAME", (0, idx), (0, idx), "Helvetica-Bold"))
    breakdown_table.setStyle(TableStyle(breakdown_style))
    story.append(breakdown_table)

    story.append(PageBreak())
    story.append(Paragraph("Activity Log Detail", heading_style))
    story.append(Paragraph(f"Range: {_fmt_date(start_date)} to {_fmt_date(end_date)}", sub_style))
    story.append(Spacer(1, 4 * mm))

    detail_headers = ["Date", "Category", "Activity", "Amount", "Unit", "CO2 (kg)", "Threshold", "Status"]
    detail_rows = [detail_headers]
    for row in enriched_logs:
        log_dt = row.get("logged_at")
        date_label = _fmt_date(_coerce_date(log_dt))
        detail_rows.append(
            [
                date_label,
                str((row.get("category") or "other")).capitalize(),
                str(row.get("activity_name") or "-"),
                f"{float(row.get('amount') or 0):.2f}",
                str(row.get("unit") or "-"),
                f"{float(row.get('co2_kg') or 0):.2f}",
                f"{daily_limit:.2f}",
                _status_title(str(row.get("status") or "under")),
            ]
        )

    detail_table = Table(
        detail_rows,
        repeatRows=1,
        colWidths=[25 * mm, 20 * mm, 38 * mm, 16 * mm, 14 * mm, 18 * mm, 20 * mm, 16 * mm],
    )
    detail_style = [
        ("BACKGROUND", (0, 0), (-1, 0), DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-2, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]

    for row_idx in range(1, len(detail_rows)):
        status_value = str(detail_rows[row_idx][-1]).lower()
        if status_value == "over":
            detail_style += [
                ("BACKGROUND", (-1, row_idx), (-1, row_idx), colors.HexColor("#fef2f2")),
                ("TEXTCOLOR", (-1, row_idx), (-1, row_idx), RED),
                ("FONTNAME", (-1, row_idx), (-1, row_idx), "Helvetica-Bold"),
            ]
        elif status_value == "near":
            detail_style += [
                ("BACKGROUND", (-1, row_idx), (-1, row_idx), colors.HexColor("#fefce8")),
                ("TEXTCOLOR", (-1, row_idx), (-1, row_idx), YELLOW),
                ("FONTNAME", (-1, row_idx), (-1, row_idx), "Helvetica-Bold"),
            ]
        else:
            detail_style += [
                ("BACKGROUND", (-1, row_idx), (-1, row_idx), colors.HexColor("#f0fdf4")),
                ("TEXTCOLOR", (-1, row_idx), (-1, row_idx), GREEN),
                ("FONTNAME", (-1, row_idx), (-1, row_idx), "Helvetica-Bold"),
            ]

    detail_table.setStyle(TableStyle(detail_style))
    story.append(detail_table)

    story.append(PageBreak())
    story.append(Paragraph("Monthly Trends", heading_style))

    monthly_data = [["Month", "Total CO2", "Avg/Day", "Days Logged"]]
    if monthly_trends:
        for row in monthly_trends:
            monthly_data.append(
                [
                    row["month"],
                    f"{float(row['total_co2']):.2f}",
                    f"{float(row['avg_day']):.2f}",
                    str(row["days_logged"]),
                ]
            )
    else:
        monthly_data.append(["No data", "0.00", "0.00", "0"])

    monthly_table = Table(monthly_data, colWidths=[doc.width * 0.34, doc.width * 0.22, doc.width * 0.22, doc.width * 0.22])
    monthly_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    story.append(monthly_table)
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph("AI Insights", heading_style))
    if insights:
        bullet_style = ParagraphStyle(
            "BulletBody",
            parent=body_style,
            leftIndent=12,
            bulletIndent=2,
            spaceAfter=5,
        )
        for insight in insights:
            insight_type = str(insight.get("insight_type") or "general").upper()
            created_at = insight.get("created_at")
            when = _fmt_date(created_at) if isinstance(created_at, (date, datetime)) else "-"
            text = f"<font color='#94a3b8'>[{insight_type}]</font> {insight.get('message', '')} <font color='#94a3b8'>({when})</font>"
            story.append(Paragraph(text, bullet_style, bulletText="•"))
    else:
        story.append(Paragraph("No insights yet.", sub_style))

    doc.build(
        story,
        onFirstPage=_draw_cover_header,
        onLaterPages=lambda c, d: None,
        canvasmaker=NumberedCanvas,
    )

    buffer.seek(0)
    safe_username = "".join(ch for ch in str(username) if ch.isalnum() or ch in ("-", "_")) or "user"
    filename = f"EcoTrack_Report_{safe_username}_{date.today().strftime('%Y-%m-%d')}.pdf"
    return send_file(buffer, mimetype="application/pdf", as_attachment=True, download_name=filename)
