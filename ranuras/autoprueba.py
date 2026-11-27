"""Autoprueba: comprueba la lógica del programa SIN abrir ventanas.

Ejecútala con:   python main.py --autoprueba      (o doble clic en autoprueba.bat)
Sirve para confirmar que la instalación (Python + matplotlib) y los archivos de datos están bien.
"""
import json
import os
import sys
import tempfile
import traceback


def _p_defecto(A=12, N=3, W=200.0, T=30, H=None, **extra):
    """Parámetros equivalentes a los valores iniciales de la ventana."""
    from . import config, norma
    from .herramientas import t_compatibles, punta_compatibles, chaflan_compatibles
    from .cortes import limites_corte, limites_avance, avance_sugerido
    from . import datos
    D = config.DEFECTOS
    H = H if H is not None else min(max(D["H"], norma.ISO299[A][4]), norma.ISO299[A][5])
    E = norma.E_MAX[A]
    ts, em, ch = t_compatibles(A)[0], punta_compatibles(A, H)[0], chaflan_compatibles(A, E)[0]
    mat = D["material"]
    p = dict(L=D["L"], W=W, T=T, margen=D["margen"], piso_min=D["piso_min"], A=A,
             P=[pv for pv, ev in norma.pasos_iso(A) if not ev][0], B=ts["B"], C=ts["C"], H=H, N=N, E=E,
             T1=em["num"], H1=em["num"], D1=em["D"], FL1=em["FL"], z1=em["z"], ap=D["ap"], Fz1=D["Fz1"],
             T2=ts["num"], H2=ts["num"], t2=ts["FL"], ND2=ts["ND"], z2=ts["z"],
             T3=ch["num"], H3=ch["num"], D3=ch["D"], dt3=ch["dt"], z3=ch["z"], Fz3=D["Fz3"],
             mat=mat, rpm_maq=D["rpm_maq"], pat1=D["pat1"], pat2=D["pat2"], pat3=D["pat3"],
             sentido=D["sentido"], orden1=D["orden1"], n1=em["ref"], n2=ts["ref"], n3=ch["ref"],
             R1=em["R"], FL3=ch["FL"])
    for op, Dh, z in ((1, em["D"], em["z"]), (2, ts["B"], ts["z"]), (3, ch["D"], ch["z"])):
        lim = limites_corte(mat, op, Dh, z, p["rpm_maq"])
        p[f"S{op}"] = lim["rpm_sug"]
        p[f"F{op}"] = round(avance_sugerido(lim, lim["rpm_sug"]), 1)
    p.update(extra)
    return p


def ejecutar():
    resultados = []

    def prueba(nombre, fn):
        try:
            detalle = fn()
            resultados.append((True, nombre, detalle or ""))
        except Exception:
            resultados.append((False, nombre, traceback.format_exc(limit=3)))

    from . import datos, norma, herramientas, validacion, macro, interprete, verificacion, proyecto

    def t_datos():
        assert len(datos.FRESAS_PUNTA) > 0 and len(datos.FRESAS_T) > 0 and len(datos.FRESAS_CHAFLAN) > 0
        assert len(datos.MATERIALES) > 0 and set(datos.OPERACIONES_CORTE) == {1, 2, 3}
        return f"{len(datos.FRESAS_PUNTA)} fresas de punta, {len(datos.FRESAS_T)} fresas T, {len(datos.FRESAS_CHAFLAN)} de chaflán, {len(datos.MATERIALES)} materiales"

    def t_A():
        As = herramientas.A_disponibles()
        assert 12 in As
        return "A disponibles: " + ", ".join(map(str, As))

    def t_validar():
        err, avi = validacion.validar(_p_defecto())
        assert not err, err
        err2, _ = validacion.validar(_p_defecto(W=100.0))
        assert err2, "debió rechazar una placa demasiado estrecha"
        return "caso válido sin errores y caso inválido rechazado"

    def t_macro():
        total = 0
        for pat in ("zigzag", "uni"):
            for sen in ("concordancia", "oposicion"):
                for ordn in ("ranura", "nivel"):
                    p = _p_defecto(pat1=pat, pat2=pat, pat3=pat, sentido=sen, orden1=ordn)
                    mv = interprete.interpretar_macro(macro.generar_macro(p))
                    assert verificacion.ruta_coincide(p, mv), (pat, sen, ordn)
                    total += 1
        for A, N, W, T, H in ((6, 1, 200.0, 30, None), (8, 2, 300.0, 30, None), (10, 2, 300.0, 40, None), (18, 2, 300.0, 50, None),
                              (22, 2, 400.0, 60, 38.0), (28, 2, 400.0, 80, 52.0)):
            p = _p_defecto(A=A, N=N, W=W, T=T, H=H)
            assert not validacion.validar(p)[0], (A, validacion.validar(p)[0])
            assert verificacion.ruta_coincide(p, interprete.interpretar_macro(macro.generar_macro(p))), A
            total += 1
        return f"{total} macros generadas; la ruta leída coincide con la esperada en todas"

    def t_proyecto():
        d = {"nombre": "prueba", "placa": {"L": 300}}
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, "p.json")
            proyecto.guardar_json(ruta, d)
            d2, avisos = proyecto.cargar_json(ruta)
            assert d2["placa"]["L"] == 300 and d2["version"] == proyecto.VERSION_PROYECTO
            open(ruta, "w").write("no es json")
            try:
                proyecto.cargar_json(ruta); raise AssertionError("debió fallar")
            except ValueError:
                pass
        return "guardar y cargar proyectos OK"

    def t_dibujos():
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.figure import Figure
        from .gui import dibujos
        p = _p_defecto()
        moves = interprete.interpretar_macro(macro.generar_macro(p))
        fin_op = {op: max(i + 1 for i, m in enumerate(moves) if m[0] == op) for op in {m[0] for m in moves}}
        with tempfile.TemporaryDirectory() as tmp:
            f1 = Figure(figsize=(14, 5.6)); dibujos.dibujar_guia(f1, dict(L=300, W=200, T=30, A=12, P=50, N=3, H=22, E=1, B=21, C=9)); f1.savefig(os.path.join(tmp, "g.png"))
            f2 = Figure(figsize=(14, 6.4)); dibujos.dibujar_2d(f2, p, moves); f2.savefig(os.path.join(tmp, "2d.png"))
            f3 = Figure(figsize=(11, 7.2)); v = dibujos.Vista3D(f3); v.preparar(p, moves, fin_op)
            for paso in (0, len(moves) // 2, len(moves)):
                v.actualizar(paso, -1, True, 2); f3.savefig(os.path.join(tmp, f"3d_{paso}.png"))
        return "guía, vistas 2D y vista 3D se dibujan sin errores"

    def t_simulacion():
        from . import simulacion, montaje
        p = _p_defecto()
        ctx = montaje.contexto(montaje.nombres_portaherramientas()[-1], {i: montaje.voladizo_sugerido(p["H"]) for i in (1, 2, 3)})
        mv = interprete.interpretar_macro(macro.generar_macro(p))
        s = simulacion.simular_arranque(p, mv, ctx)
        assert all(a["nivel"] == "info" for a in s.alertas), s.alertas
        total = sum(pa["vol"] for pa in s.pasadas)
        assert abs(total - s.vol_objetivo) < 0.02 * s.vol_objetivo, (total, s.vol_objetivo)
        ctx2 = montaje.contexto(montaje.nombres_portaherramientas()[-1], {i: 5.0 for i in (1, 2, 3)}, usar_mordazas=False)
        s2 = simulacion.simular_arranque(p, mv, ctx2)
        assert any(a["nivel"] == "error" for a in s2.alertas), "debió avisar de la colisión"
        t2 = "\n".join(l for l in macro.generar_macro(p).splitlines() if "G1X-#133F#518" not in l)
        s3 = simulacion.simular_arranque(p, interprete.interpretar_macro(t2), ctx)
        assert any("sin arrancar" in a["texto"] for a in s3.alertas), s3.alertas
        return f"arranque {total:.0f} cm3 = objetivo; detecta colisión por voladizo y material sin arrancar"

    def t_verificador():
        from . import verificador
        p = _p_defecto()
        txt = macro.generar_macro(p)
        assert all(r["nivel"] == "info" for r in verificador.verificar_macro(txt, datos.MAQUINA))
        mala = txt.replace("(OP1 FRESA DE PUNTA", "(OP1 (FRESA) DE PUNTA", 1).replace("IF[#131LT#509]GOTO20", "IF[#131LT#509]GOTO99", 1)
        errores = [r for r in verificador.verificar_macro(mala, datos.MAQUINA) if r["nivel"] == "error"]
        assert len(errores) >= 2, errores
        mv, tr = interprete.ejecutar_macro(txt, traza=True)
        assert len(tr) > 100 and tr[-1]["texto"].strip() == "M30"
        return f"macro correcta sin problemas; macro con fallos: {len(errores)} errores detectados; traza de {len(tr)} bloques"

    def t_pdf():
        from . import simulacion, montaje, proceso, verificador
        from .gui import dibujos
        p = _p_defecto()
        ctx = montaje.contexto(montaje.nombres_portaherramientas()[-1], {i: montaje.voladizo_sugerido(p["H"]) for i in (1, 2, 3)})
        txt = macro.generar_macro(p); mv = interprete.interpretar_macro(txt)
        s = simulacion.simular_arranque(p, mv, ctx)
        figs = proceso.figuras_hoja(p, mv, txt, s, proceso.tiempos(mv, datos.MAQUINA), ctx, verificador.verificar_macro(txt, datos.MAQUINA), dibujos)
        pdf = proceso.exportar_pdf(figs)
        assert pdf[:4] == b"%PDF" and len(figs) >= 8
        return f"hoja de proceso PDF de {len(figs)} páginas ({len(pdf) // 1024} KB)"

    for n, f in (("Tablas de datos (CSV)", t_datos), ("Anchos A disponibles", t_A), ("Validación", t_validar),
                 ("Generación de la macro y lectura de la ruta", t_macro), ("Proyectos (.json)", t_proyecto), ("Dibujos (matplotlib)", t_dibujos),
                 ("Simulación del arranque y colisiones", t_simulacion), ("Verificador y depurador de la macro", t_verificador), ("Hoja de proceso (PDF)", t_pdf)):
        prueba(n, f)
    print("=" * 64); print("AUTOPRUEBA DEL GENERADOR DE MACROS"); print("=" * 64)
    for ok, n, d in resultados:
        print(("[ OK ] " if ok else "[FALLA] ") + n); 
        if d: print("        " + d.replace("\n", "\n        "))
    malas = [r for r in resultados if not r[0]]
    print("-" * 64)
    print("RESULTADO: " + ("TODO CORRECTO" if not malas else f"{len(malas)} PRUEBA(S) CON ERROR"))
    return 0 if not malas else 1
