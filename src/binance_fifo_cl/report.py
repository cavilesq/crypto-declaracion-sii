"""PDF report generation from the engine results.

Turns results.csv and final_inventory.csv into a technical tax report a
contador can read: figures by tax year, breakdown by coin, integrity checks,
methodology and declared assumptions.

ASCII-only output: reportlab's default fonts do not embed accented glyphs
reliably across platforms, so text is normalised before drawing.
"""
import argparse
import unicodedata
from datetime import date
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

GRAY_HEAD = colors.HexColor('#D9D9D9')
GRAY_ZEBRA = colors.HexColor('#F2F2F2')
LINE = colors.HexColor('#666666')


def ascii_only(text):
    """Strip accents so the default PDF fonts render every character."""
    return unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode('ascii')


def clp(value):
    """1234567 -> '1.234.567' with Chilean thousand separators."""
    neg = value < 0
    digits = f'{abs(round(value)):,}'.replace(',', '.')
    return ('-' if neg else '') + digits


def _styles():
    base = getSampleStyleSheet()
    return {
        'title': ParagraphStyle('t', parent=base['Title'], fontName='Helvetica-Bold', fontSize=16),
        'sub': ParagraphStyle('s', parent=base['Normal'], fontSize=10,
                              textColor=colors.HexColor('#444444'), alignment=1, spaceAfter=14),
        'h1': ParagraphStyle('h1', parent=base['Heading1'], fontName='Helvetica-Bold',
                             fontSize=12, spaceBefore=14, spaceAfter=6),
        'body': ParagraphStyle('b', parent=base['Normal'], fontSize=9, leading=13,
                               alignment=TA_JUSTIFY, spaceAfter=6),
        'small': ParagraphStyle('sm', parent=base['Normal'], fontSize=7.5, leading=10,
                                textColor=colors.HexColor('#444444')),
    }


CELL = ParagraphStyle('cell', fontName='Helvetica', fontSize=7.5, leading=9.5)


def _cell(value):
    """Wrap long text in a Paragraph so it wraps inside the column."""
    text = ascii_only(value)
    return Paragraph(text, CELL) if len(text) > 45 else text


def table(headers, rows, widths, align_right=()):
    """Build a zebra-striped table. `align_right` holds column indexes."""
    data = [[ascii_only(h) for h in headers]]
    data += [[_cell(c) for c in r] for r in rows]
    style = [
        ('BACKGROUND', (0, 0), (-1, 0), GRAY_HEAD),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 7.5),
        ('GRID', (0, 0), (-1, -1), 0.4, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]
    for col in align_right:
        style.append(('ALIGN', (col, 0), (col, -1), 'RIGHT'))
    for i in range(1, len(data)):
        if i % 2 == 0:
            style.append(('BACKGROUND', (0, i), (-1, i), GRAY_ZEBRA))
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle(style))
    return t


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont('Helvetica', 7)
    canvas.setFillColor(colors.HexColor('#666666'))
    canvas.drawRightString(letter[0] - 2.2 * cm, 1.4 * cm, f'Pagina {doc.page}')
    canvas.restoreState()


def build_tax(results_csv, inventory_csv, output_pdf, entity='', rut='', period=''):
    res = pd.read_csv(results_csv, parse_dates=['time'])
    res['year'] = res.time.dt.year
    inv = pd.read_csv(inventory_csv) if Path(inventory_csv).exists() else pd.DataFrame()

    st = _styles()
    story = []
    W = letter[0] - 4.4 * cm

    story.append(Paragraph('INFORME TECNICO-TRIBUTARIO', st['title']))
    header = 'Resultado de operaciones en criptoactivos'
    if entity:
        header += f' - {entity}'
    if rut:
        header += f' (RUT {rut})'
    story.append(Paragraph(ascii_only(header), st['sub']))

    meta = f'Periodo: {period or "segun archivos de origen"}. '
    meta += f'Fecha de emision: {date.today().strftime("%d/%m/%Y")}. '
    meta += 'Generado con binance-fifo-cl. Este documento contiene un calculo reproducible '
    meta += 'y no constituye asesoria tributaria.'
    story.append(Paragraph(ascii_only(meta), st['small']))
    story.append(Spacer(1, 12))

    # ---- 1. resultado por tipo y ejercicio ----
    story.append(Paragraph('1. Resultado por tipo y ejercicio (CLP)', st['h1']))
    base = res[res.tipo != 'APORTE_ESPECIE']
    piv = base.pivot_table(index='tipo', columns='year', values='clp', aggfunc='sum').fillna(0)
    years = sorted(piv.columns)
    rows = []
    for tipo in piv.index:
        rows.append([tipo] + [clp(piv.loc[tipo, y]) for y in years] +
                    [clp(sum(piv.loc[tipo, y] for y in years))])
    rows.append(['RESULTADO TRIBUTARIO'] + [clp(piv[y].sum()) for y in years] +
                [clp(piv.values.sum())])
    ncol = len(years) + 2
    story.append(table(['Concepto'] + [str(y) for y in years] + ['Total'], rows,
                       [W * 0.34] + [W * 0.66 / (ncol - 1)] * (ncol - 1),
                       align_right=range(1, ncol)))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        'ENAJENACION corresponde al resultado de disposiciones costeadas por FIFO. FUTUROS al '
        'resultado diario neto de contratos perpetuos. INGRESO a rentas gratuitas valorizadas a '
        'mercado en la recepcion. GASTO a intereses de prestamos y comisiones pagadas en '
        'criptoactivos. Los aportes en especie se excluyen por no constituir resultado.', st['body']))

    # ---- 2. enajenaciones por moneda ----
    story.append(Paragraph('2. Enajenaciones por moneda y ejercicio (CLP)', st['h1']))
    en = res[res.tipo == 'ENAJENACION'].groupby(['year', 'coin']).agg(
        n=('clp', 'count'), clp=('clp', 'sum')).reset_index()
    rows = []
    for y in years:
        sub = en[en.year == y].copy()
        sub['abs'] = sub.clp.abs()
        sub = sub.sort_values('abs', ascending=False)
        top, rest = sub[sub['abs'] >= 100000], sub[sub['abs'] < 100000]
        for r in top.itertuples():
            rows.append([str(y), r.coin, str(int(r.n)), clp(r.clp)])
        if len(rest):
            rows.append([str(y), f'Otras {len(rest)} monedas', str(int(rest.n.sum())),
                         clp(rest.clp.sum())])
        rows.append([str(y), 'SUBTOTAL', '', clp(sub.clp.sum())])
    story.append(table(['Ejercicio', 'Moneda', 'Operaciones', 'Resultado CLP'], rows,
                       [W * 0.14, W * 0.40, W * 0.20, W * 0.26], align_right=(2, 3)))

    # ---- 3. brutos ----
    story.append(Paragraph('3. Composicion bruta del resultado', st['h1']))
    e = res[res.tipo == 'ENAJENACION']
    f = res[res.tipo == 'FUTUROS']
    rows = [
        ['Enajenaciones con utilidad', str(len(e[e.clp > 0])), clp(e[e.clp > 0].clp.sum())],
        ['Enajenaciones con perdida', str(len(e[e.clp < 0])), clp(e[e.clp < 0].clp.sum())],
        ['Futuros, dias con resultado positivo', str(len(f[f.clp > 0])), clp(f[f.clp > 0].clp.sum())],
        ['Futuros, dias con resultado negativo', str(len(f[f.clp < 0])), clp(f[f.clp < 0].clp.sum())],
    ]
    story.append(table(['Concepto', 'Registros', 'CLP'], rows,
                       [W * 0.50, W * 0.20, W * 0.30], align_right=(1, 2)))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        'El resultado neto es el saldo de operaciones de ambos signos. Esta apertura permite '
        'dimensionar el volumen operado y no solo su resultado final.', st['body']))

    # ---- 4. inventario residual ----
    if len(inv):
        story.append(Paragraph('4. Inventario residual al cierre', st['h1']))
        rows = [[r.coin, f'{r.qty:.8f}', f'{r.cost_usd:,.2f}'.replace(',', '.'), clp(r.cost_clp)]
                for r in inv.itertuples()]
        rows.append(['TOTAL', '', '', clp(inv.cost_clp.sum())])
        story.append(table(['Moneda', 'Unidades', 'Costo USD', 'Costo CLP'], rows,
                           [W * 0.18, W * 0.32, W * 0.22, W * 0.28], align_right=(1, 2, 3)))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            'Si el historial maestro cierra en cero para todas las monedas, este inventario no '
            'existe fisicamente: son unidades que el modelo no alcanzo a consumir, tipicamente '
            'por el spread de ejecucion en pagos de prestamo con cargo al colateral. Verificada '
            'la conciliacion del prestamo, corresponde reconocer su costo integro como perdida '
            'con ingreso cero. Ver docs/methodology.md, seccion 9.', st['body']))

    story.append(PageBreak())

    # ---- 5. controles ----
    story.append(Paragraph('5. Controles de integridad', st['h1']))
    story.append(Paragraph(
        'Antes de usar estas cifras deben verificarse tres controles independientes. El primero '
        'valida la fuente; los otros dos validan el calculo.', st['body']))
    rows = [
        ['Saldo cero por moneda',
         'La suma algebraica de los movimientos del historial maestro debe cerrar en cero para '
         'cada moneda, si todas las posiciones fueron cerradas. Si no cierra, falta un archivo.'],
        ['Conciliacion de prestamos',
         'El total prestado debe igualar el total cancelado menos el interes implicito. El motor '
         'lo imprime al final de cada corrida.'],
        ['Razonabilidad economica',
         'El valor neto ingresado a la plataforma menos el retirado debe aproximarse al resultado '
         'calculado si la cuenta cerro en cero. Diferencias del orden del 3% son esperables por '
         'las distintas bases de valorizacion.'],
    ]
    story.append(table(['Control', 'Verificacion'], rows, [W * 0.26, W * 0.74]))

    # ---- 6. metodologia ----
    story.append(Paragraph('6. Metodologia aplicada', st['h1']))
    for line in [
        'a) Conversion de cada operacion a pesos con el Dolar Observado del SII de la fecha de la '
        'operacion, aplicando el ultimo valor publicado para fechas sin publicacion.',
        'b) Costeo FIFO por moneda, con las monedas estables excluidas del inventario y tratadas '
        'como caja en dolares.',
        'c) Permutas entre criptoactivos tratadas como enajenacion a valor de mercado.',
        'd) Futuros perpetuos valorizados por resultado diario neto, incluyendo PnL realizado, '
        'comisiones, funding, fondo de seguro y rebates.',
        'e) Prestamos con garantia: interes implicito prorrateado sobre las cancelaciones; pagos '
        'con colateral y liquidaciones forzadas tratados como enajenacion del colateral.',
        'f) Rentas gratuitas a valor de mercado al momento de la recepcion.',
        'g) Precios intradia reconstruidos desde las propias operaciones contra monedas estables, '
        'sin consultar fuentes externas de precios.',
    ]:
        story.append(Paragraph(ascii_only(line), st['body']))

    # ---- 7. supuestos ----
    story.append(Paragraph('7. Criterios sin pronunciamiento expreso', st['h1']))
    story.append(Paragraph(
        'Los siguientes criterios se adoptan por ser tecnicamente razonables o por analogia, y '
        'no cuentan con pronunciamiento expreso del Servicio de Impuestos Internos. Requieren '
        'validacion profesional antes de declarar.', st['body']))
    rows = [
        ['Tipo de cambio y paridad de monedas estables',
         'Se aplica el Dolar Observado de la fecha de cada operacion y se asume paridad uno a uno '
         'entre las monedas estables y el dolar.'],
        ['Pagos con colateral y liquidacion forzada',
         'Tratados como enajenacion del colateral a valor de mercado, por analogia con el criterio '
         'que trata la permuta entre criptoactivos como enajenacion.'],
        ['Atribucion del resultado',
         'Este calculo determina el resultado de una cuenta. Quien debe declararlo es una cuestion '
         'juridica que depende de la titularidad y de los instrumentos que documenten el encargo, '
         'y queda fuera del alcance de esta herramienta.'],
    ]
    story.append(table(['Criterio', 'Tratamiento adoptado'], rows, [W * 0.30, W * 0.70]))

    story.append(Spacer(1, 16))
    story.append(Paragraph(
        'Este informe fue generado automaticamente a partir de los archivos de exportacion de la '
        'plataforma. Las cifras son reproducibles ejecutando el motor sobre los mismos archivos. '
        'No constituye asesoria tributaria ni legal.', st['small']))

    doc = SimpleDocTemplate(str(output_pdf), pagesize=letter,
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return output_pdf


def build_traceability(out_dir, entity='', rut='', period=''):
    """Audit-oriented report: chain of funds, integrity checks and annexes."""
    out_dir = Path(out_dir)
    res = pd.read_csv(out_dir / 'results.csv', parse_dates=['time'])
    res['year'] = res.time.dt.year
    flows_path = out_dir / 'capital_flows.csv'
    fl = pd.read_csv(flows_path, parse_dates=['time']) if flows_path.exists() else pd.DataFrame()

    st = _styles()
    story = []
    W = letter[0] - 4.4 * cm

    story.append(Paragraph('INFORME DE TRAZABILIDAD Y RESPALDO', st['title']))
    header = 'Cadena de fondos y operaciones en criptoactivos'
    if entity:
        header += f' - {entity}'
    if rut:
        header += f' (RUT {rut})'
    story.append(Paragraph(ascii_only(header), st['sub']))
    story.append(Paragraph(ascii_only(
        f'Periodo: {period or "segun archivos de origen"}. '
        f'Fecha de emision: {date.today().strftime("%d/%m/%Y")}. '
        'Soporte documental para eventual fiscalizacion. Generado con binance-fifo-cl.'),
        st['small']))
    story.append(Spacer(1, 12))

    story.append(Paragraph('1. Proposito', st['h1']))
    story.append(Paragraph(
        'Documentar el origen, el recorrido y el destino de los fondos vinculados a la operativa, '
        'con identificadores verificables, de modo que un tercero pueda reconstruir y auditar el '
        'calculo del resultado declarado a partir de los archivos de origen.', st['body']))

    if len(fl):
        fl['year'] = fl.time.dt.year
        years = sorted(fl.year.unique())

        story.append(Paragraph('2. Flujos de capital valorizados al peso', st['h1']))
        story.append(Paragraph(
            'Entradas y salidas de valor de la cuenta operativa. Las ordenes P2P se valorizan a su '
            'precio efectivo en pesos; los demas conceptos, a valor de mercado del momento '
            'convertido al Dolar Observado de la fecha.', st['body']))
        for direction, label in [('IN', '2.1 Ingresos a la cuenta'), ('OUT', '2.2 Egresos de la cuenta')]:
            sub = fl[fl.direction == direction]
            if not len(sub):
                continue
            story.append(Paragraph(label, st['h1']))
            piv = sub.pivot_table(index='concept', columns='year', values='clp',
                                  aggfunc='sum').fillna(0)
            rows = [[c] + [clp(piv.loc[c, y]) for y in years] +
                    [clp(sum(piv.loc[c, y] for y in years))] for c in piv.index]
            rows.append(['TOTAL'] + [clp(piv[y].sum()) for y in years] + [clp(piv.values.sum())])
            n = len(years) + 2
            story.append(table(['Concepto'] + [str(y) for y in years] + ['Total'], rows,
                               [W * 0.34] + [W * 0.66 / (n - 1)] * (n - 1),
                               align_right=range(1, n)))
            story.append(Spacer(1, 8))

        story.append(Paragraph('3. Control de razonabilidad economica', st['h1']))
        ing = fl[fl.direction == 'IN'].clp.sum()
        egr = fl[fl.direction == 'OUT'].clp.sum()
        neto = ing - egr
        base = res[res.tipo != 'APORTE_ESPECIE']
        resultado = base.clp.sum()
        dif = neto + resultado
        rows = [
            ['Ingresos totales a la cuenta operativa', clp(ing)],
            ['Egresos totales de la cuenta operativa', clp(-egr)],
            ['Valor neto ingresado a la operativa', clp(neto)],
            ['Resultado tributario determinado', clp(resultado)],
            ['Diferencia', clp(dif)],
        ]
        story.append(table(['Concepto', 'CLP'], rows, [W * 0.68, W * 0.32], align_right=(1,)))
        story.append(Spacer(1, 6))
        pct = abs(dif) / abs(neto) * 100 if neto else 0
        story.append(Paragraph(ascii_only(
            f'La diferencia representa un {pct:.1f}% del valor neto ingresado. Si la cuenta cerro '
            'en cero, ambas magnitudes deben converger: todo el valor neto que entro fue '
            'consumido por la operativa. Las diferencias se explican por las distintas bases de '
            'valorizacion, ya que los flujos P2P se miden al precio efectivo pactado mientras que '
            'el resultado tributario valoriza cada evento al Dolar Observado de su fecha, y '
            'porque el momento de reconocimiento del resultado no coincide con el del flujo. '
            'Diferencias del orden del 3% son esperables. Una diferencia mayor suele explicarse '
            'por el inventario residual: si el historial maestro cerro en cero, ese inventario no '
            'existe fisicamente y su costo, al darse de baja, cierra parte de la brecha.'),
            st['body']))

    story.append(PageBreak())
    story.append(Paragraph('4. Controles de integridad', st['h1']))
    story.append(Paragraph(
        'Quien revise este informe debe verificar tres controles independientes sobre los archivos '
        'de origen. El primero valida la fuente; los otros dos validan el calculo.', st['body']))
    rows = [
        ['Saldo cero por moneda',
         'La suma algebraica de los movimientos del historial maestro debe cerrar en cero para '
         'cada moneda al final del periodo, si todas las posiciones fueron cerradas. Si no cierra, '
         'la exportacion esta incompleta y el calculo no es valido.'],
        ['Conciliacion de prestamos',
         'El total prestado debe igualar el total cancelado menos el interes implicito. El motor '
         'lo imprime al final de cada corrida.'],
        ['Liquidaciones forzadas',
         'Las unidades y deudas de cada liquidacion deben coincidir con el archivo dedicado de '
         'liquidacion de la plataforma.'],
    ]
    story.append(table(['Control', 'Que se verifica'], rows, [W * 0.24, W * 0.76]))

    story.append(Paragraph('5. Reproducibilidad', st['h1']))
    story.append(Paragraph(
        'El calculo es integramente reproducible. Ejecutando el motor sobre los mismos archivos de '
        'exportacion se obtienen las mismas cifras, sin intervencion manual y sin consultar '
        'fuentes externas de precios: los precios se reconstruyen desde las propias operaciones '
        'del contribuyente contra monedas estables. El detalle transaccional acompana a este '
        'informe en results.csv, con una fila por evento con resultado.', st['body']))

    if len(fl):
        story.append(PageBreak())
        story.append(Paragraph('Anexo A. Detalle de flujos de capital', st['h1']))
        story.append(Paragraph(
            'Una fila por movimiento de entrada o salida de valor, con su identificador cuando la '
            'plataforma lo entrega. Las ordenes P2P incluyen el order ID unico, verificable contra '
            'el archivo de origen.', st['body']))
        rows = [[r.time.strftime('%d/%m/%Y %H:%M'), r.direction, r.concept, r.coin,
                 f'{r.qty:.8f}' if pd.notna(r.qty) else '', clp(r.clp),
                 (str(r.ref)[:24] if pd.notna(r.ref) else '')]
                for r in fl.itertuples()]
        story.append(table(['Fecha', 'Sentido', 'Concepto', 'Moneda', 'Cantidad', 'CLP', 'Referencia'],
                           rows, [W * 0.14, W * 0.08, W * 0.16, W * 0.09, W * 0.16, W * 0.13, W * 0.24],
                           align_right=(4, 5)))

    story.append(Spacer(1, 14))
    story.append(Paragraph(
        'Generado automaticamente a partir de los archivos de exportacion de la plataforma. No '
        'constituye asesoria tributaria ni legal.', st['small']))

    doc = SimpleDocTemplate(str(out_dir / 'informe_trazabilidad.pdf'), pagesize=letter,
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_dir / 'informe_trazabilidad.pdf'


def build_declaration(out_dir, entity='', rut='', period=''):
    """One-page summary with the figures that go into the annual tax return."""
    out_dir = Path(out_dir)
    res = pd.read_csv(out_dir / 'results.csv', parse_dates=['time'])
    res['year'] = res.time.dt.year
    inv_path = out_dir / 'final_inventory.csv'
    inv = pd.read_csv(inv_path) if inv_path.exists() else pd.DataFrame()

    st = _styles()
    story = []
    W = letter[0] - 4.4 * cm

    story.append(Paragraph('RESUMEN PARA LA DECLARACION ANUAL DE RENTA', st['title']))
    header = 'Cifras a incorporar en la declaracion'
    if entity:
        header += f' - {entity}'
    if rut:
        header += f' (RUT {rut})'
    story.append(Paragraph(ascii_only(header), st['sub']))
    story.append(Paragraph(ascii_only(
        f'Periodo: {period or "segun archivos de origen"}. '
        f'Fecha de emision: {date.today().strftime("%d/%m/%Y")}. Generado con binance-fifo-cl.'),
        st['small']))
    story.append(Spacer(1, 12))

    story.append(Paragraph('1. Resultado a declarar por ejercicio', st['h1']))
    base = res[res.tipo != 'APORTE_ESPECIE']
    years = sorted(base.year.unique())
    rows = []
    for y in years:
        total = base[base.year == y].clp.sum()
        rows.append([str(y), f'AT{y + 1}', clp(total),
                     'Utilidad' if total > 0 else 'Perdida'])
    rows.append(['TOTAL', '', clp(base.clp.sum()), ''])
    story.append(table(['Ejercicio comercial', 'Ano tributario', 'Resultado CLP', 'Signo'], rows,
                       [W * 0.28, W * 0.22, W * 0.28, W * 0.22], align_right=(2,)))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        'Estas son las cifras que deben incorporarse a la determinacion de la renta del ejercicio '
        'respectivo. La linea del formulario en que se declaran depende del regimen tributario '
        'del contribuyente y de si opera como persona natural o como empresa, por lo que su '
        'asignacion corresponde al contador.', st['body']))

    story.append(Paragraph('2. Apertura del resultado', st['h1']))
    piv = base.pivot_table(index='tipo', columns='year', values='clp', aggfunc='sum').fillna(0)
    rows = [[t] + [clp(piv.loc[t, y]) for y in years] + [clp(sum(piv.loc[t, y] for y in years))]
            for t in piv.index]
    n = len(years) + 2
    story.append(table(['Concepto'] + [str(y) for y in years] + ['Total'], rows,
                       [W * 0.34] + [W * 0.66 / (n - 1)] * (n - 1), align_right=range(1, n)))

    story.append(Paragraph('3. Puntos que debe resolver el contador', st['h1']))
    rows = [
        ['Regimen tributario aplicable',
         'La determinacion asume base de ingresos percibidos y gastos pagados, sin correccion '
         'monetaria. Si el contribuyente tributa bajo otro regimen, la base y el tratamiento '
         'cambian y esta determinacion debe rehacerse.'],
        ['Clasificacion de la renta',
         'Definir la clasificacion aplicable al resultado de criptoactivos y la linea del '
         'formulario que corresponde.'],
        ['Tratamiento de contratos de futuros',
         'Puede corresponder el regimen general o el de instrumentos derivados, con declaraciones '
         'juradas asociadas cuya omision puede impedir la deduccion de las perdidas.'],
        ['Inventario residual al cierre',
         'Si el historial maestro cierra en cero, el inventario residual no existe fisicamente y '
         'debe darse de baja. Definir si se reconoce como perdida, castigo de activos o diferencia '
         'de valorizacion.'],
        ['Arrastre de perdidas',
         'Si el resultado es negativo, definir el registro y control de la perdida tributaria para '
         'su imputacion a rentas de ejercicios futuros.'],
    ]
    story.append(table(['Materia', 'Que debe definirse'], rows, [W * 0.28, W * 0.72]))

    if len(inv):
        story.append(Paragraph('4. Inventario residual', st['h1']))
        rows = [[r.coin, f'{r.qty:.8f}', clp(r.cost_clp)] for r in inv.itertuples()]
        rows.append(['TOTAL', '', clp(inv.cost_clp.sum())])
        story.append(table(['Moneda', 'Unidades', 'Costo CLP'], rows,
                           [W * 0.28, W * 0.40, W * 0.32], align_right=(1, 2)))

    story.append(Paragraph('5. Respaldo que acompana a esta declaracion', st['h1']))
    rows = [
        ['informe_tributario.pdf', 'Determinacion completa con metodologia y supuestos declarados'],
        ['informe_trazabilidad.pdf', 'Cadena de fondos y controles de integridad para fiscalizacion'],
        ['results.csv', 'Detalle transaccional: una fila por evento con resultado'],
        ['final_inventory.csv', 'Inventario residual por moneda con su costo'],
        ['capital_flows.csv', 'Entradas y salidas de valor con identificadores'],
        ['Archivos de exportacion', 'Los CSV originales de la plataforma, sin ediciones'],
    ]
    story.append(table(['Archivo', 'Contenido'], rows, [W * 0.32, W * 0.68]))

    story.append(Spacer(1, 14))
    story.append(Paragraph(
        'Este resumen ordena cifras calculadas a partir de los archivos de la plataforma. No '
        'constituye asesoria tributaria: la determinacion final y su presentacion corresponden al '
        'profesional competente.', st['small']))

    doc = SimpleDocTemplate(str(out_dir / 'resumen_declaracion.pdf'), pagesize=letter,
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_dir / 'resumen_declaracion.pdf'


def build_all(out_dir, entity='', rut='', period=''):
    """Build the three PDF reports from the engine output folder."""
    out_dir = Path(out_dir)
    return [
        build_tax(out_dir / 'results.csv', out_dir / 'final_inventory.csv',
                  out_dir / 'informe_tributario.pdf', entity, rut, period),
        build_traceability(out_dir, entity, rut, period),
        build_declaration(out_dir, entity, rut, period),
    ]


def main():
    ap = argparse.ArgumentParser(description='Build the PDF reports from engine results.')
    ap.add_argument('-o', '--output', default='output', help='folder holding the engine output')
    ap.add_argument('--entity', default='', help='name of the taxpayer shown on the cover')
    ap.add_argument('--rut', default='', help='taxpayer ID shown on the cover')
    ap.add_argument('--period', default='', help='period covered, free text')
    args = ap.parse_args()
    for path in build_all(args.output, args.entity, args.rut, args.period):
        print(f'Report written to {path}')


if __name__ == '__main__':
    main()
