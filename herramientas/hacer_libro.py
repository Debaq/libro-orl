#!/usr/bin/env python3
"""Arma el PDF del libro desde capitulos/*.md, por piezas.

Lo normal es armar solo lo que cambió (todo sale a salida/):

    python3 herramientas/hacer_libro.py 11              -> salida/capitulo-11.pdf (también H4, B2...)
    python3 herramientas/hacer_libro.py prelim          -> salida/prelim.pdf (todas las preliminares)
    python3 herramientas/hacer_libro.py prelim prologo  -> salida/prelim-prologo.pdf (una o varias)
    python3 herramientas/hacer_libro.py portadas        -> salida/portadas.pdf (portada, portadilla,
                                                           portada interior, créditos, autores y
                                                           contraportada); con --tomo I o II, las del tomo
    python3 herramientas/hacer_libro.py indice          -> salida/indice.pdf (sin números de página)
    python3 herramientas/hacer_libro.py parte III       -> salida/parte-III.pdf (separador y sus
                                                           capítulos, con la caché del armado
                                                           incremental); también: parte bases,
                                                           parte herramientas
    python3 herramientas/hacer_libro.py frente          -> cambia preliminares y portadas en libro.pdf,
                                                           libro-tomo-I.pdf y -II.pdf; los capítulos
                                                           van como estén en la caché, sin componer
                                                           ninguno aunque hayan cambiado

El libro entero solo se arma si se pide (él, 2026-10-19: "no quiero que
estemos haciendo libros completos sino por capítulos y partes"):

    ... --completo                                      -> libro.pdf (la edición de tapa dura en un tomo)
    ... --completo --tomo I (o II), --completo --tomos  -> libro-tomo-I.pdf, -II.pdf
    ... --completo --solo-frente                        -> solo portada, índice y contraportada, sin
                                                           recomponer capítulos (un cambio de portada)

Cada {{caso <nombre>}} del capítulo se expande a la ficha del paciente:
encabezado, antecedentes del caso, otoscopía y las figuras del motor
(figuras/salida/<nombre>_*.svg, en el orden del pedido; hay que haberlas
hecho antes con figuras/hacer_figuras.py). Los "> ✍ ..." son huecos para el
texto del autor y salen marcados en el PDF, para que no se escapen.

Mismo diagramador que el manual (markdown + WeasyPrint, fuentes del manual).
"""
import html
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

import markdown

AQUI = pathlib.Path(__file__).resolve().parent        # docs/libro/herramientas
LIBRO = AQUI.parent                                   # docs/libro
TEXTO = LIBRO / 'texto'                               # capítulos, preliminares e índice
MATERIAL = LIBRO / 'material'                         # casos, figuras, ilustraciones, fotos, logos
RAIZ = MATERIAL / 'labsim'   # copia de los recursos de LabSim que usa el armado (material/labsim/LEEME.md)
SALIDA = LIBRO / 'salida'                             # PDF de capítulos sueltos (no se versiona)
DIGITAL = LIBRO / 'ediciones' / 'digital'            # libro.pdf y los dos tomos A4 (no se versionan)
CAPITULOS = TEXTO / 'capitulos'
CASOS = MATERIAL / 'casos'
SALIDA_FIG = MATERIAL / 'figuras' / 'salida'
ROSTROS = MATERIAL / 'rostros'
OTOSCOPIAS = MATERIAL / 'otoscopias'
FUENTES = RAIZ / 'docs' / 'manual' / 'fuentes'
CASOS_DEMO = RAIZ / 'docs' / 'manual' / 'capturas' / 'casos_demo.json'

# Formato de página. 'a4': para imprimir y anillar ya (margen interior más
# ancho del lado del anillado, alternando páginas pares e impares). 'libro':
# para enviar a imprenta; el tamaño se ajusta al libro de referencia cuando se
# decida (python3 docs/libro/herramientas/hacer_libro.py --formato libro).
FORMATOS = {
    'a4': {'tamano': 'A4', 'interior': '24mm', 'exterior': '14mm', 'arriba': '17mm', 'abajo': '18mm'},
    'libro': {'tamano': '210mm 280mm', 'interior': '22mm', 'exterior': '15mm', 'arriba': '18mm', 'abajo': '20mm'},
}
FORMATO = FORMATOS['a4']

# Tipografía del texto corrido. 'actual' es la de siempre; las otras se
# prueban con LIBRO_TIPO=<clave> para comparar páginas (2026-10-16: él pidió
# bajar el total de páginas sin dejar el A4).
TIPOS = {
    'actual': None,
    'sans9': {'familia': "'Plus Jakarta Sans', sans-serif", 'tam': '9pt', 'interlinea': '1.42', 'gap': '6mm'},
    'serif10': {'familia': "'Source Serif 4', Georgia, serif", 'tam': '10pt', 'interlinea': '1.32', 'gap': '6mm'},
    'serif95': {'familia': "'Source Serif 4', Georgia, serif", 'tam': '9.5pt', 'interlinea': '1.3', 'gap': '6mm'},
}
TIPO = TIPOS[os.environ.get('LIBRO_TIPO', 'serif95')]   # elegido por él el 2026-10-16
# Orden de las figuras del motor: 'actual' (figura arriba, globos abajo, a todo
# el ancho) o 'lado' (figura y globos lado a lado: usa el blanco a los costados).
ORDEN = os.environ.get('LIBRO_ORDEN', 'lado')   # elegido por él el 2026-10-16

# Título elegido por él el 2026-10-15: un solo libro que crece por secciones
# (audición, equilibrio, nariz, rehabilitación). Los simuladores (LabSim,
# trainHIT, labyrinthus3d) son herramientas de apoyo, no el título.
TITULO = 'Evaluación y rehabilitación en otorrinolaringología'
BAJADA = 'Un libro de casos clínicos'
# Autores (él, 2026-10-17). En la portada y la contraportada, solo los
# apellidos compuestos, todos iguales y por orden alfabético (no quiso al
# editor destacado en la portada); el editor va primero y rotulado en la
# portada interior y los créditos. El nombre
# completo, en la portada interior, los créditos y la página de autores.
# Títulos (él, 2026-10-17: "todos tecnólogos médicos"); grados y afiliación
# leídos de cada ORCID público. falta = lo que todavía no se sabe.
UACH_PM = 'Escuela de Tecnología Médica, Universidad Austral de Chile, Sede Puerto Montt'
TECMEDHUB = 'TecMedHub'   # segunda afiliación (él, 2026-10-19): Baier, López, Uribe, Catipillán, Vargas
AUTORES = {
    'baier': dict(nombre='Nicolás', apellidos='Baier-Quezada', rol='Editor',
                  areas='Electrofisiología, física acústica y salud ocupacional',
                  titulo=['Tecnólogo Médico', 'Magíster en Neurociencias Cognitivas', 'Doctor (c) en Bioingeniería'],
                  afiliacion=[UACH_PM, TECMEDHUB], orcid='0000-0003-2818-0990'),
    'casanova': dict(nombre='Geovana', apellidos='Casanova-Torres', areas='Audífonos y procesamiento auditivo central',
                     titulo=['Tecnóloga Médica'], afiliacion=UACH_PM, orcid='0009-0009-7163-8099'),
    'catipillan': dict(nombre='Benjamín', apellidos='Catipillán-Ulloa', rol='Revisor general de los casos clínicos',
                       titulo=['Tecnólogo Médico'], orcid='0009-0007-1411-3638',
                       afiliacion=['Independiente. Trabaja en un proyecto ANID adjudicado a la Universidad Austral de Chile', TECMEDHUB]),
    'lopez': dict(nombre='Fernanda', apellidos='López-Moncada', areas='Fisiología e histología',
                  titulo=['Tecnóloga Médica', 'Doctora en Ciencias Biomédicas'],
                  afiliacion=[UACH_PM, TECMEDHUB], orcid='0000-0002-0810-7684'),
    'poza': dict(nombre='Pablo', apellidos='Poza-Nauto', areas='Evaluación y rehabilitación vestibular',
                 titulo=['Tecnólogo Médico', 'Máster en Neurociencia Aplicada mención Neurotología'],
                 afiliacion=UACH_PM, orcid='0009-0006-1364-4990'),
    'uribe': dict(nombre='Vanessa', apellidos='Uribe-Hernández', areas='Audiología y rinología',
                  titulo=['Tecnóloga Médica', 'Máster en Inteligencia Artificial en Salud'],
                  afiliacion=[UACH_PM, TECMEDHUB], orcid='0009-0003-0795-7921'),
    'vargas': dict(nombre='Cristina', apellidos='Vargas-Bustamante', areas='Audiología y electrofisiología',
                   titulo=['Tecnóloga Médica', 'Máster MBA en Gestión Clínica, Dirección Médica y Asistencial (TECh, España)'],
                   afiliacion=[UACH_PM, TECMEDHUB], falta='ORCID'),
    'vallejos': dict(nombre='Jocelyn', apellidos='Vallejos-Sandoval', rol='Revisora de los casos clínicos',
                     titulo=['Tecnóloga Médica'], falta='ORCID y afiliación (por confirmar)'),
    'moreira': dict(nombre='Carlos', apellidos='Moreira-Quichahual', areas='Espirometría, sueño y salud ocupacional',
                    titulo=['Licenciado en Tecnología Médica'], orcid='0009-0000-8205-726X',
                    afiliacion='Cesfam Piedra del Águila, Municipalidad de Angol'),
}
EDITOR = 'baier'
# Revisión de los casos de los capítulos clínicos, mitad y mitad y mezclada
# (él, 2026-10-22: "que cada uno revise de cada área y no sea tedioso"):
# alternados dentro de cada parte, 72 casos cada uno.
REVISORES_CASOS = {'catipillan': [1, 3, 5, 7, 9, 11, 13, 16, 18, 20, 21, 23, 25, 27, 29, 31, 34, 35, 37],
                   'vallejos': [2, 4, 6, 8, 10, 12, 14, 15, 17, 19, 22, 24, 26, 28, 30, 32, 33, 36, 38]}


def revisor_casos(cap):
    return next(k for k, caps in REVISORES_CASOS.items() if int(cap) in caps)


def _autoria():
    """Capítulo -> autores, según en qué es experto cada uno (él, 2026-10-17)."""
    a = {'B1': ['baier', 'catipillan', 'uribe'], 'B2': ['lopez'], 'B3': ['lopez'], 'B4': ['baier'], 'B5': ['casanova'],
         'H12': ['poza', 'baier'], 'H15': ['casanova'], 'H24': ['baier', 'moreira']}
    for n in range(1, 9):
        a[f'H{n}'] = ['uribe', 'vargas']                 # audiología
    for n in (9, 10, 11, 13, 14):
        a[f'H{n}'] = ['vargas', 'baier']                 # electrofisiología
    for n in range(16, 21):
        a[f'H{n}'] = ['poza']                            # vestibular
    for n in (21, 22, 23):
        a[f'H{n}'] = ['casanova']                        # audífonos
    for n in (25, 26, 27, 28, 29):
        a[f'H{n}'] = ['uribe']                           # nasal
    for n in (30, 31, 32):
        a[f'H{n}'] = ['uribe', 'moreira']                # espirometría y sueño (él, 2026-10-18)
    for n in (1, 2, 3, 4, 5, 7, 8, 10, 19):
        a[str(n)] = ['uribe', 'vargas']
    a['6'] = ['uribe', 'vargas', 'baier']                # ruido: también salud ocupacional
    for n in (9, 11, 12, 13, 14, 15, 16, 17, 18):
        a[str(n)] = ['vargas', 'baier']
    a['20'] = ['poza', 'baier']
    for n in (21, 22, 23, 24, 25, 26, 27, 31, 32):
        a[str(n)] = ['poza']
    for n in (28, 29, 30):
        a[str(n)] = ['casanova']
    for n in (33, 34):
        a[str(n)] = ['baier', 'moreira']                 # salud ocupacional (él, 2026-10-19)
    for n in (35, 36):
        a[str(n)] = ['uribe']
    for n in (37, 38):
        a[str(n)] = ['uribe', 'moreira']                 # nariz y pulmón, sueño (él, 2026-10-22)
    return {cap: firma_ordenada(aut) for cap, aut in a.items()}


# Quién va primero en la firma de un capítulo cuando están los dos (él,
# 2026-10-19). No cambiarlo sin preguntarle.
PRIMERO = [('baier', 'vargas'), ('vargas', 'uribe'), ('moreira', 'uribe')]


def firma_ordenada(autores):
    autores = list(autores)
    cambio = True
    while cambio:
        cambio = False
        for x, y in PRIMERO:
            if x in autores and y in autores and autores.index(x) > autores.index(y):
                autores.insert(autores.index(y), autores.pop(autores.index(x)))   # x justo antes de y
                cambio = True
    return autores


AUTORIA = _autoria()


def nombre_completo(clave):
    return f"{AUTORES[clave]['nombre']} {AUTORES[clave]['apellidos']}"


# Orden de los autores en las preliminares (él, 2026-10-19: "esto es
# importante"): fijo, no alfabético. No cambiarlo sin preguntarle.
ORDEN_AUTORES = ['baier', 'vargas', 'casanova', 'poza', 'lopez', 'uribe', 'moreira', 'catipillan', 'vallejos']
assert sorted(ORDEN_AUTORES) == sorted(AUTORES), 'ORDEN_AUTORES y AUTORES no calzan'


def orden_autores():
    """Portada interior, créditos y página de autores: en ORDEN_AUTORES."""
    return list(ORDEN_AUTORES)


def alfabetico():
    """Todos por apellido, sin destacar al editor (portada y contraportada)."""
    return sorted(AUTORES, key=lambda k: AUTORES[k]['apellidos'])


def lista_alfabetica():
    """'Apellidos, Nombre' en orden alfabético: el apellido primero deja ver
    que el orden es por apellido (él, 2026-10-19)."""
    # cada nombre entero en su línea: la partición cortaba "Ló-pez-Moncada"
    return ' · '.join(f'<span style="white-space: nowrap">{AUTORES[k]["apellidos"]}, {AUTORES[k]["nombre"]}</span>'
                      for k in alfabetico())


def cita_vancouver(clave):
    a = AUTORES[clave]
    return f"{a['apellidos']} {a['nombre'][0]}"


def firma_capitulo(cap):
    """Autores bajo el título del capítulo, revisión de casos en los clínicos."""
    autores = AUTORIA.get(cap)
    if not autores:
        return ''
    h = f'<p class="ap-autores">{" · ".join(nombre_completo(k) for k in autores)}</p>'
    if cap.isdigit():
        h += f'<p class="ap-revision">Revisión de los casos: {nombre_completo(revisor_casos(cap))}</p>'
    return h


MARCA_IA = '{IA}'   # al inicio del pie: dibujo hecho con IA, a reemplazar (sale en rojo)


def aviso_ia(titulo):
    """Quita la marca {IA} del pie y devuelve (pie, aviso en rojo)."""
    if titulo.startswith(MARCA_IA):
        return titulo[len(MARCA_IA):].lstrip(), '<span class="aviso-ia">Hecha con IA: cambiar</span> '
    return titulo, ''


# SIN_IA=1: versión aparte sin los dibujos hechos con IA; cada uno sale como
# recuadro "Ilustración pendiente" con su descripción (él, 2026-10-30)
SIN_IA = os.environ.get('SIN_IA') == '1'


def ilustracion_pendiente(desc, src, pie):
    """Recuadro de una ilustración por hacer, con la descripción y el archivo."""
    desc = re.sub(r'\s*Imagen: ilustración generada con inteligencia artificial\.?', '', desc)
    corto = re.split(r'(?<=[.:;])\s', desc, maxsplit=1)[0].rstrip('.:;')
    return (f'<figure class="ilustracion"><div class="ilu-pendiente"><span>Ilustración pendiente</span>'
            f'{html.escape(desc)}<br><small>{html.escape(src)}</small></div>'
            f'<figcaption>{pie}{html.escape(corto)}.</figcaption></figure>')


def capitulos_de(clave):
    """Lista compacta de los capítulos de un autor, en el orden del libro."""
    def orden(c):
        return ({'B': 0, 'H': 1}.get(c[:1], 2), int(re.sub(r'\D', '', c)))
    caps = sorted((c for c, ks in AUTORIA.items() if clave in ks), key=orden)
    grupos, previo = [], None
    for c in caps:
        o = orden(c)
        if grupos and previo and o[0] == previo[0] and o[1] == previo[1] + 1:
            grupos[-1][1] = c
        else:
            grupos.append([c, c])
        previo = o
    return ', '.join(a if a == b else f'{a}-{b}' for a, b in grupos)


LICENCIA = 'CC BY-NC-SA 4.0'
EDICION = 'Primera edición'
SELLO = ['TecMedHub', 'Universidad Austral de Chile', 'Sede Puerto Montt']
CIUDAD = 'Puerto Montt'
LOGOS = MATERIAL / 'logos'
PRELIMINARES = TEXTO / 'preliminares'

# Tomos (él, 2026-10-19): la obra sale en dos tomos (libro-tomo-I.pdf y
# libro-tomo-II.pdf) y en una edición de tapa dura de un solo tomo
# (libro.pdf). El corte cae donde el libro ya cambia de tipo de capítulo, así
# que no se renumera nada: las claves dicen el tomo (B y H en el I, los
# capítulos numerados en el II) y las remisiones (→ H3, → cap. 6) sirven
# igual en las tres. Cada tomo pagina desde 1.
TOMOS = {'I': 'Bases y caja de herramientas', 'II': 'Casos clínicos'}
# Color de acento de la portada de cada tomo (él, 2026-10-19: la misma
# portada; el tomo II con los trazos en menta). El libro en un tomo, rosa.
ACENTO = {None: '#E7A7BA', 'I': '#E7A7BA', 'II': '#9fd6c9'}


def tomo_de(cap):
    return 'I' if cap[:1] in ('B', 'H') else 'II'


def estilo_t2(cap):
    """¿Va con la maquetación del tomo II (letra, texto corrido, leyendas en el
    pie, créditos al final, paginador)? El tomo II siempre. El tomo I (él,
    2026-10-22: "copiar las reglas del tomo II") también; ESTILO_T2_TOMO1 lo
    gobierna: por defecto "todos" (activado el 2026-10-22); una lista ("H3,H10") o "no"
    para probar o volver atrás."""
    if tomo_de(cap) == 'II':
        return True
    pedido = os.environ.get('ESTILO_T2_TOMO1', 'todos').strip().lower()
    return pedido == 'todos' or cap.lower() in {x.strip() for x in pedido.split(',')}


# Créditos de las imágenes del tomo II (él, 2026-10-20): la fuente, los autores
# y la licencia salen del pie de la figura ("Imagen: ...", "Imagen propia ...")
# y van a un índice al final del tomo. {capítulo: [(número de figura, crédito)]},
# lo llena capitulo() y lo usa armado_incremental.segmentos().
CREDITOS = {}
CREDITO = re.compile(r'\s*(Imagen(?: propia)?\b[:\s].*)$', re.S)


def separar_credito(cap, numero, titulo):
    """(título sin crédito, crédito). Solo en el tomo II; en el I no cambia."""
    if not estilo_t2(cap):
        return titulo, None
    m = CREDITO.search(titulo or '')
    if not m:
        return titulo, None
    credito = m[1].strip()
    CREDITOS.setdefault(cap, []).append((numero, credito))
    return titulo[:m.start()].rstrip(), credito

NOMBRE_FIGURA = {
    'audiograma': 'Audiometría tonal', 'acumetria': 'Acumetría', 'logoaudiometria': 'Logoaudiometría', 'timpanograma': 'Timpanometría',
    'reflejos': 'Reflejos estapediales', 'teoae': 'Emisiones otoacústicas transitorias',
    'dpoae': 'Productos de distorsión', 'abr': 'Potenciales evocados auditivos de tronco',
    'ecochg': 'Electrococleografía', 'vemp': 'VEMP', 'campo_libre': 'Campo libre',
    'cortical': 'Potenciales de latencia media y tardía',
}
ANTECEDENTES = {
    'hipoacusia_familiar': 'hipoacusia familiar', 'ototoxicos': 'ototóxicos', 'trauma_acustico': 'trauma acústico',
    'otitis': 'otitis', 'meningitis': 'meningitis', 'tce': 'TEC', 'diabetes': 'diabetes', 'hta': 'HTA',
}


class CasoPendiente(Exception):
    pass


def cargar(nombre):
    if not (CASOS / f'{nombre}.json').exists():
        raise CasoPendiente(nombre)
    spec = json.loads((CASOS / f'{nombre}.json').read_text(encoding='utf-8'))
    if isinstance(spec['caso'], dict):
        gen = CASOS / 'generados' / f'{nombre}.json'
        if not gen.exists():
            raise CasoPendiente(nombre)
        datos = json.loads(gen.read_text(encoding='utf-8'))['data']
    else:
        tipo, _, clave = spec['caso'].partition(':')
        datos = json.loads(CASOS_DEMO.read_text(encoding='utf-8'))[clave] if tipo == 'demo' else {}
        datos = datos.get('data', datos)
    return spec, datos


def hace(dias):
    d = abs(int(dias))
    if d >= 365:
        n = round(d / 365)
        return f'Hace {n} año{"s" if n > 1 else ""}'
    if d >= 60:
        return f'Hace {round(d / 30)} meses'
    return f'Hace {d} día{"s" if d != 1 else ""}'


def historia(texto):
    """'{{-500}} texto' por línea -> 'Hace 1 año: texto'."""
    out = []
    for linea in (texto or '').splitlines():
        m = re.match(r'\s*\{\{(-?\d+)\}\}\s*(.*)', linea)
        if m:
            out.append(f'<li><span class="cuando">{hace(m[1])}</span> {html.escape(m[2])}</li>')
        elif linea.strip():
            out.append(f'<li>{html.escape(linea.strip())}</li>')
    return f'<ul class="historia">{"".join(out)}</ul>' if out else ''


def clave_rostro(nombre, spec):
    """Un rostro por persona: el paciente de práctica (demo:NN) es el mismo en
    todos los capítulos (rostros/demo-NN.png); un caso armado por cuadro usa
    el nombre del caso. Los genera herramientas/rostros.py."""
    if isinstance(spec['caso'], str) and spec['caso'].startswith('demo:'):
        return 'demo-' + spec['caso'].split(':', 1)[1]
    return nombre


_OTO = []
FUENTE_OTO = {'KPJ': 'OtitisMediaKPJ (Kaggle, 2026)', 'Polat': 'eardrum (figshare, 2021)',
              'Viscaino': 'Ear imagery database (figshare, 2020)'}


def _modificada(ruta):
    """['girada', 'recortada', …] según otoscopias/AJUSTES.json (revisar_otoscopias.py)."""
    try:
        import armar_otoscopias
    except ImportError:
        return []
    if not _OTO_AJ:
        _OTO_AJ.append(armar_otoscopias.leer_ajustes())
    return armar_otoscopias.modificada(_OTO_AJ[0].get(ruta))


_OTO_AJ = []


def otoscopias_datos():
    """{archivo: (normal, crédito)} de las tablas otoscopias/CREDITOS-*.md y
    {oído: descripción} de otoscopias/DESCRIPCIONES.md (él, 2026-10-21: todos
    los pacientes del tomo II con otoscopía, y su descripción al lado; desde el
    2026-10-27 también los casos de las H del tomo I)."""
    if not _OTO:
        fotos, desc = {}, {}
        for cred in sorted(OTOSCOPIAS.glob('CREDITOS-*.md')) if OTOSCOPIAS.exists() else []:
            cab = None
            for linea in cred.read_text(encoding='utf-8').splitlines():
                celdas = [c.strip() for c in linea.strip().strip('|').split('|')]
                if linea.startswith('| Archivo'):
                    cab = celdas
                    continue
                if not cab or not re.match(r'(?:cap|h)\d+_\S+\.jpg$', celdas[0]):   # tomo II y casos de las H
                    continue
                f = dict(zip(cab, celdas))
                hallazgo = f.get('Hallazgo') or f.get('Hallazgo (rótulo del banco)') or ''
                banco = f.get('Banco', '')
                credito = ', '.join(x for x in (f.get('Autor'), FUENTE_OTO.get(banco, banco), f.get('Licencia')) if x)
                if (f.get('Reflejada') or '').lower().startswith('s'):
                    credito += ', reflejada horizontalmente'
                # girada, recortada o aclarada en revisar_otoscopias.py (2026-11-27)
                ruta = next((v.strip('`') for k, v in f.items() if k.startswith('Ruta original')), '')
                for cosa in _modificada(ruta):
                    credito += f', {cosa}'
                fotos[celdas[0]] = (bool(re.search(r'\bnormal\b', hallazgo, re.I)), credito)
        arch = OTOSCOPIAS / 'DESCRIPCIONES.md'
        if arch.exists():
            for linea in arch.read_text(encoding='utf-8').splitlines():
                m = re.match(r'\|\s*((?:cap|h)\d+_\S+_o[di])\s*\|\s*(.+?)\s*\|\s*$', linea)
                if m:
                    desc[m[1]] = m[2]
        _OTO.append((fotos, desc))
    return _OTO[0]


# Pacientes de práctica que vuelven en las H (él, 2026-10-28: "vamos creciendo
# con el caso"). La primera vez que aparecen en el tomo I van con la ficha
# completa; las siguientes, con la cara, el nombre, una línea de resumen (el
# motivo de consulta, sin el diagnóstico) y dónde está cada cosa. Patricia
# Rivas (demo 38) no entra: sigue con la ficha completa (él). En el tomo II
# las fichas no cambian.
RESUMEN_PACIENTE = {
    'demo:33': 'Examen preocupacional para una minera; no nota problemas para oír.',
    'demo:34': 'Oye menos por el oído derecho desde su segundo embarazo, y cada vez peor.',
    'demo:35': 'Resfríos y otitis desde el invierno; no responde cuando lo llaman.',
    'demo:36': 'Le cuesta entender a sus nietos y en los almuerzos familiares.',
    'demo:37': '22 años en un chancador; pito en los dos oídos y no entiende desde otra pieza.',
    'demo:39': 'Pito en el oído derecho; por ese lado oye la voz, pero no entiende.',
    'demo:41': 'Supura del oído izquierdo con cada resfrío y oye cada vez menos por ese lado.',
    'demo:42': 'No oye por el oído derecho desde las paperas, a los 6 años.',
}
NO_RECORRE = {'demo:38'}
TEMA_H = {'H1': 'Anamnesis', 'H2': 'Acumetría', 'H3': 'Audiometría', 'H4': 'Enmascaramiento',
          'H5': 'Logoaudiometría', 'H6': 'Supraliminares', 'H7': 'Impedanciometría',
          'H8': 'Audiometría pediátrica', 'H9': 'Emisiones', 'H10': 'PEAT', 'H11': 'ECochG',
          'H12': 'VEMP', 'H21': 'Prueba de audífonos', 'H24': 'Audiometría ocupacional'}
_RECORRIDO = {}


def recorrido_tomo1():
    """{paciente demo: [(capítulo, número de caso, caso)]} en el orden de las H.
    El número es el orden de {{caso}} en el capítulo, como lo numera capitulo()."""
    if not _RECORRIDO:
        _RECORRIDO['_listo'] = True
        mds = [(int(m[1]), f) for f in CAPITULOS.glob('H*.md') if (m := re.match(r'H(\d+)-', f.name))]
        for n, md in sorted(mds):
            casos = re.findall(r'\{\{caso\s+([a-z0-9_]+)\}\}', md.read_text(encoding='utf-8'))
            for i, c in enumerate(casos, 1):
                arch = CASOS / f'{c}.json'
                o = json.loads(arch.read_text(encoding='utf-8')).get('caso') if arch.exists() else None
                if isinstance(o, str) and o.startswith('demo:') and o not in NO_RECORRE:
                    _RECORRIDO.setdefault(o, []).append((f'H{n}', i, c))
    return _RECORRIDO


def mapa_paciente(vueltas, aqui):
    """'Anamnesis y otoscopía: caso H2.1 · Acumetría: H2.1 · …' sin el caso de aquí."""
    primero = vueltas[0]
    partes = [f'Anamnesis y otoscopía: caso {primero[0]}.{primero[1]}']
    partes += [f'{TEMA_H.get(c, c)}: {c}.{n}' for c, n, _ in vueltas if (c, n) != aqui and c != 'H1']
    return ' · '.join(partes)


def ficha(nombre, numero, cap, labsim=True):
    spec, d = cargar(nombre)
    pac = d.get('paciente_snapshot') or {}
    quien = ' '.join(x for x in (pac.get('nombre', '').split(' ')[0], pac.get('apellido', '').split(' ')[0]) if x) or nombre
    edad = d.get('edad')
    horas = d.get('edad_horas')
    try:
        horas = float(horas) if horas not in (None, '') else None
    except (TypeError, ValueError):
        horas = None
    if edad:
        edad_txt = f'{edad} años'
    elif horas is not None and horas >= 24 * 60:
        edad_txt = f'{round(horas / 720)} meses'
    elif horas is not None and horas >= 72:
        edad_txt = f'{round(horas / 24)} días'
    elif horas is not None:
        edad_txt = f'{horas:g} horas de vida'
    else:
        edad_txt = ''
    sexo = 'mujer' if str(d.get('gender')) == '1' else 'hombre'
    iniciales = ''.join(p[0] for p in quien.split()[:2]).upper()
    rostro_de = clave_rostro(nombre, spec)
    foto = next((p for p in (ROSTROS / f'{rostro_de}.png', ROSTROS / f'{rostro_de}.jpg') if p.exists()), None)
    rostro = (f'<img class="rostro" src="{foto.as_uri()}">' if foto
              else f'<div class="rostro vacio">{html.escape(iniciales)}</div>')
    if labsim:
        # el caso se puede atender en LabSim (él, 2026-10-19): sello al lado de la foto
        rostro = (f'<div class="rostro-marco">{rostro}'
                  f'<img class="sello-labsim" src="{(LOGOS / "labsim.png").as_uri()}"></div>')

    origen = spec.get('caso')
    vueltas = recorrido_tomo1().get(origen) if cap.startswith('H') and isinstance(origen, str) else None
    if vueltas and len(vueltas) > 1 and (cap, numero) != vueltas[0][:2]:
        # ya se presentó en una H anterior: cara, nombre, resumen y dónde está cada cosa
        return f'''<section class="caso caso-vuelve">
<div class="caso-cab">{rostro}<div><p class="caso-num">Caso {cap}.{numero}</p>
<p class="caso-quien">{html.escape(quien)}</p><p class="caso-datos">{edad_txt} · {sexo}</p></div></div>
<div class="anamnesis"><p class="resumen">{html.escape(RESUMEN_PACIENTE.get(origen, ''))}</p>
<p class="mapa">{mapa_paciente(vueltas, (cap, numero))}</p></div>
</section>'''

    an = d.get('Anamnesis') or {}
    marcados = [v for k, v in ANTECEDENTES.items() if (an.get('antecedentes') or {}).get(k)]
    partes = []
    if an.get('otros'):
        partes.append(f'<p>{html.escape(an["otros"])}</p>')
    if marcados:
        partes.append(f'<p><strong>Antecedentes:</strong> {", ".join(marcados)}.</p>')
    for k, rot in (('medicamentos', 'Medicamentos'), ('cirugias', 'Cirugías')):
        if an.get(k):
            partes.append(f'<p><strong>{rot}:</strong> {html.escape(an[k])}</p>')
    hc = historia(d.get('historia_clinica'))
    if hc:
        partes.append('<p class="rotulo-chico">Historia clínica</p>' + hc)
    # Sin anamnesis en el caso (los armados por cuadro): la cuenta el texto del capítulo
    anamnesis = ''.join(partes)

    # Otoscopía de cada oído: la foto y, al lado, su descripción; un oído sin
    # foto va con la descripción sola. El tamaño es del paciente, no del oído:
    # si una oreja está alterada, las dos van grandes; si las dos son
    # normales, las dos chicas (él, 2026-10-21). El crédito va al índice de
    # créditos del tomo.
    fotos, descripciones = otoscopias_datos()
    oidos = []
    for lado in ('od', 'oi'):
        f = next((p for p in OTOSCOPIAS.glob(f'{nombre}_{lado}.*')), None) if OTOSCOPIAS.exists() else None
        texto = descripciones.get(f'{nombre}_{lado}')
        if f is not None or texto is not None:
            oidos.append((lado, f, texto))
    # un oído sin foto es un hallazgo (ningún banco lo trae): cuenta como alterado
    tam = 'chica' if oidos and all(f is not None and fotos.get(f.name, (False,))[0] for _, f, _ in oidos) else 'grande'
    if tomo_de(cap) == 'I':
        tam = 'mediana'     # tomo I: todas del mismo tamaño, medianas (él, 2026-10-28)
    otos = []
    for lado, f, texto in oidos:
        credito = fotos.get(f.name, (False, None))[1] if f else None
        if credito:
            CREDITOS.setdefault(cap, []).append((f'Caso {cap}.{numero}, otoscopía {lado.upper()}', credito))
        img = (f'<img class="{tam}" src="{f.as_uri()}">' if f
               else f'<div class="sin-foto {tam}">sin foto</div>')
        otos.append(f'<figure class="oto">{img}<figcaption><strong class="{lado}">{lado.upper()}</strong> '
                    f'{html.escape(texto or "")}</figcaption></figure>')

    # la primera vez de un paciente que vuelve: dónde vuelve
    vuelve = ''
    if vueltas and len(vueltas) > 1:
        vuelve = ('<p class="mapa">Vuelve en: '
                  + ' · '.join(f'{TEMA_H.get(c, c)}, {c}.{n}' for c, n, _ in vueltas[1:]) + '.</p>')
    cab = f'''<section class="caso">
<div class="caso-cab">{rostro}<div><p class="caso-num">Caso {cap}.{numero}</p>
<p class="caso-quien">{html.escape(quien)}</p><p class="caso-datos">{edad_txt} · {sexo}</p></div></div>
<div class="anamnesis">{anamnesis}</div>
{f'<div class="otoscopia">{"".join(otos)}</div>' if otos else ''}
{vuelve}</section>'''
    return cab


def resultados(nombre, numero, cap):
    spec, _ = cargar(nombre)
    figs, vistos = [], {}
    for k, f in enumerate(spec.get('figuras', []), start=1):
        t = f['tipo']
        vistos[t] = vistos.get(t, 0) + 1
        archivo = SALIDA_FIG / (f'{nombre}_{t}' + (f'_{vistos[t]}' if vistos[t] > 1 else '') + '.svg')
        rot = NOMBRE_FIGURA.get(t, t)
        if t == 'logoaudiometria' and f.get('enmascarado') is False:
            rot += ' sin enmascarar'
        if archivo.exists():
            svg = re.sub(r'<svg ', '<svg class="grafico" ', archivo.read_text(encoding='utf-8'), count=1)
            svg = re.sub(r'<metadata id="anclas">.*?</metadata>', '', svg)
            figs.append(f'<figure class="fig">{svg}<figcaption>Figura {cap}.{numero}.{k}. {rot}.</figcaption></figure>')
        else:
            figs.append(f'<p class="pendiente">Falta la figura {archivo.name}: correr figuras/hacer_figuras.py {nombre}</p>')

    return '<p class="rotulo-chico">Resultados</p>' + ''.join(figs)


# Caracteres desde los que un recuadro (de una columna; el doble si va a todo
# el ancho) se puede partir entre páginas: ~1/3 de columna
CAJA_LARGA = 1100
CAJAS = {
    'objetivos': 'En este capítulo', 'ayuda': 'Ayuda memoria', 'sabias': '¿Sabías que?',
    'ojo': 'Ojo clínico', 'pregunta': 'Pregunta abierta', 'comentario': 'Comentario',
    'docente': 'Para el docente', 'truco': 'Truco del oficio', 'simulador': 'Simulador',
}
SECCIONES_DOS_COLUMNAS = ('Técnica', 'Técnica en foco', 'Fisiología', 'Patología', 'Razonamiento',
                          'Para qué sirve', 'Fundamento', 'Antes de empezar', 'Paso a paso',
                          'Cómo se informa', 'Errores frecuentes', 'En LabSim', 'Para practicar')


GRILLAS = ('#e7e5e0', '#cfccc5', '#f4f2ee')
R_GLOBO = 7.5


def obstaculos(svg):
    """Puntos de lo dibujado (trazos, símbolos, textos), para que un globo
    no tape un valor. La grilla y los fondos no cuentan."""
    pts = []

    def tramo(x1, y1, x2, y2):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / 3))
        pts.extend((x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n) for i in range(n + 1))

    for d in re.findall(r'<path d="([^"]+)"', svg):
        previo = None
        for cmd, x, y in re.findall(r'([MLZ]?)\s*(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)', d):
            x, y = float(x), float(y)
            if previo and cmd != 'M':
                tramo(*previo, x, y)
            else:
                pts.append((x, y))
            previo = (x, y)
    for cx, cy, r in re.findall(r'<circle cx="([\d.-]+)" cy="([\d.-]+)" r="([\d.]+)"', svg):
        cx, cy, r = float(cx), float(cy), float(r)
        pts.extend((cx + r * math.cos(a / 4 * math.pi), cy + r * math.sin(a / 4 * math.pi)) for a in range(8))
        pts.append((cx, cy))
    for x1, y1, x2, y2, color in re.findall(
            r'<line x1="([\d.-]+)" y1="([\d.-]+)" x2="([\d.-]+)" y2="([\d.-]+)" stroke="([^"]+)"', svg):
        if color not in GRILLAS:
            tramo(float(x1), float(y1), float(x2), float(y2))
    for x, y, tam, ancla, texto in re.findall(
            r'<text x="([\d.-]+)" y="([\d.-]+)" font-size="([\d.]+)"[^>]*?text-anchor="(\w+)"[^>]*>([^<]*)</text>', svg):
        x, y, tam = float(x), float(y), float(tam)
        w = len(html.unescape(texto)) * tam * 0.56
        x0 = x - w if ancla == 'end' else x - w / 2 if ancla == 'middle' else x
        for i in range(int(w / 3) + 1):
            pts.append((x0 + i * 3, y - tam * 0.35))
    return pts


def ubicar_globo(x, y, pts, puestos, ancho, alto):
    """La posición alrededor de (x, y) que menos tapa: prueba ángulos y
    distancias y se queda con la de menos puntos dibujados debajo."""
    mejor = None
    for dist in (16, 21, 27, 34, 42, 52):
        for paso in range(12):
            ang = math.radians(-45 + paso * 30)        # parte arriba a la derecha
            gx, gy = x + dist * math.cos(ang), y + dist * math.sin(ang)
            if not (R_GLOBO + 1 < gx < ancho - R_GLOBO - 1 and R_GLOBO + 1 < gy < alto - R_GLOBO - 1):
                continue
            tapa = sum(1 for px, py in pts if (px - gx) ** 2 + (py - gy) ** 2 < (R_GLOBO + 3) ** 2)
            choca = sum(1 for bx, by in puestos if (bx - gx) ** 2 + (by - gy) ** 2 < (2 * R_GLOBO + 4) ** 2)
            puntaje = tapa * 10 + choca * 1000 + dist * 0.25 + paso * 0.05
            if mejor is None or puntaje < mejor[0]:
                mejor = (puntaje, gx, gy)
    return (mejor[1], mejor[2]) if mejor else (x + 13, y - 15)


def leyenda_globos(obs, numero):
    """Lo que dice cada número de una figura. Tomo II: en el pie, en letra
    chica (él, 2026-10-20: los cuadros bajo la figura ocupaban espacio y
    cortaban el texto). Tomo I: el cuadro de siempre, abajo.
    obs: [(número o None, html)]. Devuelve (para el pie, para abajo)."""
    if not obs:
        return '', ''
    if estilo_t2(str(numero).split('.')[0]):
        partes = [f'<span class="ley">' + (f'<span class="globo-mini">{k}</span> ' if k else '') + f'{h}</span>'
                  for k, h in obs]
        return f'<span class="leyenda">{" ".join(partes)}</span>', ''
    items = [(f'<li><span class="globo">{k}</span>{h}</li>' if k else f'<li class="sin-globo">{h}</li>') for k, h in obs]
    return '', f'<ol class="obs">{"".join(items)}</ol>'


def figura_con_globos(nombre, tipo, n, lineas, numero_fig):
    """Una figura del motor con globos numerados y las observaciones abajo.

    Cada línea es '- @ANCLA | texto' (con globo sobre el gráfico) o '- texto'.
    Las anclas las deja el motor en el SVG (<metadata id="anclas">).
    """
    archivo = SALIDA_FIG / (f'{nombre}_{tipo}' + (f'_{n}' if n > 1 else '') + '.svg')
    if not archivo.exists():
        # figuras del motor hechas a mano (versionadas): ilustraciones/
        archivo = MATERIAL / 'ilustraciones' / archivo.name
    if not archivo.exists():
        return f'<p class="pendiente">Falta la figura {archivo.name}: correr figuras/hacer_figuras.py {nombre}</p>'
    svg = archivo.read_text(encoding='utf-8')
    m = re.search(r'<metadata id="anclas">(.*?)</metadata>', svg)
    anclas = json.loads(m[1]) if m else {}
    globos, obs, k = [], [], 0
    pts = obstaculos(svg)
    puestos = []
    vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    ancho, alto = (float(vb[1]), float(vb[2])) if vb else (600.0, 400.0)
    for linea in lineas:
        linea = re.sub(r'^\s*[-*]\s*', '', linea).strip()
        if not linea:
            continue
        if linea.startswith('@'):
            ref, _, texto = linea[1:].partition('|')
            ref = ref.strip()
            if ref not in anclas:
                cerca = [a for a in anclas if a.split(' ')[0] == ref.split(' ')[0]][:12]
                raise SystemExit(f'{archivo.name}: no hay ancla "{ref}". Algunas: {", ".join(cerca)}')
            k += 1
            x, y = anclas[ref]
            gx, gy = ubicar_globo(x, y, pts, puestos, ancho, alto)
            puestos.append((gx, gy))
            gx, gy = round(gx, 2), round(gy, 2)
            # la guía termina 4 px antes del dato, para no taparlo
            d = math.hypot(gx - x, gy - y) or 1
            lx, ly = round(x + (gx - x) * 4 / d, 2), round(y + (gy - y) * 4 / d, 2)
            globos.append(f'<line x1="{lx}" y1="{ly}" x2="{gx}" y2="{gy}" stroke="#24101a" stroke-width="0.9"/>'
                          f'<circle cx="{gx}" cy="{gy}" r="7.5" fill="#24101a" stroke="#ffffff" stroke-width="1.5"/>'
                          f'<text x="{gx}" y="{gy + 3.2}" font-size="9" font-weight="700" fill="#ffffff" '
                          f'text-anchor="middle">{k}</text>')
            obs.append((k, markdown.markdown(texto.strip())[3:-4]))
        else:
            obs.append((None, markdown.markdown(linea)[3:-4]))
    svg = re.sub(r'<metadata id="anclas">.*?</metadata>', '', svg)   # ya se usaron; ids repetidos en la página
    svg = svg.replace('</svg>', ''.join(globos) + '</svg>')
    svg = re.sub(r'<svg ', '<svg class="grafico" ', svg, count=1)
    # Sin width/height el alto sale del viewBox: con ellos, al lado de los
    # globos (flex) la figura reservaba el alto sin escalar y dejaba ~17 mm
    # en blanco bajo cada resultado
    svg = re.sub(r'^(<svg [^>]*?) width="[\d.]+" height="[\d.]+"', r'\1', svg, count=1)
    rot = NOMBRE_FIGURA.get(tipo, tipo)
    if 'sin enmascarar' in svg and 'sin enmascarar' not in rot:
        rot += ' sin enmascarar'
    leyenda, lista = leyenda_globos(obs, numero_fig)
    # apaisada (emisiones, timpanograma...) o de ondas (PEAT, ECochG, VEMP: un
    # panel por oído, alta si tiene muchos niveles): en el texto a dos columnas
    # corta las columnas, como los dibujos de teoría (él, 2026-10-27: el PEAT
    # H10.1.2 se veía muy chico en la columna)
    apaisada = ' apaisada' if ancho / alto >= APAISADA or tipo in ('abr', 'ecochg', 'vemp', 'cortical') else ''
    # una de ondas con muchos niveles es alta: al 80 % del ancho (~138 mm)
    # pasaría de 110 mm de alto y dejaría la página vacía; se achica a ese alto
    tope = ''
    if apaisada and 0.8 * (2 * COLUMNA_MM + 6) * alto / ancho > 110:
        tope = f' style="width:{110 * ancho / alto:.0f}mm"'
    # angosta (audiograma unido, campo libre, logo): fuera de la columna va a
    # media página en el tomo I (ver TOMO2_CSS); los de dos paneles, no
    angosta = ' angosta' if ancho / alto < 1.5 else ''
    return (f'<div class="figobs figobs-motor fig-{tipo}{apaisada}{angosta}"><figure class="fig"{tope}>{svg}<figcaption>Figura {numero_fig}. {rot}.{leyenda}</figcaption></figure>'
            f'{lista}</div>')


def proporcion(archivo):
    """Ancho / alto de una imagen (SVG por su viewBox o width/height), o None."""
    try:
        if archivo.suffix == '.svg':
            s = archivo.read_text(encoding='utf-8', errors='ignore')[:3000]
            m = re.search(r'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', s)
            if not m:
                m = re.search(r'width="([\d.]+)[^"]*"[^>]*height="([\d.]+)', s)
            return float(m[1]) / float(m[2]) if m else None
        from PIL import Image
        w, h = Image.open(archivo).size
        return w / h
    except Exception:
        return None


# Una figura de teoría el doble de ancha que de alta, o más, corta las columnas
# y va a todo el ancho (él, 2026-10-21: en la columna no se leían, p. ej. la
# cóclea desenrollada del cap. 5 o la función tubaria del cap. 2)
APAISADA = 1.9


# Y un dibujo (SVG) cuya letra, a ancho de columna (~83 mm), quedaría impresa
# bajo 7 pt también va a todo el ancho (él, 2026-10-21: "cualquiera con letras
# muy chicas"). En una foto no se puede medir la letra: vale la proporción.
COLUMNA_MM, LETRA_MIN_PT = 83.0, 7.0


def letra_en_columna(archivo):
    """La letra más chica de un SVG, en pt, impreso a ancho de columna; o None."""
    try:
        s = archivo.read_text(encoding='utf-8', errors='ignore')
        m = re.search(r'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', s)
        tams = [float(x) for x in re.findall(r'font-size[=:]\s*"?([\d.]+)', s)]
        return min(tams) * (COLUMNA_MM / float(m[1])) / 0.3528 if m and tams else None
    except Exception:
        return None


def clase_apaisada(archivo):
    p = proporcion(archivo)
    if p and p >= APAISADA:
        return ' apaisada'
    if archivo.suffix == '.svg':
        letra = letra_en_columna(archivo)
        if letra is not None and letra < LETRA_MIN_PT:
            return ' apaisada'
    return ''


def imagen_con_globos(ruta, titulo, lineas, numero, ancho=None):
    """Una imagen (dibujo o captura de LabSim) con globos numerados encima.

    Líneas '- @x,y | texto' (x e y en % del ancho y el alto de la imagen) o
    '- texto' sin globo. La ruta es relativa a docs/libro/ (o absoluta al
    repo con '/docs/...'). `ancho` (p. ej. '60%' o '80mm') achica la imagen;
    sin él ocupa lo que dé la columna."""
    titulo, ia = aviso_ia(titulo)
    archivo = (RAIZ / ruta.lstrip('/')) if ruta.startswith('/') else (MATERIAL / ruta)
    if ia and SIN_IA:
        return ilustracion_pendiente(titulo, ruta, f'Figura {numero}. ')
    if not archivo.exists():
        return f'<p class="pendiente"><span>Falta la imagen</span> {html.escape(ruta)}</p>'
    globos, obs, k = [], [], 0
    for linea in lineas:
        linea = re.sub(r'^\s*[-*]\s*', '', linea).strip()
        if not linea:
            continue
        m = re.match(r'@\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\|(.*)', linea)
        if m:
            k += 1
            globos.append(f'<span class="globo-img" style="left:{m[1]}%;top:{m[2]}%">{k}</span>')
            obs.append((k, markdown.markdown(m[3].strip())[3:-4]))
        else:
            obs.append((None, markdown.markdown(linea)[3:-4]))
    leyenda, lista = leyenda_globos(obs, numero)
    # El contenedor de los globos es inline-block: mide lo que la imagen y no
    # lo que la columna, así los % de los globos son de la imagen (WeasyPrint
    # no entiende width: fit-content).
    estilo = f' style="width:{ancho}"' if ancho else ''
    return (f'<div class="figobs{clase_apaisada(archivo)}"><figure class="fig"><div class="img-centro"><div class="img-globos"{estilo}>'
            f'<img src="{archivo.as_uri()}">{"".join(globos)}</div></div><figcaption>{ia}Figura {numero}. {html.escape(titulo)}{leyenda}</figcaption></figure>{lista}</div>')


# Capítulos vestibulares, nasales y de pulmón y sueño (37, 38): sus casos llevan el sello de LabSim solo si
# tienen VEMP, que es lo único de ellos que se hace en el simulador
CAPS_SIN_LABSIM = {'21', '22', '23', '24', '25', '26', '27', '31', '32', '35', '36', '37', '38'}


def capitulo(md_texto):
    cap = re.match(r'#\s+([A-Z]?\d+)\.', md_texto)
    cap = cap[1] if cap else '0'
    CREDITOS[cap] = []
    marcas, contador, actual, nfig = {}, [0], {}, {}
    etiquetas = {}      # id de una :::imagen -> su número ("7.1")

    def guardar(h):
        clave = f'@@BLOQUE{len(marcas)}@@'
        marcas[clave] = h
        return f'\n\n{clave}\n\n'

    def pendiente(nombre):
        return guardar(f'<p class="pendiente"><span>Caso pendiente</span> {nombre}: correr el generador del capítulo</p>')

    def caso(nombre):
        contador[0] += 1
        actual[nombre] = contador[0]
        # Lo vestibular y lo nasal no se hacen en LabSim; el VEMP sí
        labsim = cap not in CAPS_SIN_LABSIM or re.search(rf':::figura {re.escape(nombre)} vemp\b', md_texto)
        try:
            return guardar(ficha(nombre, contador[0], cap, bool(labsim)))
        except CasoPendiente:
            return pendiente(nombre)

    def res(nombre):
        try:
            return guardar(resultados(nombre, actual.get(nombre, 0), cap))
        except CasoPendiente:
            return pendiente(nombre)

    def fig(nombre, tipo, n, cuerpo_fig, completa=False):
        # ':::figura nombre tipo [n] completa': a todo el ancho aunque no sea
        # apaisada (él, 2026-10-27: la radiografía del audiograma de H3)
        def guardar_fig(h):
            if completa and ' apaisada' not in h[:60]:
                h = h.replace('<div class="figobs figobs-motor', '<div class="figobs figobs-motor apaisada', 1)
            return guardar(h)
        if nombre not in actual:
            # figura del motor que no es de un caso (p. ej. la radiografía de
            # un audiograma de H3): se numera como las imágenes, H3.N
            n_suelta = numeros['fig'].pop(0) if numeros['fig'] else 0
            return guardar_fig(figura_con_globos(nombre, tipo, int(n or 1), cuerpo_fig.splitlines(),
                                                 f'{cap}.{n_suelta}'))
        num = actual.get(nombre, 0)
        nfig[num] = nfig.get(num, 0) + 1
        return guardar_fig(figura_con_globos(nombre, tipo, int(n or 1), cuerpo_fig.splitlines(),
                                             f'{cap}.{num}.{nfig[num]}'))

    def caja(m):
        tipo, titulo, dentro = m[1], (m[2] or '').strip(), m[3]
        if tipo == 'lado':
            # ':::lado' con una figura y una tabla: en una fila, la figura a la
            # izquierda y la tabla a la derecha (él, 2026-10-20: la mariposa con
            # el vHIT al lado). La figura ya viene como marca: se resuelve aquí.
            html_lado = markdown.markdown(dentro, extensions=['tables'])
            figs = re.findall(r'<p>(@@BLOQUE\d+@@)</p>', html_lado)
            tablas = re.findall(r'<table>.*?</table>', html_lado, re.S)
            # ':::lado ancho': dos figuras de la misma forma (las dos curvas de
            # logoaudiometría) que llenan el ancho, cada una a la mitad y con su
            # alto proporcional (él, 2026-10-21: apiladas quedaban enormes)
            ancha = titulo == 'ancho'
            if ancha:
                titulo = ''
            tit = f'<p class="caja-titulo">{html.escape(titulo)}</p>' if titulo else ''
            # sin pop: guardar() numera por len(marcas)
            def como_img(h):
                # una figura del motor va como SVG en línea, que en una fila
                # guarda su alto propio y deja un hueco: se pasa a <img> para
                # que tome la altura de la fila, como las demás
                def rep(m):
                    import base64
                    datos = base64.b64encode(m[0].replace(' class="grafico"', '', 1).encode('utf-8')).decode('ascii')
                    return f'<img class="grafico-img" src="data:image/svg+xml;base64,{datos}">'
                h = h.replace(' apaisada"', '"', 1)   # en la fila no corta columnas
                return re.sub(r'<svg class="grafico".*?</svg>', rep, h, count=1, flags=re.S)
            def aspecto(h):
                # ancho / alto de la figura de una celda (SVG en línea o archivo)
                m = re.search(r'<svg class="grafico"[^>]*viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+) ([\d.]+)"', h)
                if m:
                    return float(m[1]) / float(m[2])
                m = re.search(r'<img src="file://([^"]+)"', h)
                return (proporcion(pathlib.Path(urllib.parse.unquote(m[1]))) if m else None) or 1.0
            # en la fila ancha cada figura crece según su proporción: así las
            # dos quedan a la misma altura y llenan el ancho (él, 2026-10-21:
            # el campo libre de Adrián al lado de su audiograma)
            celdas = [f'<div class="fila-fig"' + (f' style="flex: {aspecto(marcas[f]):.3f} 1 0"' if ancha else '')
                      + f'>{como_img(marcas[f])}</div>' for f in figs]
            if tablas:
                celdas.append(f'<div class="fila-tab">{tit}{"".join(tablas)}</div>')
            return guardar(f'<div class="fila{" fila-ancha" if ancha else ""}">{"".join(celdas)}</div>')
        # Un solo libro (decisión 2026-10-15): la guía del docente va
        # dentro de cada caso, en su recuadro verde, no en otra edición.
        ancho = tipo.endswith('-ancho')
        tipo = tipo.replace('-ancho', '')
        tipo = {'mana': 'truco'}.get(tipo, tipo)      # nombre anterior del recuadro
        titulo = titulo or CAJAS.get(tipo, '')
        cuerpo_caja = markdown.markdown(dentro, extensions=['tables'])
        # Un recuadro que es solo dos tablas las pone lado a lado (él, 2026-10-20:
        # calórica y vHIT; posicionales en decúbito y con la cabeza colgando)
        tablas = re.findall(r'<table>.*?</table>', cuerpo_caja, re.S)
        lado = len(tablas) == 2 and not re.sub(r'<table>.*?</table>|\s', '', cuerpo_caja, flags=re.S)
        if lado:
            # una tabla de maquetación (con flex, WeasyPrint las encimaba)
            cuerpo_caja = f'<table class="tablas-lado"><tr><td>{tablas[0]}</td><td>{tablas[1]}</td></tr></table>'
        # Un recuadro largo se puede partir entre páginas: entero saltaba y
        # dejaba el resto de la página en blanco (pasada de huecos, 2026-10-19)
        largo = (tipo == 'docente'
                 or len(re.sub(r'<[^>]+>', '', cuerpo_caja)) > (CAJA_LARGA * 2 if ancho else CAJA_LARGA))
        # Los pasos 1-3 de un caso van lado a lado (él, 2026-10-19); ver pasos()
        paso = tipo == 'pregunta' and titulo.startswith('Paso ')
        if paso or lado:
            largo = False
        # Tomo II: la letra de los recuadros, como la de la bibliografía (él, 2026-10-20)
        return guardar(f'<aside class="caja caja-{tipo}{" ancho" if ancho else ""}{" larga" if largo else ""}'
                       f'{" paso" if paso else ""}{" t2" if estilo_t2(cap) else ""}">'
                       f'<p class="caja-titulo">{html.escape(titulo)}</p>{cuerpo_caja}</aside>')

    # En orden de aparición: la ficha numera el caso y sus figuras toman ese número
    patron = re.compile(r'\{\{caso\s+([a-z0-9_]+)\}\}|\{\{resultados\s+([a-z0-9_]+)\}\}'
                        r'|^:::figura\s+([a-z0-9_]+)\s+([a-z_]+)(?:\s+(\d+))?(\s+completa)?\s*\n(.*?)^:::\s*$', re.M | re.S)

    def img(ruta, titulo, cuerpo_img):
        cuerpo_img = re.sub(r'<!--.*?-->', '', cuerpo_img, flags=re.S)   # notas internas (p. ej. el pedido del dibujo)
        nfig['img'] = numeros['img'].pop(0) if numeros['img'] else nfig.get('img', 0) + 1
        # ':::imagen ruta ancho=60% Título': el tamaño va antes del título
        m = re.match(r'ancho=(\d+(?:\.\d+)?(?:%|mm))\s*(.*)', titulo or '')
        ancho, titulo = (m[1], m[2]) if m else (None, titulo)
        # 'completa' (después del ancho): a todo el ancho aunque no sea apaisada
        m = re.match(r'completa\s+(.*)', titulo or '')
        completa = bool(m)
        if m:
            titulo = m[1]
        # 'id=nombre' (después del ancho): el texto la cita con {{fig nombre}}
        # y el armado pone el número, que así no se desfasa si se mueve una figura
        m = re.match(r'id=([a-z0-9-]+)\s*(.*)', titulo or '')
        if m:
            etiquetas[m[1]] = f'{cap}.{nfig["img"]}'
            titulo = m[2]
        titulo, _ = separar_credito(cap, f'{cap}.{nfig["img"]}', titulo or '')
        h = imagen_con_globos(ruta, titulo or '', cuerpo_img.splitlines(), f'{cap}.{nfig["img"]}', ancho)
        if completa and ' apaisada' not in h[:40]:
            h = h.replace('<div class="figobs', '<div class="figobs apaisada', 1)
        return guardar(h)

    texto_img = re.compile(r'^:::imagen\s+(\S+)(?:[ \t]+(.*?))?\s*\n(.*?)^:::\s*$', re.M | re.S)
    # Imágenes, figuras del motor que no son de un caso e ilustraciones
    # (![...](...)) comparten la serie "Figura H3.N" (una sola serie por
    # capítulo, como en los libros de texto; antes las ilustraciones llevaban
    # la suya) y se procesan en pasadas distintas: el número sale del orden en
    # que aparecen en el texto, no del orden de proceso.
    casos_md = set(re.findall(r'\{\{caso\s+([a-z0-9_]+)\}\}', md_texto))
    serie = [('img' if m[1] else 'ilu' if m[3] else 'fig') for m in re.finditer(
        r'^:::(imagen)\s|^:::figura\s+([a-z0-9_]+)\s|^(!)\[', md_texto, re.M)
        if m[1] or m[3] or m[2] not in casos_md]
    numeros = {k: [i for i, t in enumerate(serie, 1) if t == k] for k in ('img', 'fig', 'ilu')}
    md_texto = texto_img.sub(lambda m: img(m[1], m[2], m[3]), md_texto)

    def uno(m):
        if m[1]:
            return caso(m[1])
        if m[2]:
            return res(m[2])
        return fig(m[3], m[4], m[5], m[7], bool(m[6]))

    texto = patron.sub(uno, md_texto)
    texto = re.sub(r'^:::([a-z-]+)(?:[ \t]+(.*?))?\n(.*?)^:::\s*$', caja, texto, flags=re.M | re.S)
    cuerpo = markdown.markdown(texto, extensions=['tables'])
    # Técnica, Fisiología, Patología y Razonamiento a dos columnas. Lo que va
    # a todo el ancho (fichas de caso, figuras relatadas, recuadros -ancho)
    # CORTA las columnas en vez de usar column-span: WeasyPrint perdía todo lo
    # que seguía cuando un column-span caía justo en un salto de página.
    tomo2 = estilo_t2(cap)

    def es_ancho(h):
        # Tomo II: las figuras ya no cortan las columnas (él, 2026-10-20: "se
        # lee super mal" con un bloque de dos columnas tras otro en la misma
        # página): van dentro de la columna, a su ancho, y el texto fluye de
        # una columna a la otra. Solo cortan las fichas de caso y los
        # recuadros -ancho. El tomo I sigue como estaba.
        figura = h.startswith(('<div class="figobs"', '<div class="figobs '))
        # Tomo I: la figura apaisada (a todo el ancho) también corta el bloque
        # en vez de ir con column-span: WeasyPrint perdía todo el texto que la
        # seguía hasta la próxima ficha (2026-10-28, H3: de "Conoce tu equipo"
        # a "Los símbolos"). Se ve igual: las columnas se cierran sobre ella.
        apaisada = figura and ' apaisada' in h[:80] and tomo_de(cap) == 'I'
        return (h.startswith('<section class="caso') or (figura and not tomo2) or apaisada
                or re.match(r'<aside class="caja [^"]*\bancho\b', h) is not None)

    def dos_columnas(seccion):
        salida, columna = [], []
        for trozo in re.split(r'(<p>@@BLOQUE\d+@@</p>)', seccion):
            m = re.fullmatch(r'<p>(@@BLOQUE\d+@@)</p>', trozo)
            if m and es_ancho(marcas[m[1]]):
                if ''.join(columna).strip():
                    salida.append(f'<div class="dos-col">{"".join(columna)}</div>')
                columna = []
                salida.append(trozo)
            else:
                columna.append(trozo)
        if ''.join(columna).strip():
            salida.append(f'<div class="dos-col">{"".join(columna)}</div>')
        return ''.join(salida)

    es_base = re.match(r'\s*#\s*B\d', md_texto) is not None
    partes = re.split(r'(<h2>.*?</h2>)', cuerpo)
    # Las secciones a dos columnas que van seguidas se componen como UN solo
    # texto que corre de columna en columna, con su título (h2) dentro de la
    # columna (él, 2026-10-20): cerrar cada sección como bloque dejaba en una
    # misma página dos bloques de dos columnas, uno sobre otro, y se leía mal.
    salida, corrido = [partes[0]], []

    def soltar():
        if corrido:
            salida.append(dos_columnas(''.join(corrido)))
            corrido.clear()
    for i in range(1, len(partes) - 1, 2):
        titulo = re.sub(r'<.*?>', '', partes[i]).strip()
        # Las Bases (B1-B4) son texto de consulta: todas sus secciones van
        # a dos columnas, como las de las herramientas.
        if titulo in SECCIONES_DOS_COLUMNAS or (es_base and titulo not in ('Referencias', 'Ayuda memoria')):
            if tomo2:
                corrido.append(partes[i].replace('<h2>', '<h2 class="en-columna">', 1) + partes[i + 1])
                continue
            soltar()
            salida.append(partes[i] + dos_columnas(partes[i + 1]))
            continue
        soltar()
        if titulo == 'Referencias':
            # a dos columnas y en letra más chica que el texto: ocupaban
            # páginas enteras
            salida.append(partes[i] + f'<div class="referencias">{partes[i + 1]}</div>')
        else:
            salida.append(partes[i] + partes[i + 1])
    soltar()
    if len(partes) % 2 == 0:
        salida.append(partes[-1])
    cuerpo = ''.join(salida)
    for clave, h in marcas.items():
        cuerpo = cuerpo.replace(f'<p>{clave}</p>', h)
    # Pasos seguidos de un caso: en una fila (apilados ocupaban media página)
    cuerpo = re.sub(r'(?:<aside class="caja caja-pregunta paso(?: t2)?">.*?</aside>\s*){2,}',
                    lambda m: f'<div class="pasos">{m[0].strip()}</div>\n', cuerpo, flags=re.S)
    # Ilustraciones (dibujos tipo BioRender): ![descripción](ilustraciones/x.png).
    # Si el archivo todavía no existe sale un recuadro con la descripción,
    # para que se vea dónde va y qué tiene que mostrar.

    def ilustracion(m):
        alt, src = html.unescape(m[1]), m[2]
        alt, ia = aviso_ia(alt)
        n = numeros['ilu'].pop(0) if numeros['ilu'] else 0
        ruta = MATERIAL / src
        alt, _ = separar_credito(cap, f'{cap}.{n}', alt)
        if ia and SIN_IA:
            return ilustracion_pendiente(alt, src, f'Figura {cap}.{n}. ')
        pie = f'<figcaption>{ia}Figura {cap}.{n}. {html.escape(alt)}</figcaption>'
        if ruta.exists():
            return f'<figure class="ilustracion{clase_apaisada(ruta)}"><img src="{ruta.as_uri()}">{pie}</figure>'
        # pendiente: la descripción completa va en el recuadro; el pie, solo la primera frase
        corto = re.split(r'(?<=[.:;])\s', alt, maxsplit=1)[0].rstrip('.:;')
        pie = f'<figcaption>Figura {cap}.{n}. {html.escape(corto)}.</figcaption>'
        return (f'<figure class="ilustracion"><div class="ilu-pendiente"><span>Ilustración pendiente</span>'
                f'{html.escape(alt)}<br><small>{html.escape(src)}</small></div>{pie}</figure>')

    cuerpo = re.sub(r'<p>\s*<img alt="([^"]*)" src="([^"]*)"\s*/?>\s*</p>', ilustracion, cuerpo)
    # huecos del autor
    cuerpo = re.sub(r'<blockquote>\s*<p>✍\s*(.*?)</p>\s*</blockquote>',
                    r'<div class="pendiente"><span>Falta texto</span> \1</div>', cuerpo, flags=re.S)
    # Tablas numeradas ("Tabla H3.2"), para poder nombrarlas. Un párrafo
    # "Tabla: título" justo antes de la tabla se vuelve su título. Las de los
    # preliminares (abreviaturas) no se numeran.
    if cap != '0':
        ntab = [0]

        def tabla(m):
            ntab[0] += 1
            titulo = (m[1] or '').strip()
            pie = f'<span class="tabla-n">Tabla {cap}.{ntab[0]}</span>' + (f' {titulo}' if titulo else '')
            # Tomo II: la letra de las tablas, como la de la bibliografía (él, 2026-10-20)
            clase = ' class="t2"' if estilo_t2(cap) else ''
            return f'<table{clase}><caption>{pie}</caption>'
        cuerpo = re.sub(r'(?:<p>Tabla:\s*(.*?)</p>\s*)?<table>', tabla, cuerpo, flags=re.S)

    # Apertura del capítulo: bloque con el número y el título (estilo de libro de texto)
    m = re.search(r'<h1>\s*(?:[A-Z]?\d+\.\s*)?(.*?)</h1>', cuerpo, re.S)
    if m and cap == '0':                       # preliminares: Prólogo, Cómo usar...
        cuerpo = cuerpo.replace(m[0], f'<h1 class="prelim">{m[1]}</h1>', 1)
        # Los recuadros de muestra de "Cómo usar", como cards en una grilla
        # (él, 2026-10-19: apilados ocupaban una página)
        cuerpo = re.sub(r'(?:<aside class="caja [^"]*">.*?</aside>\s*){3,}',
                        lambda g: f'<div class="cards">{g[0].strip()}</div>\n', cuerpo, flags=re.S)
        # Las siglas, en dos columnas y letra chica en vez de una tabla
        if m[1].strip() == 'Abreviaturas':
            filas = re.findall(r'<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>', cuerpo, re.S)
            siglas = ''.join(f'<p><strong>{a}</strong> {b}</p>' for a, b in filas)
            cuerpo = re.sub(r'(?:<p class="tabla-n">.*?</p>\s*)?<table>.*?</table>',
                            lambda _: f'<div class="siglas">{siglas}</div>', cuerpo, count=1, flags=re.S)
        return f'<section class="preliminar">{cuerpo}</section>'
    if m:
        tipo = {'H': 'Herramienta', 'B': 'Bases'}.get(cap[:1], 'Capítulo')
        # data-marca: el marcador del PDF lleva el número ("H2. Acumetría")
        marca = html.escape(f"{cap}. {re.sub(r'<.*?>', '', m[1]).strip()}", quote=True)
        apertura = (f'<header class="apertura" id="cap-{cap}"><div class="ap-num"><span class="ap-tipo">{tipo}</span>'
                    f'<span class="ap-n">{cap}</span></div><div class="ap-tit"><h1 class="capitulo" data-marca="{marca}">'
                    f'{m[1]}</h1>{firma_capitulo(cap)}</div></header>')
        cuerpo = cuerpo[:m.start()] + apertura + cuerpo[m.end():]
    # citas a figuras con etiqueta: {{fig nombre}} -> "figura 7.1"
    def cita(m):
        if m[1] not in etiquetas:
            print(f'  aviso: cap. {cap} cita la figura "{m[1]}", que no existe', file=sys.stderr)
            return 'figura ?'
        return f'figura {etiquetas[m[1]]}'
    cuerpo = re.sub(r'\{\{fig\s+([a-z0-9-]+)\}\}', cita, cuerpo)
    if estilo_t2(cap):
        # la letra del tomo II (él, 2026-10-20): ver TOMO2_CSS
        # tomo1: las figuras del motor en la columna, a su ancho (ver TOMO2_CSS)
        return f'<div class="tomo2{" tomo1" if tomo_de(cap) == "I" else ""}">{cuerpo}</div>'
    return cuerpo


def fuentes_serif():
    out = []
    for peso, estilo in (('400', 'normal'), ('400', 'italic'), ('600', 'normal'), ('700', 'normal')):
        for sub in ('latin', 'latin-ext'):
            f = FUENTES / f'source-serif-4-{sub}-{peso}-{estilo}.woff2'
            if f.exists():
                out.append(f"@font-face {{ font-family: 'Source Serif 4'; font-weight: {peso}; font-style: {estilo}; "
                           f"src: url('{f.as_uri()}'); }}")
    return '\n'.join(out)


def tipo_css():
    """El texto corrido según TIPO: tamaño, interlínea, justificado con partición."""
    orden = ''
    if ORDEN == 'lado':
        orden = (".figobs-motor { display: flex; align-items: flex-start; gap: 4mm; }\n"
                 ".figobs-motor .fig { flex: 0 0 60%; margin: 0; }\n"
                 ".figobs-motor ol.obs { flex: 1 1 auto; column-count: 1; }\n")
    if not TIPO:
        return orden
    return (f"html {{ font-family: {TIPO['familia']}; font-size: {TIPO['tam']}; line-height: {TIPO['interlinea']}; }}\n"
            f".dos-col {{ column-gap: {TIPO['gap']}; }}\n"
            "p, li { text-align: justify; hyphens: auto; }\n"
            ".caja p, .caja li, td p, figcaption, ol.obs li { text-align: left; hyphens: manual; }\n" + orden)


# Letra del tomo II (él, 2026-10-20; +0,5 el 2026-10-21): texto corrido en 9 pt y
# lo chico (recuadros, tablas, pies, leyendas, rótulos) en 7,7 pt; la
# bibliografía se queda en 7,2 pt. El tomo I no cambia.
TOMO2_CSS = """
div.tomo2 { font-size: 9pt; }
div.tomo2 h1.capitulo { font-size: 25pt; }
div.tomo2 h2 { font-size: 14pt; }
div.tomo2 h3 { font-size: 11pt; }
div.tomo2 .caja, div.tomo2 .caja.t2, div.tomo2 .pasos .caja.t2, div.tomo2 .cards .caja { font-size: 7.7pt; }
div.tomo2 table, div.tomo2 table.t2, div.tomo2 .caja table.t2 { font-size: 7.7pt; }
div.tomo2 .referencias { font-size: 7.2pt; }
div.tomo2 .referencias h3 { font-size: 8pt; }
div.tomo2 figcaption { font-size: 7.7pt; }
div.tomo2 .leyenda { font-size: 7.7pt; }
div.tomo2 .caja-titulo { font-size: 7.7pt; }
div.tomo2 .rotulo-chico { font-size: 7.7pt; }
/* tomo II: las figuras del motor ya no llevan el cuadro de notas al lado
   (la leyenda va en el pie), así que van solas, centradas, al 80 % */
div.tomo2 .figobs-motor { display: block; }
div.tomo2 .figobs-motor .fig { width: 80%; margin: 0 auto; }
div.tomo2 .fila .figobs-motor .fig { width: 100%; }
/* figuras de teoría apaisadas: cortan las columnas y van a todo el ancho (ver APAISADA) */
div.tomo2 .dos-col .apaisada { column-span: all; margin: 3mm 0; }
div.tomo2 .dos-col .apaisada .img-globos, div.tomo2 .dos-col figure.apaisada img { max-width: 100%; }
/* la logoaudiometría del tomo II es compacta (letra grande): sola, a media página */
div.tomo2 .figobs-motor.fig-logoaudiometria .fig { width: 50%; }
/* las emisiones del tomo II (compactas): cada una a todo el ancho (él, 2026-10-21) */
div.tomo2 .figobs-motor.fig-teoae .fig, div.tomo2 .figobs-motor.fig-dpoae .fig { width: 100%; }
/* tomo I (él, 2026-10-27: "usar los tamaños del tomo 2"): las figuras del motor
   que van en la columna, a todo su ancho (~83 mm). Así el audiograma unido
   mide lo que el de la hoja auditiva del tomo II (76 mm) y la logo compacta, lo
   que la del tomo II a media página; al 80 % de la columna no se leían.
   Fuera de la columna (caso a todo el ancho), las angostas (audiograma unido,
   campo libre, logo) a media página: al 80 % el audiograma unido quedaba de 138 mm */
div.tomo2.tomo1 .figobs-motor.angosta .fig { width: 50%; }
div.tomo2.tomo1 .dos-col .figobs-motor:not(.apaisada) .fig { width: 100%; }
.fila { display: flex; gap: 4mm; align-items: flex-start; break-inside: avoid; margin: 2mm 0 3mm; }
.fila-fig { flex: 1.7 1 0; }
.fila-tab { flex: 1 1 0; }
.fila .figobs, .fila .fig { margin: 0; }
/* las dos figuras de la fila, a la misma altura (la de la menor) y sin el
   alto intrínseco del SVG, que en una fila dejaba un hueco grande debajo */
.fila .img-globos { width: auto !important; }
.fila .img-globos img { height: 38mm; width: auto; max-width: 100%; }
.fila .fig { margin: 0; }
.fila figcaption { margin-top: 1mm; }
.fila table { margin: 0; }
/* figuras del motor en una fila (TEOAE y DPOAE), pasadas a <img>: la misma altura */
.fila img.grafico-img { display: block; height: 36mm; width: auto; max-width: 100%; margin: 0 auto; }
/* ':::lado ancho': las dos mitades del ancho, alto proporcional */
.fila-ancha .fila-fig { flex: 1 1 0; min-width: 0; }
.fila-ancha .img-globos { width: 100% !important; }
.fila-ancha .img-globos img { height: auto; width: 100%; }
.fila-ancha img.grafico-img { height: auto; width: 100%; }
"""


def css():
    return f"""
@font-face {{ font-family: Fraunces; src: url('{(FUENTES / 'fraunces-latin.woff2').as_uri()}'); }}
{fuentes_serif()}
@font-face {{ font-family: 'Plus Jakarta Sans'; src: url('{(FUENTES / 'plus-jakarta-sans-latin.woff2').as_uri()}'); }}
@font-face {{ font-family: 'Plus Jakarta Sans'; src: url('{(FUENTES / 'plus-jakarta-sans-latin-ext.woff2').as_uri()}'); }}
@page {{ size: {FORMATO['tamano']}; margin: {FORMATO['arriba']} {FORMATO['exterior']} {FORMATO['abajo']} {FORMATO['interior']};
        @bottom-right {{ content: counter(page); font: 8pt 'Plus Jakarta Sans'; color: #8f7a83; }}
        @bottom-left {{ content: "{TITULO}"; font: 8pt 'Plus Jakarta Sans'; color: #8f7a83; }} }}
@page :left {{ margin-left: {FORMATO['exterior']}; margin-right: {FORMATO['interior']};
        @bottom-left {{ content: counter(page); font: 8pt 'Plus Jakarta Sans'; color: #8f7a83; }}
        @bottom-right {{ content: "{TITULO}"; font: 8pt 'Plus Jakarta Sans'; color: #8f7a83; }} }}
@page :right {{ @top-right {{ content: string(capitulo); font: 7.5pt 'Plus Jakarta Sans'; color: #8f7a83; }} }}
@page :left {{ @top-left {{ content: string(capitulo); font: 7.5pt 'Plus Jakarta Sans'; color: #8f7a83; }} }}
@page portada {{ margin: 0; background: #24101a; @top-left {{ content: none; }} @top-right {{ content: none; }}
                @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}
@page inicial {{ @top-left {{ content: none; }} @top-right {{ content: none; }}
                @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}
@page frontal {{ @top-left {{ content: none; }} @top-right {{ content: none; }} @bottom-left {{ content: none; }}
                @bottom-right {{ content: counter(page, lower-roman); font: 8pt 'Plus Jakarta Sans'; color: #8f7a83; }} }}
@page frontal:left {{ @bottom-right {{ content: none; }}
                @bottom-left {{ content: counter(page, lower-roman); font: 8pt 'Plus Jakarta Sans'; color: #8f7a83; }} }}
@page :blank {{ @top-left {{ content: none; }} @top-right {{ content: none; }}
               @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}
@page parte {{ margin: 0; background: #8e2a4a; @top-left {{ content: none; }} @top-right {{ content: none; }}
              @bottom-left {{ content: none; }} @bottom-right {{ content: none; }} }}
html {{ font: 9.8pt/1.55 'Plus Jakarta Sans', sans-serif; color: #2a1a20; }}
body {{ margin: 0; }}
.portada {{ page: portada; position: relative; height: 297mm; color: #F8F1F3; box-sizing: border-box; }}
.pt-banda-sup {{ position: absolute; top: 0; left: 0; right: 0; height: 14mm; background: #8e2a4a; color: #fff;
                 font: 700 10pt/14mm 'Plus Jakarta Sans'; letter-spacing: 3pt; text-transform: uppercase; padding-left: 22mm; }}
.pt-centro {{ position: absolute; top: 58mm; left: 22mm; right: 22mm; border-left: 3pt solid var(--acento, #E7A7BA); padding-left: 8mm; }}
.portada h1 {{ font: 700 38pt/1.08 Fraunces, serif; color: #F8F1F3; margin: 0 0 7mm; }}
.portada .bajada {{ font: 15pt/1.3 'Plus Jakarta Sans'; color: var(--acento, #E7A7BA); margin: 0; }}
.portada .trazos {{ position: absolute; left: 0; right: 0; top: 150mm; width: 210mm; height: 78mm; }}
.portada .autores {{ position: absolute; left: 22mm; right: 22mm; bottom: 38mm; margin: 0; padding-top: 5mm;
                     border-top: .8pt solid #5a2a3c; color: #F8F1F3; }}
.pt-ed {{ font: 700 17pt/1.2 Fraunces, serif; margin: 0 0 3mm; }}
.pt-ed span, .in-ed span {{ display: block; font: 700 7pt 'Plus Jakarta Sans'; letter-spacing: 2.5pt; text-transform: uppercase;
                           color: #E7A7BA; margin-bottom: 1.2mm; }}
.pt-aut {{ font: 600 10.5pt/1.7 'Plus Jakarta Sans'; letter-spacing: .5pt; color: #F1DCE3; margin: 0; text-align: left; }}
.pt-logos, .cp-logos {{ position: absolute; left: 22mm; right: 22mm; bottom: 16mm; display: flex; align-items: center; gap: 10mm; }}
.pt-logos .logo, .cp-logos .logo {{ height: 13mm; }}
.pt-logos .logo.tm, .cp-logos .logo.tm {{ height: 17mm; }}
/* preliminares: números romanos, sin cabecera; el cuerpo arranca en 1 */
/* portadilla, portada interior y créditos van sin número; el resto de las preliminares, en romanos */
.portadilla, .interior, .creditos {{ page: inicial; }}
.indice, .preliminar {{ page: frontal; }}
/* El cuerpo es un grupo de páginas que parte en 1. Con counter-reset en el
   elemento WeasyPrint daba 1 en todo el índice (target-counter). */
.cuerpo {{ page: cuerpo; }}
@page cuerpo:nth(1 of cuerpo) {{ counter-reset: page 1; }}
.portadilla, .interior, .indice, .preliminar {{ break-before: right; }}
.creditos {{ break-before: left; }}
.interior {{ text-align: center; padding-top: 28mm; height: 255mm; box-sizing: border-box; position: relative; }}
.in-titulo {{ font: 700 28pt/1.12 Fraunces, serif; color: #24101a; margin: 0 10mm 4mm; }}
.in-bajada {{ font: 13pt 'Plus Jakarta Sans'; color: #8e2a4a; margin: 0 0 22mm; }}
.in-ed {{ font: 700 14pt Fraunces, serif; color: #24101a; margin: 0 0 7mm; }}
.in-ed span {{ color: #8e2a4a; margin: 1.5mm 0 0; order: 2; }}
.in-autores {{ font: 500 11pt/1.85 'Plus Jakarta Sans'; color: #2a1a20; margin: 0 0 12mm; }}
.in-edicion {{ font: 600 10pt 'Plus Jakarta Sans'; letter-spacing: 1.5pt; text-transform: uppercase; color: #8e2a4a; }}
.in-sello {{ position: absolute; left: 0; right: 0; bottom: 6mm; }}
.in-sello .logo {{ height: 15mm; margin: 0 6mm; vertical-align: middle; }}
.in-sello .logo.tm {{ height: 22mm; }}
.in-sello p {{ font: 9pt/1.5 'Plus Jakarta Sans'; color: #6f5a63; margin: 4mm 0 0; }}
h1.prelim {{ font: 700 24pt Fraunces, serif; color: #24101a; margin: 0 0 6mm; padding-bottom: 3mm; border-bottom: 2pt solid #8e2a4a; }}
.autores-lista {{ columns: 2; column-gap: 9mm; }}
.autor {{ margin: 0 0 6mm; break-inside: avoid; padding-left: 3mm; border-left: 1.5pt solid #E7A7BA; }}
.autor-n {{ font: 400 13pt Fraunces, serif; color: #24101a; margin: 0 0 1mm; }}
.autor-n span {{ font-weight: 700; }}
.autor p {{ text-align: left; hyphens: none; }}
.autor p {{ text-align: left; hyphens: none; }}
.autor-t {{ font: italic 8.6pt/1.4 'Plus Jakarta Sans'; color: #2a1a20; margin: 0; }}
.autor-a {{ font: 8.2pt/1.4 'Plus Jakarta Sans'; color: #6f5a63; margin: 0 0 1.2mm; }}
.autor-d {{ font: 600 8.6pt/1.4 'Plus Jakarta Sans'; color: #8e2a4a; margin: 0; }}
.autor-c {{ font: 8.2pt/1.4 'Plus Jakarta Sans'; color: #6f5a63; margin: .8mm 0 0; }}
.autor .pendiente {{ margin-top: 1.5mm; }}
.ap-tit {{ flex: 1; }}
.ap-autores {{ font: 600 9.6pt/1.4 'Plus Jakarta Sans'; color: #8e2a4a; margin: 2.5mm 0 0; letter-spacing: .2pt; }}
.ap-revision {{ font: 7.8pt/1.3 'Plus Jakarta Sans'; color: #8f7a83; margin: .8mm 0 0; }}
.simuladores {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5mm 7mm; margin: 6mm 0; }}
.sim {{ display: flex; gap: 4mm; align-items: flex-start; break-inside: avoid; padding: 3mm; border: .6pt solid #e7dde1;
        border-radius: 2.5mm; }}
.sim-qr {{ flex: none; width: 26mm; height: 26mm; }}
.sim-txt p {{ margin: 0; text-align: left; hyphens: none; }}
.sim-n {{ font: 700 12pt Fraunces, serif; color: #24101a; margin-bottom: 1mm !important; }}
.sim-d {{ font: 8.4pt/1.4 'Plus Jakarta Sans'; color: #4a3a40; }}
.sim-u {{ font: 600 8.2pt 'Plus Jakarta Sans'; color: #8e2a4a; margin-top: 1.5mm !important; }}
.sim-l {{ font: 7.6pt 'Plus Jakarta Sans'; color: #8f7a83; }}
.aviso-ia {{ display: inline-block; background: #c62f3a; color: #fff; font: 700 7pt 'Plus Jakarta Sans';
             letter-spacing: .6pt; text-transform: uppercase; padding: .4mm 1.6mm; border-radius: 1mm; margin-right: 1.5mm; }}
.toc-aut {{ font: italic 7.8pt/1.2 'Plus Jakarta Sans'; color: #8f7a83; margin: -1mm 0 1.6mm 11mm; }}
.contraportada {{ page: portada; break-before: left; position: relative; height: 297mm; color: #F8F1F3; }}
.cp-titulo {{ position: absolute; top: 40mm; left: 25mm; right: 25mm; margin: 0; font: 700 22pt/1.15 Fraunces, serif; }}
.cp-texto {{ position: absolute; top: 80mm; left: 25mm; right: 25mm; margin: 0; font: 11pt/1.6 'Plus Jakarta Sans'; color: #E9D6DD; }}
.cp-autores {{ position: absolute; left: 25mm; right: 25mm; bottom: 50mm; margin: 0; font: 600 10pt/1.6 'Plus Jakarta Sans'; text-align: left; }}
.cp-licencia {{ position: absolute; right: 25mm; bottom: 20mm; margin: 0; font: 8pt 'Plus Jakarta Sans'; color: #A68F98; }}
.portadilla {{ padding-top: 80mm; text-align: center; }}
.pd-titulo {{ font: 700 24pt/1.15 Fraunces, serif; color: #24101a; margin: 0 20mm 4mm; }}
.pd-bajada {{ font: 12pt 'Plus Jakarta Sans'; color: #8e2a4a; }}
.creditos {{ padding-top: 85mm; font-size: 8.4pt; line-height: 1.5; color: #4a3a40; }}
.creditos p {{ margin: 0 0 3mm; }}

.titulo-indice {{ font: 700 26pt Fraunces, serif; color: #24101a; margin: 0 0 6mm; padding-bottom: 3mm; border-bottom: 2pt solid #8e2a4a; }}
.toc-parte {{ font: 700 8pt 'Plus Jakarta Sans'; letter-spacing: 1.2pt; text-transform: uppercase; color: #8e2a4a;
              margin: 5mm 0 1.5mm; break-after: avoid; }}
a.toc {{ display: block; color: #2a1a20; text-decoration: none; font-size: 10pt; margin: 0 0 1.4mm; }}
/* El número lo escribe el armador en data-pag (dos pasadas): target-counter
   de WeasyPrint daba 1 en todo con el cuerpo como grupo de páginas. */
a.toc::after {{ content: leader('.') attr(data-pag); color: #8f7a83; }}
.toc-n {{ display: inline-block; width: 11mm; font-weight: 700; color: #8e2a4a; }}
/* Tomos sueltos: el índice es el de la obra; lo del otro tomo va en gris */
.toc-tomo {{ font: 700 13pt Fraunces, serif; color: #24101a; margin: 7mm 0 1mm; break-after: avoid; }}
.toc-tomo:first-of-type {{ margin-top: 0; }}
a.toc.otro-tomo, a.toc.otro-tomo .toc-n {{ color: #a8979e; }}
.pt-tomo {{ font: 600 11pt 'Plus Jakarta Sans'; letter-spacing: 2pt; text-transform: uppercase; color: #F8F1F3; margin: 6mm 0 0; }}
.in-tomo {{ font: 600 10pt 'Plus Jakarta Sans'; letter-spacing: 1.5pt; text-transform: uppercase; color: #24101a; margin: -16mm 0 22mm; }}
.cp-titulo span {{ display: block; margin-top: 3mm; font: 600 10pt 'Plus Jakarta Sans'; letter-spacing: 1.5pt;
                   text-transform: uppercase; color: var(--acento, #E7A7BA); }}
.parte {{ page: parte; break-before: right; height: 297mm; position: relative; color: #fff; }}
.pt-num {{ position: absolute; top: 95mm; left: 25mm; margin: 0; font: 700 13pt 'Plus Jakarta Sans'; letter-spacing: 3pt;
           text-transform: uppercase; color: #F5C9D6; }}
.pt-titulo {{ position: absolute; top: 108mm; left: 25mm; right: 25mm; margin: 0; font: 700 34pt/1.1 Fraunces, serif; color: #fff; }}
.apertura {{ break-before: right; display: flex; align-items: flex-end; gap: 6mm; margin: 0 0 7mm; padding-bottom: 4mm;
             border-bottom: 2pt solid #8e2a4a; }}
.ap-num {{ flex: none; width: 28mm; height: 28mm; background: #24101a; color: #fff; border-radius: 0 0 4mm 0;
           display: flex; flex-direction: column; justify-content: center; align-items: center; }}
.ap-tipo {{ font: 700 6.6pt 'Plus Jakarta Sans'; letter-spacing: 1.2pt; text-transform: uppercase; color: #E7A7BA; }}
.ap-n {{ font: 700 28pt/1 Fraunces, serif; margin-top: 1mm; }}
.apertura h1.capitulo {{ string-set: capitulo content(); break-before: auto; border: 0; padding: 0; margin: 0;
                         font: 700 25pt/1.1 Fraunces, serif; color: #24101a; }}
h1.capitulo {{ break-before: page; font: 700 26pt/1.1 Fraunces, serif; color: #24101a; margin: 0 0 6mm;
              padding-bottom: 3mm; border-bottom: 2pt solid #8e2a4a; }}
h2 {{ font: 600 15pt/1.2 Fraunces, serif; color: #24101a; margin: 8mm 0 2.5mm; break-after: avoid; }}
/* Índice del PDF (marcadores): parte > capítulo > sección. Los h3/h4 no
   entran: con ellos el panel era una mazamorra. */
.pt-titulo {{ bookmark-level: 1; bookmark-label: attr(data-marca); }}
h1.capitulo {{ bookmark-level: 2; bookmark-label: attr(data-marca); }}
h2 {{ bookmark-level: 3; }}
.preliminar h2 {{ bookmark-level: 2; }}
h3, h4, h5, h6 {{ bookmark-level: none; }}
h3 {{ font: 600 12pt/1.25 Fraunces, serif; color: #641c34; margin: 5mm 0 1.5mm; break-after: avoid; }}
h4 {{ font: 700 8.5pt 'Plus Jakarta Sans'; letter-spacing: .8pt; text-transform: uppercase; color: #7a2341;
      margin: 4mm 0 1mm; break-after: avoid; }}
p {{ margin: 0 0 2.4mm; orphans: 3; widows: 3; }}
li {{ orphans: 2; widows: 2; }}
h2, h3, h4, .rotulo-chico, .caja-titulo {{ break-after: avoid; }}
/* la ficha del caso no abre página (con break-before: page cada caso dejaba
   media hoja en blanco). Tampoco arrastra a los pasos que la siguen: la
   cadena de break-after: avoid hacía saltar ficha y pasos juntos y dejaba
   ~18 págs. en blanco en el libro (pasada de huecos, 2026-10-19) */
.caso {{ break-after: auto; }}
/* la ficha puede partirse en la historia clínica (entera dejaba media hoja en
   blanco); la cabecera y la anamnesis van juntas */
.caso-cab, .anamnesis {{ break-inside: avoid; }}
.historia li {{ break-inside: avoid; }}
/* un título de sección no queda solo al pie de la página */
h2 + p, h3 + p, h4 + p, h2 + ul, h3 + ul, h2 + ol, h3 + ol {{ break-before: avoid; }}
.caja {{ break-inside: avoid; }}
/* el recuadro largo sí se parte (entero saltaba y dejaba media página en
   blanco); el borde y el fondo se repiten en cada trozo */
.caja.larga {{ break-inside: auto; box-decoration-break: clone; }}
.caja.larga tr {{ break-inside: avoid; }}
/* la viñeta larga también se parte (dos líneas a cada lado, como todo li): entera
   saltaba de página y empujaba el final del capítulo a una hoja más. La guía del
   docente no: la parte acomodar.py entre viñetas, con su "continúa" */
.caja-docente li {{ break-inside: avoid; }}
/* figura con globos: la figura no se parte, pero la lista de globos puede
   seguir en la página siguiente (entera saltaba y dejaba el hueco) */
.figobs {{ break-inside: auto; }}
.figobs .fig {{ break-after: avoid; }}
/* sin lista de notas, la figura no tiene que quedar con lo que sigue (dejaba huecos) */
.figobs .fig:last-child {{ break-after: auto; }}
table {{ break-inside: auto; }}
tr {{ break-inside: avoid; }}
thead {{ display: table-header-group; }}
/* una tabla larga de los preliminares (abreviaturas) se parte entre filas:
   entera saltaba de página y dejaba el título solo */
.preliminar table {{ break-inside: auto; }}
.preliminar tr {{ break-inside: avoid; }}
.preliminar thead {{ display: table-header-group; }}
ol, ul {{ margin: 0 0 2.5mm; padding-left: 5mm; }}
li {{ margin-bottom: .8mm; }}
.pendiente {{ background: #fff6d6; border-left: 2pt solid #d9a400; padding: 2mm 3mm; margin: 1mm 0 3mm;
              font-size: 8.8pt; color: #5c4a00; border-radius: 0 1.5mm 1.5mm 0; }}
.pendiente span {{ font-weight: 700; text-transform: uppercase; letter-spacing: .6pt; font-size: 7.5pt; margin-right: 2mm; }}
.caso {{ border-top: 1.2pt solid #8e2a4a; margin: 8mm 0 3mm; padding-top: 4mm; }}
.caso-cab {{ display: flex; align-items: center; gap: 5mm; }}
.rostro {{ width: 24mm; height: 24mm; border-radius: 50%; object-fit: cover; flex: none; }}
.rostro-marco {{ position: relative; flex: none; width: 24mm; height: 24mm; }}
.sello-labsim {{ position: absolute; right: -1.2mm; bottom: -1.2mm; width: 8.5mm; height: 8.5mm;
                 border: .6mm solid #fff; border-radius: 50%; }}
.rostro.vacio {{ background: #f1e4e9; color: #8e2a4a; font: 700 15pt Fraunces, serif; display: flex;
                 align-items: center; justify-content: center; }}
.caso-num {{ font: 700 8pt 'Plus Jakarta Sans'; letter-spacing: 1pt; text-transform: uppercase; color: #8e2a4a; margin: 0; }}
.caso-quien {{ font: 600 15pt/1.2 Fraunces, serif; color: #24101a; margin: 0; }}
.caso-datos {{ color: #7d6670; margin: 0; }}
.estrella {{ color: #b08900; letter-spacing: 0; text-transform: none; font-weight: 600; }}
.anamnesis {{ margin: 3mm 0; }}
/* paciente que vuelve (H): resumen y mapa de dónde está cada cosa */
.resumen {{ margin: 0 0 1mm; }}
.mapa {{ font: 7.7pt/1.45 'Plus Jakarta Sans'; color: #7d6670; margin: 1mm 0 2mm; }}
.rotulo-chico {{ font: 700 7.5pt 'Plus Jakarta Sans'; letter-spacing: 1pt; text-transform: uppercase; color: #8f7a83;
                 margin: 3mm 0 1mm; break-after: avoid; }}
.historia {{ list-style: none; padding: 0; font-size: 8.8pt; }}
.historia .cuando {{ font-weight: 700; color: #7a2341; margin-right: 1.5mm; }}
.otoscopia {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6mm; margin: 2mm 0 4mm; break-inside: avoid; }}
/* cada oído: la foto y, a su lado, la descripción; la alterada más grande (él, 2026-10-21) */
.oto {{ display: flex; align-items: center; gap: 3mm; margin: 0; }}
.oto img {{ flex: none; border-radius: 50%; object-fit: cover; }}
.oto img.grande {{ width: 34mm; height: 34mm; }}
.oto img.chica {{ width: 24mm; height: 24mm; }}
.oto img.mediana, .oto .sin-foto.mediana {{ width: 29mm; height: 29mm; }}
.oto .sin-foto.grande {{ width: 34mm; height: 34mm; }}
.oto .sin-foto {{ flex: none; width: 24mm; height: 24mm; border-radius: 50%; border: .8pt dashed #c9b3bc;
  color: #a8939b; font-size: 7.2pt; display: flex; align-items: center; justify-content: center; }}
.oto figcaption {{ font-size: 8pt; line-height: 1.35; text-align: left; margin: 0; }}
.oto figcaption .od {{ color: #c62f3a; }}
.oto figcaption .oi {{ color: #2c5cb0; }}
.dos-col {{ column-count: 2; column-gap: 7mm; }}
.referencias {{ column-count: 2; column-gap: 6mm; font-size: 7.6pt; line-height: 1.38; color: #3a2a30; }}
.referencias h3 {{ font-size: 9pt; margin: 2.5mm 0 1mm; }}
.referencias ol {{ padding-left: 4.5mm; margin-bottom: 1.5mm; }}
.referencias li {{ margin-bottom: .5mm; overflow-wrap: anywhere; }}
/* la pone acomodar.py cuando la última página del capítulo queda casi vacía */
.referencias.apretada {{ font-size: 7.3pt; line-height: 1.3; }}
.referencias.apretada li {{ margin-bottom: 0; }}
.dos-col h3 {{ break-after: avoid; }}
.dos-col h2.en-columna {{ break-after: avoid; margin-top: 4mm; }}
.dos-col h2.en-columna:first-child {{ margin-top: 0; }}
.dos-col .ancho, .dos-col table.ancho {{ column-span: all; }}
/* fichas y figuras relatadas van siempre a todo el ancho, aunque caigan en una sección a dos columnas */
.dos-col .caso, .dos-col .caja-pregunta.ancho {{ column-span: all; }}
/* dentro de las columnas, la figura va al ancho de la columna */
.dos-col .figobs {{ break-inside: avoid; margin: 2mm 0 3mm; }}
.dos-col .figobs .img-globos {{ width: 100% !important; }}
.caja {{ break-inside: avoid; border-radius: 2mm; padding: 2.6mm 3.4mm 1.4mm; margin: 2mm 0 4mm; font-size: 8.9pt; line-height: 1.45; }}
.caja p, .caja li {{ margin-bottom: 1.2mm; }}
.caja.t2 {{ font-size: 7.6pt; line-height: 1.38; }}
table.t2, .caja table.t2 {{ font-size: 7.6pt; line-height: 1.32; }}
table.t2 td, table.t2 th {{ padding: .7mm 1.3mm; }}
.caja.t2 p, .caja.t2 li {{ margin-bottom: .9mm; }}
.caja ul, .caja ol {{ padding-left: 4.5mm; }}
.caja-titulo {{ font: 700 7.6pt 'Plus Jakarta Sans'; letter-spacing: 1pt; text-transform: uppercase; margin: 0 0 1.5mm !important; }}
/* Tablas con grilla: sin líneas no se leían las filas ni las columnas. */
table {{ width: 100%; border-collapse: collapse; font-size: 8.6pt; line-height: 1.4; margin: 1mm 0 3mm;
         border: .7pt solid #b9a3ad; }}
th, td {{ padding: 1mm 1.6mm; border: .5pt solid #cdbcc4; text-align: left; vertical-align: top; }}
th {{ background: #f1e4e9; color: #24101a; font-weight: 700; }}
tbody tr:nth-child(even) td {{ background: #faf6f8; }}
/* símbolos y palabras del oído en el texto: <span class="od">○</span> */
span.od {{ color: #c62f3a; font-weight: 700; }}
span.oi {{ color: #2c5cb0; font-weight: 700; }}
span.cl {{ color: #2e8540; font-weight: 700; }}
table caption {{ caption-side: top; text-align: left; font-size: 8pt; color: #5c4a52; padding: 0 0 1mm; }}
.tabla-n {{ font-weight: 700; color: #8e2a4a; letter-spacing: .3pt; }}
.caja table {{ font-size: 8pt; }}
.caja td, .caja th {{ padding: .9mm 1.4mm; }}
.tablas-lado, .tablas-lado > tbody > tr > td {{ border: none; background: none !important; padding: 0; margin: 0; }}
.tablas-lado > tbody > tr > td + td {{ padding-left: 3mm; }}
.tablas-lado table {{ margin: 0; }}
.tablas-lado table td:first-child, .tablas-lado table th {{ white-space: nowrap; }}
.caja-objetivos {{ background: #24101a; color: #f8eef1; }}
.caja-objetivos .caja-titulo {{ color: #E7A7BA; }}
.caja-objetivos strong {{ color: #fff; }}
.caja-ayuda {{ background: #eef4fb; border-left: 2.4pt solid #2c5cb0; }}
.caja-ayuda .caja-titulo {{ color: #2c5cb0; }}
.caja-sabias {{ background: #f4f1fb; border-left: 2.4pt solid #6a4fb3; }}
.caja-sabias .caja-titulo {{ color: #6a4fb3; }}
.caja-ojo {{ background: #fdf0ef; border-left: 2.4pt solid #c62f3a; }}
.caja-ojo .caja-titulo {{ color: #c62f3a; }}
.caja-pregunta {{ background: #fff8e6; border: .8pt dashed #c99400; }}
.caja-pregunta .caja-titulo {{ color: #9a7100; }}
.caja-docente {{ background: #eaf6ef; border: 1pt solid #2e7d4f; }}
.caja-docente .caja-titulo {{ color: #2e7d4f; }}
/* la guía partida (acomodar.py): "continúa" al pie del primer trozo */
.caja .continua {{ text-align: right; font: 600 7.4pt 'Plus Jakarta Sans'; letter-spacing: .6pt; color: #2e7d4f;
                  margin: 0 0 1mm !important; }}
/* los pasos 1-3 de un caso, en una fila y en letra más chica */
.pasos {{ display: flex; gap: 3mm; align-items: stretch; margin: 2mm 0 4mm; break-inside: avoid; }}
.pasos .caja {{ flex: 1 1 0; margin: 0; font-size: 8.2pt; line-height: 1.38; padding: 2mm 2.6mm 1mm; }}
.pasos .caja.t2 {{ font-size: 7.6pt; }}
.pasos .caja-titulo {{ font-size: 6.8pt; letter-spacing: .6pt; }}
/* preliminares: recuadros de muestra en cards y siglas a dos columnas */
.cards {{ display: flex; flex-wrap: wrap; gap: 3mm; margin: 2mm 0 4mm; }}
.cards .caja {{ flex: 1 1 30%; margin: 0; font-size: 8.4pt; line-height: 1.38; }}
.siglas {{ column-count: 2; column-gap: 7mm; font-size: 8pt; line-height: 1.35; text-align: left; hyphens: none; }}
.siglas p {{ break-inside: avoid; margin: 0 0 1.1mm; padding-left: 3mm; text-indent: -3mm; text-align: left !important; hyphens: none; }}
.siglas strong {{ color: #8e2a4a; }}
.caja-truco {{ background: #f0f7f2; border: 1pt solid #2e8540; border-radius: 2mm; }}
.caja-truco .caja-titulo {{ color: #2e8540; }}
.caja-truco .caja-titulo::before {{ content: '✦ '; }}
.caja-comentario {{ background: #f3f3f1; border-left: 2.4pt solid #8a8a90; font-style: italic; }}
.caja-comentario .caja-titulo {{ color: #55555b; font-style: normal; }}
/* LabSim es una herramienta, no el tema (él, 2026-10-19): una o dos líneas,
   qué caso usar y qué hacer para ver el resultado */
.caja-simulador {{ background: #f1f5f6; border-left: 2.4pt solid #3d7a8a; font-size: 8.4pt; }}
.caja-simulador .caja-titulo {{ color: #3d7a8a; }}
.caja-simulador .caja-titulo::before {{ content: '▶ '; }}
.figobs {{ margin: 3mm 0 5mm; }}
.figobs .fig {{ margin: 0 0 1mm; }}
.leyenda {{ display: block; font-size: 7.2pt; line-height: 1.38; margin-top: 1mm; color: #4a3a41; }}
.leyenda .ley {{ margin-right: 1.2mm; }}
.globo-mini {{ display: inline-block; width: 3.4mm; height: 3.4mm; line-height: 3.4mm; border-radius: 50%; background: #24101a;
               color: #fff; font: 700 6pt 'Plus Jakarta Sans'; text-align: center; vertical-align: .2mm; }}
ol.obs {{ list-style: none; padding: 2.4mm 3mm 1mm; margin: 0; background: #f7f3f4; border-radius: 2mm;
          column-count: 2; column-gap: 6mm; font-size: 8.7pt; line-height: 1.42; }}
ol.obs li {{ break-inside: avoid; margin: 0 0 1.8mm; padding-left: 6.5mm; position: relative; }}
ol.obs li.sin-globo {{ padding-left: 0; }}
.globo {{ position: absolute; left: 0; top: .2mm; width: 4.6mm; height: 4.6mm; border-radius: 50%; background: #24101a;
          color: #fff; font: 700 7.4pt/4.6mm 'Plus Jakarta Sans'; text-align: center; }}
.ilustracion {{ margin: 2mm 0 4mm; break-inside: avoid; text-align: center; }}
.ilustracion img {{ max-width: 100%; max-height: 95mm; }}
.ilu-pendiente {{ border: 1pt dashed #b9a3ac; border-radius: 2mm; background: #fbf8f9; color: #6f5a63; padding: 8mm 5mm;
                  font-size: 8.8pt; }}
.ilu-pendiente span {{ display: block; font: 700 7.5pt 'Plus Jakarta Sans'; letter-spacing: 1pt; text-transform: uppercase;
                       color: #8e2a4a; margin-bottom: 1.5mm; }}
.img-centro {{ text-align: center; }}
.img-globos {{ position: relative; display: inline-block; max-width: 100%; text-align: left; }}
.img-globos img {{ display: block; width: 100%; max-height: 170mm; border-radius: 1.5mm; }}
.img-globos:not([style]) img {{ width: auto; max-width: 100%; }}
.globo-img {{ position: absolute; transform: translate(-50%, -50%); width: 5.4mm; height: 5.4mm; border-radius: 50%;
              background: #24101a; color: #fff; border: .5mm solid #fff; font: 700 7.6pt/5.4mm 'Plus Jakarta Sans';
              text-align: center; box-shadow: 0 0 0 .3mm rgba(0,0,0,.15); }}
.fig {{ margin: 2mm 0 5mm; break-inside: avoid; }}
.fig svg.grafico {{ display: block; max-width: 100%; height: auto; margin: 0 auto; }}
figcaption {{ font-size: 7.8pt; color: #7d6670; margin-top: 1.2mm; text-align: center; }}
strong {{ color: #24101a; }}
{tipo_css()}
{TOMO2_CSS}
"""


def partes_del_indice():
    """{clave de capítulo: (parte, título de la parte)} leído de indice.md."""
    out, parte = {}, None
    for linea in (TEXTO / 'indice.md').read_text(encoding='utf-8').splitlines():
        m = re.match(r'^## (.+)$', linea)
        if m:
            titulo = m[1].strip()
            pm = re.match(r'Parte ([IVX]+) — (.+)', titulo)
            parte = (f'Parte {pm[1]}', pm[2]) if pm else (titulo, '')
            continue
        m = re.match(r'^### ([HB]?\d+)\. ', linea)
        if m and parte:
            out[m[1]] = parte
    return out


def trazos_portada(color=ACENTO[None]):
    """Franja de trazos de PEAT para la portada, dibujados con la misma forma que el motor."""
    import math
    w, h, filas = 600, 220, 7
    caminos = []
    for k in range(filas):
        base = 30 + k * 27
        amp = 14 * (1 - k / (filas + 2))
        lat = 5.6 + k * 0.35
        pts = []
        for i in range(301):
            ms = i / 25
            y = sum(a * math.exp(-((ms - l) / 0.28) ** 2) for a, l in ((0.5, 1.6 + k * .08), (0.7, 3.8 + k * .2), (1.0, lat)))
            y -= 0.5 * math.exp(-((ms - lat - 1.1) / 0.5) ** 2)
            y += 0.06 * math.sin(ms * 7 + k)
            pts.append(f'{ms / 12 * w:.1f},{base - y * amp:.1f}')
        op = 0.85 - k * 0.09
        caminos.append(f'<path d="M{" L".join(pts)}" fill="none" stroke="{color}" stroke-width="1.6" stroke-opacity="{op:.2f}"/>')
    return (f'<svg class="trazos" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" preserveAspectRatio="none">'
            + ''.join(caminos) + '</svg>')


def logo(nombre, clase=''):
    return f'<img class="logo {clase}" src="{(LOGOS / nombre).as_uri()}">'


def paginas_iniciales(capitulos, tomo=None, piezas=False):
    """Portada, portadilla, portada interior, créditos, autores, prólogo,
    presentación, índice, cómo usar y abreviaturas. Cada una empieza en
    página derecha; las hojas blancas de por medio las pone el paginado.
    tomo: 'I' o 'II' para un tomo suelto (None, el libro en un tomo): el
    prólogo y la presentación van solo en el I y el índice es el de la obra
    entera, con lo del otro tomo rotulado y sin número.
    piezas: devuelve cada página por su nombre, para armarlas sueltas."""
    anio = __import__('datetime').date.today().year
    rotulo = f'Tomo {tomo} · {TOMOS[tomo]}' if tomo else ''
    acento = f' style="--acento: {ACENTO[tomo]}"'
    portada = (f'<section class="portada"{acento}><div class="pt-banda-sup">TecMedHub · Universidad Austral de Chile</div>'
               f'<div class="pt-centro"><h1>{TITULO}</h1><p class="bajada">{BAJADA}</p>'
               + (f'<p class="pt-tomo">{rotulo}</p>' if tomo else '') + '</div>'
               f'{trazos_portada(ACENTO[tomo])}'
               + f'<div class="autores"><p class="pt-aut">{lista_alfabetica()}</p></div>' +
               f'<div class="pt-logos">{logo("uach-pm-blanco.png")}{logo("tecmedhub-blanco.png", "tm")}</div></section>')
    portadilla = (f'<section class="portadilla"><p class="pd-titulo">{TITULO}</p>'
                  + (f'<p class="pd-bajada">Tomo {tomo}</p>' if tomo else '') + '</section>')
    interior = (f'<section class="interior"><p class="in-titulo">{TITULO}</p><p class="in-bajada">{BAJADA}</p>'
                + (f'<p class="in-tomo">{rotulo}</p>' if tomo else '')
                + f'<p class="in-ed">{nombre_completo(EDITOR)}<span>editor</span></p>'
                f'<p class="in-autores">{"<br>".join(nombre_completo(k) for k in orden_autores()[1:])}</p>' +
                f'<p class="in-edicion">{EDICION}</p>'
                f'<div class="in-sello">{logo("uach-pm.png")}{logo("tecmedhub.png", "tm")}'
                f'<p>{" · ".join(SELLO)}<br>{CIUDAD}, {anio}</p></div></section>')
    volumen = f'Vol. {"1" if tomo == "I" else "2"}, {TOMOS[tomo]}. ' if tomo else ''
    obra = ('<p>Obra en dos tomos. Tomo I: Bases (B1-B5) y Caja de herramientas (H1-H32). '
            'Tomo II: capítulos clínicos (1-38). Las remisiones a B y H llevan al tomo I; '
            'las remisiones a capítulos, al tomo II.</p>')
    creditos = (f'<section class="creditos"><p><strong>{TITULO}</strong><br>{BAJADA}'
                + (f'<br>{rotulo}' if tomo else '') + '</p>'
                f'<p>{EDICION}, {anio}</p>'
                + (obra if tomo else '')
                + f'<p>Editor: {nombre_completo(EDITOR)}.<br>Autoras y autores: '
                f'{", ".join(nombre_completo(k) for k in orden_autores())}.<br>'
                f'Revisión de los casos clínicos: {" y ".join(nombre_completo(k) for k in REVISORES_CASOS)}, '
                'mitad cada uno (el revisor de cada capítulo va bajo su título).</p>'
                f'<p>Cómo citar este libro: {cita_vancouver(EDITOR)}, editor. {TITULO}. {BAJADA}. {volumen}1.ª ed. '
                f'{CIUDAD}: TecMedHub, Universidad Austral de Chile; {anio}.</p>'
                # uno solo, acá (él, 2026-10-19): antes iba al final de cada capítulo
                f'<p>Cómo citar un capítulo: Autores del capítulo. Título del capítulo. En: {cita_vancouver(EDITOR)}, '
                f'editor. {TITULO}. {BAJADA}. {volumen}1.ª ed. {CIUDAD}: TecMedHub, Universidad Austral de Chile; '
                f'{anio}. Los autores de cada capítulo van bajo su título.</p>' +
                f'<p>Edita: {", ".join(SELLO)}. {CIUDAD}, Chile.</p>'
                f'<p>ISBN: en trámite</p>'
                f'<p>Esta obra se distribuye con licencia <strong>Creative Commons Atribución-NoComercial-'
                f'CompartirIgual 4.0 Internacional ({LICENCIA})</strong>. Puedes copiarla, distribuirla y adaptarla '
                f'sin fines comerciales, citando a los autores y compartiendo las obras derivadas con la misma licencia.</p>'
                f'<p>Los pacientes de los casos son ficticios. Sus exámenes fueron generados con simuladores de apoyo '
                f'(LabSim y, en las secciones que los usan, trainHIT y labyrinthus3d). '
                f'Las otoscopías provienen de bancos de imágenes de acceso libre, con su autoría y licencia en el pie '
                f'de cada figura.</p>'
                f'<p>La audiología avanza: las normas, valores de referencia y criterios de este libro se revisaron '
                f'con la bibliografía citada en cada capítulo, pero quien atiende a un paciente debe contrastarlos '
                f'con la normativa vigente y el protocolo de su lugar de trabajo.</p>'
                f'<p>Diseño y diagramación: TecMedHub, con herramientas propias.</p></section>')
    def ficha_autor(k):
        a = AUTORES[k]
        datos = [x for x in (a.get('rol'), a.get('areas')) if x]
        caps = capitulos_de(k)
        return (f'<div class="autor"><p class="autor-n">{a["nombre"]} <span>{a["apellidos"]}</span></p>'
                + f'<p class="autor-t">{". ".join(a.get("titulo", []))}</p>'
                # afiliacion: una o varias (lista), cada una en su línea
                + ''.join(f'<p class="autor-a">{x}</p>' for x in ([a['afiliacion']] if isinstance(a.get('afiliacion'), str)
                                                                   else a.get('afiliacion', [])))
                + ''.join(f'<p class="autor-d">{x}</p>' for x in datos)
                + (f'<p class="autor-c">Capítulos: {caps}</p>' if caps else '')
                + (f'<p class="autor-c">Revisó los casos de los capítulos {", ".join(map(str, REVISORES_CASOS[k][:-1]))} '
                   f'y {REVISORES_CASOS[k][-1]}</p>' if k in REVISORES_CASOS else '')
                + (f'<p class="autor-c">ORCID {a["orcid"]}</p>' if a.get('orcid') else '')
                + (f'<div class="pendiente"><span>Falta texto</span> {a["falta"]}</div>' if a.get('falta') else '')
                + '</div>')
    autores = ('<section class="preliminar"><h1 class="prelim">Autoras y autores</h1><div class="autores-lista">'
               + ''.join(ficha_autor(k) for k in orden_autores()) + '</div></section>')
    prelim = {f.stem: capitulo(f.read_text(encoding='utf-8')) for f in sorted(PRELIMINARES.glob('*.md'))}
    antes = ''.join(v for k, v in prelim.items() if k[:2] in ('01', '02')) if tomo in (None, 'I') else ''
    despues = ''.join(v for k, v in prelim.items() if k[:2] not in ('01', '02'))
    filas, parte_actual, tomo_actual = [], None, None
    for cap, titulo, parte in capitulos:
        if tomo and tomo_de(cap) != tomo_actual:
            tomo_actual = tomo_de(cap)
            filas.append(f'<p class="toc-tomo">Tomo {tomo_actual} · {TOMOS[tomo_actual]}</p>')
        if parte and parte != parte_actual:
            filas.append(f'<p class="toc-parte">{parte[0]}{" · " + parte[1] if parte[1] else ""}</p>')
            parte_actual = parte
        if tomo and tomo_de(cap) != tomo:
            filas.append(f'<a class="toc otro-tomo" data-pag="Tomo {tomo_de(cap)}"><span class="toc-n">{cap}</span>{titulo}</a>')
        else:
            filas.append(f'<a class="toc" href="#cap-{cap}" data-pag="@@PAG-{cap}@@"><span class="toc-n">{cap}</span>{titulo}</a>')
        if AUTORIA.get(cap):
            filas.append(f'<p class="toc-aut">{", ".join(AUTORES[k]["apellidos"] for k in AUTORIA[cap])}</p>')
    indice = f'<section class="indice"><h1 class="titulo-indice">Índice</h1>{"".join(filas)}</section>'
    if piezas:
        return dict(portada=portada, portadilla=portadilla, interior=interior, creditos=creditos,
                    autores=autores, indice=indice)
    return portada + portadilla + interior + creditos + autores + antes + indice + despues


def contraportada(tomo=None):
    return (f'<section class="contraportada" style="--acento: {ACENTO[tomo]}"><p class="cp-titulo">{TITULO}'
            + (f'<span>Tomo {tomo} · {TOMOS[tomo]}</span>' if tomo else '') + '</p>'
            f'<p class="cp-texto">Un libro para aprender a evaluar y rehabilitar en otorrinolaringología como se '
            f'aprende en el box: con pacientes. Cada técnica se explica paso a paso y cada caso se razona desde la '
            f'anamnesis hasta el diagnóstico, con los exámenes relatados sobre sus gráficos. Los simuladores de '
            f'apoyo generan los pacientes y sus resultados, así que muchos casos se pueden atender en el '
            f'simulador.</p>'
            + f'<p class="cp-autores">{lista_alfabetica()}</p>' +
            f'<div class="cp-logos">{logo("uach-pm-blanco.png")}{logo("tecmedhub-blanco.png", "tm")}</div>'
            f'<p class="cp-licencia">{LICENCIA}</p></section>')


def separador(parte):
    # data-marca: el separador es el primer nivel del índice del PDF y los
    # capítulos cuelgan de él
    if not parte[1]:          # Bases, Caja de herramientas: el nombre va grande
        marca = html.escape(parte[0], quote=True)
        return f'<section class="parte"><p class="pt-titulo" data-marca="{marca}">{parte[0]}</p></section>'
    marca = html.escape(f'{parte[0]} · {parte[1]}', quote=True)
    return (f'<section class="parte"><p class="pt-num">{parte[0]}</p>'
            f'<p class="pt-titulo" data-marca="{marca}">{parte[1]}</p></section>')


def escribir_con_indice(doc, destino):
    """Libro completo en dos pasadas: la primera ubica la página de cada
    capítulo (anclas cap-*), la segunda escribe esos números en el índice.
    Los números del índice no cambian el largo de nada, así que la segunda
    pasada pagina igual que la primera."""
    import logging
    from weasyprint import HTML
    logging.getLogger('weasyprint').setLevel(logging.ERROR)
    # '000' ocupa lo que un número real: el índice pagina igual en las dos pasadas
    primera = HTML(string=re.sub(r'@@PAG-[^@]+@@', '000', doc), base_url=str(LIBRO) + '/').render()
    pagina_de, inicio = {}, None
    for i, pag in enumerate(primera.pages):
        for ancla in pag.anchors:
            if ancla == 'inicio-cuerpo' and inicio is None:
                inicio = i
            if ancla.startswith('cap-') and ancla not in pagina_de:
                pagina_de[ancla] = i
    inicio = inicio or 0
    doc = re.sub(r'@@PAG-([A-Z]?\d+)@@',
                 lambda m: str(pagina_de[f'cap-{m[1]}'] - inicio + 1) if f'cap-{m[1]}' in pagina_de else '',
                 doc)
    HTML(string=doc, base_url=str(LIBRO) + '/').write_pdf(str(destino))


PIEZAS = ('prelim', 'portadas', 'indice', 'parte', 'frente')


def sin_tildes(s):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')


def lista_capitulos():
    """[(cap, título, parte)] en el orden del libro, sin componer nada (para el índice)."""
    partes = partes_del_indice()
    out = []
    for a in sorted(CAPITULOS.glob('*.md'), key=lambda a: ({'B': 0, 'H': 1}.get(a.name[:1].upper(), 2), a.name)):
        m = re.match(r'#\s+([A-Z]?\d+)\.\s*(.+)', a.read_text(encoding='utf-8'))
        cap, titulo = (m[1], m[2].strip()) if m else ('', a.stem)
        out.append((cap, titulo, partes.get(cap)))
    return out


def escribir_suelto(cuerpo, destino):
    """Una pieza suelta (preliminares, portadas, índice) en salida/, de una pasada."""
    doc = (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{TITULO}</title>'
           f'<style>{css()}</style></head><body>{cuerpo}</body></html>')
    SALIDA.mkdir(exist_ok=True)
    weasy = shutil.which('weasyprint') or str(pathlib.Path.home() / '.local' / 'bin' / 'weasyprint')
    with tempfile.NamedTemporaryFile('w', suffix='.html', encoding='utf-8', delete=False) as f:
        f.write(doc)
    temporal = destino.with_name(f'.{destino.stem}.{os.getpid()}.pdf')
    try:
        subprocess.run([weasy, '-u', str(LIBRO) + '/', f.name, str(temporal)], check=True)
        os.replace(temporal, destino)
    finally:
        pathlib.Path(f.name).unlink()
        temporal.unlink(missing_ok=True)
    print(destino)


def armar_pieza(pieza, nombres, tomo=None):
    sufijo = f'-tomo-{tomo}' if tomo else ''
    if pieza == 'frente':
        # preliminares y portadas nuevas en libro.pdf y los dos tomos, a la vez:
        # los capítulos salen de la caché (un capítulo que sí cambió se recompone)
        # solo preliminares y portadas (él, 2026-10-19: "ahora maquetearé y
        # podemos confundirnos"): los capítulos van tal como están en la caché,
        # sin componer ninguno; los tres PDF a la vez
        orden = [sys.executable, __file__, '--completo', '--solo-cache']
        procesos = [subprocess.Popen([*orden, *t]) for t in ([], ['--tomo', 'I'], ['--tomo', 'II'])]
        if any(p.wait() for p in procesos):
            sys.exit('Falló el armado de alguno de los tres PDF')
        return
    if pieza == 'prelim':
        todos = sorted(PRELIMINARES.glob('*.md'))
        archivos = [f for f in todos if not nombres or any(sin_tildes(n) in sin_tildes(f.stem) for n in nombres)]
        if not archivos:
            sys.exit(f'No hay preliminares con "{" ".join(nombres)}". Hay: {", ".join(f.stem for f in todos)}')
        cuerpo = ''.join(capitulo(f.read_text(encoding='utf-8')) for f in archivos)
        escribir_suelto(cuerpo, SALIDA / ('prelim' + ''.join(f'-{sin_tildes(n)}' for n in nombres) + '.pdf'))
    elif pieza == 'portadas':
        p = paginas_iniciales([], tomo, piezas=True)
        cuerpo = p['portada'] + p['portadilla'] + p['interior'] + p['creditos'] + p['autores'] + contraportada(tomo)
        escribir_suelto(cuerpo, SALIDA / f'portadas{sufijo}.pdf')
    elif pieza == 'indice':
        # los números de página y los enlaces solo existen con el libro entero
        indice = paginas_iniciales(lista_capitulos(), tomo, piezas=True)['indice']
        indice = re.sub(r'@@PAG-[A-Z]?\d+@@| href="#cap-[A-Z]?\d+"', '', indice)
        escribir_suelto(indice, SALIDA / f'indice{sufijo}.pdf')
    else:
        # una parte: su separador y sus capítulos, con la misma caché que el libro
        import armado_incremental
        if not nombres:
            sys.exit('Falta la parte: parte III, parte bases, parte herramientas...')
        partes = partes_del_indice()
        for n in nombres:
            romano = re.fullmatch(r'[IVXivx]+', n)
            caps = {c for c, p in partes.items()
                    if (p[0] == f'Parte {n.upper()}' if romano else sin_tildes(n) in sin_tildes(' '.join(p)))}
            halladas = {partes[c] for c in caps}
            if len(halladas) != 1:
                sys.exit(f'"{n}" no calza con una sola parte: '
                         + (', '.join(' · '.join(x for x in p if x) for p in halladas) or 'ninguna'))
            nombre = n.upper() if romano else re.sub(r'\W+', '-', sin_tildes(n))
            armado_incremental.armar(caps=caps, con_frente=False, destino=SALIDA / f'parte-{nombre}.pdf',
                                     sufijo=f'-parte-{nombre}')


def main():
    global FORMATO
    args = sys.argv[1:]
    if '--sin-completo' in args:      # ya es lo normal; se acepta por quien todavía lo pase
        args.remove('--sin-completo')
    completo = '--completo' in args
    if completo:
        args.remove('--completo')
    if '--formato' in args:
        i = args.index('--formato')
        FORMATO = FORMATOS[args[i + 1]]
        del args[i:i + 2]
    una_pieza = '--de-una-pieza' in args
    if una_pieza:
        args.remove('--de-una-pieza')
    solo_frente = '--solo-frente' in args
    if solo_frente:
        args.remove('--solo-frente')
    solo_cache = '--solo-cache' in args
    if solo_cache:
        args.remove('--solo-cache')
    tomos = []
    if '--tomos' in args:
        args.remove('--tomos')
        tomos = list(TOMOS)
    if '--tomo' in args:
        i = args.index('--tomo')
        tomos = [{'1': 'I', '2': 'II'}.get(args[i + 1], args[i + 1].upper())]
        del args[i:i + 2]
        if tomos[0] not in TOMOS:
            sys.exit(f'Tomo desconocido: {tomos[0]} (hay {", ".join(TOMOS)})')
    pedido = args
    if pedido and pedido[0] in PIEZAS:
        armar_pieza(pedido[0], pedido[1:], tomos[0] if len(tomos) == 1 else None)
        return
    if (tomos or una_pieza or not pedido) and not completo:
        print(__doc__)
        sys.exit('El libro entero (o un tomo) se arma solo con --completo.')
    if tomos:
        # libro-tomo-I.pdf / libro-tomo-II.pdf, con la misma caché que libro.pdf
        import armado_incremental
        for t in tomos:
            armado_incremental.armar(tomo=t, solo_frente=solo_frente, solo_cache=solo_cache)
        return
    if not pedido and not una_pieza:
        # Libro completo: por capítulos con caché (armado_incremental.py).
        # --de-una-pieza compone las ~500 páginas juntas, en dos pasadas.
        import armado_incremental
        armado_incremental.armar(solo_frente=solo_frente, solo_cache=solo_cache)
        return

    def clave(x):
        # 'H04' -> 'H4', '011' -> '11'
        return re.sub(r'^([A-Za-z]?)0*', r'\1', str(x)).upper()

    # orden del libro: Bases (B1...), Caja de herramientas (H1...), capítulos clínicos
    archivos = sorted(CAPITULOS.glob('*.md'), key=lambda a: ({'B': 0, 'H': 1}.get(a.name[:1].upper(), 2), a.name))
    if pedido:
        archivos = [a for a in archivos if clave(a.name.split('-')[0]) in {clave(p) for p in pedido}]
    if not archivos:
        sys.exit('No hay capítulos que armar en capitulos/')
    if pedido:
        # un capítulo suelto: sin portada, índice ni separadores
        cuerpo = ''.join(capitulo(a.read_text(encoding='utf-8')) for a in archivos)
    else:
        partes = partes_del_indice()
        capitulos, cuerpo_caps, parte_actual = [], [], None
        for a in archivos:
            md = a.read_text(encoding='utf-8')
            m = re.match(r'#\s+([A-Z]?\d+)\.\s*(.+)', md)
            cap, titulo = (m[1], m[2].strip()) if m else ('', a.stem)
            parte = partes.get(cap)
            capitulos.append((cap, titulo, parte))
            if parte and parte != parte_actual:
                cuerpo_caps.append(separador(parte))
                parte_actual = parte
            cuerpo_caps.append(capitulo(md))
        cuerpo = (paginas_iniciales(capitulos) + '<div class="cuerpo" id="inicio-cuerpo">' + ''.join(cuerpo_caps) + '</div>'
                  + contraportada())
    doc = f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{TITULO}</title><style>{css()}</style></head><body>{cuerpo}</body></html>'
    if pedido:
        SALIDA.mkdir(exist_ok=True)
        destino = SALIDA / f'capitulo-{"-".join(pedido)}.pdf'
    else:
        destino = DIGITAL / 'libro.pdf'
    weasy = shutil.which('weasyprint') or str(pathlib.Path.home() / '.local' / 'bin' / 'weasyprint')
    with tempfile.NamedTemporaryFile('w', suffix='.html', encoding='utf-8', delete=False) as f:
        f.write(doc)
    # Se escribe aparte y se reemplaza de una vez: quien tenga libro.pdf
    # abierto (o dos armados a la vez) nunca ve un PDF a medio escribir.
    temporal = destino.with_name(f'.{destino.stem}.{os.getpid()}.pdf')
    try:
        if pedido and all(estilo_t2(clave(x)) for x in pedido):
            # Tomo II: con el acomodo (acomodar.py), para que la prueba de un
            # capítulo salga como en el tomo: el texto sube a los huecos de las
            # columnas y las figuras se achican si hace falta
            import acomodar
            acomodar.componer(doc, str(LIBRO) + '/').write_pdf(str(temporal))
        elif pedido:
            subprocess.run([weasy, '-u', str(LIBRO) + '/', f.name, str(temporal)], check=True)
        else:
            escribir_con_indice(doc, temporal)
        os.replace(temporal, destino)
    finally:
        pathlib.Path(f.name).unlink()
        temporal.unlink(missing_ok=True)
    print(destino)


if __name__ == '__main__':
    main()
