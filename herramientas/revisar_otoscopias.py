#!/usr/bin/env python3
"""Página para revisar las otoscopías de los casos: de qué oído es cada foto
del banco, y girarla, recortarla o aclararla (2026-11-27).

    python3 herramientas/revisar_otoscopias.py        -> http://127.0.0.1:8765

Se decide por foto del banco, no por caso: si una foto es de un oído
izquierdo, va reflejada en todos los casos que la usan como OD y tal cual en
los que la usan como OI. Al guardar:
  - se escribe otoscopias/AJUSTES.json (oído, giro, recorte, brillo, nota);
  - se actualiza la columna "Reflejada" de las tablas CREDITOS-*.md;
  - se regeneran las fotos del tomo II que usan esa foto del banco
    (las del tomo I, h*, no se tocan: quedan para cuando se retome).
El crédito del libro dice "reflejada", "girada", "recortada" o "con brillo o
contraste ajustado" según corresponda (hacer_libro.py).
Solo escucha en la propia máquina (127.0.0.1). Ctrl+C para cerrar.
"""
import json
import re
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import armar_otoscopias as A  # noqa: E402

LIBRO = AQUI.parent
OTOS = A.OTOS
BANCOS = OTOS / 'bancos'
CAPITULOS = LIBRO / 'texto' / 'capitulos'
PUERTO = 8765


# --- datos -----------------------------------------------------------------

def descripciones():
    out = {}
    arch = OTOS / 'DESCRIPCIONES.md'
    if arch.exists():
        for linea in arch.read_text(encoding='utf-8').splitlines():
            m = re.match(r'\|\s*((?:cap|h)\d+_\S+_o[di])\s*\|\s*(.+?)\s*\|\s*$', linea)
            if m:
                out[m[1]] = m[2]
    return out


_CASOS = {}


def caso_de(paciente):
    """'cap06_p33' -> '6.1' (por el orden de los {{caso}} del capítulo)."""
    m = re.match(r'cap(\d+)_', paciente)
    if not m:
        return ''
    cap = int(m.group(1))
    if cap not in _CASOS:
        f = sorted(CAPITULOS.glob(f'{cap:02d}-*.md'))
        ids = re.findall(r'^\{\{caso\s+(\S+?)\}\}', f[0].read_text(encoding='utf-8'), re.M) if f else []
        _CASOS[cap] = {ident: f'{cap}.{n}' for n, ident in enumerate(ids, 1)}
    return _CASOS[cap].get(paciente, '')


def hallazgos():
    """{archivo: (hallazgo, banco)} de las tablas."""
    out = {}
    for cred in sorted(OTOS.glob('CREDITOS-*.md')):
        cab = None
        for linea in cred.read_text(encoding='utf-8').splitlines():
            celdas = [x.strip() for x in linea.strip().strip('|').split('|')]
            if linea.startswith('| Archivo'):
                cab = celdas
                continue
            if cab and re.match(r'(?:cap|h)\d+_\S+\.jpg$', celdas[0]):
                f = dict(zip(cab, celdas))
                hall = next((v for k, v in f.items() if k.startswith('Hallazgo')), '')
                out[celdas[0]] = (hall, f.get('Banco', ''))
    return out


def fotos():
    """Una entrada por foto del banco, con sus usos en los casos."""
    aj = A.leer_ajustes()
    desc = descripciones()
    hall = hallazgos()
    por_ruta = {}
    for archivo, ruta, refl, cred in A.filas():
        if not (BANCOS / ruta).exists():
            continue
        paciente = archivo.rsplit('_', 1)[0]
        lado = A.lado_de(archivo)
        tomo = 'II' if archivo.startswith('cap') else 'I'
        e = por_ruta.setdefault(ruta, dict(ruta=ruta, usos=[], ajuste=aj.get(ruta, {}),
                                           hallazgo=hall.get(archivo, ('', ''))[0],
                                           banco=hall.get(archivo, ('', ''))[1]))
        e['usos'].append(dict(archivo=archivo, paciente=paciente, lado=lado, tomo=tomo,
                              caso=caso_de(paciente) or paciente.split('_')[0].upper(),
                              cap=int(re.match(r'(?:cap|h)(\d+)', archivo).group(1)),
                              descripcion=desc.get(archivo[:-4], ''),
                              reflejada=A.reflejar(archivo, ruta, refl, aj),
                              tabla=cred.name))
    lista = [e for e in por_ruta.values() if any(u['tomo'] == 'II' for u in e['usos'])]
    for e in lista:
        e['usos'].sort(key=lambda u: (u['tomo'] != 'II', u['cap'], u['caso'], u['lado']))
    lista.sort(key=lambda e: (e['usos'][0]['cap'], e['usos'][0]['caso'], e['usos'][0]['lado']))
    return lista


# --- guardar ---------------------------------------------------------------

def poner_reflejada(archivo, valor):
    """Escribe 'sí' o 'no' en la columna Reflejada de la fila del archivo; si su
    tabla no tiene la columna, se la agrega (antes de Autor) con 'no' en el resto."""
    for cred in sorted(OTOS.glob('CREDITOS-*.md')):
        lineas = cred.read_text(encoding='utf-8').split('\n')
        if not any(re.match(rf'\|\s*{re.escape(archivo)}\s*\|', l) for l in lineas):
            continue
        cab_i = None
        for i, l in enumerate(lineas):
            if l.startswith('| Archivo'):
                cab_i = i
            if re.match(rf'\|\s*{re.escape(archivo)}\s*\|', l):
                break
        cab = [x.strip() for x in lineas[cab_i].strip().strip('|').split('|')]
        if 'Reflejada' not in cab:
            pos = cab.index('Autor') if 'Autor' in cab else len(cab)
            j = cab_i
            while j < len(lineas) and lineas[j].startswith('|'):
                celdas = lineas[j].strip().strip('|').split('|')
                nuevo = 'Reflejada' if j == cab_i else ('---' if j == cab_i + 1 else 'no')
                celdas.insert(pos, f' {nuevo} ' if nuevo != '---' else '---')
                lineas[j] = '|' + '|'.join(celdas) + '|'
                j += 1
            cab.insert(pos, 'Reflejada')
        col = cab.index('Reflejada')
        for i, l in enumerate(lineas):
            if re.match(rf'\|\s*{re.escape(archivo)}\s*\|', l):
                celdas = l.strip().strip('|').split('|')
                celdas[col] = f' {"sí" if valor else "no"} '
                lineas[i] = '|' + '|'.join(celdas) + '|'
        cred.write_text('\n'.join(lineas), encoding='utf-8')
        return


def guardar(dato):
    ruta = dato['ruta']
    if not (BANCOS / ruta).resolve().is_relative_to(BANCOS.resolve()) or not (BANCOS / ruta).exists():
        raise ValueError('ruta fuera del banco')
    aj = A.leer_ajustes()
    nuevo = {k: dato[k] for k in ('lado', 'rot', 'zoom', 'dx', 'dy', 'brillo', 'contraste', 'nota')
             if k in dato}
    nuevo['revisado'] = str(date.today())
    previo = aj.get(ruta, {})
    for k in ('origen', 'revisores'):
        if k in previo:
            nuevo[k] = previo[k]
    aj[ruta] = nuevo
    A.AJUSTES.write_text(json.dumps(aj, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                         encoding='utf-8')
    hechas = []
    for archivo, r, refl, _ in A.filas():
        if r != ruta or not archivo.startswith('cap'):
            continue
        reflejada = A.reflejar(archivo, ruta, refl, aj)
        if reflejada != refl:
            poner_reflejada(archivo, reflejada)
        A.procesar(ruta, reflejada, nuevo, OTOS / archivo)
        hechas.append(archivo)
    return hechas


# --- servidor --------------------------------------------------------------

class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def enviar(self, cuerpo, tipo='application/json; charset=utf-8', codigo=200):
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode('utf-8')
        self.send_response(codigo)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(cuerpo)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(cuerpo)

    def archivo(self, base, rel):
        p = (base / rel).resolve()
        if not p.is_relative_to(base.resolve()) or not p.is_file():
            return self.enviar('no existe', 'text/plain; charset=utf-8', 404)
        tipo = 'image/png' if p.suffix.lower() == '.png' else 'image/jpeg'
        self.enviar(p.read_bytes(), tipo)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/':
            return self.enviar(PAGINA, 'text/html; charset=utf-8')
        if u.path == '/api/fotos':
            return self.enviar(json.dumps(fotos(), ensure_ascii=False))
        if u.path == '/banco':
            return self.archivo(BANCOS, parse_qs(u.query).get('ruta', [''])[0])
        if u.path.startswith('/actual/'):
            return self.archivo(OTOS, unquote(u.path[len('/actual/'):]))
        self.enviar('no existe', 'text/plain; charset=utf-8', 404)

    def do_POST(self):
        if urlparse(self.path).path != '/api/guardar':
            return self.enviar('no existe', 'text/plain; charset=utf-8', 404)
        try:
            dato = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
            hechas = guardar(dato)
            self.enviar(json.dumps({'ok': True, 'regeneradas': hechas}, ensure_ascii=False))
        except Exception as e:   # noqa: BLE001 — se muestra en la página
            self.enviar(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False), codigo=400)


PAGINA = r'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Otoscopías: de qué oído es cada foto</title>
<style>
:root { --vino:#6F5A63; --od:#c0392b; --oi:#1f5fa8; --gris:#6e6e73; --fondo:#f6f4f5; --linea:#ddd; }
* { box-sizing:border-box; }
body { margin:0; font:14px/1.4 system-ui, sans-serif; color:#222; background:var(--fondo); height:100vh; display:flex; flex-direction:column; }
header { background:var(--vino); color:#fff; padding:8px 14px; display:flex; gap:14px; align-items:center; flex-wrap:wrap; }
header h1 { font-size:16px; margin:0; font-weight:600; }
header select, header label { font-size:13px; }
header .cuenta { margin-left:auto; font-size:13px; opacity:.9; }
main { flex:1; display:grid; grid-template-columns:250px 1fr 330px; min-height:0; }
#lista { overflow-y:auto; border-right:1px solid var(--linea); background:#fff; }
.item { display:flex; gap:8px; padding:6px 8px; border-bottom:1px solid #eee; cursor:pointer; align-items:center; }
.item:hover { background:#f3eef0; } .item.activa { background:#e8dde2; }
.item img { width:46px; height:46px; object-fit:cover; border-radius:50%; background:#000; flex:none; }
.item .t { font-size:12px; } .item .t b { font-size:13px; }
.punto { width:9px; height:9px; border-radius:50%; flex:none; margin-left:auto; }
.p-rev { background:#2e9d58; } .p-sen { background:#e0a400; } .p-nada { background:#ccc; }
#centro { padding:12px 16px; overflow-y:auto; display:flex; flex-direction:column; align-items:center; gap:10px; }
#marco { width:min(54vh,540px); height:min(54vh,540px); display:flex; align-items:center; justify-content:center; background:#111; border-radius:6px; position:relative; user-select:none; cursor:grab; }
#marco:active { cursor:grabbing; }
.ventana { overflow:hidden; background:#000; position:relative; }
.ventana img { width:100%; height:100%; display:block; transform-origin:50% 50%; pointer-events:none; }
#reloj { position:absolute; inset:0; pointer-events:none; }
.botones { display:flex; gap:8px; flex-wrap:wrap; justify-content:center; }
button { font:inherit; padding:7px 12px; border-radius:5px; border:1px solid #bbb; background:#fff; cursor:pointer; }
button:hover { background:#f0f0f0; }
button.od { border-color:var(--od); color:var(--od); font-weight:600; }
button.oi { border-color:var(--oi); color:var(--oi); font-weight:600; }
button.od.sel { background:var(--od); color:#fff; } button.oi.sel { background:var(--oi); color:#fff; }
button.nose.sel { background:#888; color:#fff; }
button.guardar { background:var(--vino); color:#fff; border-color:var(--vino); font-weight:600; }
.ajustes { display:grid; grid-template-columns:90px 1fr 52px; gap:4px 8px; align-items:center; width:min(54vh,540px); }
.ajustes input[type=range] { width:100%; }
.ajustes .v { font-variant-numeric:tabular-nums; text-align:right; color:var(--gris); }
#nota { width:min(54vh,540px); font:inherit; padding:6px; border:1px solid #ccc; border-radius:5px; }
#derecha { overflow-y:auto; border-left:1px solid var(--linea); background:#fff; padding:10px 12px; }
#derecha h2 { font-size:14px; margin:6px 0; color:var(--vino); }
.uso { border:1px solid #e3e3e3; border-radius:6px; padding:8px; margin-bottom:10px; }
.uso .cab { display:flex; justify-content:space-between; font-weight:600; margin-bottom:6px; }
.uso .lado-od { color:var(--od); } .uso .lado-oi { color:var(--oi); }
.uso .previas { display:flex; gap:8px; }
.uso .previas div { text-align:center; font-size:11px; color:var(--gris); }
.uso .ventana { width:130px; height:130px; border-radius:50%; margin-bottom:3px; }
.uso .actual { display:block; width:130px; height:130px; border-radius:50%; object-fit:cover; background:#000; margin-bottom:3px; }
.uso .desc { font-size:12px; color:#444; margin-top:6px; }
.aviso { font-size:12px; padding:6px 8px; border-radius:5px; background:#fff6d6; margin:6px 0; }
.ayuda { font-size:12px; color:#333; background:#f7f3f5; border-radius:6px; padding:8px 10px; }
.ayuda b.od { color:var(--od); } .ayuda b.oi { color:var(--oi); }
.meta { font-size:12px; color:var(--gris); text-align:center; }
#estado { font-size:13px; min-height:18px; }
.teclas { font-size:11px; color:var(--gris); text-align:center; }
</style></head>
<body>
<header>
  <h1>Otoscopías: de qué oído es cada foto</h1>
  <select id="filtro">
    <option value="todas">Todas</option>
    <option value="sen">Señaladas por los revisores, sin confirmar</option>
    <option value="sin">Sin revisar</option>
    <option value="rev">Revisadas</option>
    <option value="nota">Con nota</option>
  </select>
  <select id="cap"><option value="">Todos los capítulos</option></select>
  <label><input type="checkbox" id="verReloj" checked> reloj</label>
  <span class="cuenta" id="cuenta"></span>
</header>
<main>
  <div id="lista"></div>
  <div id="centro">
    <div class="meta" id="meta"></div>
    <div id="marco"><div class="ventana" id="vEditor"><img id="imgEditor" alt=""></div><svg id="reloj"></svg></div>
    <div class="botones">
      <button class="od" id="bOD">Es oído DERECHO (D)</button>
      <button class="oi" id="bOI">Es oído IZQUIERDO (I)</button>
      <button class="nose" id="bNS">No sé (N)</button>
    </div>
    <div class="ajustes">
      <span>Giro</span><input type="range" id="rot" min="-180" max="180" step="0.5"><span class="v" id="vrot"></span>
      <span>Acercar</span><input type="range" id="zoom" min="1" max="4" step="0.01"><span class="v" id="vzoom"></span>
      <span>Brillo</span><input type="range" id="brillo" min="0.5" max="1.6" step="0.01"><span class="v" id="vbrillo"></span>
      <span>Contraste</span><input type="range" id="contraste" min="0.5" max="1.8" step="0.01"><span class="v" id="vcontraste"></span>
    </div>
    <div class="botones">
      <button id="bGiroM90">↺ 90°</button><button id="bGiroP90">↻ 90°</button>
      <button id="bReset">Volver a la foto original (R)</button>
    </div>
    <input id="nota" placeholder="Nota (opcional): por ejemplo, «poco nítida, cambiarla»">
    <div class="botones"><button id="bAnt">← Anterior</button><button class="guardar" id="bGuardar">Guardar y seguir (Enter)</button><button id="bSig">Siguiente →</button></div>
    <div id="estado"></div>
    <div class="teclas">D / I / N: oído · Q / E: girar 1° (con Mayús, 5°) · arrastrar: mover · rueda: acercar · R: original · Enter: guardar · ← →: anterior y siguiente</div>
  </div>
  <div id="derecha">
    <div class="ayuda">
      <b>Cómo saber el oído.</b> Mira la foto como viene del banco (al centro).
      <b class="od">Oído derecho</b>: la apófisis corta del martillo hacia la 1, el mango baja hacia el centro inclinado hacia la izquierda de la imagen, y el triángulo luminoso sale del umbo hacia las <b class="od">5</b>.
      <b class="oi">Oído izquierdo</b>: al revés, apófisis corta hacia las 11, el mango inclinado hacia la derecha, triángulo hacia las <b class="oi">7</b>.
      Si giras la foto, el reloj queda fijo: endereza primero el mango (apófisis corta arriba) y después decide.
    </div>
    <h2>Así queda en el libro</h2>
    <div id="usos"></div>
  </div>
</main>
<script>
const $ = s => document.querySelector(s);
let FOTOS = [], vista = [], i = 0, A = null, arr = null;
const POR_DEFECTO = {lado:null, rot:0, zoom:1, dx:0, dy:0, brillo:1, contraste:1, nota:''};

function estado(f) {
  const a = f.ajuste || {};
  if (a.revisado) return 'rev';
  if (a.origen) return 'sen';
  return 'sin';
}
function etiqueta(f) {
  const ii = f.usos.filter(u => u.tomo === 'II');
  return ii.map(u => 'Caso ' + u.caso + ' ' + u.lado.toUpperCase()).join(' · ');
}
function filtrar() {
  const fl = $('#filtro').value, cap = $('#cap').value;
  vista = FOTOS.filter(f => {
    if (cap && !f.usos.some(u => u.tomo === 'II' && String(u.cap) === cap)) return false;
    const e = estado(f);
    if (fl === 'sen') return e === 'sen';
    if (fl === 'sin') return e !== 'rev';
    if (fl === 'rev') return e === 'rev';
    if (fl === 'nota') return (f.ajuste || {}).nota;
    return true;
  });
  const n = FOTOS.filter(f => estado(f) === 'rev').length;
  $('#cuenta').textContent = `Revisadas ${n} de ${FOTOS.length} fotos del banco · en la lista: ${vista.length}`;
  const L = $('#lista'); L.innerHTML = '';
  vista.forEach((f, k) => {
    const d = document.createElement('div');
    d.className = 'item' + (k === i ? ' activa' : '');
    const u0 = f.usos.find(u => u.tomo === 'II');
    d.innerHTML = `<img loading="lazy" src="/actual/${u0.archivo}?t=${f._t||0}"><div class="t"><b>${etiqueta(f)}</b><br>${f.hallazgo||''}</div><span class="punto p-${{rev:'rev',sen:'sen',sin:'nada'}[estado(f)]}"></span>`;
    d.onclick = () => { i = k; abrir(); };
    L.appendChild(d);
  });
}
function abrir() {
  if (!vista.length) { $('#meta').textContent = 'No hay fotos con ese filtro.'; return; }
  i = Math.max(0, Math.min(i, vista.length - 1));
  const f = vista[i];
  A = Object.assign({}, POR_DEFECTO, f.ajuste || {});
  $('#imgEditor').src = '/banco?ruta=' + encodeURIComponent(f.ruta);
  $('#imgEditor').onload = () => { tamanos(); pintar(); };
  $('#nota').value = A.nota || '';
  let m = `<b>${etiqueta(f)}</b> · ${f.hallazgo || ''} · ${f.banco || ''} · <code>${f.ruta}</code>`;
  $('#meta').innerHTML = m;
  document.querySelectorAll('.item').forEach((d, k) => d.classList.toggle('activa', k === i));
  const act = document.querySelectorAll('.item')[i]; if (act) act.scrollIntoView({block:'nearest'});
  $('#estado').textContent = '';
  usos();
}
function tamanos() {
  const img = $('#imgEditor'), M = $('#marco').clientWidth;
  const w = img.naturalWidth, h = img.naturalHeight, s = M / Math.max(w, h);
  const v = $('#vEditor'); v.style.width = (w * s) + 'px'; v.style.height = (h * s) + 'px';
  dibujarReloj(w * s, h * s);
}
function transf(a) {
  return `scale(${a.zoom}) translate(${-a.dx * 100}%, ${-a.dy * 100}%) rotate(${a.rot}deg)`;
}
function filtroCss(a) { return `brightness(${a.brillo}) contrast(${a.contraste})`; }
function pintar() {
  const img = $('#imgEditor');
  img.style.transform = transf(A); img.style.filter = filtroCss(A);
  for (const k of ['rot','zoom','brillo','contraste']) { $('#' + k).value = A[k]; }
  $('#vrot').textContent = A.rot.toFixed(1) + '°';
  $('#vzoom').textContent = A.zoom.toFixed(2) + '×';
  $('#vbrillo').textContent = A.brillo.toFixed(2);
  $('#vcontraste').textContent = A.contraste.toFixed(2);
  $('#bOD').classList.toggle('sel', A.lado === 'od');
  $('#bOI').classList.toggle('sel', A.lado === 'oi');
  $('#bNS').classList.toggle('sel', A.lado === '?');
  usosPrevia();
}
function dibujarReloj(w, h) {
  const r = Math.min(w, h) / 2 - 6, cx = w / 2, cy = h / 2;
  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">`;
  s += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="rgba(255,255,255,.35)" stroke-dasharray="4 6"/>`;
  for (let k = 1; k <= 12; k++) {
    const ang = (k * 30 - 90) * Math.PI / 180, x = cx + Math.cos(ang) * r, y = cy + Math.sin(ang) * r;
    const col = k === 5 ? '#ff6b5b' : k === 7 ? '#5fa8ff' : 'rgba(255,255,255,.75)';
    const fw = (k === 5 || k === 7 || k === 1 || k === 11) ? 700 : 400;
    s += `<text x="${x}" y="${y + 5}" text-anchor="middle" font-size="15" font-weight="${fw}" fill="${col}" stroke="rgba(0,0,0,.6)" stroke-width="3" paint-order="stroke">${k}</text>`;
  }
  s += `<line x1="${cx-8}" y1="${cy}" x2="${cx+8}" y2="${cy}" stroke="rgba(255,255,255,.5)"/><line x1="${cx}" y1="${cy-8}" x2="${cx}" y2="${cy+8}" stroke="rgba(255,255,255,.5)"/></svg>`;
  const R = $('#reloj'); R.outerHTML = s.replace('<svg ', '<svg id="reloj" style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);pointer-events:none;' + ($('#verReloj').checked ? '' : 'display:none') + '" ');
}
function usos() {
  const f = vista[i], U = $('#usos'); U.innerHTML = '';
  f.usos.forEach((u, k) => {
    const d = document.createElement('div'); d.className = 'uso';
    const t1 = u.tomo === 'I' ? ' <span style="font-weight:400;color:#888">(tomo I: no se regenera)</span>' : '';
    d.innerHTML = `<div class="cab"><span>Caso ${u.caso}${t1}</span><span class="lado-${u.lado}">${u.lado.toUpperCase()}</span></div>
      <div class="previas"><div><div class="ventana" id="pv${k}"><img src="/banco?ruta=${encodeURIComponent(f.ruta)}"></div>así quedará<br><span id="pr${k}"></span></div>
      <div><img class="actual" id="ac${k}" src="/actual/${u.archivo}?t=${f._t||0}">en el libro hoy</div></div>
      <div class="desc">${u.descripcion || ''}</div>`;
    U.appendChild(d);
  });
  usosPrevia();
}
function usosPrevia() {
  const f = vista[i]; if (!f) return;
  f.usos.forEach((u, k) => {
    const v = document.getElementById('pv' + k); if (!v) return;
    const refl = (A.lado === 'od' || A.lado === 'oi') ? A.lado !== u.lado : u.reflejada;
    v.style.transform = refl ? 'scaleX(-1)' : '';
    const im = v.querySelector('img'); im.style.transform = transf(A); im.style.filter = filtroCss(A);
    document.getElementById('pr' + k).textContent = refl ? 'reflejada' : 'tal cual';
  });
}
function lado(l) { A.lado = l; pintar(); }
async function guardar(seguir) {
  const f = vista[i];
  if (!A.lado) { $('#estado').textContent = 'Falta decir de qué oído es la foto (D, I o N).'; return; }
  A.nota = $('#nota').value.trim();
  const cuerpo = {ruta: f.ruta, lado: A.lado, rot: +A.rot, zoom: +A.zoom, dx: +A.dx, dy: +A.dy,
                  brillo: +A.brillo, contraste: +A.contraste, nota: A.nota};
  $('#estado').textContent = 'Guardando…';
  const r = await fetch('/api/guardar', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(cuerpo)});
  const j = await r.json();
  if (!j.ok) { $('#estado').textContent = 'Error: ' + j.error; return; }
  f.ajuste = Object.assign({}, f.ajuste, cuerpo, {revisado: new Date().toISOString().slice(0,10)});
  f.usos.forEach(u => { if (u.tomo === 'II' && (A.lado === 'od' || A.lado === 'oi')) u.reflejada = A.lado !== u.lado; });
  f._t = Date.now();
  $('#estado').textContent = 'Guardado: ' + (j.regeneradas.length ? j.regeneradas.join(', ') : 'sin fotos del tomo II que regenerar');
  const sel = i; filtrar();
  if (seguir) { i = Math.min(vista.indexOf(f) + 1, vista.length - 1); if (vista.indexOf(f) < 0) i = Math.min(sel, vista.length - 1); }
  else { i = Math.max(0, vista.indexOf(f)); }
  abrir();
}
// arrastrar y rueda
$('#marco').addEventListener('mousedown', e => { arr = {x:e.clientX, y:e.clientY}; });
window.addEventListener('mouseup', () => arr = null);
window.addEventListener('mousemove', e => {
  if (!arr || !A) return;
  const v = $('#vEditor');
  A.dx -= (e.clientX - arr.x) / (A.zoom * v.clientWidth);
  A.dy -= (e.clientY - arr.y) / (A.zoom * v.clientHeight);
  arr = {x:e.clientX, y:e.clientY}; pintar();
});
$('#marco').addEventListener('wheel', e => { e.preventDefault(); A.zoom = Math.max(1, Math.min(4, A.zoom * (e.deltaY < 0 ? 1.05 : 1/1.05))); pintar(); }, {passive:false});
for (const k of ['rot','zoom','brillo','contraste']) $('#' + k).addEventListener('input', e => { A[k] = +e.target.value; pintar(); });
$('#bOD').onclick = () => lado('od'); $('#bOI').onclick = () => lado('oi'); $('#bNS').onclick = () => lado('?');
$('#bGiroM90').onclick = () => { A.rot = ((A.rot - 90 + 540) % 360) - 180; pintar(); };
$('#bGiroP90').onclick = () => { A.rot = ((A.rot + 90 + 540) % 360) - 180; pintar(); };
$('#bReset').onclick = () => { Object.assign(A, {rot:0, zoom:1, dx:0, dy:0, brillo:1, contraste:1}); pintar(); };
$('#bGuardar').onclick = () => guardar(true);
$('#bAnt').onclick = () => { i--; abrir(); }; $('#bSig').onclick = () => { i++; abrir(); };
$('#filtro').onchange = () => { i = 0; filtrar(); abrir(); };
$('#cap').onchange = () => { i = 0; filtrar(); abrir(); };
$('#verReloj').onchange = () => tamanos();
window.addEventListener('resize', () => { if (A) tamanos(); });
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'INPUT' && e.target.type === 'text') { if (e.key === 'Enter') guardar(true); return; }
  const k = e.key.toLowerCase(), paso = e.shiftKey ? 5 : 1;
  if (k === 'd') lado('od'); else if (k === 'i') lado('oi'); else if (k === 'n') lado('?');
  else if (k === 'q') { A.rot -= paso; pintar(); } else if (k === 'e') { A.rot += paso; pintar(); }
  else if (k === 'r') $('#bReset').click();
  else if (e.key === 'Enter') guardar(true);
  else if (e.key === 'ArrowLeft') { i--; abrir(); } else if (e.key === 'ArrowRight') { i++; abrir(); }
  else return;
  e.preventDefault();
});
fetch('/api/fotos').then(r => r.json()).then(d => {
  FOTOS = d;
  const caps = [...new Set(d.flatMap(f => f.usos.filter(u => u.tomo === 'II').map(u => u.cap)))].sort((a, b) => a - b);
  caps.forEach(c => { const o = document.createElement('option'); o.value = c; o.textContent = 'Cap. ' + c; $('#cap').appendChild(o); });
  filtrar(); abrir();
});
</script>
</body></html>
'''


def main():
    srv = ThreadingHTTPServer(('127.0.0.1', PUERTO), Manejador)
    print(f'Revisión de otoscopías en http://127.0.0.1:{PUERTO}  (Ctrl+C para cerrar)')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\ncerrado')


if __name__ == '__main__':
    main()
