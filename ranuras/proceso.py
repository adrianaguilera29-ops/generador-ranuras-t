"""Hoja de proceso: tiempos del ciclo, tabla de herramientas y condiciones, y exportación a PDF.

La hoja de proceso reúne lo que necesita quien va a fabricar la pieza: datos de la pieza, herramientas con sus
condiciones de corte, procedimiento (preparación, operaciones, control), alertas de la simulación, gráficos y el
texto de la macro.
"""
import datetime
import io
import math

from matplotlib.figure import Figure
from matplotlib.backends.backend_pdf import PdfPages

from .norma import tolerancia_paso

NOMBRES_OP = {1: "Op1 ranura recta", 2: "Op2 ensanche en T", 3: "Op3 chaflán"}
TIPO_HERR = {1: "Fresa de punta", 2: "Fresa para ranura en T", 3: "Fresa de chaflán 45°"}


# ------------------------------------------------------------------
# Tiempos y costo
# ------------------------------------------------------------------
def tiempos(moves, maquina):
    """Tiempo del ciclo: corte (G1 a su avance), rápidos (a la velocidad de rápido de la máquina) y cambios de herramienta.
    Devuelve {"ops": {op: {corte, rapido, mm_corte, mm_rapido}}, "cambios", "total", "costo"} (tiempos en minutos)."""
    rapido = maquina["rapido_mm_min"]
    ops = {}
    for (op, g, x0, y0, z0, x1, y1, z1, f) in moves:
        if op not in (1, 2, 3):
            continue
        L = math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2)
        d = ops.setdefault(op, dict(corte=0.0, rapido=0.0, mm_corte=0.0, mm_rapido=0.0))
        if g == 1:
            d["mm_corte"] += L; d["corte"] += L / f if f > 0 else 0.0
        else:
            d["mm_rapido"] += L; d["rapido"] += L / rapido
    cambios = len(ops) * maquina["cambio_herramienta_s"] / 60.0
    total = sum(d["corte"] + d["rapido"] for d in ops.values()) + cambios
    costo = total / 60.0 * maquina["tarifa_hora"] if maquina["tarifa_hora"] > 0 else None
    return dict(ops=ops, cambios=cambios, total=total, costo=costo)


def tabla_herramientas(p, ctx, tiempo):
    """Filas de la tabla de herramientas y condiciones de corte."""
    filas = []
    for op, D, z in ((1, p["D1"], p["z1"]), (2, p["B"], p["z2"]), (3, p["D3"], p["z3"])):
        S, F = p[f"S{op}"], p[f"F{op}"]
        t = tiempo["ops"].get(op, {})
        filas.append([NOMBRES_OP[op], f"T{p[f'T{op}']:02d} / H{p[f'H{op}']:02d}", p[f"n{op}"], TIPO_HERR[op], f"{D:g}", f"{z}",
                      f"{ctx['vol'][op]:g}", f"{S:g}", f"{math.pi * D * S / 1000:.0f}", f"{F:g}", f"{F / (S * z):.3f}" if S * z else "-",
                      f"{t.get('corte', 0) + t.get('rapido', 0):.1f}"])
    return filas


# ------------------------------------------------------------------
# Texto del procedimiento
# ------------------------------------------------------------------
def procedimiento(p, ctx):
    """Lista de (título, [líneas]) con el procedimiento de fabricación."""
    mord = ctx.get("mordazas")
    prep = [
        f"Placa de {p['L']:g} x {p['W']:g} x {p['T']:g} mm. Sujétala en el tornillo de banco con las mordazas en los lados Y: las ranuras son pasantes "
        "a lo largo de X y los extremos en X deben quedar libres para la entrada y salida de las fresas.",
        "Cero pieza G54: X0 Y0 en el centro de la placa y Z0 en la cara superior."
        + (f" La placa debe sobresalir de las mordazas al menos {mord['sobresale']:g} mm." if mord else ""),
        "Mide las longitudes de herramienta y carga los offsets H con el mismo número que la herramienta (T111 -> H111). "
        "La fresa T se mide en su cara inferior y la fresa de chaflán en su punta.",
        f"Voladizos usados en la simulación (punta -> portaherramientas): Op1 {ctx['vol'][1]:g} mm, Op2 {ctx['vol'][2]:g} mm, Op3 {ctx['vol'][3]:g} mm. "
        f"Portaherramientas: {ctx['holder']['nombre']}.",
        "Antes de cortar, simula el programa en el control o en NX y reduce el avance (override) en las primeras pasadas.",
    ]
    ops = [
        f"Op1 - Ranura recta: ancho A = {p['A']:g} mm y profundidad H = {p['H']:g} mm con la fresa de punta {p['n1']} (D{p['D1']:g}), "
        f"en pasadas de {p['H'] / math.ceil(p['H'] / p['ap'] - 1e-9):.2f} mm. Patrón: {'zig-zag' if p['pat1'] == 'zigzag' else 'unidireccional'}.",
        f"Op2 - Ensanche en T: ancho B = {p['B']:g} mm y altura C = {p['C']:g} mm con la fresa T {p['n2']} (cabeza D{p['B']:g} x {p['t2']:g}).",
        f"Op3 - Chaflán: E = {p['E']:g} mm a 45° en el borde superior del cuello con la fresa {p['n3']} (D{p['D3']:g}, punta {p['dt3']:g}). "
        f"Sentido en las pasadas laterales: {p['sentido']}.",
        f"Material: {p['mat']}. RPM máximas de la máquina: {p['rpm_maq']:g}.",
    ]
    ctrl = [
        f"Ancho del cuello A = {p['A']:g} mm: tolerancia H12 en ranuras de fijación y H8 en ranuras de referencia (ISO 299).",
        f"Paso P = {p['P']:g} mm entre ejes de ranuras: tolerancia ±{tolerancia_paso(p['P']):g} mm, no acumulativa.",
        "Con N par no hay ranura central: identifica claramente la ranura de referencia en la pieza." if p["N"] % 2 == 0 else
        "La ranura central es la de referencia (simetría respecto al centro de la placa).",
        "Verifica el ancho del cuello y del ensanche y la profundidad con calibre o galga antes de retirar la pieza.",
    ]
    return [("1. Preparación", prep), ("2. Operaciones", ops), ("3. Control", ctrl)]


# ------------------------------------------------------------------
# Figuras de la hoja (cada una es una página)
# ------------------------------------------------------------------
def _envolver(texto, ancho):
    lineas, actual = [], ""
    for w in texto.split():
        if len(actual) + len(w) + 1 > ancho:
            lineas.append(actual); actual = w
        else:
            actual = (actual + " " + w).strip()
    if actual:
        lineas.append(actual)
    return lineas


def figuras_hoja(p, moves, txt, sim, tiempo, ctx, issues, dibujos):
    """Devuelve la lista de figuras (páginas A4 horizontales) de la hoja de proceso.
    `dibujos` es el módulo ranuras.gui.dibujos (se pasa para no depender de la interfaz)."""
    A4 = (11.69, 8.27)
    figs = []
    # --- Página 1: pieza, tiempos y alertas
    f = Figure(figsize=A4); figs.append(f)
    f.text(0.04, 0.95, "HOJA DE PROCESO - Placa con ranuras en T (ISO 299)", fontsize=16, fontweight="bold", va="top")
    f.text(0.04, 0.91, f"Generada el {datetime.date.today().strftime('%d/%m/%Y')} · Programa FANUC Macro B", fontsize=9, color="0.4", va="top")
    y = 0.86

    def bloque(titulo, lineas, y, x=0.04, ancho=70, fs=9):
        f.text(x, y, titulo, fontsize=11, fontweight="bold", va="top"); y -= 0.035
        for ln in lineas:
            for sub in _envolver(ln, ancho):
                f.text(x + 0.01, y, sub, fontsize=fs, va="top"); y -= 0.027
        return y - 0.015
    y1 = bloque("Pieza", [f"Placa: {p['L']:g} x {p['W']:g} x {p['T']:g} mm (X x Y x espesor)",
                          f"Ranuras en T pasantes a lo largo de X: N = {p['N']}, paso P = {p['P']:g} mm",
                          f"A = {p['A']:g} · B = {p['B']:g} · C = {p['C']:g} · H = {p['H']:g} · E = {p['E']:g} mm",
                          f"Material: {p['mat']}", f"Borde mínimo entre ranura y canto: {p['margen']:g} mm (configurado)"], y)
    t = tiempo
    lin_t = [f"Corte: {sum(d['corte'] for d in t['ops'].values()):.1f} min · Rápidos: {sum(d['rapido'] for d in t['ops'].values()):.1f} min · "
             f"Cambios de herramienta: {t['cambios']:.1f} min", f"TIEMPO TOTAL ESTIMADO: {t['total']:.1f} min"]
    if t["costo"] is not None:
        lin_t.append(f"Costo estimado de máquina: {t['costo']:.2f} (tarifa por hora configurada)")
    y1 = bloque("Tiempo del ciclo (estimado)", lin_t, y1)
    marca = {"error": "[ERROR]", "aviso": "[AVISO]", "info": "[OK]"}
    al = [marca[a["nivel"]] + " " + a["texto"] for a in sim.alertas]
    iss = [marca[r["nivel"]] + (f" (línea {r['linea']}) " if r["linea"] else " ") + r["texto"] for r in issues]
    y2 = bloque("Simulación del arranque y colisiones", al, y, x=0.52, ancho=62)
    bloque("Revisión del texto de la macro", iss, y2, x=0.52, ancho=62)
    # --- Página 2: herramientas y condiciones
    f = Figure(figsize=A4); figs.append(f)
    f.text(0.04, 0.95, "Herramientas y condiciones de corte", fontsize=14, fontweight="bold", va="top")
    ax = f.add_axes([0.03, 0.45, 0.94, 0.42]); ax.axis("off")
    cols = ["Operación", "T / H", "Libref (NX)", "Tipo", "Ø (mm)", "Filos", "Voladizo (mm)", "RPM", "Vc (m/min)", "Avance (mm/min)", "fz (mm/diente)", "Tiempo (min)"]
    tb = ax.table(cellText=tabla_herramientas(p, ctx, tiempo), colLabels=cols, loc="upper center", cellLoc="center",
                  colWidths=[0.13, 0.07, 0.11, 0.15, 0.05, 0.04, 0.07, 0.05, 0.06, 0.08, 0.08, 0.07])
    tb.auto_set_font_size(False); tb.set_fontsize(8); tb.scale(1, 2.2)
    for (r, c), cell in tb.get_celld().items():
        if r == 0:
            cell.set_facecolor("#cfdbe8"); cell.set_text_props(fontweight="bold")
    f.text(0.04, 0.40, "Condiciones por operación calculadas con el material, la herramienta y las RPM máximas de la máquina (valores de referencia: contrastar con el catálogo).",
           fontsize=8, color="0.3", va="top")
    maq = ctx.get("maquina", {})
    f.text(0.04, 0.35, f"Máquina: recorridos X {maq.get('recorrido_x', 0):g} · Y {maq.get('recorrido_y', 0):g} · Z {maq.get('recorrido_z', 0):g} mm · "
                       f"rápido {maq.get('rapido_mm_min', 0):g} mm/min · cambio de herramienta {maq.get('cambio_herramienta_s', 0):g} s", fontsize=9, va="top")
    # --- Página 3: procedimiento
    f = Figure(figsize=A4); figs.append(f)
    f.text(0.04, 0.95, "Procedimiento de fabricación", fontsize=14, fontweight="bold", va="top")
    y = 0.89
    for titulo, lineas in procedimiento(p, ctx):
        f.text(0.04, y, titulo, fontsize=11, fontweight="bold", va="top"); y -= 0.035
        for ln in lineas:
            for i, s in enumerate(_envolver(ln, 150)):
                f.text(0.05, y, ("• " if i == 0 else "  ") + s, fontsize=9, va="top"); y -= 0.027
        y -= 0.02
    # --- Páginas 4 a 7: gráficos
    f = Figure(figsize=(14, 5.6)); figs.append(f)
    dibujos.dibujar_guia(f, dict(L=p["L"], W=p["W"], T=p["T"], A=p["A"], P=p["P"], N=p["N"], H=p["H"], E=p["E"], B=p["B"], C=p["C"]))
    f = Figure(figsize=(14, 6.4)); figs.append(f)
    dibujos.dibujar_2d(f, p, moves)
    fin_op = {op: max(i + 1 for i, m in enumerate(moves) if m[0] == op) for op in {m[0] for m in moves}}
    f = Figure(figsize=(11, 7.2)); figs.append(f)
    v3 = dibujos.Vista3D(f); v3.preparar(p, moves, fin_op); v3.actualizar(len(moves), -1, True, 2)
    f = Figure(figsize=(14, 6)); figs.append(f)
    dibujos.dibujar_simulacion(f, sim, len(sim.pasadas))
    # --- Texto de la macro (62 líneas por página)
    lineas = [f"{i:4d}  {l}" for i, l in enumerate(txt.splitlines(), 1)]
    for ini in range(0, len(lineas), 62):
        f = Figure(figsize=A4); figs.append(f)
        f.text(0.04, 0.96, f"Macro FANUC (líneas {ini + 1} a {min(ini + 62, len(lineas))} de {len(lineas)})", fontsize=10, fontweight="bold", va="top")
        f.text(0.04, 0.925, "\n".join(lineas[ini:ini + 62]), fontsize=7, family="monospace", va="top", linespacing=1.15)
    return figs


def exportar_pdf(figs):
    """Escribe las figuras como un PDF de varias páginas y devuelve los bytes."""
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        for f in figs:
            pdf.savefig(f)
    return buf.getvalue()
