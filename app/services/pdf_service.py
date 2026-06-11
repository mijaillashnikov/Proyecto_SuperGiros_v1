"""Generación de comprobantes PDF para transacciones liquidadas.

Usa fpdf2 (pure-python, sin dependencias del sistema) para crear un
recibo básico y lo almacena localmente en la carpeta COMPROBANTES_DIR.
"""
import os
from datetime import datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.config import COMPROBANTES_DIR

_BANCOS = {
    "bcp": "BCP",
    "bbva": "BBVA",
    "interbank": "Interbank",
    "scotiabank": "Scotiabank",
    "banbif": "BanBif",
    "otros": "Otro Banco",
}


def _nombre_banco(codigo: str) -> str:
    if not codigo:
        return "-"
    return _BANCOS.get(codigo.lower(), codigo)


def generar_comprobante_pdf(transaccion) -> str:
    """Genera el PDF del comprobante y devuelve la ruta absoluta del archivo.

    Args:
        transaccion: instancia de models.transaccion.Transaccion.

    Returns:
        Ruta absoluta al PDF generado.
    """
    t = transaccion
    es_giro = (t.tipo or "").lower() == "giro"

    fecha = t.timestamp
    if isinstance(fecha, datetime):
        fecha_str = fecha.strftime("%d/%m/%Y %H:%M")
    else:
        fecha_str = str(fecha or "-")

    pdf = FPDF()
    pdf.add_page()

    # Encabezado
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(39, 54, 140)  # azul SuperGiros
    pdf.cell(0, 12, "SuperGiros", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.set_font("Helvetica", "", 12)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(0, 8, "Comprobante de Operacion", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.ln(4)

    pdf.set_draw_color(39, 54, 140)
    pdf.set_line_width(0.5)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(6)

    pdf.set_text_color(0, 0, 0)

    def fila(label, valor):
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(60, 8, f"{label}:", border=0)
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 8, str(valor), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Datos de la operación
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(39, 54, 140)
    pdf.cell(0, 9, "Datos de la Operacion", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)
    fila("ID Transaccion", f"#{t.id}")
    fila("Fecha", fecha_str)
    fila("Tipo", (t.tipo or "-").upper())
    fila("Estado", "COMPLETADO")
    fila("Concepto", t.concepto or "-")
    pdf.ln(3)

    # Remitente
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(39, 54, 140)
    pdf.cell(0, 9, "Remitente", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)
    fila("Nombre", t.remitente_nombre or "-")
    fila("DNI", t.remitente_dni or "-")
    pdf.ln(3)

    # Destinatario
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(39, 54, 140)
    pdf.cell(0, 9, "Destinatario", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)
    fila("Nombre", t.destinatario_nombre or "-")
    if es_giro:
        fila("DNI Destinatario", t.destinatario_dni or "-")
    else:
        fila("Banco", _nombre_banco(t.banco_destino))
        fila("Cuenta", t.cuenta_destino or "-")
    pdf.ln(3)

    # Montos
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(39, 54, 140)
    pdf.cell(0, 9, "Montos", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)
    fila("Monto Base", f"S/ {float(t.monto):.2f}")
    fila("Comision", f"S/ {float(t.comision):.2f}")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(60, 9, "Total Pagado:", border=0)
    pdf.cell(0, 9, f"S/ {t.total:.2f}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 6, "Gracias por usar SuperGiros.", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")

    nombre_archivo = f"Comprobante_{t.id}.pdf"
    ruta = os.path.join(COMPROBANTES_DIR, nombre_archivo)
    pdf.output(ruta)
    return ruta
