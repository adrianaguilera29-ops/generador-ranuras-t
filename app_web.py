"""Versión WEB (Streamlit) del generador de macros FANUC para placas con ranuras en T (ISO 299).

Usa exactamente la misma lógica que la versión de escritorio (carpeta `ranuras`). Para probarla en tu computador:
    py -m streamlit run app_web.py
Para publicarla gratis con un enlace, lee LEEME_web.txt.
"""
import io
import json
import time

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import streamlit as st

from ranuras import datos, proyecto, montaje, simulacion, verificador, proceso
from ranuras.config import DEFECTOS as D, LIMITES_PLACA, ESPESORES_ESTANDAR
from ranuras.norma import ISO299, E_MAX, pasos_iso
from ranuras.herramientas import t_compatibles, punta_compatibles, chaflan_compatibles, A_disponibles
from ranuras.cortes import limites_corte, limites_avance, avance_sugerido, vc_de_rpm
from ranuras.validacion import validar
from ranuras.macro import generar_macro
from ranuras.interprete import ejecutar_macro
from ranuras.verificacion import ruta_coincide, resumen_proceso
from ranuras.gui import dibujos

st.set_page_config(page_title="Generador de macros FANUC - Ranuras en T", layout="wide")
ss = st.session_state

OP_PAT = {"zigzag": "Zig-zag (alterna el sentido)", "uni": "Unidireccional (mismo sentido)"}
OP_SENTIDO = {"concordancia": "Concordancia", "oposicion": "Oposición"}
OP_ORDEN = {"ranura": "Ranura por ranura", "nivel": "Nivel por nivel"}
VISTAS = ["1 Resultado", "2 Guía de la ranura", "3 Vistas 2D", "4 Vista 3D", "5 Macro y resumen",
          "6 Simulación del arranque", "7 Verificación y depurador", "8 Proceso y PDF"]


# ======================================================================
# Utilidades
# ======================================================================
def acotar(clave, lo, hi):
    """Ajusta el valor guardado de un control al rango permitido (antes de crear el control)."""
    v = ss[clave]
    nuevo = min(max(v, lo), hi)
    ss[clave] = type(lo)(nuevo) if not isinstance(nuevo, type(lo)) else nuevo


def num_input(etiqueta, lo, hi, paso, clave, formato=None):
    """number_input que tolera un único valor permitido (lo == hi): en ese caso muestra el valor fijo sin control."""
    if hi - lo < 1e-9:
        ss[clave] = lo
        st.caption(f"{etiqueta}: {lo:g} (único valor permitido)")
        return lo
    return st.number_input(etiqueta, min_value=lo, max_value=hi, step=paso, format=formato, key=clave)


def buscar(lista, ref):
    return next((x for x in lista if x["ref"] == ref), None)


def iniciar_estado():
    """Valores iniciales (solo la primera vez)."""
    if "iniciado" in ss:
        return
    As = A_disponibles()
    A = D["A"] if D["A"] in As else As[0]
    m = datos.MAQUINA
    ss.update(iniciado=True, L=float(D["L"]), W=float(D["W"]), T=int(D["T"]), margen=float(D["margen"]), piso_min=float(D["piso_min"]),
              A=A, _A_prev=None, N=int(D["N"]), H=float(D["H"]), E=float(E_MAX[A]), P=[pv for pv, ev in pasos_iso(A) if not ev][0],
              pat1=D["pat1"], pat2=D["pat2"], pat3=D["pat3"], sentido=D["sentido"], orden1=D["orden1"],
              mat=D["material"] if D["material"] in datos.MATERIALES else list(datos.MATERIALES)[0], rpm_maq=int(D["rpm_maq"]), ap=float(D["ap"]),
              Fz1=float(D["Fz1"]), Fz3=float(D["Fz3"]), _cond_key=None, _rpm_prev={1: None, 2: None, 3: None},
              hold=montaje.nombres_portaherramientas()[0], vol_auto=True, vol1=32.0, vol2=32.0, vol3=32.0,
              mord=bool(D["usar_mordazas"]), mord_ancho=float(D["mordaza_ancho"]), mord_sobre=float(D["mordaza_sobresale"]),
              rec_x=float(m["recorrido_x"]), rec_y=float(m["recorrido_y"]), rec_z=float(m["recorrido_z"]), rapido=float(m["rapido_mm_min"]),
              cambio=float(m["cambio_herramienta_s"]), tarifa=float(m["tarifa_hora"]), res=None, msgs=[], pdf=None, up_visto=None,
              nombre_proy=D["proyecto"], nombre_txt=D["nombre_archivo"])


# ======================================================================
# Proyectos (guardar / cargar)
# ======================================================================
def proyecto_a_dict():
    return {"nombre": ss.get("nombre_proy", D["proyecto"]),
            "placa": {k: ss[k] for k in ("L", "W", "T", "margen", "piso_min")},
            "ranura": {k: ss[k] for k in ("A", "P", "H", "E", "N")},
            "herramientas": {"op1": ss.get("EM"), "op2": ss.get("TS"), "op3": ss.get("CH")},
            "corte": {"material": ss["mat"], "rpm_maq": ss["rpm_maq"], "ap": ss["ap"], "S1": ss.get("S1"), "F1": ss.get("F1"), "Fz1": ss["Fz1"],
                      "S2": ss.get("S2"), "F2": ss.get("F2"), "S3": ss.get("S3"), "F3": ss.get("F3"), "Fz3": ss["Fz3"]},
            "patrones": {k: ss[k] for k in ("pat1", "pat2", "pat3", "sentido", "orden1")},
            "montaje": {"portaherramientas": ss["hold"], "vol1": ss["vol1"], "vol2": ss["vol2"], "vol3": ss["vol3"], "vol_auto": ss["vol_auto"],
                        "mordazas": ss["mord"], "mordaza_ancho": ss["mord_ancho"], "mordaza_sobresale": ss["mord_sobre"]},
            "maquina": {"recorrido_x": ss["rec_x"], "recorrido_y": ss["rec_y"], "recorrido_z": ss["rec_z"], "rapido_mm_min": ss["rapido"],
                        "cambio_herramienta_s": ss["cambio"], "tarifa_hora": ss["tarifa"], "version": 1}}


def aplicar_proyecto(d):
    """Pone los valores de un proyecto en los controles. Debe llamarse ANTES de crear los controles. Devuelve avisos."""
    avisos = []
    g = lambda sec, k: d.get(sec, {}).get(k)

    def poner(clave, sec, k, et, tipo, lo=None, hi=None, opciones=None):
        v = g(sec, k)
        if v is None:
            avisos.append(f"Falta «{et}»: se mantiene el valor actual."); return
        try:
            v = tipo(v)
        except (TypeError, ValueError):
            avisos.append(f"{et}: el valor «{v}» no es válido; se mantiene el actual."); return
        if opciones is not None and v not in opciones:
            avisos.append(f"{et}: «{v}» no es una opción válida; se mantiene el valor actual."); return
        if lo is not None and not (lo <= v <= hi):
            ajustado = min(max(v, lo), hi); avisos.append(f"{et}: {v:g} estaba fuera de rango, se ajustó a {ajustado:g}."); v = ajustado
        ss[clave] = v
    for k, et, lim in (("L", "Longitud X", (LIMITES_PLACA["L_min"], LIMITES_PLACA["L_max"])), ("W", "Ancho Y", (LIMITES_PLACA["W_min"], LIMITES_PLACA["W_max"])),
                       ("margen", "Margen al borde", (0.0, 100.0)), ("piso_min", "Material bajo ranura", (0.0, 50.0))):
        poner(k, "placa", k, et, float, *lim)
    poner("T", "placa", "T", "Espesor", int, opciones=ESPESORES_ESTANDAR)
    As = A_disponibles()
    poner("A", "ranura", "A", "Ancho A", int, opciones=As)
    A = ss["A"]
    ss["_A_prev"] = A                                  # evita que el cambio de A reinicie los valores cargados
    Bmin, Bmax, Cmin, Cmax, Hmin, Hmax, _a, _b = ISO299[A]
    poner("H", "ranura", "H", "Profundidad H", float, Hmin, Hmax)
    poner("E", "ranura", "E", "Chaflán E", float, 0.1, E_MAX[A])
    poner("N", "ranura", "N", "Número de ranuras", int, 1, 15)
    poner("P", "ranura", "P", "Paso P", int, opciones=[pv for pv, _e in pasos_iso(A)])
    for k, op in (("pat1", OP_PAT), ("pat2", OP_PAT), ("pat3", OP_PAT), ("sentido", OP_SENTIDO), ("orden1", OP_ORDEN)):
        poner(k, "patrones", k, k, str, opciones=list(op))
    poner("mat", "corte", "material", "Material", str, opciones=list(datos.MATERIALES))
    poner("rpm_maq", "corte", "rpm_maq", "RPM de la máquina", int, 500, 60000)
    poner("ap", "corte", "ap", "Pasada en Z", float, 0.1, 20.0)
    poner("Fz1", "corte", "Fz1", "Penetración Op1", float, 10.0, 2000.0)
    poner("Fz3", "corte", "Fz3", "Penetración Op3", float, 10.0, 2000.0)
    em, ts, ch = punta_compatibles(A, ss["H"]), t_compatibles(A), chaflan_compatibles(A, ss["E"])
    for clave, k, et, lista in (("EM", "op1", "Fresa de punta", em), ("TS", "op2", "Fresa T", ts), ("CH", "op3", "Fresa de chaflán", ch)):
        ref = g("herramientas", k)
        if ref is None: avisos.append(f"Falta «{et}»: se usa la sugerida.")
        elif buscar(lista, ref): ss[clave] = ref
        else: avisos.append(f"{et}: «{ref}» no es compatible o no está en la biblioteca; se usa la sugerida.")
        if clave not in ss or not buscar(lista, ss[clave]):
            ss.pop(clave, None)
    # RPM y avances: se conservan tal como vienen (se ajustan a los límites al crear los controles)
    for k in ("S1", "F1", "S2", "F2", "S3", "F3"):
        v = g("corte", k)
        if v is not None:
            ss[k] = int(v) if k.startswith("S") else float(v)
    ss["_cond_key"] = ("__cargado__",)
    ss["_rpm_prev"] = {1: g("corte", "S1"), 2: g("corte", "S2"), 3: g("corte", "S3")}
    if "montaje" in d:
        poner("hold", "montaje", "portaherramientas", "Portaherramientas", str, opciones=montaje.nombres_portaherramientas())
        ss["vol_auto"] = bool(g("montaje", "vol_auto"))
        for k, kk, et in (("vol1", "vol1", "Voladizo Op1"), ("vol2", "vol2", "Voladizo Op2"), ("vol3", "vol3", "Voladizo Op3"),
                          ("mord_ancho", "mordaza_ancho", "Espesor de mordaza"), ("mord_sobre", "mordaza_sobresale", "Sobresale de la mordaza")):
            poner(k, "montaje", kk, et, float, 0.0, 1000.0)
        ss["mord"] = bool(g("montaje", "mordazas"))
    if "maquina" in d:
        for k, kk, et in (("rec_x", "recorrido_x", "Recorrido X"), ("rec_y", "recorrido_y", "Recorrido Y"), ("rec_z", "recorrido_z", "Recorrido Z"),
                          ("rapido", "rapido_mm_min", "Rápido"), ("cambio", "cambio_herramienta_s", "Cambio de herramienta"), ("tarifa", "tarifa_hora", "Tarifa")):
            poner(k, "maquina", kk, et, float, 0.0, 1e6)
    ss["nombre_proy"] = d.get("nombre", ss.get("nombre_proy", D["proyecto"]))
    return avisos


# ======================================================================
# Barra lateral: parámetros
# ======================================================================
def barra_lateral():
    """Dibuja los controles y devuelve (p, ctx, pre) con los parámetros actuales."""
    sb = st.sidebar
    sb.title("Parámetros")
    # ---- Proyecto
    with sb.expander("Proyecto (guardar y cargar)", expanded=False):
        f = st.file_uploader("Cargar proyecto (.json)", type=["json"], key="up_proy")
        if f is None:
            ss["up_visto"] = None                      # el usuario quitó el archivo: podrá cargar el mismo otra vez
        if f is not None and (f.name, f.size) != ss["up_visto"]:
            ss["up_visto"] = (f.name, f.size)
            try:
                d = json.loads(f.getvalue().decode("utf-8"))
                if not isinstance(d, dict) or "version" not in d:
                    raise ValueError("No parece un proyecto de este programa.")
                ss["avisos_proy"] = aplicar_proyecto(d) + ["Proyecto cargado: pulsa «Generar y verificar macro»."]
            except Exception as e:
                ss["avisos_proy"] = [f"No se pudo abrir el proyecto: {e}"]
        for a in ss.get("avisos_proy", []):
            st.caption("• " + a)
        st.text_input("Nombre del proyecto", key="nombre_proy")
        proyecto_json = json.dumps({**proyecto_a_dict(), "version": proyecto.VERSION_PROYECTO}, indent=2, ensure_ascii=False)
        st.download_button("Guardar proyecto (.json)", data=proyecto_json.encode("utf-8"), file_name=f"{ss['nombre_proy'] or 'Proyecto'}.json", mime="application/json")
    # ---- Placa
    with sb.expander("Placa", expanded=True):
        st.number_input("Longitud X (mm)", min_value=float(LIMITES_PLACA["L_min"]), max_value=float(LIMITES_PLACA["L_max"]), step=1.0, key="L")
        st.number_input("Ancho Y (mm)", min_value=float(LIMITES_PLACA["W_min"]), max_value=float(LIMITES_PLACA["W_max"]), step=1.0, key="W")
        st.selectbox("Espesor (mm)", ESPESORES_ESTANDAR, key="T")
        st.number_input("Margen mínimo al borde (mm)", min_value=0.0, max_value=100.0, step=1.0, key="margen")
        st.number_input("Material mínimo bajo la ranura (mm)", min_value=0.0, max_value=50.0, step=1.0, key="piso_min")
    # ---- Ranura ISO 299
    with sb.expander("Ranura en T (ISO 299)", expanded=True):
        A = st.selectbox("Ancho A (mm)", A_disponibles(), key="A")
        Bmin, Bmax, Cmin, Cmax, Hmin, Hmax, _a, _b = ISO299[A]
        if ss["_A_prev"] != A:                          # A cambió: se reinician los valores que dependen de A
            ss["_A_prev"] = A
            ss["E"] = float(E_MAX[A]); ss["P"] = [pv for pv, ev in pasos_iso(A) if not ev][0]
            ss["_cond_key"] = None
            for k in ("EM", "TS", "CH"):
                ss.pop(k, None)
        pasos = pasos_iso(A)
        if ss["P"] not in [pv for pv, _e in pasos]:
            ss["P"] = [pv for pv, ev in pasos if not ev][0]
        st.selectbox("Paso P (mm)", [pv for pv, _e in pasos], key="P", format_func=lambda v: f"{v:g}" + (" (evitar)" if dict(pasos)[v] else ""))
        acotar("H", float(Hmin), float(Hmax)); acotar("E", 0.1, float(E_MAX[A]))
        H = st.number_input("H profundidad total (mm)", min_value=float(Hmin), max_value=float(Hmax), step=0.1, format="%.1f", key="H")
        E = st.number_input("E chaflán 45° (mm)", min_value=0.1, max_value=float(E_MAX[A]), step=0.1, format="%.1f", key="E")
        st.number_input("N ranuras", min_value=1, max_value=15, step=1, key="N")
        st.caption(f"Rangos ISO 299 para A={A}: H {Hmin:g}-{Hmax:g} · E máx {E_MAX[A]:g} · (B {Bmin:g}-{Bmax:g} y C {Cmin:g}-{Cmax:g} los fija la fresa T)")
    # ---- Herramientas
    ts, em, ch = t_compatibles(A), punta_compatibles(A, H), chaflan_compatibles(A, E)
    with sb.expander("Herramientas (biblioteca de NX)", expanded=True):
        for clave, lista, titulo, fmt in (
                ("EM", em, "Op1 fresa de punta", lambda e: f"T{e['num']} · {e['ref']} · D{e['D']:g} · filo {e['FL']:g} · R{e['R']:g} · {e['z']} filos"),
                ("TS", ts, "Op2 fresa T", lambda t: f"T{t['num']} · {t['ref']} · D{t['D']:g} · cuello {t['ND']:g} · espesor {t['FL']:g} · {t['z']} filos"),
                ("CH", ch, "Op3 fresa de chaflán", lambda c: f"T{c['num']} · {c['ref']} · D{c['D']:g} · punta {c['dt']:g} · {c['z']} filos · " + ("1 pasada" if c["una_pasada"] else "2 pasadas"))):
            if not lista:
                st.error(f"{titulo}: no hay ninguna herramienta compatible.")
                continue
            if clave not in ss or not buscar(lista, ss[clave]):
                ss[clave] = lista[0]["ref"]
            etiquetas = {x["ref"]: fmt(x) for x in lista}
            st.selectbox(titulo, list(etiquetas), key=clave, format_func=lambda r, e=etiquetas: e[r])
        tsel = buscar(ts, ss.get("TS"))
        if tsel:
            st.caption(f"B = {tsel['B']:g} mm (diámetro de la fresa T) · C = {tsel['C']:g} mm (espesor {tsel['FL']:g}" + (", se corta en varios niveles" if tsel["C"] - tsel["FL"] >= 0.05 else "") + ")")
    # ---- Patrones
    with sb.expander("Patrones de corte", expanded=False):
        for k, t in (("pat1", "Op1 patrón"), ("pat2", "Op2 patrón"), ("pat3", "Op3 patrón")):
            st.selectbox(t, list(OP_PAT), key=k, format_func=OP_PAT.get)
        st.selectbox("Sentido (pasadas laterales)", list(OP_SENTIDO), key="sentido", format_func=OP_SENTIDO.get)
        st.selectbox("Op1 orden", list(OP_ORDEN), key="orden1", format_func=OP_ORDEN.get)
    # ---- Condiciones de corte
    with sb.expander("Condiciones de corte", expanded=True):
        mat = st.selectbox("Material de la placa", list(datos.MATERIALES), key="mat")
        rpm_maq = st.number_input("RPM máximas de la máquina", min_value=500, max_value=60000, step=100, key="rpm_maq")
        em_s, ts_s, ch_s = buscar(em, ss.get("EM")), buscar(ts, ss.get("TS")), buscar(ch, ss.get("CH"))
        datos_op = {1: (em_s["D"], em_s["z"]) if em_s else None, 2: (ts_s["B"], ts_s["z"]) if ts_s else None, 3: (ch_s["D"], ch_s["z"]) if ch_s else None}
        clave_cond = (mat, rpm_maq, ss.get("EM"), ss.get("TS"), ss.get("CH"))
        reiniciar = ss["_cond_key"] != clave_cond and ss["_cond_key"] != ("__cargado__",)
        ss["_cond_key"] = clave_cond
        st.number_input("Op1 pasada en Z (mm)", min_value=0.1, max_value=20.0, step=0.1, format="%.1f", key="ap")
        for op in (1, 2, 3):
            if datos_op[op] is None:
                continue
            Dh, z = datos_op[op]
            lim = limites_corte(mat, op, Dh, z, rpm_maq)
            kS, kF = f"S{op}", f"F{op}"
            if reiniciar or kS not in ss:
                ss[kS] = int(lim["rpm_sug"])
            ss[kS] = int(min(max(ss[kS], lim["rpm_lo"]), lim["rpm_hi"]))
            S = num_input(f"Op{op} RPM", int(lim["rpm_lo"]), int(lim["rpm_hi"]), 50, kS)
            fmin, fmax = (round(v, 1) for v in limites_avance(lim, S))
            previo = ss["_rpm_prev"].get(op)
            if reiniciar or kF not in ss:
                ss[kF] = round(avance_sugerido(lim, S), 1)
            elif previo and S != previo:
                ss[kF] = ss[kF] * S / previo                  # mismo fz con las nuevas RPM
            ss["_rpm_prev"][op] = S
            ss[kF] = float(min(max(ss[kF], fmin), fmax))
            F = num_input(f"Op{op} avance de corte (mm/min)", float(fmin), float(fmax), 10.0, kF, "%.1f")
            fz = F / (S * z) if S * z else 0
            st.caption(f"Vc = {vc_de_rpm(Dh, S):.0f} m/min (rango {lim['vc'][0]:.0f}-{lim['vc'][1]:.0f}) · fz = {fz:.3f} mm/diente "
                       f"(rango {lim['fz'][0]:.3f}-{lim['fz'][1]:.3f}) · {z} filos · RPM {lim['rpm_lo']}-{lim['rpm_hi']}")
            if not lim["alcanza"]:
                st.warning("La máquina no alcanza la velocidad de corte mínima recomendada.")
            if op in (1, 3):
                st.number_input(f"Op{op} avance de penetración (mm/min)", min_value=10.0, max_value=2000.0, step=10.0, key=f"Fz{op}")
    # ---- Montaje y máquina
    with sb.expander("Montaje y sujeción (solo simulación)", expanded=False):
        st.selectbox("Portaherramientas", montaje.nombres_portaherramientas(), key="hold")
        st.checkbox("Voladizo automático (H + 10 mm)", key="vol_auto")
        if ss["vol_auto"]:
            for i in (1, 2, 3):
                ss[f"vol{i}"] = float(montaje.voladizo_sugerido(H))
        for i in (1, 2, 3):
            st.number_input(f"Voladizo Op{i} (mm)", min_value=5.0, max_value=400.0, step=1.0, key=f"vol{i}", disabled=ss["vol_auto"])
        st.checkbox("Revisar mordazas del tornillo (a los lados Y)", key="mord")
        st.number_input("Espesor de la mordaza (mm)", min_value=5.0, max_value=100.0, step=1.0, key="mord_ancho")
        st.number_input("La placa sobresale de la mordaza (mm)", min_value=0.0, max_value=100.0, step=1.0, key="mord_sobre")
    with sb.expander("Máquina (tabla datos/maquina.csv)", expanded=False):
        for k, t, lo, hi, stp in (("rec_x", "Recorrido X (mm)", 50.0, 10000.0, 10.0), ("rec_y", "Recorrido Y (mm)", 50.0, 10000.0, 10.0),
                                  ("rec_z", "Recorrido Z (mm)", 50.0, 10000.0, 10.0), ("rapido", "Rápido (mm/min)", 100.0, 100000.0, 100.0),
                                  ("cambio", "Cambio de herramienta (s)", 0.0, 300.0, 1.0), ("tarifa", "Tarifa de máquina por hora", 0.0, 100000.0, 1.0)):
            st.number_input(t, min_value=lo, max_value=hi, step=stp, key=k)
    return leer_parametros(em, ts, ch, A)


def leer_parametros(em, ts, ch, A):
    """Arma el diccionario p (igual que en la versión de escritorio) y el contexto de montaje."""
    e, t, c = buscar(em, ss.get("EM")), buscar(ts, ss.get("TS")), buscar(ch, ss.get("CH"))
    pre = []
    if e is None: pre.append("No hay fresa de punta compatible: ninguna alcanza la profundidad H elegida.")
    if t is None: pre.append("No hay fresa T compatible para esta ranura.")
    if c is None: pre.append("No hay fresa de chaflán compatible.")
    maq = dict(recorrido_x=ss["rec_x"], recorrido_y=ss["rec_y"], recorrido_z=ss["rec_z"], rapido_mm_min=ss["rapido"],
               cambio_herramienta_s=ss["cambio"], tarifa_hora=ss["tarifa"])
    ctx = montaje.contexto(ss["hold"], {1: ss["vol1"], 2: ss["vol2"], 3: ss["vol3"]}, ss["mord"], ss["mord_ancho"], ss["mord_sobre"], maq)
    if pre:
        return None, ctx, pre
    p = dict(L=ss["L"], W=ss["W"], T=ss["T"], margen=ss["margen"], piso_min=ss["piso_min"], A=A, P=ss["P"], B=t["B"], C=t["C"], H=ss["H"], N=int(ss["N"]), E=ss["E"],
             T1=e["num"], H1=e["num"], D1=e["D"], FL1=e["FL"], z1=e["z"], ap=ss["ap"], S1=int(ss["S1"]), F1=ss["F1"], Fz1=ss["Fz1"],
             T2=t["num"], H2=t["num"], t2=t["FL"], ND2=t["ND"], z2=t["z"], S2=int(ss["S2"]), F2=ss["F2"],
             T3=c["num"], H3=c["num"], D3=c["D"], dt3=c["dt"], z3=c["z"], S3=int(ss["S3"]), F3=ss["F3"], Fz3=ss["Fz3"],
             mat=ss["mat"], rpm_maq=int(ss["rpm_maq"]), pat1=ss["pat1"], pat2=ss["pat2"], pat3=ss["pat3"], sentido=ss["sentido"], orden1=ss["orden1"],
             n1=e["ref"], n2=t["ref"], n3=c["ref"], R1=e["R"], FL3=c["FL"])
    return p, ctx, []


def firma(p, ctx):
    return json.dumps([p, ctx], sort_keys=True, default=str)


# ======================================================================
# Generar y verificar
# ======================================================================
def generar(p, ctx):
    errs, avi = validar(p)
    if errs:
        ss["msgs"] = ["NO SE GENERÓ LA MACRO. Corrige:"] + ["  x " + e for e in errs]
        ss["res"] = None
        return
    txt = generar_macro(p)
    moves, traza = ejecutar_macro(txt, traza=True)
    fin_op = {op: max(i + 1 for i, m in enumerate(moves) if m[0] == op) for op in {m[0] for m in moves}}
    sim = simulacion.simular_arranque(p, moves, ctx)
    issues = verificador.verificar_macro(txt, ctx["maquina"])
    tiempo = proceso.tiempos(moves, ctx["maquina"])
    ss["res"] = dict(p=p, ctx=ctx, txt=txt, moves=moves, traza=traza, fin_op=fin_op, sim=sim, issues=issues, tiempo=tiempo,
                     coincide=ruta_coincide(p, moves), avisos=avi, sig=firma(p, ctx))
    ss["pdf"] = None
    ss["msgs"] = []
    for k in ("paso3d", "pasada_sim", "paso_dep"):      # los controles de las vistas parten de su valor por defecto
        ss.pop(k, None)


# ======================================================================
# Vistas
# ======================================================================
def vista_resultado(res, obsoleta, p, ctx):
    if ss["msgs"]:
        for m in ss["msgs"]:
            st.write(m)
    if res is None:
        st.info("Ajusta los parámetros en la barra lateral y pulsa **«1. Generar y verificar macro»**.")
        return
    if obsoleta:
        st.warning("⚠ Cambiaste parámetros: vuelve a pulsar «Generar y verificar macro» antes de descargar.")
    else:
        st.success("✓ Macro generada y verificada. Revisa las vistas; si es lo que querías, descarga el TXT.")
    st.write("**Herramientas:** " + " | ".join(f"T{res['p']['T' + str(i)]:02d} {res['p']['n' + str(i)]}" for i in (1, 2, 3)))
    st.write(f"**B = {res['p']['B']:g} mm, C = {res['p']['C']:g} mm** (fijados por la fresa T)")
    for a in res["avisos"]:
        st.caption("! " + a)
    st.write("Verificación de la ruta leída de la macro: " + ("**OK, coincide con la geometría esperada.**" if res["coincide"] else "**ATENCIÓN: no coincide con la geometría esperada.**"))
    sim = res["sim"]
    errores = [a for a in sim.alertas if a["nivel"] == "error"]; avisos = [a for a in sim.alertas if a["nivel"] == "aviso"]
    st.write(f"Simulación del arranque: **{len(errores)} error(es)** y {len(avisos)} aviso(s). Tiempo total estimado: **{res['tiempo']['total']:.1f} min**.")
    for a in errores + avisos:
        st.caption("! " + a["texto"])
    st.text_input("Nombre del archivo", key="nombre_txt")
    nombre = ss["nombre_txt"] if ss["nombre_txt"].lower().endswith(".txt") else ss["nombre_txt"] + ".txt"
    st.download_button("2. Descargar TXT", data=res["txt"].encode("ascii"), file_name=nombre, mime="text/plain", type="primary", disabled=obsoleta)


def vista_guia(p, ctx):
    A = ss["A"]
    ts = buscar(t_compatibles(A), ss.get("TS"))
    Bmin, Bmax, Cmin, Cmax = ISO299[A][:4]
    q = dict(L=ss["L"], W=ss["W"], T=ss["T"], A=A, P=ss["P"], N=int(ss["N"]), H=ss["H"], E=ss["E"],
             B=ts["B"] if ts else (Bmin + Bmax) / 2, C=ts["C"] if ts else (Cmin + Cmax) / 2)
    fig = Figure(figsize=(14, 5.6)); dibujos.dibujar_guia(fig, q)
    st.pyplot(fig)
    st.markdown("**Qué es cada parámetro:** **A** ancho del cuello (lista de ISO 299) · **B** ancho del ensanche (diámetro de la fresa T) · "
                "**C** altura del ensanche (espesor de la fresa T) · **H** profundidad total (cuello + ensanche) · **E** chaflán a 45° en el borde superior · "
                "**P** paso entre ejes de ranuras vecinas · **N** número de ranuras (simétricas al centro) · **L, W, T** largo (X), ancho (Y) y espesor de la placa · "
                "**borde** material entre la última ranura y el canto.  \nOrden: Op1 ranura recta (fresa de punta) → Op2 ensanche (fresa T) → Op3 chaflán.")


def vista_2d(res):
    fig = Figure(figsize=(14, 6.4)); dibujos.dibujar_2d(fig, res["p"], res["moves"]); st.pyplot(fig)


def vista_3d(res):
    moves = res["moves"]; n = len(moves)
    c1, c2, c3, c4 = st.columns(4)
    paso = c1.slider("Paso de la ruta", 0, n, value=n, key="paso3d")
    etapa_txt = c2.selectbox("Estado de la placa", ["Automática", "0 - sin mecanizar", "1 - tras Op1", "2 - tras Op2", "3 - tras Op3"], key="etapa3d")
    ruta = c3.checkbox("Mostrar ruta de la herramienta", value=True, key="ruta3d")
    esc = c4.slider("Exagerar Z ×", 1, 6, 2, key="esc3d")
    c5, c6, c7 = st.columns(3)
    el = c5.slider("Elevación", 5, 89, 28, key="el3d"); az = c6.slider("Giro (azimut)", -180, 180, -60, key="az3d")
    vel = c7.selectbox("Velocidad de reproducción", ["1x", "2x", "4x", "8x"], index=1, key="vel3d")
    etapa = -1 if etapa_txt == "Automática" else int(etapa_txt[0])
    fig = Figure(figsize=(11, 7.2)); v = dibujos.Vista3D(fig); v._camara = (el, az); v.preparar(res["p"], moves, res["fin_op"])
    v.actualizar(paso, etapa, ruta, esc)
    marco = st.empty(); marco.pyplot(fig)
    if st.button("▶ Reproducir la ruta", key="play3d"):
        salto = {"1x": 6, "2x": 12, "4x": 24, "8x": 48}[vel]
        for k in range(0, n + 1, salto):
            v.actualizar(k, etapa, ruta, esc); marco.pyplot(fig); time.sleep(0.05)
        v.actualizar(n, etapa, ruta, esc); marco.pyplot(fig)
    st.caption("La vista se orienta con los controles de elevación y giro. Para girarla con el mouse usa la versión de escritorio.")


def vista_macro(res):
    t = res["tiempo"]; ops = resumen_proceso(res["moves"])
    filas = [{"Operación": dibujos.NOMBRE_OP[op], "Herramienta": f"T{res['p']['T' + str(op)]:02d} · {res['p']['n' + str(op)]}", "Pasadas de corte": d["pasadas"],
              "Longitud de corte (mm)": round(d["corte"]), "Tiempo de corte (min)": round(d["min"], 1)} for op, d in sorted(ops.items())]
    st.dataframe(filas, hide_index=True)
    st.caption("El tiempo es solo de corte (G1) a los avances programados; no incluye rápidos ni cambios de herramienta.")
    st.code("\n".join(f"{i:4d}  {l}" for i, l in enumerate(res["txt"].splitlines(), 1)), language=None)


def vista_sim(res):
    sim = res["sim"]; n = len(sim.pasadas)
    c1, c2, c3, c4 = st.columns(4)
    k = c1.slider("Pasada", 0, max(n, 1), value=n, key="pasada_sim")
    obj = c2.checkbox("Geometría objetivo", value=True, key="s_obj"); al = c3.checkbox("Sobrecorte y sin arrancar", value=True, key="s_al")
    zoom = c4.checkbox("Acercar a las ranuras", value=True, key="s_zoom")
    fig = Figure(figsize=(14, 6)); dibujos.dibujar_simulacion(fig, sim, k, obj, al, zoom)
    marco = st.empty(); marco.pyplot(fig)
    if st.button("▶ Reproducir el arranque", key="play_sim"):
        for kk in range(0, n + 1, max(1, n // 40)):
            dibujos.dibujar_simulacion(fig, sim, kk, obj, al, zoom); marco.pyplot(fig); time.sleep(0.05)
        dibujos.dibujar_simulacion(fig, sim, n, obj, al, zoom); marco.pyplot(fig)
    for a in sim.alertas:
        {"error": st.error, "aviso": st.warning, "info": st.success}[a["nivel"]](a["texto"])


def vista_verificacion(res):
    txt = res["txt"] if res else None
    f = st.file_uploader("Abrir otro TXT para revisarlo (opcional)", type=["txt"], key="up_txt")
    origen = "la macro generada por el programa"
    if f is not None:
        crudo = f.getvalue()
        try:
            txt = crudo.decode("utf-8")
        except UnicodeDecodeError:
            txt = crudo.decode("cp1252")
        origen = f"el archivo {f.name}"
    if txt is None:
        st.info("Genera la macro o abre un TXT para revisarlo."); return
    maq = res["ctx"]["maquina"] if res else dict(datos.MAQUINA)
    st.subheader(f"Revisión del texto de {origen}")
    issues = verificador.verificar_macro(txt, maq)
    st.dataframe([{"Nivel": {"error": "ERROR", "aviso": "AVISO", "info": "OK"}[r["nivel"]], "Línea": r["linea"] or "-", "Descripción": r["texto"]} for r in issues], hide_index=True)
    st.subheader("Depurador paso a paso")
    try:
        _m, traza = ejecutar_macro(txt, traza=True)
    except Exception as e:
        st.error(f"No se pudo ejecutar la macro paso a paso: {e}"); return
    if not traza:
        return
    paso = st.slider("Paso (cada paso ejecuta un bloque)", 1, max(len(traza), 2), value=1, key="paso_dep")
    t = traza[paso - 1]
    st.info(f"Línea {t['linea']}: {t['texto'].strip()}  →  {t['nota'] or 'sin movimiento'}  |  X{t['pos'][0]:.2f} Y{t['pos'][1]:.2f} Z{t['pos'][2]:.2f}  |  G{t['g']}  |  Op{t['op']}")
    lineas = txt.splitlines(); a = max(0, t["linea"] - 9); b = min(len(lineas), t["linea"] + 8)
    col1, col2 = st.columns([3, 1])
    col1.code("\n".join(("▶ " if i + 1 == t["linea"] else "  ") + f"{i + 1:4d}  {lineas[i]}" for i in range(a, b)), language=None)
    acum = {}
    for x in traza[:paso]:
        acum.update(x["cambios"])
    col2.dataframe([{"Variable": f"#{v}", "Valor": round(val, 4), "Cambió": "●" if v in t["cambios"] else ""} for v, val in sorted(acum.items())], hide_index=True, height=360)


def vista_proceso(res, obsoleta):
    t = res["tiempo"]
    filas = [{"Operación": dibujos.NOMBRE_OP[op], "Corte (min)": round(d["corte"], 1), "Rápidos (min)": round(d["rapido"], 1), "Total (min)": round(d["corte"] + d["rapido"], 1)}
             for op, d in sorted(t["ops"].items())]
    filas.append({"Operación": "Cambios de herramienta", "Corte (min)": None, "Rápidos (min)": None, "Total (min)": round(t["cambios"], 1)})
    filas.append({"Operación": "TOTAL", "Corte (min)": None, "Rápidos (min)": None, "Total (min)": round(t["total"], 1)})
    st.dataframe(filas, hide_index=True)
    if t["costo"] is not None:
        st.write(f"Costo de máquina estimado: **{t['costo']:.2f}**")
    st.subheader("Alertas de la simulación y colisiones")
    for a in res["sim"].alertas:
        {"error": st.error, "aviso": st.warning, "info": st.success}[a["nivel"]](a["texto"])
    st.subheader("Hoja de proceso (PDF)")
    if obsoleta:
        st.warning("Cambiaste parámetros: genera la macro de nuevo antes de exportar la hoja de proceso.")
        return
    if st.button("Preparar la hoja de proceso", key="prep_pdf"):
        with st.spinner("Creando el PDF..."):
            figs = proceso.figuras_hoja(res["p"], res["moves"], res["txt"], res["sim"], res["tiempo"], res["ctx"], res["issues"], dibujos)
            ss["pdf"] = (res["sig"], proceso.exportar_pdf(figs))
    if ss.get("pdf") and ss["pdf"][0] == res["sig"]:
        st.download_button("Descargar hoja de proceso (PDF)", data=ss["pdf"][1], file_name="HojaDeProceso.pdf", mime="application/pdf", type="primary")
    st.caption("Incluye pieza, herramientas y condiciones, procedimiento, alertas, gráficos y el texto de la macro.")


# ======================================================================
# Programa principal
# ======================================================================
def main():
    iniciar_estado()
    p, ctx, pre = barra_lateral()
    st.title("Generador de macros FANUC · Placa con ranuras en T (ISO 299)")
    res = ss["res"]
    obsoleta = bool(res) and (p is None or res["sig"] != firma(p, ctx))
    c1, c2 = st.columns([1, 3])
    if c1.button("1. Generar y verificar macro", type="primary", key="btn_generar"):
        if pre:
            ss["msgs"] = ["NO SE GENERÓ LA MACRO. Corrige:"] + ["  x " + m for m in pre]; ss["res"] = None
        else:
            generar(p, ctx)
        res = ss["res"]; obsoleta = False
    vista = st.radio("Vista", VISTAS, horizontal=True, key="vista", label_visibility="collapsed")
    if vista == VISTAS[0]:
        vista_resultado(res, obsoleta, p, ctx)
    elif vista == VISTAS[1]:
        vista_guia(p, ctx)
    elif res is None and vista != VISTAS[6]:
        st.info("Genera la macro (botón «1. Generar y verificar macro») para ver esta vista.")
    elif vista == VISTAS[2]:
        vista_2d(res)
    elif vista == VISTAS[3]:
        vista_3d(res)
    elif vista == VISTAS[4]:
        vista_macro(res)
    elif vista == VISTAS[5]:
        vista_sim(res)
    elif vista == VISTAS[6]:
        vista_verificacion(res)
    elif vista == VISTAS[7]:
        vista_proceso(res, obsoleta)
    if obsoleta and vista != VISTAS[0]:
        st.warning("⚠ Cambiaste parámetros desde la última vez que generaste la macro: lo que ves corresponde a la macro anterior.")


main()
