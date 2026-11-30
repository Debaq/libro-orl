#!/usr/bin/env python3
"""Copia a otoscopias/ las fotos de otoscopía de los casos (tomo II y, desde el
2026-10-27, los de las H del tomo I), según las tablas otoscopias/CREDITOS-*.md:
desde los bancos (otoscopias/bancos/, que no se versionan), en JPEG de calidad
90 con el lado mayor en 800 px, y reflejadas horizontalmente si la columna
"Reflejada" dice "sí" (una foto del otro lado).

Desde el 2026-11-27 lee también otoscopias/AJUSTES.json, que escribe
revisar_otoscopias.py (la página donde se decide de qué oído es cada foto del
banco y se gira, recorta o aclara). Los ajustes son de la foto del banco, no
del caso: un paciente que aparece en varios capítulos se ve igual en todos.
Si el ajuste dice de qué oído es la foto, eso manda sobre la columna
"Reflejada" (se refleja cuando el oído del banco no es el del caso).

    python3 herramientas/armar_otoscopias.py            # todas
    python3 herramientas/armar_otoscopias.py cap05_p36   # las de esos casos
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

OTOS = Path(__file__).resolve().parent.parent / 'material' / 'otoscopias'
AJUSTES = OTOS / 'AJUSTES.json'


def leer_ajustes():
    """{ruta en bancos/: {lado, rot, zoom, dx, dy, brillo, contraste, ...}}."""
    if AJUSTES.exists():
        return json.loads(AJUSTES.read_text(encoding='utf-8'))
    return {}


def lado_de(archivo):
    m = re.search(r'_(od|oi)\.jpg$', archivo)
    return m.group(1) if m else None


def filas():
    """(archivo, ruta en bancos/, reflejada según la tabla) de todas las tablas
    CREDITOS-*.md que tengan la columna de la ruta original, leyendo las
    columnas por su nombre. Sin columna "Reflejada", cuenta como "no"."""
    for cred in sorted(OTOS.glob('CREDITOS-*.md')):
        cab = None
        for linea in cred.read_text(encoding='utf-8').splitlines():
            celdas = [x.strip() for x in linea.strip().strip('|').split('|')]
            if linea.startswith('| Archivo'):
                cab = celdas if any(c.startswith('Ruta original') for c in celdas) else None
                continue
            if not cab or not re.match(r'(?:cap|h)\d+_\S+_o[di]\.jpg$', celdas[0]):
                continue
            f = dict(zip(cab, celdas))
            ruta = next(v for k, v in f.items() if k.startswith('Ruta original'))
            yield celdas[0], ruta.strip('`'), (f.get('Reflejada') or '').lower().startswith('s'), cred


def reflejar(archivo, ruta, reflejada_tabla, ajustes):
    """¿Va reflejada? Si se sabe de qué oído es la foto del banco, eso manda."""
    lado = (ajustes.get(ruta) or {}).get('lado')
    if lado in ('od', 'oi') and lado_de(archivo):
        return lado != lado_de(archivo)
    return reflejada_tabla


def modificada(aj):
    """Lo que se le hizo a la foto, para el crédito ('girada, recortada')."""
    aj = aj or {}
    cosas = []
    if abs(aj.get('rot', 0)) > 0.05:
        cosas.append('girada')
    if aj.get('zoom', 1) > 1.001 or abs(aj.get('dx', 0)) > 0.001 or abs(aj.get('dy', 0)) > 0.001:
        cosas.append('recortada')
    if abs(aj.get('brillo', 1) - 1) > 0.005 or abs(aj.get('contraste', 1) - 1) > 0.005:
        cosas.append('con brillo o contraste ajustado')
    return cosas


def procesar(ruta, reflejada, aj, destino):
    """Foto del banco -> JPEG del libro. Orden: girar, recortar, brillo y
    contraste, achicar a 800 px y reflejar (el mismo orden que la vista
    previa de revisar_otoscopias.py)."""
    aj = aj or {}
    im = Image.open(OTOS / 'bancos' / ruta).convert('RGB')
    rot = aj.get('rot', 0)
    if abs(rot) > 0.05:
        im = im.rotate(-rot, resample=Image.BICUBIC, fillcolor=(0, 0, 0))   # rot: grados horarios
    z, dx, dy = aj.get('zoom', 1), aj.get('dx', 0), aj.get('dy', 0)
    if z > 1.001 or abs(dx) > 0.001 or abs(dy) > 0.001:
        w, h = im.size
        cx, cy = w / 2 + dx * w, h / 2 + dy * h
        im = im.crop((round(cx - w / (2 * z)), round(cy - h / (2 * z)),
                      round(cx + w / (2 * z)), round(cy + h / (2 * z))))
    if abs(aj.get('brillo', 1) - 1) > 0.005:
        im = ImageEnhance.Brightness(im).enhance(aj['brillo'])
    if abs(aj.get('contraste', 1) - 1) > 0.005:
        im = ImageEnhance.Contrast(im).enhance(aj['contraste'])
    im.thumbnail((800, 800))
    if reflejada:
        im = ImageOps.mirror(im)
    im.save(destino, quality=90)


def main(pedidos):
    ajustes = leer_ajustes()
    hechas = 0
    for archivo, ruta, reflejada, _ in filas():
        if pedidos and not any(archivo.startswith(p) for p in pedidos):
            continue
        if not (OTOS / 'bancos' / ruta).exists():
            print(f'  sin la foto del banco, se deja como está: {archivo} ({ruta})')
            continue
        procesar(ruta, reflejar(archivo, ruta, reflejada, ajustes), ajustes.get(ruta), OTOS / archivo)
        hechas += 1
    print(f'{hechas} otoscopías en {OTOS}')


if __name__ == '__main__':
    main(sys.argv[1:])
