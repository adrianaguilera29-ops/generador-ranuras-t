"""Validación de los parámetros (norma, placa, herramientas y condiciones de corte)."""
from .config import LIMITES_PLACA
from .norma import ISO299, E_MAX, tolerancia_paso
from .cortes import limites_corte, limites_avance

# ============================================================
# VALIDACIÓN DE LOS PARÁMETROS
# ============================================================
def validar(p):
    """Revisa el diccionario de parámetros p. Devuelve (errores, avisos).
    Si hay errores no se genera la macro. Los avisos solo informan."""
    err, avi = [], []
    A = p["A"]
    if A not in ISO299:
        return ["Ancho de ranura A no esta en ISO 299."], avi
    Bmin, Bmax, Cmin, Cmax, Hmin, Hmax, _, _ = ISO299[A]
    lim = LIMITES_PLACA

    # --- Dimensiones de la placa dentro de los límites configurados
    if not (lim["L_min"] <= p["L"] <= lim["L_max"]):
        err.append(f"Longitud X debe estar entre {lim['L_min']:g} y {lim['L_max']:g} mm.")
    if not (lim["W_min"] <= p["W"] <= lim["W_max"]):
        err.append(f"Ancho Y debe estar entre {lim['W_min']:g} y {lim['W_max']:g} mm.")

    # --- B, C y H dentro de los rangos de ISO 299
    if not (Bmin <= p["B"] <= Bmax):
        err.append(f"B debe estar entre {Bmin:g} y {Bmax:g} mm (ISO 299, A={A}).")
    if not (Cmin <= p["C"] <= Cmax):
        err.append(f"C debe estar entre {Cmin:g} y {Cmax:g} mm (ISO 299, A={A}).")
    if not (Hmin <= p["H"] <= Hmax):
        err.append(f"H debe estar entre {Hmin:g} y {Hmax:g} mm (ISO 299, A={A}).")
    if p["H"] <= p["C"]:
        err.append("H debe ser mayor que C.")

    # --- La placa debe tener material suficiente bajo la ranura y entre ranuras
    if p["T"] < p["H"] + p["piso_min"]:
        err.append(f"Espesor {p['T']:g} mm insuficiente: se requiere al menos H + piso minimo = {p['H'] + p['piso_min']:g} mm.")
    if p["P"] <= p["B"]:
        err.append("El paso P debe ser mayor que B.")
    ancho_req = (p["N"] - 1) * p["P"] + p["B"] + 2 * p["margen"]      # ancho Y que ocupan las N ranuras + márgenes
    if ancho_req > p["W"]:
        err.append(f"Las {p['N']} ranuras no caben: se requieren {ancho_req:g} mm de ancho Y (incluye margen de borde) y la placa tiene {p['W']:g} mm.")

    # --- Herramientas
    if not (A / 2 <= p["D1"] <= A):
        err.append(f"Diametro de fresa de punta debe estar entre A/2 = {A/2:g} y A = {A:g} mm.")
    if not (0 < p["t2"] <= p["C"] + 0.05):
        err.append(f"Espesor de fresa T debe ser > 0 y <= C = {p['C']:g} mm.")
    if p["ap"] <= 0:
        err.append("La profundidad de pasada debe ser mayor que 0.")
    if "FL1" in p and p["FL1"] < p["H"] - 1e-9:
        err.append(f"La fresa de punta ({p['FL1']:g} mm de filo) no alcanza la profundidad H = {p['H']:g} mm.")
    if "ND2" in p and p["ND2"] >= A:
        err.append(f"El cuello de la fresa T ({p['ND2']:g} mm) no pasa por la ranura A = {A:g} mm.")

    # --- Chaflán E
    if not (0 < p["E"] <= E_MAX[A] + 1e-9):
        err.append(f"Chaflan E debe ser > 0 y <= {E_MAX[A]:g} mm (ISO 299, A={A}).")
    if p["dt3"] >= p["D3"]:
        err.append("El diametro de punta de la fresa de chaflan debe ser menor que su diametro maximo.")
    elif (p["D3"] - p["dt3"]) / 2 < p["E"]:
        err.append(f"La fresa de chaflan no alcanza: altura de cono (D-d)/2 = {(p['D3']-p['dt3'])/2:g} mm < E = {p['E']:g} mm.")
    if p["dt3"] > A:
        err.append(f"El diametro de punta de la fresa de chaflan ({p['dt3']:g}) no cabe en la ranura A = {A:g} mm.")

    # --- Condiciones de corte: RPM y avance dentro de lo permitido por el material, la herramienta y la máquina
    if "mat" in p:
        for op, D in ((1, p["D1"]), (2, p["B"]), (3, p["D3"])):          # diámetro de cada fresa (Op2: D = B)
            S, F = p[f"S{op}"], p[f"F{op}"]
            lim = limites_corte(p["mat"], op, D, p[f"z{op}"], p["rpm_maq"])
            if S > p["rpm_maq"] + 1e-9:
                err.append(f"Op{op}: {S:g} RPM superan las RPM maximas de la maquina ({p['rpm_maq']:g}).")
            elif not (lim["rpm_lo"] - 1 <= S <= lim["rpm_hi"] + 1):
                err.append(f"Op{op}: las RPM ({S:g}) deben estar entre {lim['rpm_lo']} y {lim['rpm_hi']} para {p['mat']}.")
            fmin, fmax = limites_avance(lim, S)
            if not (fmin - 1 <= F <= fmax + 1):
                err.append(f"Op{op}: el avance ({F:g} mm/min) debe estar entre {fmin:.0f} y {fmax:.0f} mm/min con {S:g} RPM y {p[f'z{op}']} filos.")
            if not lim["alcanza"]:
                avi.append(f"Op{op}: la maquina ({p['rpm_maq']:g} RPM) no alcanza la velocidad de corte minima recomendada para {p['mat']} con esta fresa.")

    # --- Avisos informativos
    if p["P"] in ISO299[A][7]:
        avi.append(f"El paso P={p['P']:g} esta entre parentesis en ISO 299: conviene evitarlo (poco material entre ranuras).")
    avi.append(f"Tolerancia del paso P segun ISO 299: +/-{tolerancia_paso(p['P']):g} mm (no acumulativa).")
    avi.append(f"Material entre ranuras (P - B): {p['P'] - p['B']:g} mm.")
    if p["N"] % 2 == 0:
        avi.append("N par: no hay ranura central; ISO 299 exige identificar claramente la ranura de referencia en la pieza.")
    if p["D1"] < A - 0.05:
        avi.append(f"Fresa de punta menor que A: se haran 2 pasadas radiales por nivel (desfase +/-{(A - p['D1'])/2:g} mm).")
    return err, avi
