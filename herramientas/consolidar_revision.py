#!/usr/bin/env python3
"""Consolida las hojas de revisión que devuelven los colegas (2026-11-27).

    python3 herramientas/consolidar_revision.py
        -> trabajo/revision_colegas/consolidado_revision.xlsx

Lee todos los .xlsx de trabajo/revision_colegas/descargas_*/ (los Excel de
tareas_revision_autores que devolvió cada uno). Para cada autor toma la hoja
con su apellido del archivo en que la llenó; si la llenó en más de uno, se
queda con el que tiene más contenido y lo avisa en «Recepción».

Hojas del consolidado:
  Léeme        qué es y cómo se usa.
  Recepción    quién devolvió, de qué archivo, avance y avisos.
  Observaciones todas las observaciones (y los comentarios de tarea con
               contenido), ordenadas por tomo, capítulo y página, con tema,
               coincidencias entre revisores y columnas para la decisión.
  Protocolo    las opiniones sobre los puntos de protocolo_vs_libro.
  Por capítulo cuántas observaciones hay por capítulo y revisor.

Al volver a correrlo se pierde lo escrito en «Decisión» y «Nota del editor»:
antes de decidir, copiar el consolidado con otro nombre o pedir que se
conserven esas columnas.
"""
import pathlib
import re
import subprocess
from collections import Counter, defaultdict

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

LIBRO = pathlib.Path(__file__).resolve().parent.parent
CARPETA = LIBRO / 'trabajo' / 'revision_colegas'
SALIDA = CARPETA / 'consolidado_revision.xlsx'

AUTORES = ['Baier', 'Vargas', 'Casanova', 'Poza', 'López', 'Uribe', 'Moreira',
           'Catipillán', 'Vallejos']

FUENTE = 'Arial'
VINO = '6F5A63'
F_TIT = Font(name=FUENTE, size=14, bold=True, color=VINO)
F_CAB = Font(name=FUENTE, size=10, bold=True, color='FFFFFF')
F_TXT = Font(name=FUENTE, size=10)
F_NEG = Font(name=FUENTE, size=10, bold=True)
R_CAB = PatternFill('solid', fgColor=VINO)
R_LLENAR = PatternFill('solid', fgColor='FFF2CC')
R_AVISO = PatternFill('solid', fgColor='FCE4E4')
LINEA = Side(style='thin', color='D0D0D0')
BORDE = Border(left=LINEA, right=LINEA, top=LINEA, bottom=LINEA)
ARRIBA = Alignment(vertical='top', wrap_text=True)

DECISIONES = '"Aplicar,No aplicar,Conversar,Ya corregido,Duda"'

# Páginas de preliminares sin número impreso en los PDF enviados (22-10-2026):
# página del PDF = número impreso + desfase. Algunos revisores anotaron el
# número impreso; se detecta por revisor y se pasa a página del PDF.
PLANTILLA = CARPETA / 'tareas_revision_autores.xlsx'
DESFASE = {'I': 22, 'II': 20}
PDF_TOMO2 = LIBRO / 'ediciones' / 'digital' / 'libro-tomo-II.pdf'   # el enviado (22-10)
PDF_TOMO1 = LIBRO / 'ediciones' / 'digital' / 'libro-tomo-I.pdf'    # rearmado; solo para pies de figura
CAPITULOS = LIBRO / 'texto' / 'capitulos'

# Bloques que se cierran juntos cuando todos sus revisores devolvieron.
BLOQUES = {
    'Nariz y vía aérea': ['H25', 'H26', 'H27', 'H28', 'H29', 'H30', 'H31', 'H32',
                          '35', '36', '37', '38'],
}


# --- lectura ---------------------------------------------------------------

def texto(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def leer_hoja(ws):
    """Tareas, observaciones y fila de cabecera de la hoja de un autor."""
    cab = [r for r in range(1, ws.max_row + 1) if texto(ws.cell(r, 1).value) == 'N.º']
    if len(cab) < 2:
        return None
    t0, o0 = cab[0], cab[1]
    tareas = []
    for r in range(t0 + 1, o0):
        fila = [texto(ws.cell(r, c).value) for c in range(1, 10)]
        if fila[0] and fila[3]:
            tareas.append(dict(n=fila[0], tomo=fila[1], cap=fila[2], titulo=fila[3],
                               paginas=fila[4], que=fila[5], con=fila[6],
                               estado=fila[7], comentario=fila[8], fila=r))
    obs = []
    vacias = 0
    for r in range(o0 + 1, min(ws.max_row, o0 + 2000) + 1):
        fila = [texto(ws.cell(r, c).value) for c in range(1, 11)]
        if not any(fila[1:]):
            vacias += 1
            if vacias > 50:
                break
            continue
        vacias = 0
        if not (fila[4] or fila[7] or fila[8] or fila[9]):
            continue                      # fila con tomo o tipo, sin observación
        obs.append(dict(n=fila[0], tomo=fila[1], cap=fila[2], pag=fila[3],
                        donde=fila[4], tipo=fila[5], grav=fila[6], obs=fila[7],
                        prop=' '.join(x for x in fila[8:10] if x), fila=r))
    return dict(nombre=texto(ws.cell(1, 1).value), tareas=tareas, obs=obs)


def contenido(h):
    """Cuánto llenó el autor: estados cambiados, comentarios y observaciones."""
    return (sum(t['estado'] not in ('', 'Pendiente') for t in h['tareas'])
            + sum(bool(t['comentario']) for t in h['tareas'])
            + 3 * len(h['obs']))


def recolectar():
    hojas = defaultdict(list)            # autor -> [(contenido, archivo, hoja)]
    for f in sorted(CARPETA.glob('descargas_*/*.xlsx')):
        wb = openpyxl.load_workbook(f)
        for au in AUTORES:
            if au not in wb.sheetnames:
                continue
            h = leer_hoja(wb[au])
            if h and contenido(h):
                hojas[au].append((contenido(h), f, h))
    return hojas


# --- normalización ---------------------------------------------------------

def cap_normal(cap, tomo, tareas):
    """'H1-Paso a Paso' -> 'H1'; 'Cap 1' -> '1'; título -> código de sus tareas."""
    c = texto(cap)
    if not c:
        return ''
    m = re.match(r'^([BH])\s*0*(\d+)', c, re.I)
    if m:
        return m.group(1).upper() + m.group(2)
    m = re.match(r'^(?:cap(?:ítulo|\.)?\s*)?0*(\d+)\b', c, re.I)
    if m:
        return m.group(1)
    for t in tareas:
        tit = t['titulo'].lower()
        if t['cap'] not in ('', '—') and (c.lower().startswith(tit[:18]) or tit.startswith(c.lower()[:18])):
            return t['cap']
    return c


def clave_cap(tomo, cap):
    m = re.match(r'^([BH])(\d+)$', cap)
    if m:
        return (0 if tomo == 'I' else 1, 0 if m.group(1) == 'B' else 1, int(m.group(2)))
    if cap.isdigit():
        return (0 if tomo == 'I' else 1, 2, int(cap))
    return (0 if tomo == 'I' else 1, 3, 0)


def rangos_globales():
    """{(tomo, cap): (primera, última)} del PDF enviado, de las tareas de todos."""
    r = {}
    wb = openpyxl.load_workbook(PLANTILLA)
    for au in AUTORES:
        h = leer_hoja(wb[au]) if au in wb.sheetnames else None
        for t in (h['tareas'] if h else []):
            m = re.match(r'(\d+)\D+(\d+)', t['paginas'])
            if m and t['tomo'] in DESFASE and t['cap'] not in ('', '—'):
                r[(t['tomo'], t['cap'])] = (int(m.group(1)), int(m.group(2)))
    return r


def numeros(pag):
    return [int(x) for x in re.findall(r'\d+', re.sub(r'\([^)]*\)', '', pag))]   # '174 (c.10)' -> 174


def cap_de_figura(donde):
    """'fig. 21.23' -> '21'; 'Figura H26.4' -> 'H26'."""
    m = re.search(r'\bfig(?:ura)?\.?\s*([BH]?)\s*(\d+)\s*\.\s*\d+', donde, re.I)
    return (m.group(1).upper() + m.group(2)) if m else ''


def usa_impresa(obs, rangos):
    """¿Este revisor anotó el número impreso? Compara cuántas páginas caen
    dentro de su capítulo tal cual y sumando el desfase."""
    tal, corrida = 0, 0
    for o in obs:
        k = (o['tomo'], o['cap'])
        ns = numeros(o['pag_anotada'])
        if k not in rangos or len(ns) != 1:
            continue
        a, b = rangos[k]
        tal += a <= ns[0] <= b
        corrida += a <= ns[0] + DESFASE[o['tomo']] <= b
    return corrida > tal


# --- ubicar en el libro (tomo II) -------------------------------------------

def espaciado(palabra):
    """Patrón que acepta la palabra con letras separadas ('C A S O')."""
    return r'\s?'.join(re.escape(c) for c in palabra)


def numero_espaciado(txt):
    return int(re.sub(r'\s', '', txt))


def indice_tomo2(rangos):
    """{página: dict(cap, caso, resolucion, figuras=[(num, pie)])} del PDF enviado."""
    if not PDF_TOMO2.exists():
        return {}
    txt = subprocess.run(['pdftotext', str(PDF_TOMO2), '-'], capture_output=True,
                         text=True, check=True).stdout
    cap_de_pag = {}
    for (tomo, cap), (a, b) in rangos.items():
        if tomo == 'II':
            for n in range(a, b + 1):
                cap_de_pag[n] = cap
    pat_caso = re.compile(espaciado('CASO') + r'\s+((?:\d\s?)+)\.\s?((?:\d\s?)+)')
    pat_res = re.compile(espaciado('Resolución') + r'\s+' + espaciado('de') + r'\s+' + espaciado('los') + r'\s+' + espaciado('casos'), re.I)
    pat_res_caso = re.compile(r'(?m)^Caso (\d+)\.(\d+)\s*$')
    pat_fig = re.compile(r'Figura (\d+\.\d+)\.\s*(.{0,80})', re.S)
    idx, actual, cap_ant, res = {}, None, None, False
    for i, p in enumerate(txt.split('\f'), 1):
        cap = cap_de_pag.get(i)
        if cap != cap_ant:
            actual, res, cap_ant = None, False, cap
        if pat_res.search(p):
            res = True
        if res:
            m = pat_res_caso.findall(p)
            if m:
                actual = f'{m[0][0]}.{m[0][1]}'
        else:
            m = pat_caso.findall(p)
            if m:
                actual = f'{numero_espaciado(m[-1][0])}.{numero_espaciado(m[-1][1])}'
        figs = [(f, re.sub(r'\s+', ' ', pie)) for f, pie in pat_fig.findall(p)
                if not pie.lstrip().startswith(('1.', '2.', '3.'))]   # subfiguras de emisiones
        empieza = bool(pat_caso.search(p)) and not res
        idx[i] = dict(cap=cap, caso=actual, resolucion=res, figuras=figs, empieza=empieza)
    return idx


def md_capitulo(cap):
    m = re.match(r'^([BH]?)(\d+)$', cap or '')
    if not m:
        return None
    f = sorted(CAPITULOS.glob(f'{m.group(1)}{int(m.group(2)):02d}-*.md'))
    return f[0] if f else None


def casos_md(cap):
    """{'6.1': (id de LabSim, línea del {{caso}}, línea de su resolución)} del .md."""
    f = md_capitulo(cap)
    if not f:
        return {}, None
    lineas = f.read_text(encoding='utf-8').split('\n')
    ids = [(i, m.group(1)) for i, l in enumerate(lineas, 1) for m in [re.match(r'\{\{caso\s+(\S+?)\}\}', l)] if m]
    res = {m.group(1): i for i, l in enumerate(lineas, 1) for m in [re.match(r'#+\s*Caso (\d+\.\d+)', l)] if m}
    out = {}
    for n, (lin, ident) in enumerate(ids, 1):
        k = f'{int(cap)}.{n}'
        out[k] = (ident, lin, res.get(k))
    return out, f


def linea_md(f, texto_buscado):
    """Primera línea del .md que contiene el texto (sin fijarse en espacios ni mayúsculas)."""
    if not f or len(texto_buscado) < 12:
        return None
    clave = re.sub(r'\s+', ' ', texto_buscado).strip().lower()
    for i, l in enumerate(f.read_text(encoding='utf-8').split('\n'), 1):
        if clave in re.sub(r'\s+', ' ', l).lower():
            return i
    return None


_PIES = {}


def pies_de_figura():
    """{'H25.3': 'pie…', '6.2': 'pie…'} de los dos PDF."""
    if not _PIES:
        for pdf in (PDF_TOMO1, PDF_TOMO2):
            if pdf.exists():
                txt = subprocess.run(['pdftotext', str(pdf), '-'], capture_output=True,
                                     text=True, check=True).stdout
                for num, pie in re.findall(r'Figura ([BH]?\d+(?:\.\d+)+)\.\s*(.{0,80})', txt, re.S):
                    _PIES.setdefault(num, re.sub(r'\s+', ' ', pie).strip())
    return _PIES


CITA = re.compile(r'[«"“]([^»"”]{12,})[»"”]')


def ubicar(d, idx):
    """Caso, paciente de LabSim, figura y archivo:línea de una observación del tomo II."""
    d.update(caso='', paciente='', figura='', md='')
    rel = lambda f, l: f'{f.relative_to(LIBRO)}:{l}' if f and l else ''
    texto_obs = ' '.join([d['donde'], d['obs'], d['prop']])
    # 1. cita textual: lo que está entre comillas y, si no hay, los trozos
    #    largos de la observación y de la propuesta (muchos copian el texto sin comillas)
    fmd = md_capitulo(d['cap'])
    candidatos = CITA.findall(texto_obs)
    for t in (d['obs'], d['prop']):
        candidatos += [x.strip(' .') for x in re.split(r'--|[.?!:;]\s', t) if len(x.strip()) >= 15]
    for c in candidatos:
        l = linea_md(fmd, c[:60])
        if l:
            d['md'] = rel(fmd, l)
            break
    m = re.search(r'\bfig(?:ura)?\.?\s*([BH]?\d+(?:\s*\.\s*\d+)+)', d['donde'], re.I)
    if m and not d['md']:
        num = re.sub(r'\s', '', m.group(1)).upper()
        pie = pies_de_figura().get(num, '')
        if pie:
            d['figura'] = f'Fig. {num}: {pie[:60]}'
            f2 = md_capitulo(num.rsplit('.', 1)[0])
            l = linea_md(f2, pie.split(':')[0][:40]) or linea_md(f2, pie[:40])
            if l:
                d['md'] = rel(f2, l)
    if d['tomo'] != 'II' or not d['pags']:
        return
    # 2. por página: caso y figura
    casos, pacientes, lugares = [], [], []
    for n in d['pags']:
        info = idx.get(n)
        if not info or not info['caso']:
            continue
        cap_c = info['caso'].split('.')[0]
        cm, fm = casos_md(cap_c)
        etiqueta = info['caso'] + (' (resolución)' if info['resolucion'] else '')
        if etiqueta not in casos:
            casos.append(etiqueta)
        if info['caso'] in cm:
            ident, lin, lres = cm[info['caso']]
            if ident not in pacientes:
                pacientes.append(ident)
            lugares.append(rel(fm, lres if info['resolucion'] else lin))
    d['caso'] = ', '.join(casos)
    d['paciente'] = ', '.join(pacientes)
    if len(d['pags']) == 1:
        info = idx.get(d['pags'][0], {})
        m = re.search(r'\bfig(?:ura)?\.?\s*(\d+)\s*\.\s*(\d+)', d['donde'], re.I)
        figs = info.get('figuras', [])
        if m:
            num = f'{m.group(1)}.{m.group(2)}'
            figs = [x for x in figs if x[0] == num] or [(num, '')]
        elif 'otoscop' in texto_obs.lower() or 'tímpano' in texto_obs.lower():
            figs = []
            d['figura'] = 'Otoscopía de la ficha del caso' if info.get('empieza') else ''
        if figs:
            d['figura'] = '; '.join(f'Fig. {f}' + (f': {pie[:60]}' if pie else '') for f, pie in figs)
            if len(figs) == 1 and figs[0][1] and not d['md']:
                cm, fm = casos_md(figs[0][0].split('.')[0])
                l = linea_md(fm, figs[0][1].split(':')[0][:40] + ':' if ':' in figs[0][1] else figs[0][1][:40])
                if l:
                    d['md'] = rel(fm, l)
    if not d['md'] and lugares:
        d['md'] = ', '.join(dict.fromkeys(lugares))


def tema(o):
    t = ' '.join([o['donde'], o['obs'], o['prop']]).lower()
    if 'otoscop' in t and re.search(r'cambiad|misma del|oído izquierdo|oído derecho|son derecha|de oi\b|de od\b|oi y corregir', t):
        return 'Otoscopia: lado cambiado'
    if 'otoscop' in t or 'tímpano' in t:
        return 'Otoscopia: falta o mejorar'
    if 'ldl' in t and 'no corresponde' in t:
        return 'LDL sin indicación'
    if 'ldl' in t or 'ptp' in t:
        return 'LDL / PTP en audiograma'
    if re.search(r'enmascar|masking|\bmsk\b', t):
        return 'Enmascaramiento'
    if re.search(r'\bsdt\b|\bsrt\b|\bumd\b|fowler', t):
        return 'Logoaudiometría y supraliminares'
    if 'página en blanco' in t:
        return 'Página en blanco'
    if o['tipo'].startswith('Figura'):
        return 'Figura o tabla'
    if o['tipo'] in ('Redacción', 'Errata'):
        return 'Redacción o errata'
    return o['tipo'] or 'Otro'


TRIVIALES = re.compile(r'^(sin (observaciones|comentarios)\.?|ver observaci[oó]n(es)?\b.*)$', re.I)


# --- escritura -------------------------------------------------------------

def tabla(ws, fila, cabeceras, filas, anchos, llenar=()):
    for j, c in enumerate(cabeceras, 1):
        x = ws.cell(fila, j, c)
        x.font, x.fill, x.alignment, x.border = F_CAB, R_CAB, ARRIBA, BORDE
    for i, valores in enumerate(filas, fila + 1):
        for j, v in enumerate(valores, 1):
            x = ws.cell(i, j, v)
            x.font, x.alignment, x.border = F_TXT, ARRIBA, BORDE
            if j in llenar:
                x.fill = R_LLENAR
    for j, a in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(j)].width = a
    ws.freeze_panes = ws.cell(fila + 1, 1)
    if filas:
        ws.auto_filter.ref = f'A{fila}:{get_column_letter(len(cabeceras))}{fila + len(filas)}'


def hoja_bloque(wb, nombre, caps, hojas, plantilla, datos, filas_prot):
    """Cobertura, protocolo y observaciones de un grupo de capítulos."""
    ws = wb.create_sheet(nombre[:31])
    ws['A1'] = f'Bloque «{nombre}»'
    ws['A1'].font = F_TIT
    cobertura, faltan = [], set()
    for cap in caps:
        for au in AUTORES:
            h = leer_hoja(plantilla[au]) if au in plantilla.sheetnames else None
            for t in (h['tareas'] if h else []):
                if t['cap'] != cap or 'protocolo_vs_libro' in t['titulo']:
                    continue
                rol = 'Casos' if t['que'].startswith('Revisor') else 'Autor'
                if au in hojas:
                    tt = next((x for x in hojas[au][0][2]['tareas'] if x['n'] == t['n']), t)
                    estado, com = tt['estado'], tt['comentario']
                else:
                    estado, com = 'No devolvió', ''
                    faltan.add(au)
                n = sum(1 for d in datos if d['au'] == au and d['cap'] == cap and d['origen'] == 'Observación')
                cobertura.append([t['tomo'], cap, t['titulo'], au, rol, t['con'], estado, com, n])
    ws['A2'] = ('Completo: todos los que tienen tareas en estos capítulos devolvieron su hoja.'
                if not faltan else f'Falta que devuelvan: {", ".join(sorted(faltan, key=AUTORES.index))}.')
    ws['A2'].font = F_NEG
    tabla(ws, 4, ['Tomo', 'Capítulo', 'Título', 'Revisor', 'Rol', 'Comparte con', 'Estado',
                  'Comentario de la tarea', 'Observaciones'], cobertura,
          [6, 9, 34, 11, 8, 18, 12, 60, 13])
    for r in range(5, 5 + len(cobertura)):
        if ws.cell(r, 7).value != 'Listo':
            ws.cell(r, 7).fill = R_AVISO
    r0 = 6 + len(cobertura)
    ws.cell(r0, 1, 'Puntos de protocolo').font = F_TIT
    prot = [f for f in filas_prot if f[1] in caps]
    for j, c in enumerate(['Revisor', 'Capítulo', 'Punto', 'Qué se pedía', 'Estado', 'Opinión'], 1):
        x = ws.cell(r0 + 1, j, c)
        x.font, x.fill, x.alignment, x.border = F_CAB, R_CAB, ARRIBA, BORDE
    for i, f in enumerate(prot, r0 + 2):
        for j, v in enumerate(f[:6], 1):
            x = ws.cell(i, j, v)
            x.font, x.alignment, x.border = F_TXT, ARRIBA, BORDE
        if not f[5]:
            ws.cell(i, 6, 'Sin opinión').fill = R_AVISO
    r0 = r0 + 3 + len(prot)
    ws.cell(r0, 1, 'Observaciones del bloque (el ID es el de la hoja «Observaciones»)').font = F_TIT
    cab = ['ID', 'Revisor', 'Capítulo', 'Caso', 'Página del PDF', 'Dónde', 'Tipo', 'Gravedad',
           'Observación', 'Propuesta y fuente', 'En el .md', 'Aviso']
    for j, c in enumerate(cab, 1):
        x = ws.cell(r0 + 1, j, c)
        x.font, x.fill, x.alignment, x.border = F_CAB, R_CAB, ARRIBA, BORDE
    i = r0 + 2
    for k, d in enumerate(datos, 1):
        if d['cap'] not in caps:
            continue
        for j, v in enumerate([k, d['au'], d['cap'], d['caso'], d['pag'], d['donde'], d['tipo'],
                               d['grav'], d['obs'], d['prop'], d['md'], d['aviso']], 1):
            x = ws.cell(i, j, v)
            x.font, x.alignment, x.border = F_TXT, ARRIBA, BORDE
        i += 1
    ws.freeze_panes = None
    ws.auto_filter.ref = None


def main():
    hojas = recolectar()
    wb = openpyxl.Workbook()

    # Léeme
    ws = wb.active
    ws.title = 'Léeme'
    ws['A1'] = 'Consolidado de la revisión de colegas (primera versión del libro)'
    ws['A1'].font = F_TIT
    lineas = [
        ('Qué es', 'Todo lo que los colegas anotaron en su hoja de tareas_revision_autores.xlsx, junto en un solo lugar. Lo arma herramientas/consolidar_revision.py desde trabajo/revision_colegas/descargas_*/.'),
        ('Recepción', 'Quién devolvió, de qué archivo se tomó su hoja, cuánto avanzó y lo que llama la atención (versiones repetidas, observaciones anunciadas que no están, puntos sin responder).'),
        ('Observaciones', 'Una fila por observación. «Origen» dice si viene de la tabla de observaciones o del comentario de una tarea. «Tema» agrupa lo repetido (por ejemplo, otoscopias con el lado cambiado). «Coincide con» marca otro revisor que anotó la misma página.'),
        ('Decidir', 'Las columnas amarillas son las del editor: «Decisión» (Aplicar, No aplicar, Conversar, Ya corregido, Duda) y «Nota del editor».'),
        ('Páginas', '«Página del PDF» es la del PDF enviado el 22-10 (el tomo I se rearmó después y ya no calza). Algunos anotaron el número impreso al pie; el script lo detecta y suma los preliminares (tomo I +22, tomo II +20). «Página anotada» es lo que escribió el revisor. Si la página sigue fuera del capítulo, o si el capítulo se corrigió por el número de figura, se dice en «Aviso».'),
        ('Ojo', 'Si se vuelve a correr el script, el archivo se rehace y se pierden las decisiones: copiarlo antes con otro nombre.'),
    ]
    for i, (a, b) in enumerate(lineas, 3):
        ws.cell(i, 1, a).font = F_NEG
        ws.cell(i, 2, b).font = F_TXT
        ws.cell(i, 2).alignment = ARRIBA
    ws.column_dimensions['A'].width = 16
    ws.column_dimensions['B'].width = 110

    # Recepción + observaciones
    recep, filas_obs, filas_prot = [], [], []
    for au in AUTORES:
        if au not in hojas:
            recep.append([au, '', 'No', '', '', '', '', ''])
            continue
        hojas[au].sort(key=lambda x: -x[0])
        _, f, h = hojas[au][0]
        avisos = []
        if len(hojas[au]) > 1:
            otros = ', '.join(x[1].name for x in hojas[au][1:])
            avisos.append(f'Llenó su hoja en más de un archivo; se usa el más completo. Otros: {otros}.')
            for _, f2, h2 in hojas[au][1:]:
                e1 = {t['n']: t['estado'] for t in h['tareas']}
                for t in h2['tareas']:
                    if t['estado'] != e1.get(t['n']) and t['estado'] != 'Pendiente':
                        avisos.append(f'En {f2.name} la tarea {t["n"]} está «{t["estado"]}» y en el usado «{e1.get(t["n"])}».')
        nums = sorted(int(o['n']) for o in h['obs'] if o['n'].isdigit())
        faltan = sorted(set(range(1, nums[-1] + 1)) - set(nums)) if nums else []
        if faltan:
            avisos.append(f'Saltos en la numeración de observaciones: {", ".join(map(str, faltan))}.')
        listas = sum(t['estado'] == 'Listo' for t in h['tareas'])
        prot_sin = 0
        rangos = {}
        for t in h['tareas']:
            m = re.match(r'(\d+)\D+(\d+)', t['paginas'])
            if m and t['cap'] not in ('', '—'):
                rangos[t['cap']] = (int(m.group(1)), int(m.group(2)))
            if 'protocolo_vs_libro' in t['titulo']:
                filas_prot.append([au, t['cap'], t['titulo'].replace('protocolo_vs_libro, ', ''),
                                   t['que'], t['estado'], t['comentario'], '', ''])
                prot_sin += not t['comentario']
                continue
            if t['comentario'] and not TRIVIALES.match(t['comentario']):
                o = dict(n=f'T{t["n"]}', tomo=t['tomo'], cap=t['cap'] if t['cap'] != '—' else '',
                         pag='', donde=f'Comentario de la tarea {t["n"]}: {t["titulo"]}', tipo='',
                         grav='', obs=t['comentario'], prop='')
                filas_obs.append((au, 'Comentario de tarea', o, {}))
            if re.search(r'señalado abajo|ver abajo', t['comentario'], re.I):
                if not any(cap_normal(o['cap'], o['tomo'], h['tareas']) == t['cap'] for o in h['obs']):
                    avisos.append(f'La tarea {t["n"]} (cap. {t["cap"]}) dice «{t["comentario"]}», pero no hay observaciones de ese capítulo.')
        if prot_sin:
            avisos.append(f'{prot_sin} punto(s) de protocolo sin opinión.')
        for o in h['obs']:
            filas_obs.append((au, 'Observación', o, rangos))
        recep.append([au, h['nombre'], 'Sí', f.name, f'{listas} de {len(h["tareas"])}',
                      len(h['obs']), sum(1 for x in filas_obs if x[0] == au and x[1] == 'Comentario de tarea'),
                      ' '.join(avisos)])

    ws = wb.create_sheet('Recepción')
    ws['A1'] = 'Quién devolvió su hoja'
    ws['A1'].font = F_TIT
    tabla(ws, 3, ['Hoja', 'Nombre', 'Devolvió', 'Archivo usado', 'Tareas listas',
                  'Observaciones', 'Comentarios de tarea con contenido', 'Avisos'],
          recep, [12, 28, 10, 34, 13, 14, 16, 90])
    for r in range(4, 4 + len(recep)):
        if ws.cell(r, 3).value == 'No':
            for c in range(1, 9):
                ws.cell(r, c).fill = R_AVISO

    # normalizar, ordenar y cruzar
    rangos = rangos_globales()
    datos = []
    for au, origen, o, _ in filas_obs:
        tareas = hojas[au][0][2]['tareas']
        tomo = o['tomo']
        cap = cap_normal(o['cap'], tomo, tareas)
        avisos = []
        fig = cap_de_figura(o['donde'])
        if fig and fig != cap:
            avisos.append(f'Capítulo según la figura ({fig}); anotó «{o["cap"]}».')
            cap = fig
        datos.append(dict(au=au, origen=origen, n=o['n'], tomo=tomo, cap=cap,
                          pag_anotada=o['pag'], donde=o['donde'], tipo=o['tipo'], grav=o['grav'],
                          obs=o['obs'], prop=o['prop'], tema=tema(o), avisos=avisos))
    impresa = {au for au in hojas
               if usa_impresa([d for d in datos if d['au'] == au and d['origen'] == 'Observación'], rangos)}
    for d in datos:
        ns = numeros(d['pag_anotada'])
        if d['au'] in impresa and d['tomo'] in DESFASE and ns:
            ns = [n + DESFASE[d['tomo']] for n in ns]
            d['avisos'].insert(0, f'Anotó el número impreso ({d["pag_anotada"]}); pasado a página del PDF (+{DESFASE[d["tomo"]]}).')
        d['pags'] = ns
        d['pag'] = ns[0] if len(ns) == 1 else ', '.join(map(str, ns))
        k = (d['tomo'], d['cap'])
        if k in rangos and len(ns) == 1 and not rangos[k][0] <= ns[0] <= rangos[k][1]:
            d['avisos'].append(f'Página fuera del capítulo {d["cap"]} en el PDF enviado ({rangos[k][0]}–{rangos[k][1]}).')
        d['aviso'] = ' '.join(d['avisos'])
    idx = indice_tomo2(rangos)
    for d in datos:
        ubicar(d, idx)
    por_pag = defaultdict(list)
    for d in datos:
        for n in d['pags']:
            por_pag[(d['tomo'], n)].append(d)
    for d in datos:
        otros = []
        for n in d['pags']:
            otros += [x for x in por_pag[(d['tomo'], n)] if x['au'] != d['au'] and x not in otros]
        d['coincide'] = ', '.join(f'{x["au"]} {x["n"]}' for x in otros)
    datos.sort(key=lambda d: (clave_cap(d['tomo'], d['cap']),
                              d['pags'][0] if d['pags'] else 99999,
                              AUTORES.index(d['au']), d['n']))

    ws = wb.create_sheet('Observaciones')
    cab = ['ID', 'Revisor', 'N.º del revisor', 'Origen', 'Tomo', 'Capítulo', 'Caso',
           'Paciente (LabSim)', 'Figura', 'En el .md', 'Página del PDF', 'Página anotada',
           'Dónde', 'Tipo', 'Gravedad', 'Tema', 'Observación', 'Propuesta y fuente',
           'Coincide con', 'Aviso', 'Decisión', 'Nota del editor']
    filas = [[i, d['au'], d['n'], d['origen'], d['tomo'], d['cap'], d['caso'], d['paciente'],
              d['figura'], d['md'], d['pag'], d['pag_anotada'], d['donde'], d['tipo'],
              d['grav'], d['tema'], d['obs'], d['prop'], d['coincide'], d['aviso'], '', '']
             for i, d in enumerate(datos, 1)]
    tabla(ws, 1, cab, filas, [5, 11, 8, 13, 6, 9, 10, 20, 30, 34, 9, 9, 26, 15, 11, 22,
                              50, 50, 14, 30, 13, 30], llenar=(21, 22))
    dv = DataValidation(type='list', formula1=DECISIONES, allow_blank=True)
    ws.add_data_validation(dv)
    if filas:
        dv.add(f'U2:U{len(filas) + 1}')
    for r in range(2, len(filas) + 2):
        if ws.cell(r, 20).value:
            ws.cell(r, 20).fill = R_AVISO

    ws = wb.create_sheet('Por caso')
    ws['A1'] = 'Observaciones por caso (paciente de LabSim): lo que hay que corregir en cada uno'
    ws['A1'].font = F_TIT
    por_caso = defaultdict(list)
    for i, d in enumerate(datos, 1):
        pacs = [x.strip() for x in d['paciente'].split(',') if x.strip()]
        casos = [x.strip() for x in d['caso'].split(',') if x.strip()]
        for pac, caso in zip(pacs, [c for c in casos if 'resolución' not in c] or casos):
            por_caso[(caso.split(' ')[0], pac)].append((i, d))
    filas = []
    for (caso, pac), lista in sorted(por_caso.items(),
                                     key=lambda x: tuple(int(n) for n in x[0][0].split('.'))):
        temas_c = Counter(d['tema'] for _, d in lista)
        cm, fm = casos_md(caso.split('.')[0])
        lin = cm.get(caso, (None, None, None))[1]
        filas.append([caso, pac, f'{fm.relative_to(LIBRO)}:{lin}' if fm and lin else '',
                      len(lista), ', '.join(sorted({d['au'] for _, d in lista}, key=AUTORES.index)),
                      '; '.join(f'{t} ({n})' for t, n in temas_c.most_common()),
                      ', '.join(str(i) for i, _ in lista)])
    tabla(ws, 3, ['Caso', 'Paciente (LabSim)', 'En el .md', 'Observaciones', 'Revisores',
                  'Temas', 'ID en «Observaciones»'], filas, [8, 30, 44, 13, 22, 60, 30])

    ws = wb.create_sheet('Por caso')
    ws['A1'] = 'Observaciones por caso (paciente de LabSim): lo que hay que corregir en cada uno'
    ws['A1'].font = F_TIT
    por_caso = defaultdict(list)
    for i, d in enumerate(datos, 1):
        pacs = [x.strip() for x in d['paciente'].split(',') if x.strip()]
        casos = [x.strip() for x in d['caso'].split(',') if x.strip()]
        for pac, caso in zip(pacs, [c for c in casos if 'resolución' not in c] or casos):
            por_caso[(caso.split(' ')[0], pac)].append((i, d))
    filas = []
    for (caso, pac), lista in sorted(por_caso.items(),
                                     key=lambda x: tuple(int(n) for n in x[0][0].split('.'))):
        temas_c = Counter(d['tema'] for _, d in lista)
        cm, fm = casos_md(caso.split('.')[0])
        lin = cm.get(caso, (None, None, None))[1]
        filas.append([caso, pac, f'{fm.relative_to(LIBRO)}:{lin}' if fm and lin else '',
                      len(lista), ', '.join(sorted({d['au'] for _, d in lista}, key=AUTORES.index)),
                      '; '.join(f'{t} ({n})' for t, n in temas_c.most_common()),
                      ', '.join(str(i) for i, _ in lista)])
    tabla(ws, 3, ['Caso', 'Paciente (LabSim)', 'En el .md', 'Observaciones', 'Revisores',
                  'Temas', 'ID en «Observaciones»'], filas, [8, 30, 44, 13, 22, 60, 30])

    plantilla = openpyxl.load_workbook(PLANTILLA)
    for nombre, caps in BLOQUES.items():
        hoja_bloque(wb, nombre, caps, hojas, plantilla, datos, filas_prot)

    ws = wb.create_sheet('Protocolo')
    ws['A1'] = 'Opiniones sobre protocolo_vs_libro'
    ws['A1'].font = F_TIT
    tabla(ws, 3, ['Revisor', 'Capítulo', 'Punto', 'Qué se pedía', 'Estado', 'Opinión',
                  'Decisión', 'Nota del editor'],
          filas_prot, [11, 12, 50, 30, 11, 60, 13, 30], llenar=(7, 8))
    dv = DataValidation(type='list', formula1='"Vuelve al protocolo,Se deja como está,Se conversa"', allow_blank=True)
    ws.add_data_validation(dv)
    if filas_prot:
        dv.add(f'G4:G{len(filas_prot) + 3}')

    ws = wb.create_sheet('Por capítulo')
    ws['A1'] = 'Observaciones por capítulo y revisor'
    ws['A1'].font = F_TIT
    revisores = [a for a in AUTORES if a in hojas]
    cuenta = Counter((d['tomo'], d['cap'], d['au']) for d in datos)
    caps = sorted({(d['tomo'], d['cap']) for d in datos}, key=lambda x: clave_cap(*x))
    filas = [[t, c] + [cuenta.get((t, c, a), 0) or '' for a in revisores]
             + [sum(cuenta.get((t, c, a), 0) for a in revisores)] for t, c in caps]
    tabla(ws, 3, ['Tomo', 'Capítulo'] + revisores + ['Total'], filas,
          [7, 10] + [12] * len(revisores) + [8])
    temas = Counter(d['tema'] for d in datos)
    r0 = 5 + len(filas)
    ws.cell(r0, 1, 'Por tema').font = F_NEG
    for i, (t, n) in enumerate(temas.most_common(), r0 + 1):
        ws.cell(i, 1, t).font = F_TXT
        ws.cell(i, 3, n).font = F_TXT

    wb.save(SALIDA)
    print(f'{SALIDA.relative_to(LIBRO)}: {len(datos)} observaciones de {len(revisores)} revisores; '
          f'{len(filas_prot)} puntos de protocolo')
    for fila in recep:
        print(' ', fila[0], fila[2], fila[3], fila[4], fila[5], '|', fila[7])
    print('  temas:', dict(temas.most_common()))


if __name__ == '__main__':
    main()
