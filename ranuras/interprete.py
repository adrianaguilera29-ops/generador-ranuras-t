"""Intérprete de Macro B: obtiene la ruta real de la herramienta (y la traza paso a paso) a partir del TXT.

Ejecuta solo el subconjunto de Macro B que usa este programa (variables, IF/GOTO, FUP, G0/G1, M6, F).
Si agregas instrucciones nuevas a la macro (otros G/M, funciones), puede que haya que enseñárselas aquí.
"""
import math
import re


def ejecutar_macro(txt, traza=False):
    """Ejecuta la macro.
    Devuelve (movimientos, traza):
      movimientos: lista de (op, g, x0, y0, z0, x1, y1, z1, avance). op = 1, 2, 3 según el orden de los cambios de herramienta.
      traza: (solo si traza=True) un diccionario por cada bloque ejecutado:
             {"linea": nº de línea del TXT, "texto": línea original, "cambios": {variable: valor}, "pos": (x, y, z),
              "g": 0/1, "op": operación, "mov": índice del último movimiento emitido (-1 si ninguno), "nota": texto}."""
    V = {}                                   # variables de macro (#nnn)
    # --- 1) Limpia el texto: quita comentarios (...), espacios y la barra de salto opcional "/"
    bloques_info = []                        # (nº de línea original, texto original, bloque limpio)
    for num, raw in enumerate(txt.splitlines(), 1):
        s = re.sub(r"\([^)]*\)", "", raw).strip().replace(" ", "")
        if s in ("", "%"):
            continue
        if s.startswith("/"):
            s = s[1:]
        bloques_info.append((num, raw, s))
    # --- 2) Separa las etiquetas N... (destinos de GOTO) del contenido de cada bloque
    etiquetas, bloques = {}, []
    for i, (num, raw, s) in enumerate(bloques_info):
        m = re.match(r"N(\d+)(.*)", s)
        if m:
            etiquetas[int(m.group(1))] = i
            s = m.group(2)
        bloques.append(s)

    def ev(e):
        """Evalúa una expresión Fanuc: #var, [corchetes], FUP[] y comparaciones GE/LE/GT/LT/EQ/NE."""
        e = e.replace("FUP", "_fup")                                       # FUP = redondeo hacia arriba
        e = re.sub(r"#(\d+)", lambda m: f"V.get({m.group(1)},0.0)", e)    # #nnn -> valor de la variable
        e = e.replace("[", "(").replace("]", ")")
        for a, b in (("GE", ">="), ("LE", "<="), ("GT", ">"), ("LT", "<"), ("EQ", "=="), ("NE", "!=")):
            e = e.replace(a, b)
        return eval(e, {"__builtins__": {}, "V": V, "_fup": lambda x: math.ceil(x - 1e-9)})

    pos = {"X": 0.0, "Y": 0.0, "Z": 50.0}    # posición inicial supuesta (Z50)
    modo, f, op, ordenT = 0, 0.0, 0, {}
    mov, tr = [], []
    pc = pasos = 0
    while pc < len(bloques):
        pasos += 1
        if pasos > 300000:
            raise RuntimeError("La macro no termina (bucle infinito).")
        idx = pc
        s = bloques[pc]; pc += 1
        if not s:
            continue
        cambios, nota = {}, ""
        terminar = False
        m = re.match(r"IF\[(.*)\]GOTO(\d+)$", s)
        if m:
            cond = ev(m.group(1))
            nota = "condición verdadera: salta a N" + m.group(2) if cond else "condición falsa: continúa"
            if cond:
                pc = etiquetas[int(m.group(2))]
        elif re.match(r"GOTO(\d+)$", s):
            n = int(re.match(r"GOTO(\d+)$", s).group(1)); pc = etiquetas[n]; nota = f"salta a N{n}"
        elif re.match(r"#(\d+)=(.*)$", s):
            m = re.match(r"#(\d+)=(.*)$", s)
            V[int(m.group(1))] = ev(m.group(2)); cambios = {int(m.group(1)): V[int(m.group(1))]}
        elif "G28" in s or s == "M30":
            if s == "M30":
                terminar = True; nota = "fin del programa"
            else:
                nota = "retorno a referencia (no se dibuja)"
        else:
            palabras = re.findall(r"([A-Z])(-?(?:#\d+|\[[^\]]*\]|\d*\.?\d+))", s)
            dest, hay_mov, cambio = dict(pos), False, None
            for w_, val in palabras:
                if w_ == "G" and float(val) in (0.0, 1.0): modo = int(float(val))     # G0 rápido / G1 corte
                elif w_ == "F": f = ev(val)                                          # avance
                elif w_ == "T": cambio = int(ev(val.lstrip("0") or "0"))             # número de herramienta
                elif w_ in "XYZ":
                    dest[w_] = -ev(val[1:]) if val.startswith("-") else ev(val); hay_mov = True
            if cambio is not None:
                op = ordenT.setdefault(cambio, len(ordenT) + 1)                      # 1ª herramienta = Op1, etc.
                nota = f"cambio a la herramienta T{cambio} (Op{op})"
            if hay_mov and modo in (0, 1):
                d2 = sum((dest[k] - pos[k]) ** 2 for k in "XYZ")
                if d2 > 1e-12:
                    mov.append((op, modo, pos["X"], pos["Y"], pos["Z"], dest["X"], dest["Y"], dest["Z"], f))
                    nota = ("corte G1" if modo == 1 else "rápido G0") + f" a X{dest['X']:.2f} Y{dest['Y']:.2f} Z{dest['Z']:.2f}"
                pos = dest
        if traza and len(tr) < 40000:
            tr.append({"linea": bloques_info[idx][0], "texto": bloques_info[idx][1], "cambios": cambios,
                       "pos": (pos["X"], pos["Y"], pos["Z"]), "g": modo, "op": op, "mov": len(mov) - 1, "nota": nota})
        if terminar:
            break
    return mov, tr


def interpretar_macro(txt):
    """Devuelve solo los movimientos G0/G1 de la macro (ver ejecutar_macro)."""
    return ejecutar_macro(txt, traza=False)[0]
