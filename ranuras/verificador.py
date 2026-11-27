"""Verificador de la macro FANUC: revisa el texto del programa y avisa de errores típicos antes de llevarlo al control o a NX."""
import re

from .interprete import ejecutar_macro


def verificar_macro(txt, maquina=None):
    """Revisa el TXT de una macro. Devuelve una lista de {"nivel": "error"|"aviso"|"info", "linea": nº o None, "texto": ...}.
    `maquina` (opcional): dict con recorrido_x/y/z para comprobar que la ruta cabe en la máquina."""
    res = []
    add = lambda nivel, linea, texto: res.append({"nivel": nivel, "linea": linea, "texto": texto})
    lineas = txt.splitlines()
    utiles = [(i, l) for i, l in enumerate(lineas, 1) if l.strip()]
    # --- Inicio y fin del programa
    if not utiles or utiles[0][1].strip() != "%":
        add("aviso", utiles[0][0] if utiles else None, "El programa no empieza con «%».")
    if not utiles or utiles[-1][1].strip() != "%":
        add("aviso", utiles[-1][0] if utiles else None, "El programa no termina con «%».")
    if not any(l.strip() == "M30" for _, l in utiles):
        add("error", None, "Falta el fin de programa M30.")
    # --- Caracteres y comentarios
    for i, l in enumerate(lineas, 1):
        if any(ord(c) > 127 for c in l):
            add("error", i, "Tiene caracteres no ASCII (acentos, ñ...): los controles Fanuc no los aceptan.")
        prof, maxprof = 0, 0
        for c in l:
            if c == "(":
                prof += 1; maxprof = max(maxprof, prof)
            elif c == ")":
                prof -= 1
        if maxprof > 1:
            add("error", i, "Paréntesis anidados en un comentario: Fanuc no los admite (error de lectura en NX).")
        elif prof != 0:
            add("error", i, "Paréntesis sin cerrar o sobrante.")
    # --- Etiquetas N y saltos GOTO
    etiquetas = {}
    for i, l in enumerate(lineas, 1):
        limpio = re.sub(r"\([^)]*\)", "", l).strip().replace(" ", "")
        if limpio.startswith("/"):
            limpio = limpio[1:]
        m = re.match(r"N(\d+)", limpio)
        if m:
            n = int(m.group(1))
            if n in etiquetas:
                add("error", i, f"La etiqueta N{n} está repetida (primera vez en la línea {etiquetas[n]}).")
            else:
                etiquetas[n] = i
    # --- Recorrido lineal: variables sin asignar, GOTO, M6/G43, avances
    definidas, tool_m6, hay_m3 = set(), None, False
    for i, l in enumerate(lineas, 1):
        limpio = re.sub(r"\([^)]*\)", "", l).strip().replace(" ", "")
        if not limpio or limpio == "%":
            continue
        if limpio.startswith("/"):
            limpio = limpio[1:]
        limpio = re.sub(r"^N\d+", "", limpio)
        m = re.match(r"#(\d+)=(.*)$", limpio)
        derecha = m.group(2) if m else limpio
        for v in re.findall(r"#(\d+)", derecha):
            if int(v) not in definidas:
                add("error", i, f"Usa la variable #{v} antes de asignarle un valor.")
                definidas.add(int(v))                      # se avisa una sola vez
        if m:
            definidas.add(int(m.group(1)))
        for g in re.findall(r"GOTO(\d+)", limpio):
            if int(g) not in etiquetas:
                add("error", i, f"Salta a N{g}, que no existe.")
        t = re.search(r"M6T(\d+)", limpio)
        if t:
            tool_m6 = int(t.group(1))
        h = re.search(r"G43H(\d+)", limpio)
        if h:
            if tool_m6 is None:
                add("error", i, "G43 (compensación de longitud) sin un cambio de herramienta M6 previo.")
            elif int(h.group(1)) != tool_m6:
                add("aviso", i, f"El offset H{int(h.group(1))} no coincide con la herramienta T{tool_m6}.")
        if re.search(r"M3(?!\d)", limpio):
            hay_m3 = True
        if re.search(r"G1(?!\d)", limpio) and not hay_m3:
            add("aviso", i, "Hay un corte G1 antes de arrancar el husillo (M3).")
    # --- Ejecución: ruta, avances y recorridos de la máquina
    try:
        moves, _t = ejecutar_macro(txt)
        if not moves:
            add("aviso", None, "La macro no genera ningún movimiento.")
        for m in moves:
            if m[1] == 1 and m[8] <= 0:
                add("error", None, "Hay movimientos de corte (G1) con avance 0 o sin avance definido (F).")
                break
        if maquina and moves:
            util = moves[1:] if len(moves) > 1 else moves        # el primer movimiento parte de una posición supuesta
            xs = [v for m in util for v in (m[2], m[5])]; ys = [v for m in util for v in (m[3], m[6])]; zs = [v for m in util for v in (m[4], m[7])]
            for eje, vals, clave in (("X", xs, "recorrido_x"), ("Y", ys, "recorrido_y"), ("Z", zs, "recorrido_z")):
                span = max(vals) - min(vals)
                if span > maquina[clave]:
                    add("error", None, f"La ruta recorre {span:.0f} mm en {eje} y la máquina solo tiene {maquina[clave]:.0f} mm de recorrido.")
    except KeyError as e:
        add("error", None, f"Hay un salto GOTO a una etiqueta que no existe (N{e.args[0]}): la macro no se puede ejecutar.")
    except Exception as e:
        add("error", None, f"No se pudo ejecutar la macro para revisarla: {e}")
    if not any(r["nivel"] in ("error", "aviso") for r in res):
        add("info", None, "No se encontraron problemas en la revisión del texto de la macro.")
    return sorted(res, key=lambda r: (r["linea"] is None, r["linea"] or 0))
