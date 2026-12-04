"""Exportación en memoria del SIG a CSV, XLSX y PDF ejecutivo.

No escribe archivos en disco: todo se genera con StringIO / BytesIO.
Recibe el consolidado producido por ReportesService.obtener_datos_exportacion:
    {"generado", "dias", "operativo", "tactico", "estrategico",
     "proyeccion", "detalle"}
Opcionales: "alcance_key", "incluir_detalle" y "metadatos" (ver ReportesService).
Todas las secciones son opcionales (se tratan como vacías si faltan).
"""
import csv
import io
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

AZUL = (26, 54, 124)  # azul institucional #1A367C
LOGO = Path(__file__).resolve().parents[2] / "static" / "img" / "logo.png"
COLS_DETALLE = [
    "id", "timestamp", "tipo", "estado", "monto", "comision",
    "remitente_dni", "remitente_nombre", "destinatario_dni",
    "destinatario_nombre", "banco_destino",
]
COLS_TOP = ["id_usuario", "nombre", "dni", "total_monto", "cantidad_tx", "porcentaje_acumulado"]


def _g(d, *claves, default=None):
    """Acceso anidado tolerante: _g(d, 'ccd', 'giro', 'total')."""
    for c in claves:
        if not isinstance(d, dict):
            return default
        d = d.get(c)
    return default if d is None else d


def _kpis(datos) -> list:
    """Filas (seccion, indicador, valor) del resumen de KPIs."""
    op, ta = _g(datos, "operativo", default={}), _g(datos, "tactico", default={})
    es, pr = _g(datos, "estrategico", default={}), _g(datos, "proyeccion", default={})
    filas = [
        ("Operativo", "Fecha", _g(op, "fecha", default="")),
        ("Operativo", "ICB (%)", _g(op, "icb", default=0.0)),
        ("Operativo", "Alerta ICB (>= 10%)", "SI" if _g(op, "alerta_icb", default=False) else "NO"),
        ("Operativo", "CCD total (S/)", _g(op, "ccd", "total", default=0.0)),
        ("Operativo", "CCD giro (S/)", _g(op, "ccd", "giro", "total", default=0.0)),
        ("Operativo", "CCD transferencia (S/)", _g(op, "ccd", "transferencia", "total", default=0.0)),
    ]
    for estado, n in (_g(op, "distribucion_estados", default={}) or {}).items():
        filas.append(("Operativo", f"Transacciones {estado}", n))
    filas += [
        ("Tactico", "Ventana (dias)", _g(ta, "dias", default="")),
        ("Tactico", "MCS giro (S/)", _g(ta, "mcs", "giro", "comision", default=0.0)),
        ("Tactico", "MCS transferencia (S/)", _g(ta, "mcs", "transferencia", "comision", default=0.0)),
        ("Tactico", "TPT (S/)", _g(ta, "tpt", default=0.0)),
        ("Tactico", "ICC Top 10 (%)", _g(ta, "icc", default=0.0)),
        ("Estrategico", "Variacion ingresos mensual (%)", _g(es, "variacion_ingresos_pct", default="N/D")),
        ("Estrategico", "TAU (%)", _g(es, "tau", default=0.0)),
        ("Proyeccion", "Liquidez proxima semana (S/)", _g(pr, "proyeccion_siguiente_semana", default="N/D")),
    ]
    return filas



SECCIONES = {
    "operativo": ("Operativo",), "tactico": ("Tactico",), "estrategico": ("Estrategico",),
    "proyeccion": ("Proyeccion",),
    "consolidado": ("Operativo", "Tactico", "Estrategico", "Proyeccion"),
}
COLS_DET_PDF = [("ID", 15, "C"), ("Fecha", 32, "C"), ("Tipo", 25, "L"), ("Estado", 25, "L"),
                ("Remitente", 48, "L"), ("Monto", 25, "R"), ("Comision", 20, "R")]
COLS_MONEDA = {"monto", "comision", "total_monto", "comisiones", "volumen", "historico", "suavizado", "media_movil"}
COLS_PCT = {"porcentaje_acumulado"}
FMT_MONEDA = '"S/ "#,##0.00'
FMT_PCT = '0.00"%"'


def _alcance(datos) -> str:
    a = str(_g(datos, "alcance_key", default="consolidado")).lower()
    return a if a in SECCIONES else "consolidado"


def _meta(datos) -> dict:
    m = _g(datos, "metadatos", default={}) or {}
    return {
        "fecha_generacion": m.get("fecha_generacion") or _g(datos, "generado", default="-"),
        "alcance": m.get("alcance") or "Consolidado Ejecutivo",
        "filtros": m.get("filtros_aplicados") or {},
        "total": m.get("total_registros_detalle", len(_g(datos, "detalle", default=[]) or [])),
    }


def _filtros_txt(filtros) -> str:
    return " | ".join(f"{k}: {v}" for k, v in filtros.items()) if filtros else "Sin filtros"


def _con_detalle(datos) -> bool:
    return bool(_g(datos, "incluir_detalle", default=True))


def _kpis_alcance(datos) -> list:
    sec = SECCIONES[_alcance(datos)]
    return [f for f in _kpis(datos) if f[0] in sec]


def _top(datos) -> list:
    return [[c.get(k, "") for k in COLS_TOP] for c in _g(datos, "tactico", "top_clientes", default=[])]


def _serie(datos):
    """(titulo, encabezado, filas) de la serie histórica según alcance, o None."""
    a = _alcance(datos)
    if a == "estrategico":
        sm = _g(datos, "estrategico", "serie_mensual", default=[])
        return "Serie Historica", ["mes", "comisiones", "volumen", "cantidad"], \
            [[m.get("mes"), m.get("comisiones"), m.get("volumen"), m.get("cantidad")] for m in sm]
    if a == "proyeccion":
        pr = _g(datos, "proyeccion", default={})
        sem, his = _g(pr, "semanas", default=[]), _g(pr, "historico", default=[])
        sua, ma = _g(pr, "suavizado", default=[]), _g(pr, "media_movil", default=[])
        return "Serie Historica", ["semana", "historico", "suavizado", "media_movil"], \
            [[sem[i], his[i], sua[i], ma[i] if ma[i] is not None else ""] for i in range(len(sem))]
    return None


def _fmt_kpi(indicador, valor) -> str:
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if "(S/)" in indicador:
            return f"S/ {valor:,.2f}"
        if "(%)" in indicador:
            return f"{valor:.2f}%"
    return str(valor)


class ExportacionService:
    # ------------------------------------------------------------------
    # CSV (UTF-8 con BOM para Excel)
    # ------------------------------------------------------------------
    def generar_csv(self, datos_reporte) -> bytes:
        d = datos_reporte or {}
        m = _meta(d)
        buf = io.StringIO(newline="")
        w = csv.writer(buf)
        w.writerow(["SuperGiros - Reporte SIG"])
        w.writerow(["Generado", m["fecha_generacion"]])
        w.writerow(["Alcance", m["alcance"]])
        w.writerow(["Filtros aplicados", _filtros_txt(m["filtros"])])
        w.writerow(["Total registros detalle", m["total"]])
        w.writerow([])
        w.writerow(["Seccion", "Indicador", "Valor"])
        w.writerows(_kpis_alcance(d))
        if _alcance(d) in ("tactico", "consolidado"):
            w.writerow([])
            w.writerow(["Top 10 clientes"])
            w.writerow(COLS_TOP)
            w.writerows(_top(d))
        serie = _serie(d)
        if serie:
            w.writerow([])
            w.writerow([serie[0]])
            w.writerow(serie[1])
            w.writerows(serie[2])
        if _con_detalle(d) and _alcance(d) not in ("estrategico", "proyeccion"):
            w.writerow([])
            w.writerow(["Detalle de transacciones"])
            w.writerow(COLS_DETALLE)
            for t in _g(d, "detalle", default=[]):
                w.writerow([t.get(k, "") for k in COLS_DETALLE])
        return buf.getvalue().encode("utf-8-sig")

    # ------------------------------------------------------------------
    # XLSX (hojas según alcance)
    # ------------------------------------------------------------------
    def generar_xlsx(self, datos_reporte) -> bytes:
        d = datos_reporte or {}
        a = _alcance(d)
        wb = Workbook()
        hojas = []  # (titulo, encabezado, filas, es_detalle)
        kp = (["Seccion", "Indicador", "Valor"], [list(f) for f in _kpis_alcance(d)])
        top = (COLS_TOP, _top(d))
        det = (COLS_DETALLE, [[t.get(k, "") for k in COLS_DETALLE] for t in _g(d, "detalle", default=[])])
        if a == "operativo":
            hojas.append(("Resumen Operativo", *kp, False))
        elif a == "tactico":
            hojas += [("Resumen Tactico", *kp, False), ("Top 10 Clientes", *top, False)]
        elif a in ("estrategico", "proyeccion"):
            hojas.append(("Resumen Estrategico" if a == "estrategico" else "Resumen Proyeccion", *kp, False))
            serie = _serie(d)
            hojas.append((serie[0], serie[1], serie[2], False))
        else:
            hojas += [("Resumen KPIs", *kp, False), ("Top 10 Clientes", *top, False)]
        if _con_detalle(d) and a not in ("estrategico", "proyeccion"):
            hojas.append(("Detalle Transacciones", *det, True))

        wb.remove(wb.active)
        for titulo, enc, filas, es_det in hojas:
            self._hoja(wb.create_sheet(titulo[:31]), titulo, enc, filas, es_det, d)
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()

    @staticmethod
    def _hoja(ws, titulo, encabezado, filas, es_detalle, datos):
        m = _meta(datos)
        borde = Border(*(Side(style="thin", color="D9E1F2"),) * 4)
        ncols = len(encabezado)
        # Cabecera corporativa
        ws.cell(1, 1, f"SuperGiros SIG - {titulo}")
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(ncols, 4))
        c = ws.cell(1, 1)
        c.font = Font(bold=True, size=14, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1A367C")
        c.alignment = Alignment(vertical="center")
        ws.row_dimensions[1].height = 26
        for i, (k, v) in enumerate((("Fecha de generacion", m["fecha_generacion"]), ("Alcance", m["alcance"]),
                                    ("Filtros aplicados", _filtros_txt(m["filtros"]))), start=2):
            ws.cell(i, 1, k).font = Font(bold=True, color="1A367C")
            ws.cell(i, 2, v)
        hdr = 6
        for j, h in enumerate(encabezado, start=1):
            c = ws.cell(hdr, j, h)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1A367C")
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = borde
        zebra = PatternFill("solid", fgColor="F4F6FA")
        for i, fila in enumerate(filas):
            r = hdr + 1 + i
            for j, v in enumerate(fila, start=1):
                c = ws.cell(r, j, v)
                c.border = borde
                if i % 2:
                    c.fill = zebra
                col = str(encabezado[j - 1])
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    if col in COLS_MONEDA:
                        c.number_format = FMT_MONEDA
                    elif col in COLS_PCT:
                        c.number_format = FMT_PCT
                    elif col == "Valor":
                        ind = str(fila[1])
                        c.number_format = FMT_MONEDA if "(S/)" in ind else FMT_PCT if "(%)" in ind else "General"
        fin = hdr + len(filas)
        # Fila de totales
        sumas = [j for j, h in enumerate(encabezado, start=1) if h in ("monto", "comision", "total_monto")]
        if filas and sumas:
            r = fin + 1
            ws.cell(r, 1, "TOTAL")
            for j in sumas:
                c = ws.cell(r, j, round(sum(f[j - 1] for f in filas if isinstance(f[j - 1], (int, float))), 2))
                c.number_format = FMT_MONEDA
            for j in range(1, ncols + 1):
                c = ws.cell(r, j)
                c.font = Font(bold=True, color="1A367C")
                c.fill = PatternFill("solid", fgColor="D9E1F2")
                c.border = Border(top=Side(style="double", color="1A367C"))
        if es_detalle and filas:
            ws.auto_filter.ref = f"A{hdr}:{get_column_letter(ncols)}{fin}"
        ws.freeze_panes = f"A{hdr + 1}"
        # Anchos (solo tabla): texto formateado + holgura
        for j in range(1, ncols + 1):
            largo = len(str(encabezado[j - 1]))
            for r in range(hdr + 1, ws.max_row + 1):
                v = ws.cell(r, j).value
                if v is None:
                    continue
                n = len(f"{v:,.2f}") + 5 if isinstance(v, float) else len(str(v))
                largo = max(largo, n)
            ws.column_dimensions[get_column_letter(j)].width = min(largo + 4, 60)
        ws.column_dimensions["A"].width = max(ws.column_dimensions["A"].width, 22)

    # ------------------------------------------------------------------
    # PDF ejecutivo
    # ------------------------------------------------------------------
    def generar_pdf_ejecutivo(self, datos_consolidados) -> bytes:
        d = datos_consolidados or {}
        a = _alcance(d)
        m = _meta(d)

        def txt(s):  # Helvetica solo admite latin-1
            return str(s).encode("latin-1", "replace").decode("latin-1")

        titulo_rep = f"Reporte {m['alcance']}"
        emision = m["fecha_generacion"]

        class PDF(FPDF):
            def header(self):
                self.set_fill_color(*AZUL)
                self.rect(0, 0, 210, 24, style="F")
                x = 10
                if LOGO.exists():
                    try:
                        self.image(str(LOGO), x=10, y=3, h=18)
                        x = 32
                    except Exception:
                        x = 10
                self.set_xy(x, 5)
                self.set_font("Helvetica", "B", 15)
                self.set_text_color(255, 255, 255)
                self.cell(0, 8, txt(titulo_rep), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
                self.set_x(x)
                self.set_font("Helvetica", "", 9)
                self.cell(0, 6, txt(f"SuperGiros - Sistema de Informacion Gerencial | Emitido: {emision}"))
                self.set_text_color(0, 0, 0)
                self.set_y(30)

            def footer(self):
                self.set_y(-12)
                self.set_font("Helvetica", "I", 8)
                self.set_text_color(110, 110, 110)
                self.cell(0, 6, txt(f"SuperGiros SIG - Generado el {emision} | Pagina {self.page_no()} de {{nb}}"),
                          align="C")

        pdf = PDF()
        pdf.alias_nb_pages()
        pdf.set_auto_page_break(auto=True, margin=16)
        pdf.add_page()

        def titulo(s):
            if pdf.will_page_break(24):
                pdf.add_page()
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(*AZUL)
            pdf.cell(0, 8, txt(s), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_draw_color(*AZUL)
            pdf.line(10, pdf.get_y(), 200, pdf.get_y())
            pdf.ln(2)
            pdf.set_text_color(0, 0, 0)

        # Caja de contexto
        lineas = [("Alcance", m["alcance"])] + list(m["filtros"].items()) + [("Registros en detalle", m["total"])]
        alto = 8 + 5.5 * len(lineas)
        y0 = pdf.get_y()
        pdf.set_fill_color(240, 242, 247)
        pdf.set_draw_color(200, 205, 215)
        pdf.rect(10, y0, 190, alto, style="DF")
        pdf.set_xy(13, y0 + 2)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*AZUL)
        pdf.cell(0, 6, "Filtros Aplicados", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_text_color(0, 0, 0)
        for k, v in lineas:
            pdf.set_x(13)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(45, 5.5, txt(f"{k}:"))
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(0, 5.5, txt(v), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_y(y0 + alto + 2)

        def tarjetas(seccion):
            filas = [f for f in _kpis(d) if f[0] == seccion]
            w, h = 61.5, 15
            for i, (_, ind, val) in enumerate(filas):
                if i % 3 == 0:
                    if pdf.will_page_break(h + 2):
                        pdf.add_page()
                    y = pdf.get_y()
                x = 10 + (i % 3) * (w + 2.75)
                pdf.set_fill_color(247, 249, 252)
                pdf.set_draw_color(217, 225, 242)
                pdf.rect(x, y, w, h, style="DF")
                pdf.set_xy(x + 2, y + 1.5)
                pdf.set_font("Helvetica", "", 7.5)
                pdf.set_text_color(100, 100, 100)
                pdf.cell(w - 4, 4, txt(ind)[:38])
                pdf.set_xy(x + 2, y + 7)
                pdf.set_font("Helvetica", "B", 11)
                pdf.set_text_color(*AZUL)
                pdf.cell(w - 4, 6, txt(_fmt_kpi(ind, val)))
                pdf.set_text_color(0, 0, 0)
                if i % 3 == 2 or i == len(filas) - 1:
                    pdf.set_y(y + h + 2)

        def tabla(cols, filas, total=None):
            """cols: [(titulo, ancho, align)]; filas: listas de str; repite encabezado."""
            def cabecera():
                pdf.set_font("Helvetica", "B", 8.5)
                pdf.set_fill_color(*AZUL)
                pdf.set_text_color(255, 255, 255)
                for t, w, _ in cols:
                    pdf.cell(w, 7, txt(t), border=1, fill=True, align="C")
                pdf.ln()
                pdf.set_text_color(0, 0, 0)
            if pdf.will_page_break(20):
                pdf.add_page()
            cabecera()
            pdf.set_draw_color(217, 225, 242)
            for i, f in enumerate(filas):
                if pdf.will_page_break(6):
                    pdf.add_page()
                    cabecera()
                pdf.set_font("Helvetica", "", 8)
                pdf.set_fill_color(*((244, 246, 250) if i % 2 else (255, 255, 255)))
                for (t, w, al), v in zip(cols, f):
                    pdf.cell(w, 6, txt(v)[: int(w / 1.7)], border=1, fill=True, align=al)
                pdf.ln()
            if total:
                pdf.set_font("Helvetica", "B", 8.5)
                pdf.set_fill_color(217, 225, 242)
                for (t, w, al), v in zip(cols, total):
                    pdf.cell(w, 6.5, txt(v), border=1, fill=True, align=al)
                pdf.ln()

        n = 0
        if a in ("operativo", "consolidado"):
            n += 1
            titulo(f"{n}. Nivel Operativo")
            tarjetas("Operativo")
        if a in ("tactico", "consolidado"):
            n += 1
            titulo(f"{n}. Nivel Tactico")
            tarjetas("Tactico")
            top = _g(d, "tactico", "top_clientes", default=[])
            if top:
                pdf.ln(1)
                tabla([("Cliente", 70, "L"), ("DNI", 25, "C"), ("Monto (S/)", 35, "R"), ("Tx", 20, "R"),
                       ("% Acum.", 40, "R")],
                      [[c.get("nombre", ""), c.get("dni", ""), f"S/ {c.get('total_monto', 0):,.2f}",
                        c.get("cantidad_tx", 0), f"{c.get('porcentaje_acumulado', 0):.2f}%"] for c in top])
        if a in ("estrategico", "consolidado"):
            n += 1
            titulo(f"{n}. Nivel Estrategico")
            tarjetas("Estrategico")
            sm = _g(d, "estrategico", "serie_mensual", default=[])
            sm = sm[-12:] if a == "estrategico" else sm[-6:]
            if sm:
                pdf.ln(1)
                tabla([("Mes", 40, "C"), ("Comisiones", 50, "R"), ("Volumen", 60, "R"), ("Tx", 40, "R")],
                      [[x["mes"], f"S/ {x['comisiones']:,.2f}", f"S/ {x['volumen']:,.2f}", x["cantidad"]] for x in sm])
        if a in ("proyeccion", "consolidado"):
            n += 1
            titulo(f"{n}. Proyeccion de Liquidez")
            tarjetas("Proyeccion")
            pr = _g(d, "proyeccion", default={})
            fila_p = (f"Parametros: alpha={_g(pr, 'alpha', default='-')}, media movil="
                      f"{_g(pr, 'ventana_ma', default='-')} sem. | Semanas analizadas: "
                      f"{len(_g(pr, 'semanas', default=[]))}")
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(0, 6, txt(fila_p), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            if a == "proyeccion":
                s = _serie(d)
                if s and s[2]:
                    pdf.ln(1)
                    tabla([("Semana", 40, "C"), ("Historico", 50, "R"), ("Suavizado", 50, "R"),
                           ("Media movil", 50, "R")],
                          [[r[0]] + [f"S/ {x:,.2f}" if x != "" else "-" for x in r[1:]] for r in s[2][-12:]])

        det = _g(d, "detalle", default=[])
        if _con_detalle(d) and a not in ("estrategico", "proyeccion"):
            n += 1
            titulo(f"{n}. Detalle de Transacciones ({len(det)})")
            if det:
                tabla(COLS_DET_PDF,
                      [[t.get("id", ""), t.get("timestamp", ""), t.get("tipo", ""), t.get("estado", ""),
                        t.get("remitente_nombre", ""), f"S/ {t.get('monto', 0):,.2f}",
                        f"S/ {t.get('comision', 0):,.2f}"] for t in det],
                      total=["", "", "", "", "TOTAL", f"S/ {sum(t.get('monto', 0) for t in det):,.2f}",
                             f"S/ {sum(t.get('comision', 0) for t in det):,.2f}"])
            else:
                pdf.set_font("Helvetica", "I", 9)
                pdf.cell(0, 6, "Sin transacciones para los filtros seleccionados.")

        return bytes(pdf.output())
