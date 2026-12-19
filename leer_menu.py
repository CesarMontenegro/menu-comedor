#!/usr/bin/env python3
"""Lee el PDF mensual del comedor (Auzolagun, Axular) y escribe menu.json.

Uso: python3 leer_menu.py <pdf> <menu.json>
Solo usa la biblioteca estándar de Python. El JSON tiene la forma que espera el widget:
{"at": "...Z", "month": "Diciembre 2026", "days": [{"date": "2026-12-01", "dishes": [...], "note": ""}]}
"""
import json, re, sys, zlib, datetime

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
NOTAS = ("fiesta", "festivo", "vacaciones", "jai", "opor")
TOK = re.compile(rb'\((?:\\.|[^\\)])*\)|<<|>>|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/\[\]()<>{}%]+|[+-]?\d*\.?\d+|[A-Za-z\'"*]+|%[^\n]*')


# ---------- objetos del PDF ----------
def objetos(d):
    objs = {}
    for m in re.finditer(rb'(\d+)\s+(\d+)\s+obj\b', d):
        n, ini = int(m.group(1)), m.end()
        fin = d.find(b'endobj', ini)
        cuerpo = d[ini:fin if fin > 0 else len(d)]
        s = re.search(rb'stream\r?\n', cuerpo)
        if s:
            cab, datos = cuerpo[:s.start()], cuerpo[s.end():]
            e = datos.rfind(b'endstream')
            datos = datos[:e] if e >= 0 else datos
            if b'FlateDecode' in cab:
                try: datos = zlib.decompressobj().decompress(datos)
                except Exception: datos = b''
            elif b'/Filter' in cab:
                datos = b''
            objs[n] = (cab, datos)
        else:
            objs[n] = (cuerpo, None)
    # objetos guardados dentro de /ObjStm
    for n, (cab, datos) in list(objs.items()):
        if datos and b'/ObjStm' in cab:
            first = int(re.search(rb'/First\s+(\d+)', cab).group(1))
            nums = list(map(int, datos[:first].split()))
            pares = list(zip(nums[0::2], nums[1::2]))
            for i, (on, off) in enumerate(pares):
                fin = pares[i + 1][1] if i + 1 < len(pares) else len(datos) - first
                objs.setdefault(on, (datos[first + off:first + fin], None))
    return objs


def ref(v):
    m = re.match(rb'\s*(\d+)\s+\d+\s+R', v or b'')
    return int(m.group(1)) if m else None


def valor(cab, clave):
    """Devuelve el texto en bruto que sigue a /clave en un diccionario (un nivel)."""
    m = re.search(rb'/' + clave + rb'(?![A-Za-z])\s*', cab)
    if not m: return None
    i, s = m.end(), cab[m.end():]
    if s.startswith(b'<<'):
        prof, j = 0, 0
        while j < len(s):
            if s.startswith(b'<<', j): prof += 1; j += 2; continue
            if s.startswith(b'>>', j):
                prof -= 1; j += 2
                if prof == 0: return s[:j]
                continue
            j += 1
        return s
    if s.startswith(b'['): return s[:s.find(b']') + 1]
    r = re.match(rb'\d+\s+\d+\s+R|/[^\s/<>\[\]]+|[^\s/<>\[\]]+', s)
    return r.group(0) if r else None


def dicc(objs, v):
    n = ref(v)
    return objs.get(n, (b'', None))[0] if n is not None else (v or b'')


# ---------- texto con su posición ----------
def mul(a, b):
    return [a[0]*b[0] + a[1]*b[2], a[0]*b[1] + a[1]*b[3], a[2]*b[0] + a[3]*b[2],
            a[2]*b[1] + a[3]*b[3], a[4]*b[0] + a[5]*b[2] + b[4], a[4]*b[1] + a[5]*b[3] + b[5]]


def literal(b):
    b = re.sub(rb'\\\r?\n', b'', b)
    b = re.sub(rb'\\([0-7]{1,3})', lambda m: bytes([int(m.group(1), 8) & 255]), b)
    b = re.sub(rb'\\(.)', lambda m: {b'n': b' ', b'r': b'', b't': b' '}.get(m.group(1), m.group(1)), b)
    return b.decode('cp1252', 'replace')


def ejecutar(objs, datos, recursos, ctm, salida, prof=0):
    if prof > 6: return
    pila, args = [], []
    tm = lm = [1, 0, 0, 1, 0, 0]
    tl = 0
    xobj = dicc(objs, valor(recursos, b'XObject'))
    for m in TOK.finditer(datos):
        x = m.group(0)
        if x.startswith(b'%'): continue
        if x[:1] in b'(<[]/' or re.match(rb'[+-]?\d*\.?\d+$', x) or x in (b'<<', b'>>'):
            args.append(x); continue
        op = x
        try:
            if op == b'q': pila.append(ctm[:])
            elif op == b'Q': ctm = pila.pop() if pila else ctm
            elif op == b'cm': ctm = mul([float(a) for a in args[-6:]], ctm)
            elif op == b'BT': tm = lm = [1, 0, 0, 1, 0, 0]
            elif op == b'Tm': tm = lm = [float(a) for a in args[-6:]]
            elif op in (b'Td', b'TD'):
                tx, ty = float(args[-2]), float(args[-1])
                lm = mul([1, 0, 0, 1, tx, ty], lm); tm = lm
                if op == b'TD': tl = -ty
            elif op == b'TL': tl = float(args[-1])
            elif op == b'T*': lm = mul([1, 0, 0, 1, 0, -tl], lm); tm = lm
            elif op in (b'Tj', b"'", b'"', b'TJ'):
                if op in (b"'", b'"'): lm = mul([1, 0, 0, 1, 0, -tl], lm); tm = lm
                if op == b'TJ':
                    j = max(i for i, a in enumerate(args) if a == b'[')
                    texto = ''.join(literal(a[1:-1]) for a in args[j:] if a.startswith(b'('))
                else:
                    texto = literal(args[-1][1:-1]) if args[-1].startswith(b'(') else ''
                g = mul(tm, ctm)
                h = len(texto) // 2
                if len(texto) % 2 == 0 and h > 2 and texto[:h] == texto[h:]: texto = texto[:h]   # "FiestaFiesta"
                if texto.strip(): salida.append((g[4], g[5], texto))
            elif op == b'Do':
                n = ref(valor(xobj, args[-1][1:]))
                if n in objs and objs[n][1] is not None and b'/Form' in objs[n][0]:
                    cab, sub = objs[n]
                    mat = valor(cab, b'Matrix')
                    fm = [float(v) for v in re.findall(rb'[+-]?\d*\.?\d+', mat)] if mat else [1, 0, 0, 1, 0, 0]
                    rec = dicc(objs, valor(cab, b'Resources')) or recursos
                    ejecutar(objs, sub, rec, mul(fm, ctm), salida, prof + 1)
        except (ValueError, IndexError):
            pass
        args = []


def textos(d):
    objs = objetos(d)
    salida = []
    for n, (cab, _) in objs.items():
        if not re.search(rb'/Type\s*/Page(?!s)', cab): continue
        rec = dicc(objs, valor(cab, b'Resources'))
        cont = valor(cab, b'Contents') or b''
        partes = [int(r) for r in re.findall(rb'(\d+)\s+\d+\s+R', cont)]
        datos = b'\n'.join(objs[p][1] or b'' for p in partes if p in objs)
        ejecutar(objs, datos, rec, [1, 0, 0, 1, 0, 0], salida)
    vistos, unicos = set(), []
    for x, y, t in salida:                      # algunos meses repiten cada texto
        k = (round(x), round(y), t)
        if k not in vistos: vistos.add(k); unicos.append((x, y, t))
    return unicos


# ---------- de los textos a los días ----------
def leer(d):
    items = textos(d)
    mes = next((MESES.index(t.strip().lower()) + 1 for _, _, t in items if t.strip().lower() in MESES), None)
    anio = next((int(t.strip()) for _, _, t in items if re.fullmatch(r'20\d\d', t.strip())), None)
    if not mes or not anio: raise SystemExit("No encuentro el mes o el año en el PDF")
    nums = [(x, y, int(t)) for x, y, t in items if re.fullmatch(r'\d{1,2}', t.strip()) and 1 <= int(t) <= 31]
    celdas = {}
    for x, y, t in items:
        t = t.rstrip()
        if not t.strip() or re.fullmatch(r'\s*\d{1,2}', t): continue
        mejor = None
        for nx, ny, n in nums:
            if ny > y and ny - y < 92 and nx - 14 <= x <= nx + 118 and (mejor is None or ny - y < mejor[0]):
                mejor = (ny - y, n)
        if mejor: celdas.setdefault(mejor[1], []).append((-round(y, 1), x, t))
    dias = []
    for n in sorted(celdas):
        try: fecha = datetime.date(anio, mes, n)
        except ValueError: continue
        lineas = []
        for _, _, t in sorted(celdas[n]):
            sigue = lineas and (lineas[-1].endswith(' ') or t[:1].islower() or re.search(r'\b(y|con|de|al|en|a)$', lineas[-1]))
            if sigue and not t.startswith('Kcal'): lineas[-1] = lineas[-1].rstrip() + ' ' + t.strip()
            else: lineas.append(t.strip())
        platos = [l for l in lineas if l and not l.startswith('Kcal') and not re.fullmatch(r'Pan( integral)?', l)]
        nota = next((l for l in platos if l.lower().startswith(NOTAS)), "")
        dias.append({"date": fecha.isoformat(), "dishes": [] if nota else platos[:6], "note": nota})
    if sum(1 for x in dias if x["dishes"]) == 0 and not any(x["note"] for x in dias):
        raise SystemExit("El PDF no tiene platos que pueda leer")
    return {"at": datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            "month": MESES[mes - 1].capitalize() + " " + str(anio), "days": dias}


if __name__ == "__main__":
    menu = leer(open(sys.argv[1], 'rb').read())
    with open(sys.argv[2], 'w', encoding='utf-8') as f:
        json.dump(menu, f, ensure_ascii=False, indent=0)
    print(menu["month"], len(menu["days"]), "días")
