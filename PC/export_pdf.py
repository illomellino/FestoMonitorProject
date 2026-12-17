from datetime import datetime
import os
import sys
import subprocess
import numpy as np
from PyQt6.QtWidgets import QMessageBox, QFileDialog

REPORTLAB_AVAILABLE = False
REPORTLAB_IMPORT_ERROR = None

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    )
    from reportlab.lib.units import mm
    from reportlab.graphics.shapes import Drawing, Group, Line, PolyLine, String
    REPORTLAB_AVAILABLE = True
except ImportError as exc:
    REPORTLAB_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"


def _fmt_ts(ts):
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%d/%m/%Y %H:%M:%S")
    except Exception:
        return str(ts)


def _nice_step(span, target=6):
    """Passo arrotondato per le tacche degli assi del grafico."""
    if span <= 0:
        return 1.0
    raw = span / target
    mag = 10.0 ** np.floor(np.log10(raw))
    for m in (1.0, 2.0, 2.5, 5.0, 10.0):
        step = m * mag
        if step >= raw:
            return float(step)
    return float(10.0 * mag)


def _axis_format(step):
    """Formato delle tacche, senza etichette duplicate."""
    if step < 0.01:
        return '%.3f'
    if step < 0.1:
        return '%.2f'
    if step < 1:
        return '%.1f'
    return '%.0f'


def _make_combined_chart(t, p, f, time_origin):
    """Un solo grafico: Pressione (asse sinistro) e Portata (asse destro) sovrapposte."""
    t = np.asarray(t, dtype=float)
    p = np.asarray(p, dtype=float)
    f = np.asarray(f, dtype=float)
    if len(t) < 2:
        return None

    # Limita i punti disegnati: un'ora a 10 Hz sarebbero 36.000 punti
    if len(t) > 600:
        idx = np.linspace(0, len(t) - 1, 600).astype(int)
        t, p, f = t[idx], p[idx], f[idx]

    valid = f >= 0
    if not np.any(valid):
        return None

    x = (t - t[0]) / 60.0
    x_lo, x_hi = float(x.min()), float(x.max())
    x_pad = max((x_hi - x_lo) * 0.02, 0.005)
    x_min, x_max = max(0.0, x_lo - x_pad), x_hi + x_pad

    p_lo, p_hi = float(p.min()), float(p.max())
    p_pad = max((p_hi - p_lo) * 0.08, 0.001)
    p_min, p_max = p_lo - p_pad, p_hi + p_pad

    fv = f[valid]
    f_lo, f_hi = float(fv.min()), float(fv.max())
    f_pad = max((f_hi - f_lo) * 0.08, 0.1)
    f_min, f_max = f_lo - f_pad, f_hi + f_pad

    W, H = 174 * mm, 105 * mm
    left, right, top, bottom = 26 * mm, 26 * mm, 14 * mm, 20 * mm
    pw, ph = W - left - right, H - top - bottom
    x0, y0 = left, bottom

    def axis_title(text, x, y, color, clockwise=False):
        """Titolo di asse ruotato, con unità di misura."""
        g = Group()
        g.add(String(0, 0, text, fontName='Helvetica-Bold', fontSize=9,
                     fillColor=color, textAnchor='middle'))
        a = -90 if clockwise else 90
        rad = np.deg2rad(a)
        cos_a, sin_a = float(np.cos(rad)), float(np.sin(rad))
        g.transform = (cos_a, sin_a, -sin_a, cos_a, x, y)
        return g

    def sx(v):
        return x0 + (v - x_min) / (x_max - x_min) * pw

    def sy(v, lo, hi):
        return y0 + (v - lo) / (hi - lo) * ph

    def fmt_time(v):
        try:
            return datetime.fromtimestamp(time_origin + v * 60.0).strftime("%H:%M:%S")
        except Exception:
            return f"{v:.2f}"

    d = Drawing(W, H)
    grid = colors.HexColor('#d9d9d9')
    blue = colors.HexColor('#1a56db')
    green = colors.HexColor('#15803d')

    # Griglia + orari sull'asse X
    x_step = _nice_step(x_max - x_min)
    v = np.ceil(x_min / x_step) * x_step
    while v <= x_max + 1e-9:
        gx = sx(v)
        d.add(Line(gx, y0, gx, y0 + ph, strokeColor=grid, strokeWidth=0.4))
        d.add(String(gx, y0 - 5 * mm, fmt_time(v), fontName='Helvetica',
                     fontSize=8, textAnchor='middle'))
        v += x_step

    # Griglia + tacche asse sinistro (pressione)
    p_step = _nice_step(p_max - p_min)
    v = np.ceil(p_min / p_step) * p_step
    while v <= p_max + 1e-9:
        gy = sy(v, p_min, p_max)
        d.add(Line(x0, gy, x0 + pw, gy, strokeColor=grid, strokeWidth=0.4))
        d.add(String(x0 - 3 * mm, gy, _axis_format(p_step) % v,
                     fontName='Helvetica', fontSize=8, textAnchor='end'))
        v += p_step

    # Tacche asse destro (portata)
    f_step = _nice_step(f_max - f_min)
    v = np.ceil(f_min / f_step) * f_step
    while v <= f_max + 1e-9:
        gy = sy(v, f_min, f_max)
        d.add(Line(x0 + pw, gy, x0 + pw + 1.5 * mm, gy,
                   strokeColor=colors.black, strokeWidth=0.5))
        d.add(String(x0 + pw + 3 * mm, gy, _axis_format(f_step) % v,
                     fontName='Helvetica', fontSize=8, textAnchor='start'))
        v += f_step

    # Assi
    d.add(Line(x0, y0, x0 + pw, y0, strokeColor=colors.black, strokeWidth=0.6))
    d.add(Line(x0, y0, x0, y0 + ph, strokeColor=colors.black, strokeWidth=0.6))
    d.add(Line(x0 + pw, y0, x0 + pw, y0 + ph, strokeColor=colors.black, strokeWidth=0.6))

    # Titoli degli assi con unità di misura (come nell'app)
    d.add(axis_title("Pressione (bar)", 7 * mm, y0 + ph / 2, blue))
    d.add(axis_title("Portata (Nl/min)", W - 7 * mm, y0 + ph / 2, green,
                     clockwise=True))
    d.add(String(W / 2, 3 * mm, "Data / Ora", fontName='Helvetica-Bold',
                 fontSize=9, fillColor=colors.black, textAnchor='middle'))

    # Curve sovrapposte
    d.add(PolyLine(
        points=[(sx(x[i]), sy(p[i], p_min, p_max)) for i in range(len(x))],
        strokeColor=blue, strokeWidth=1.5, fillColor=None
    ))
    d.add(PolyLine(
        points=[(sx(x[i]), sy(f[i], f_min, f_max)) for i in range(len(x)) if valid[i]],
        strokeColor=green, strokeWidth=1.5, fillColor=None
    ))

    # Legenda
    ly = y0 + ph - 4 * mm
    lx = x0 + 3 * mm
    d.add(Line(lx, ly, lx + 7 * mm, ly, strokeColor=blue, strokeWidth=1.5))
    d.add(String(lx + 8.5 * mm, ly - 1 * mm, "Pressione (bar)",
                 fontName='Helvetica', fontSize=8, fillColor=blue))
    lx2 = lx + 55 * mm
    d.add(Line(lx2, ly, lx2 + 7 * mm, ly, strokeColor=green, strokeWidth=1.5))
    d.add(String(lx2 + 8.5 * mm, ly - 1 * mm, "Portata (Nl/min)",
                 fontName='Helvetica', fontSize=8, fillColor=green))
    return d


def _open_pdf(path: str):
    """Apre il PDF con l'applicazione predefinita del sistema (compatibile ovunque)."""
    try:
        if sys.platform == "win32":
            os.startfile(path)          # Windows
        elif sys.platform == "darwin":
            subprocess.run(["open", path], check=False)   # macOS
        else:
            subprocess.run(["xdg-open", path], check=False)  # Linux
    except Exception:
        # Non bloccare l'app se non riesce ad aprire
        pass


def generate_pdf_report(parent_widget, press_data, time_data, flow_data,
                        temp_data=None, cursor_range=None,
                        machine_model="", machine_serial=""):
    """
    Report PDF.
    Se cursor_range=(t_lo, t_hi) è fornito, filtra solo quell'intervallo.
    temp_data: temperatura aria compressa (°C), opzionale.
    machine_model / machine_serial: dati macchina inseriti dall'operatore.
    """
    if not REPORTLAB_AVAILABLE:
        dettaglio = REPORTLAB_IMPORT_ERROR or "Errore di importazione non disponibile."
        QMessageBox.warning(
            parent_widget,
            "Errore caricamento ReportLab",
            "Impossibile caricare ReportLab nell'applicazione.\n\n"
            f"Dettaglio tecnico: {dettaglio}\n\n"
            "Se il problema si verifica nell'EXE, ricompila l'app e controlla "
            "il messaggio tecnico."
        )
        return
    if len(press_data) < 5:
        QMessageBox.warning(parent_widget, "Dati insufficienti", "Servono più campioni.")
        return

    p = np.array(press_data)
    t = np.array(time_data)
    f = np.array(flow_data)
    temp = np.array(temp_data) if temp_data is not None else None

    interval_note = "Registrazione completa"
    if cursor_range is not None:
        t_lo, t_hi = cursor_range
        mask = (t >= t_lo) & (t <= t_hi)
        if np.sum(mask) < 5:
            QMessageBox.warning(
                parent_widget, "Intervallo insufficiente",
                "L'intervallo tra i cursori contiene meno di 5 campioni."
            )
            return
        p = p[mask]
        t = t[mask]
        f = f[mask]
        if temp is not None:
            temp = temp[mask]
        interval_note = "Solo intervallo cursori C1–C2"

    path, _ = QFileDialog.getSaveFileName(
        parent_widget, "Salva Report PDF",
        f"report_air_{datetime.now():%Y%m%d_%H%M%S}.pdf",
        "PDF (*.pdf)"
    )
    if not path:
        return

    try:
        duration = float(t[-1] - t[0]) if len(t) > 1 else 0.0

        total_nl = 0.0
        for i in range(1, len(t)):
            if f[i] >= 0:
                dt_min = (t[i] - t[i - 1]) / 60.0
                if 0 < dt_min < 10:
                    total_nl += f[i] * dt_min

        valid_f = f[f >= 0]
        if len(valid_f) == 0:
            valid_f = f

        # --- Temperatura media per l'header (sempre definita) ---
        temp_string = "N/A"
        if temp is not None and len(temp) > 0:
            t_valid = temp[temp > -126.5]
            if len(t_valid) > 0:
                temp_string = f"{np.mean(t_valid):.2f} °C"

        doc = SimpleDocTemplate(
            path, pagesize=A4,
            rightMargin=18 * mm, leftMargin=18 * mm,
            topMargin=15 * mm, bottomMargin=15 * mm
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'Title', parent=styles['Heading1'],
            fontSize=16, spaceAfter=8, textColor=colors.black
        )
        h2 = ParagraphStyle(
            'H2', parent=styles['Heading2'],
            fontSize=12, spaceBefore=10, spaceAfter=4, textColor=colors.black
        )
        note_style = ParagraphStyle(
            'Note', parent=styles['Normal'],
            fontSize=9, textColor=colors.black, spaceAfter=6
        )

        elements = [
            Paragraph("AirFlowTrace | Pneumatic Data Logger | Report", title_style),
            Paragraph(
                "Valori già normalizzati dallo strumento secondo DIN 1343 "
                "(Pn = 1,01325 bar · Tn = 0 °C).",
                note_style
            ),
        ]

        header = [
            ["Logger", "AirFlowTrace (ESP32 + ADS1115 + DS18B20)"],
            ["Modello macchina", str(machine_model).strip() or "N/A"],
            ["Matricola macchina", str(machine_serial).strip() or "N/A"],
            ["Unità di misura", "Nl/min (DIN 1343) | °C"],
            ["Ambito report", interval_note],
            ["Inizio", _fmt_ts(t[0])],
            ["Fine", _fmt_ts(t[-1])],
            ["Durata", f"{duration:.1f} s"],
            ["Temperatura Media", temp_string],
            ["Campioni", str(len(p))],
            ["Consumo totale", f"{total_nl:.2f} Nl"],
            ["Report generato", datetime.now().strftime("%d/%m/%Y %H:%M:%S")],
        ]
        ht = Table(header, colWidths=[50 * mm, 124 * mm])
        ht.setStyle(TableStyle([
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('LINEBELOW', (0, 0), (-1, -2), 0.3, colors.grey),
        ]))
        elements.append(ht)
        elements.append(Spacer(1, 14))

        table_style = TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.black),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ])

        elements.append(Paragraph("Statistiche Pressione", h2))
        stats_p = [
            ["Grandezza", "Minimo", "Massimo", "Media"],
            [
                "Pressione (bar)",
                f"{np.min(p):.4f}",
                f"{np.max(p):.4f}",
                f"{np.mean(p):.4f}",
            ],
        ]
        st_p = Table(stats_p, colWidths=[50 * mm, 40 * mm, 40 * mm, 44 * mm])
        st_p.setStyle(table_style)
        elements.append(st_p)
        elements.append(Spacer(1, 12))

        elements.append(Paragraph("Statistiche Portata", h2))
        stats_f = [
            ["Grandezza", "Minimo", "Massimo", "Media"],
            [
                "Portata (Nl/min)",
                f"{np.min(valid_f):.2f}",
                f"{np.max(valid_f):.2f}",
                f"{np.mean(valid_f):.2f}",
            ],
        ]
        st_f = Table(stats_f, colWidths=[50 * mm, 40 * mm, 40 * mm, 44 * mm])
        st_f.setStyle(table_style)
        elements.append(st_f)
        elements.append(Spacer(1, 12))

        # --- Temperatura aria compressa ---
        elements.append(Paragraph("Statistiche Temperatura", h2))
        if temp is not None and len(temp) > 0:
            t_valid = temp[temp > -126.5]
            if len(t_valid) > 0:
                stats_t = [
                    ["Grandezza", "Minimo", "Massimo", "Media"],
                    [
                        "Temperatura (°C)",
                        f"{np.min(t_valid):.2f}",
                        f"{np.max(t_valid):.2f}",
                        f"{np.mean(t_valid):.2f}",
                    ],
                ]
                st_t = Table(stats_t, colWidths=[50 * mm, 40 * mm, 40 * mm, 44 * mm])
                st_t.setStyle(table_style)
                elements.append(st_t)
                elements.append(Spacer(1, 8))
            else:
                elements.append(Paragraph(
                    "Nessun dato temperatura valido (sonda DS18B20 non collegata o fault).",
                    note_style
                ))
        else:
            elements.append(Paragraph(
                "Dati temperatura non presenti in questa registrazione.",
                note_style
            ))

        # --- Grafico unico: Pressione e Portata sovrapposte ---
        # Pagina dedicata: l'impaginazione resta pulita.
        # Se i cursori sono attivi, t/p/f sono già limitati a C1–C2.
        elements.append(PageBreak())
        elements.append(Paragraph("Grafico della registrazione", h2))
        chart = _make_combined_chart(t, p, f, float(t[0]))
        if chart is not None:
            elements.append(chart)
            elements.append(Paragraph(
                "Asse sinistro: Pressione (bar) — Asse destro: Portata (Nl/min)",
                note_style
            ))

        doc.build(elements)

        # --- Anteprima automatica ---
        _open_pdf(path)

        QMessageBox.information(
            parent_widget, "Report PDF",
            f"Salvato correttamente in:\n{path}\n\n"
                    )
    except Exception as e:
        QMessageBox.critical(parent_widget, "Errore PDF", str(e))