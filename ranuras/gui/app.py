"""Ventana principal (Tkinter) del generador de macros para placas con ranuras en T.

Estructura:
  - Clases auxiliares: PanelDesplazable, Lista (lista desplegable con valores), Campo (número con rango).
  - Clase App: construye las 5 pestañas y contiene la lógica del formulario (igual que el cuaderno de Colab):
      1 Parámetros · 2 Guía de la ranura · 3 Vistas 2D · 4 Vista 3D (se gira con el mouse) · 5 Macro y resumen
Los cambios hechos por programa (poner/opciones) NO disparan eventos; solo los hace el usuario, y cada
evento llama explícitamente a las funciones de actualización.
"""
import os
import sys
import subprocess
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from .. import datos, proyecto
from .app_proceso import MixinProceso
from ..config import LIMITES_PLACA, ESPESORES_ESTANDAR, DEFECTOS
from ..norma import ISO299, E_MAX, pasos_iso
from ..herramientas import t_compatibles, punta_compatibles, chaflan_compatibles, A_disponibles
from ..cortes import limites_corte, limites_avance, avance_sugerido, vc_de_rpm
from ..validacion import validar
from ..macro import generar_macro
from ..interprete import interpretar_macro
from ..verificacion import ruta_coincide, resumen_proceso
from . import dibujos

D = DEFECTOS
OP_PAT = [("Zig-zag (alterna el sentido)", "zigzag"), ("Unidireccional (mismo sentido)", "uni")]
OP_SENTIDO = [("Concordancia", "concordancia"), ("Oposicion", "oposicion")]
OP_ORDEN = [("Ranura por ranura", "ranura"), ("Nivel por nivel", "nivel")]
OP_ETAPA = [("Automatica (segun el paso)", -1), ("0 - placa sin mecanizar", 0), ("1 - despues de Op1", 1),
            ("2 - despues de Op2", 2), ("3 - despues de Op3 (final)", 3)]


from .app_widgets import PanelDesplazable, Lista, Campo, caja


# ============================================================
# Ventana principal
# ============================================================
class App(MixinProceso):
    def __init__(self, root):
        self.root = root
        root.title("Generador de macros FANUC - Placa ranurada en T (ISO 299)")
        root.geometry("1400x860")
        root.minsize(1000, 650)
        root.report_callback_exception = self._error_callback
        self.estado = {"p": None, "moves": None, "fin_op": {}, "txt": None, "obsoleta": False}
        self._paso = 0
        self._reproduciendo = False
        self.sim = None; self.issues = []; self.tiempo = None; self._traza_generada = None
        self._silencio = False                 # True mientras se aplican varios cambios (evita redibujar la guía varias veces)
        self._rpm_prev = {1: None, 2: None, 3: None}
        self._tools_prev = None
        self._construir()
        self._iniciar()

    # ------------------------------------------------------------------
    # Construcción de la pantalla
    # ------------------------------------------------------------------
    def _construir(self):
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True)
        self.tab_par = PanelDesplazable(self.nb)
        self.tab_guia = ttk.Frame(self.nb)
        self.tab_2d = ttk.Frame(self.nb)
        self.tab_3d = ttk.Frame(self.nb)
        self.tab_macro = ttk.Frame(self.nb)
        self.tab_sim = ttk.Frame(self.nb)
        self.tab_ver = ttk.Frame(self.nb)
        self.tab_proc = ttk.Frame(self.nb)
        for tab, nombre in ((self.tab_par, "1 Parámetros"), (self.tab_guia, "2 Guía de la ranura"), (self.tab_2d, "3 Vistas 2D"),
                            (self.tab_3d, "4 Vista 3D"), (self.tab_macro, "5 Macro y resumen"), (self.tab_sim, "6 Simulación del arranque"),
                            (self.tab_ver, "7 Verificación y depurador"), (self.tab_proc, "8 Proceso y PDF")):
            self.nb.add(tab, text=nombre)
        self._construir_parametros()
        self._construir_guia()
        self._construir_2d()
        self._construir_3d()
        self._construir_macro()
        self._construir_sim()
        self._construir_ver()
        self._construir_proc()

    def _construir_parametros(self):
        f = self.tab_par.interior
        cols = [ttk.Frame(f) for _ in range(4)]
        for i, c in enumerate(cols):
            c.grid(row=0, column=i, sticky="n", padx=4, pady=4)
        c1, c2, c3, c4 = cols
        # ---- Columna 1: placa, ranura, herramientas
        b = caja(c1, "Placa")
        self.wL = Campo(b, "Longitud X (mm)", 0, D["L"], LIMITES_PLACA["L_min"], LIMITES_PLACA["L_max"], 1, 0, self._cambio_simple)
        self.wW = Campo(b, "Ancho Y (mm)", 1, D["W"], LIMITES_PLACA["W_min"], LIMITES_PLACA["W_max"], 1, 0, self._cambio_simple)
        self.wT = Lista(b, "Espesor (mm)", 2, self._cambio_simple, 12)
        self.wT.opciones([(str(e), e) for e in ESPESORES_ESTANDAR]); self.wT.poner(D["T"])
        self.wMar = Campo(b, "Margen mínimo al borde (mm)", 3, D["margen"], 0, 100, 1, 0, self._cambio_simple)
        self.wPiso = Campo(b, "Material mínimo bajo ranura (mm)", 4, D["piso_min"], 0, 50, 1, 0, self._cambio_simple)
        b = caja(c1, "Ranura en T (ISO 299)")
        self.wA = Lista(b, "Ancho A (mm)", 0, self._on_A, 12)
        self.wP = Lista(b, "Paso P (mm)", 1, self._cambio_simple, 12)
        self.wH = Campo(b, "H profundidad total (mm)", 2, D["H"], 20, 25, 0.1, 1, self._on_H_E)
        self.wE = Campo(b, "E chaflán 45° (mm)", 3, 1.0, 0.1, 1.0, 0.1, 1, self._on_H_E)
        self.wN = Campo(b, "N ranuras", 4, D["N"], 1, 15, 1, 0, self._cambio_simple)
        self.lbl_iso = ttk.Label(b, text="", wraplength=420, justify="left"); self.lbl_iso.grid(row=5, column=0, columnspan=2, sticky="w", padx=4)
        b = caja(c1, "Herramientas (biblioteca de NX; T = número de herramienta)")
        self.wEM = Lista(b, "Op1 fresa de punta", 0, self._on_herramienta, 62)
        self.wTS = Lista(b, "Op2 fresa T", 1, self._on_herramienta, 62)
        self.wCH = Lista(b, "Op3 fresa de chaflán", 2, self._on_herramienta, 62)
        self.lbl_tools = ttk.Label(b, text="", wraplength=520, justify="left"); self.lbl_tools.grid(row=3, column=0, columnspan=2, sticky="w", padx=4)
        # ---- Columna 2: patrones, condiciones de corte y operaciones
        b = caja(c2, "Patrones de corte")
        self.wPat1 = Lista(b, "Op1 patrón", 0, self._cambio_simple, 30); self.wPat1.opciones(OP_PAT); self.wPat1.poner(D["pat1"])
        self.wPat2 = Lista(b, "Op2 patrón", 1, self._cambio_simple, 30); self.wPat2.opciones(OP_PAT); self.wPat2.poner(D["pat2"])
        self.wPat3 = Lista(b, "Op3 patrón", 2, self._cambio_simple, 30); self.wPat3.opciones(OP_PAT); self.wPat3.poner(D["pat3"])
        self.wSentido = Lista(b, "Sentido (pasadas laterales)", 3, self._cambio_simple, 30)
        self.wSentido.opciones(OP_SENTIDO); self.wSentido.poner(D["sentido"])
        self.wOrden1 = Lista(b, "Op1 orden", 4, self._cambio_simple, 30); self.wOrden1.opciones(OP_ORDEN); self.wOrden1.poner(D["orden1"])
        b = caja(c2, "Condiciones de corte")
        self.wMat = Lista(b, "Material de la placa", 0, self._on_material, 34)
        self.wRPMmaq = Campo(b, "RPM máximas de la máquina", 1, D["rpm_maq"], 500, 60000, 100, 0, self._on_material)
        b = caja(c2, "Operación 1: ranura recta")
        self.wAp = Campo(b, "Pasada en Z (mm)", 0, D["ap"], 0.1, 20, 0.1, 1, self._cambio_simple)
        self.wS1 = Campo(b, "RPM", 1, 3000, 1, 100000, 100, 0, self._on_rpm(1))
        self.wF1 = Campo(b, "Avance de corte (mm/min)", 2, 300, 1, 100000, 10, 1, self._on_avance(1))
        self.wFz1 = Campo(b, "Avance de penetración (mm/min)", 3, D["Fz1"], 10, 2000, 10, 1, self._cambio_simple)
        self.lbl_c1 = ttk.Label(b, text="", wraplength=420, justify="left"); self.lbl_c1.grid(row=4, column=0, columnspan=2, sticky="w", padx=4)
        b = caja(c2, "Operación 2: ensanche en T")
        self.wS2 = Campo(b, "RPM", 0, 1000, 1, 100000, 100, 0, self._on_rpm(2))
        self.wF2 = Campo(b, "Avance de corte (mm/min)", 1, 100, 1, 100000, 10, 1, self._on_avance(2))
        self.lbl_c2 = ttk.Label(b, text="", wraplength=420, justify="left"); self.lbl_c2.grid(row=2, column=0, columnspan=2, sticky="w", padx=4)
        b = caja(c2, "Operación 3: chaflán E")
        self.wS3 = Campo(b, "RPM", 0, 3000, 1, 100000, 100, 0, self._on_rpm(3))
        self.wF3 = Campo(b, "Avance de corte (mm/min)", 1, 300, 1, 100000, 10, 1, self._on_avance(3))
        self.wFz3 = Campo(b, "Avance de penetración (mm/min)", 2, D["Fz3"], 10, 2000, 10, 1, self._cambio_simple)
        self.lbl_c3 = ttk.Label(b, text="", wraplength=420, justify="left"); self.lbl_c3.grid(row=3, column=0, columnspan=2, sticky="w", padx=4)
        self._w_corte = {1: (self.wS1, self.wF1, self.lbl_c1), 2: (self.wS2, self.wF2, self.lbl_c2), 3: (self.wS3, self.wF3, self.lbl_c3)}
        # ---- Columna 3: salida, proyecto, datos
        b = caja(c3, "Salida")
        ttk.Label(b, text="Nombre sugerido del archivo").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        self.var_nombre = tk.StringVar(value=D["nombre_archivo"])
        ttk.Entry(b, textvariable=self.var_nombre, width=26).grid(row=0, column=1, sticky="we", padx=4, pady=2)
        ttk.Button(b, text="1. Generar y verificar macro", command=self.generar).grid(row=1, column=0, columnspan=2, sticky="we", padx=4, pady=4, ipady=6)
        self.btn_guardar_txt = ttk.Button(b, text="2. Guardar TXT...", command=self.guardar_txt, state="disabled")
        self.btn_guardar_txt.grid(row=2, column=0, columnspan=2, sticky="we", padx=4, pady=4, ipady=6)
        self.lbl_estado = ttk.Label(b, text="Aún no se ha generado la macro.", wraplength=360, justify="left")
        self.lbl_estado.grid(row=3, column=0, columnspan=2, sticky="w", padx=4, pady=2)
        b = caja(c3, "Proyecto")
        ttk.Label(b, text="Nombre del proyecto").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        self.var_proyecto = tk.StringVar(value=D["proyecto"])
        ttk.Entry(b, textvariable=self.var_proyecto, width=26).grid(row=0, column=1, sticky="we", padx=4, pady=2)
        ttk.Button(b, text="Guardar proyecto...", command=self.guardar_proyecto).grid(row=1, column=0, columnspan=2, sticky="we", padx=4, pady=3)
        ttk.Button(b, text="Abrir proyecto...", command=self.abrir_proyecto).grid(row=2, column=0, columnspan=2, sticky="we", padx=4, pady=3)
        b = caja(c3, "Tablas de datos (herramientas y materiales)")
        ttk.Button(b, text="Abrir carpeta de datos", command=self.abrir_carpeta_datos).grid(row=0, column=0, sticky="we", padx=4, pady=3)
        ttk.Button(b, text="Recargar tablas (CSV)", command=self.recargar_tablas).grid(row=0, column=1, sticky="we", padx=4, pady=3)
        self._construir_montaje(c4)
        # ---- Mensajes
        mf = ttk.LabelFrame(c3, text="Mensajes")
        mf.pack(fill="both", padx=6, pady=5)
        self.txt_msg = tk.Text(mf, height=14, width=52, wrap="word", state="disabled")
        self.txt_msg.pack(fill="both", expand=True, padx=4, pady=4)

    def _construir_guia(self):
        self.fig_guia = Figure(figsize=(14, 5.6))
        self.canvas_guia = FigureCanvasTkAgg(self.fig_guia, master=self.tab_guia)
        self.canvas_guia.get_tk_widget().pack(fill="both", expand=True)
        ley = ("Qué es cada parámetro:  A = ancho del cuello (lista de ISO 299) · B = ancho del ensanche (diámetro de la fresa T) · "
               "C = altura del ensanche (espesor de la fresa T) · H = profundidad total (cuello + ensanche) · E = chaflán a 45° en el borde "
               "superior · P = paso entre ejes de ranuras vecinas · N = número de ranuras (simétricas al centro) · L, W, T = largo (X), ancho (Y) "
               "y espesor de la placa · borde = material entre la última ranura y el canto.\n"
               "Orden de mecanizado: Op1 ranura recta con fresa de punta → Op2 ensanche con fresa T → Op3 chaflán.")
        ttk.Label(self.tab_guia, text=ley, wraplength=1300, justify="left").pack(fill="x", padx=8, pady=6)

    def _construir_2d(self):
        self.fig_2d = Figure(figsize=(14, 6.4))
        self.canvas_2d = FigureCanvasTkAgg(self.fig_2d, master=self.tab_2d)
        self.canvas_2d.get_tk_widget().pack(fill="both", expand=True)
        self.fig_2d.text(0.5, 0.5, "Genera la macro (pestaña 1) para ver las vistas del proceso.", ha="center")

    def _construir_3d(self):
        top = ttk.Frame(self.tab_3d)
        top.pack(fill="x", padx=6, pady=4)
        ttk.Button(top, text="Inicio", width=7, command=lambda: self._ir_a_paso(0)).pack(side="left", padx=1)
        self.btn_play = ttk.Button(top, text="Reproducir", width=12, command=self.reproducir)
        self.btn_play.pack(side="left", padx=1)
        ttk.Button(top, text="Fin", width=5, command=lambda: self._ir_a_paso(10 ** 9)).pack(side="left", padx=1)
        self.var_paso = tk.DoubleVar(value=0)
        self.sc_paso = ttk.Scale(top, from_=0, to=1, orient="horizontal", variable=self.var_paso, command=self._on_paso, length=420)
        self.sc_paso.pack(side="left", padx=8)
        self.lbl_paso = ttk.Label(top, text="Paso 0 / 0", width=16); self.lbl_paso.pack(side="left")
        ttk.Label(top, text="Velocidad:").pack(side="left", padx=(10, 2))
        self.cmb_vel = ttk.Combobox(top, values=["1x", "2x", "4x", "8x"], width=4, state="readonly"); self.cmb_vel.set("2x")
        self.cmb_vel.pack(side="left")
        fila2 = ttk.Frame(self.tab_3d)
        fila2.pack(fill="x", padx=6, pady=2)
        ttk.Label(fila2, text="Estado de la placa:").pack(side="left")
        self.cmb_etapa = ttk.Combobox(fila2, values=[t for t, _ in OP_ETAPA], width=28, state="readonly"); self.cmb_etapa.current(0)
        self.cmb_etapa.bind("<<ComboboxSelected>>", lambda e: self._actualizar_3d())
        self.cmb_etapa.pack(side="left", padx=4)
        self.var_ruta = tk.BooleanVar(value=True)
        ttk.Checkbutton(fila2, text="Mostrar ruta de la herramienta", variable=self.var_ruta, command=self._actualizar_3d).pack(side="left", padx=8)
        ttk.Label(fila2, text="Exagerar Z ×").pack(side="left")
        self.sp_esc = ttk.Spinbox(fila2, from_=1, to=6, width=3, command=self._actualizar_3d); self.sp_esc.set(2); self.sp_esc.pack(side="left", padx=3)
        self.sp_esc.bind("<Return>", lambda e: self._actualizar_3d())
        for texto, el, az in (("Isométrica", 28, -60), ("Superior", 90, -90), ("Frontal", 0, -90), ("Lateral", 0, 0)):
            ttk.Button(fila2, text=texto, command=lambda el=el, az=az: self._vista_camara(el, az)).pack(side="left", padx=2)
        ttk.Label(self.tab_3d, text="Gira la vista arrastrando con el botón izquierdo; acerca con el botón derecho; mueve con el central.").pack(anchor="w", padx=8)
        self.fig_3d = Figure(figsize=(11, 7.2))
        self.canvas_3d = FigureCanvasTkAgg(self.fig_3d, master=self.tab_3d)
        self.toolbar_3d = NavigationToolbar2Tk(self.canvas_3d, self.tab_3d)
        self.toolbar_3d.update()
        self.canvas_3d.get_tk_widget().pack(fill="both", expand=True)
        self.vista3d = dibujos.Vista3D(self.fig_3d)
        self.fig_3d.text(0.5, 0.5, "Genera la macro (pestaña 1) para ver la ruta en 3D.", ha="center")

    def _construir_macro(self):
        top = ttk.Frame(self.tab_macro)
        top.pack(fill="x", padx=6, pady=4)
        self.btn_guardar_txt2 = ttk.Button(top, text="Guardar TXT...", command=self.guardar_txt, state="disabled")
        self.btn_guardar_txt2.pack(side="left", padx=4)
        self.lbl_estado2 = ttk.Label(top, text="", wraplength=900); self.lbl_estado2.pack(side="left", padx=8)
        cols = ("op", "herr", "pasadas", "corte", "min")
        self.tabla = ttk.Treeview(self.tab_macro, columns=cols, show="headings", height=5)
        for c, t, w in (("op", "Operación", 160), ("herr", "Herramienta", 260), ("pasadas", "Pasadas de corte", 120),
                        ("corte", "Longitud de corte (mm)", 160), ("min", "Tiempo de corte (min)", 160)):
            self.tabla.heading(c, text=t); self.tabla.column(c, width=w, anchor="w")
        self.tabla.pack(fill="x", padx=8)
        ttk.Label(self.tab_macro, text="El tiempo es solo de corte (G1) a los avances programados; no incluye rápidos ni cambios de herramienta.").pack(anchor="w", padx=8)
        fr = ttk.Frame(self.tab_macro); fr.pack(fill="both", expand=True, padx=8, pady=6)
        sb = ttk.Scrollbar(fr, orient="vertical")
        self.txt_macro = tk.Text(fr, wrap="none", font=("Consolas", 10), yscrollcommand=sb.set, state="disabled")
        sb.configure(command=self.txt_macro.yview)
        sb.pack(side="right", fill="y"); self.txt_macro.pack(side="left", fill="both", expand=True)

    # ------------------------------------------------------------------
    # Mensajes y utilidades
    # ------------------------------------------------------------------
    def msg_limpiar(self):
        self.txt_msg.configure(state="normal"); self.txt_msg.delete("1.0", "end"); self.txt_msg.configure(state="disabled")

    def msg(self, texto):
        self.txt_msg.configure(state="normal"); self.txt_msg.insert("end", texto + "\n"); self.txt_msg.see("end")
        self.txt_msg.configure(state="disabled")

    def _estado(self, texto):
        self.lbl_estado.configure(text=texto); self.lbl_estado2.configure(text=texto)

    def _error_callback(self, exc, val, tb):
        """Cualquier error inesperado se guarda en error.log y se muestra, sin cerrar el programa."""
        texto = "".join(traceback.format_exception(exc, val, tb))
        try:
            carpeta = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd()
            with open(os.path.join(carpeta, "error.log"), "a", encoding="utf-8") as f:
                f.write(texto + "\n")
        except Exception:
            pass
        messagebox.showerror("Error inesperado", f"{val}\n\nSe guardó el detalle en error.log. Envíalo para poder corregirlo.")

    # ------------------------------------------------------------------
    # Inicio
    # ------------------------------------------------------------------
    def _iniciar(self):
        self._cargar_listas_base()
        self._on_A()
        self.wH.poner(D["H"])
        self._refrescar_herramientas(conservar=True)
        self._aplicar_condiciones(reset=True)
        self._redibujar_guia()

    def _cargar_listas_base(self):
        """Opciones que dependen de las tablas de datos (A disponibles y materiales)."""
        previo_A = self.wA.valor
        As = A_disponibles()
        self.wA.opciones([(str(a), a) for a in As], conservar=False)
        self.wA.poner(previo_A if previo_A in As else (D["A"] if D["A"] in As else As[0]))
        previo_m = self.wMat.valor
        self.wMat.opciones([(m, m) for m in datos.MATERIALES], conservar=False)
        self.wMat.poner(previo_m if previo_m in datos.MATERIALES else (D["material"] if D["material"] in datos.MATERIALES else list(datos.MATERIALES)[0]))

    # ------------------------------------------------------------------
    # Eventos del formulario
    # ------------------------------------------------------------------
    def _cambio_simple(self, *_):
        """Cambia un parámetro que solo afecta a la guía (placa, paso, N, patrones...)."""
        self._invalidar()
        self._redibujar_guia()

    def _on_A(self, *_):
        """Al cambiar A: rangos de H y E, lista de pasos P y herramientas sugeridas."""
        A = self.wA.valor
        Bmin, Bmax, Cmin, Cmax, Hmin, Hmax, _a, _b = ISO299[A]
        self.wH.rango(Hmin, Hmax)
        self.wE.rango(0.1, E_MAX[A]); self.wE.poner(E_MAX[A])
        self.wP.opciones([(f"{pv:g}" + (" (evitar)" if ev else ""), pv) for pv, ev in pasos_iso(A)], conservar=False)
        self.wP.poner([pv for pv, ev in pasos_iso(A) if not ev][0])
        self._actualizar_voladizo_auto()
        self.lbl_iso.configure(text=f"Rangos ISO 299 para A={A}: H {Hmin:g}-{Hmax:g} · E máx {E_MAX[A]:g} · "
                                    f"(B {Bmin:g}-{Bmax:g} y C {Cmin:g}-{Cmax:g} los fija la fresa T)")
        self._refrescar_herramientas(conservar=False)

    def _on_H_E(self, *_):
        """H o E cambiaron (resolución de 0,1 mm): se actualizan las herramientas compatibles."""
        for c in (self.wH, self.wE):
            c.poner(round(c.valor * 10) / 10)
        self._actualizar_voladizo_auto()
        self._refrescar_herramientas(conservar=True)

    def _on_herramienta(self, *_):
        self._aplicar_condiciones(reset=False)
        self._actualizar_info()
        self._invalidar()
        self._redibujar_guia()

    def _on_material(self, *_):
        self._aplicar_condiciones(reset=True)
        self._invalidar()

    # ------------------------------------------------------------------
    # Herramientas compatibles
    # ------------------------------------------------------------------
    def _refrescar_herramientas(self, conservar=True):
        A, H, E = int(self.wA.valor), self.wH.valor, self.wE.valor
        ts, em, ch = t_compatibles(A), punta_compatibles(A, H), chaflan_compatibles(A, E)
        self.wTS.opciones([(f"T{t['num']} · {t['ref']} · D{t['D']:g} · cuello {t['ND']:g} · espesor {t['FL']:g} · {t['z']} filos", t["ref"]) for t in ts],
                          "ninguna fresa T compatible", conservar)
        self.wEM.opciones([(f"T{e['num']} · {e['ref']} · D{e['D']:g} · filo {e['FL']:g} · R{e['R']:g} · {e['z']} filos", e["ref"]) for e in em],
                          "ninguna alcanza la profundidad H", conservar)
        self.wCH.opciones([(f"T{c['num']} · {c['ref']} · D{c['D']:g} · punta {c['dt']:g} · {c['z']} filos · " + ("1 pasada" if c["una_pasada"] else "2 pasadas"), c["ref"])
                           for c in ch], "ninguna fresa de chaflán compatible", conservar)
        self._aplicar_condiciones(reset=not conservar)
        self._actualizar_info()
        self._invalidar()
        self._redibujar_guia()

    @staticmethod
    def _buscar(lista, ref):
        return next((x for x in lista if x["ref"] == ref), None)

    def _herr_actuales(self):
        A = int(self.wA.valor)
        em = self._buscar(punta_compatibles(A, self.wH.valor), self.wEM.valor)
        ts = self._buscar(t_compatibles(A), self.wTS.valor)
        ch = self._buscar(chaflan_compatibles(A, self.wE.valor), self.wCH.valor)
        return em, ts, ch

    def _actualizar_info(self):
        em, ts, ch = self._herr_actuales()
        self.lbl_tools.configure(text="" if not ts else
            f"B = {ts['B']:g} mm (diámetro de la fresa T) · C = {ts['C']:g} mm (espesor de fresa {ts['FL']:g}"
            + (", se corta en varios niveles" if ts["C"] - ts["FL"] >= 0.05 else "") + ")")

    # ------------------------------------------------------------------
    # Condiciones de corte (material -> límites de RPM y avance)
    # ------------------------------------------------------------------
    def _datos_op(self):
        em, ts, ch = self._herr_actuales()
        return ({1: (em["D"], em["z"]) if em else None, 2: (ts["B"], ts["z"]) if ts else None,
                 3: (ch["D"], ch["z"]) if ch else None}, (self.wEM.valor, self.wTS.valor, self.wCH.valor))

    @staticmethod
    def _texto_corte(D_, z, lim, rpm, f):
        fz = f / (rpm * z) if rpm * z else 0
        t = (f"Vc = {vc_de_rpm(D_, rpm):.0f} m/min (rango {lim['vc'][0]:.0f}-{lim['vc'][1]:.0f}) · fz = {fz:.3f} mm/diente "
             f"(rango {lim['fz'][0]:.3f}-{lim['fz'][1]:.3f}) · {z} filos · RPM permitidas {lim['rpm_lo']}-{lim['rpm_hi']}")
        if not lim["alcanza"]:
            t += "\n⚠ La máquina no alcanza la velocidad de corte mínima recomendada."
        return t

    def _aplicar_condiciones(self, reset=True):
        """Recalcula límites de RPM y avance de las 3 operaciones. reset=True deja los valores sugeridos;
        reset=False conserva los actuales (ajustados a los nuevos límites). Si cambió una herramienta, se sugieren valores."""
        datos_op, herramientas = self._datos_op()
        reset = reset or herramientas != self._tools_prev
        self._tools_prev = herramientas
        mat, rpm_maq = self.wMat.valor, self.wRPMmaq.entero
        for op, (wS, wF, lbl) in self._w_corte.items():
            if datos_op[op] is None:
                lbl.configure(text=""); continue
            D_, z = datos_op[op]
            lim = limites_corte(mat, op, D_, z, rpm_maq)
            wS.rango(lim["rpm_lo"], lim["rpm_hi"])
            wS.poner(lim["rpm_sug"] if reset else wS.valor)
            rpm = wS.entero
            fmin, fmax = limites_avance(lim, rpm)
            wF.rango(round(fmin, 1), round(fmax, 1))
            wF.poner(avance_sugerido(lim, rpm) if reset else wF.valor)
            self._rpm_prev[op] = rpm
            lbl.configure(text=self._texto_corte(D_, z, lim, rpm, wF.valor))

    def _on_rpm(self, op):
        """Si el usuario cambia las RPM, el avance se reescala para mantener el mismo fz."""
        def f(campo):
            datos_op, _h = self._datos_op()
            if datos_op[op] is None:
                return
            D_, z = datos_op[op]
            wS, wF, lbl = self._w_corte[op]
            lim = limites_corte(self.wMat.valor, op, D_, z, self.wRPMmaq.entero)
            antes = self._rpm_prev[op] or wS.entero
            fmin, fmax = limites_avance(lim, wS.entero)
            nuevo = wF.valor * wS.entero / antes
            wF.rango(round(fmin, 1), round(fmax, 1)); wF.poner(nuevo)
            self._rpm_prev[op] = wS.entero
            lbl.configure(text=self._texto_corte(D_, z, lim, wS.entero, wF.valor))
            self._invalidar()
        return f

    def _on_avance(self, op):
        def f(campo):
            datos_op, _h = self._datos_op()
            if datos_op[op] is None:
                return
            D_, z = datos_op[op]
            wS, wF, lbl = self._w_corte[op]
            lim = limites_corte(self.wMat.valor, op, D_, z, self.wRPMmaq.entero)
            lbl.configure(text=self._texto_corte(D_, z, lim, wS.entero, wF.valor))
            self._invalidar()
        return f

    # ------------------------------------------------------------------
    # Guía
    # ------------------------------------------------------------------
    def _redibujar_guia(self):
        if self._silencio:
            return
        try:
            A = int(self.wA.valor)
            ts = self._buscar(t_compatibles(A), self.wTS.valor)
            Bmin, Bmax, Cmin, Cmax = ISO299[A][:4]
            q = dict(L=self.wL.valor, W=self.wW.valor, T=self.wT.valor, A=A, P=self.wP.valor or 50, N=self.wN.entero,
                     H=self.wH.valor, E=self.wE.valor,
                     B=ts["B"] if ts else (Bmin + Bmax) / 2, C=ts["C"] if ts else (Cmin + Cmax) / 2)
            dibujos.dibujar_guia(self.fig_guia, q)
            self.canvas_guia.draw_idle()
        except Exception as e:                    # la guía nunca debe romper el formulario
            self.msg(f"No se pudo dibujar la guía: {e}")

    # ------------------------------------------------------------------
    # Lectura del formulario y macro desactualizada
    # ------------------------------------------------------------------
    def leer(self):
        """Devuelve (parámetros, errores_previos): el diccionario `p` que usan el validador y el generador."""
        em, ts, ch = self._herr_actuales()
        pre = []
        if em is None: pre.append("No hay fresa de punta compatible: ninguna alcanza la profundidad H elegida.")
        if ts is None: pre.append("No hay fresa T compatible para esta ranura.")
        if ch is None: pre.append("No hay fresa de chaflán compatible.")
        if pre:
            return None, pre
        p = dict(L=self.wL.valor, W=self.wW.valor, T=self.wT.valor, margen=self.wMar.valor, piso_min=self.wPiso.valor,
                 A=int(self.wA.valor), P=self.wP.valor, B=ts["B"], C=ts["C"], H=self.wH.valor, N=self.wN.entero, E=self.wE.valor,
                 T1=em["num"], H1=em["num"], D1=em["D"], FL1=em["FL"], z1=em["z"], ap=self.wAp.valor,
                 S1=self.wS1.entero, F1=self.wF1.valor, Fz1=self.wFz1.valor,
                 T2=ts["num"], H2=ts["num"], t2=ts["FL"], ND2=ts["ND"], z2=ts["z"], S2=self.wS2.entero, F2=self.wF2.valor,
                 T3=ch["num"], H3=ch["num"], D3=ch["D"], dt3=ch["dt"], z3=ch["z"],
                 S3=self.wS3.entero, F3=self.wF3.valor, Fz3=self.wFz3.valor,
                 mat=self.wMat.valor, rpm_maq=self.wRPMmaq.entero,
                 pat1=self.wPat1.valor, pat2=self.wPat2.valor, pat3=self.wPat3.valor,
                 sentido=self.wSentido.valor, orden1=self.wOrden1.valor,
                 n1=em["ref"], n2=ts["ref"], n3=ch["ref"], R1=em["R"], FL3=ch["FL"])
        return p, []

    def _invalidar(self, *_):
        """Si cambias un parámetro después de generar, la macro mostrada ya no corresponde al formulario."""
        if self.estado["txt"] is None or self._silencio:
            return
        self.estado["obsoleta"] = True
        for b in (self.btn_guardar_txt, self.btn_guardar_txt2):
            b.configure(state="disabled")
        self._estado("⚠ Cambiaste parámetros: vuelve a pulsar «Generar y verificar macro» antes de guardar.")

    # ------------------------------------------------------------------
    # Generar y verificar
    # ------------------------------------------------------------------
    def generar(self):
        """Botón 1: valida, genera la macro, lee su ruta, dibuja las vistas y activa el guardado."""
        self.msg_limpiar()
        p, pre = self.leer()
        errs, avi = pre, []
        if not pre:
            errs, avi = validar(p)
        if errs:
            self.estado["obsoleta"] = True
            for b in (self.btn_guardar_txt, self.btn_guardar_txt2):
                b.configure(state="disabled")
            self._estado("✗ No se generó la macro: corrige los errores.")
            self.msg("NO SE GENERÓ LA MACRO. Corrige:")
            for e in errs: self.msg("  x " + e)
            return
        self.msg("Herramientas:  T%02d %s  |  T%02d %s  |  T%02d %s" % (p["T1"], p["n1"], p["T2"], p["n2"], p["T3"], p["n3"]))
        self.msg(f"B = {p['B']:g} mm, C = {p['C']:g} mm (fijados por la fresa T)")
        for a in avi: self.msg("  ! " + a)
        txt = generar_macro(p)
        try:
            moves = interpretar_macro(txt)
            self.msg("\nVerificación de la ruta leída de la macro: " +
                     ("OK, coincide con la geometría esperada." if ruta_coincide(p, moves) else "ATENCIÓN: no coincide con la geometría esperada."))
        except Exception as e:
            self.msg(f"No se pudo interpretar la macro para las vistas: {e}")
            return
        fin_op = {op: max(i + 1 for i, m in enumerate(moves) if m[0] == op) for op in {m[0] for m in moves}}
        self.estado.update(p=p, moves=moves, txt=txt, obsoleta=False, fin_op=fin_op)
        self._llenar_resumen(p, moves)
        self._analizar(p, moves, txt)
        self.txt_macro.configure(state="normal"); self.txt_macro.delete("1.0", "end")
        for i, linea in enumerate(txt.splitlines(), 1):
            self.txt_macro.insert("end", f"{i:4d}  {linea}\n")
        self.txt_macro.configure(state="disabled")
        dibujos.dibujar_2d(self.fig_2d, p, moves); self.canvas_2d.draw_idle()
        self.pausar()
        self.vista3d.preparar(p, moves, fin_op)
        self.sc_paso.configure(to=len(moves))
        self._ir_a_paso(len(moves))
        for b in (self.btn_guardar_txt, self.btn_guardar_txt2):
            b.configure(state="normal")
        self._estado("✓ Macro generada y verificada. Revisa las pestañas 3, 4 y 5; si es lo que querías, pulsa «Guardar TXT».")
        self.msg("\nMacro generada (todavía NO guardada). Revisa las pestañas Vistas 2D, Vista 3D y Macro.")

    def _llenar_resumen(self, p, moves):
        for it in self.tabla.get_children():
            self.tabla.delete(it)
        res = resumen_proceso(moves)
        tc = tt = 0.0
        for op in (1, 2, 3):
            d = res.get(op)
            if not d: continue
            self.tabla.insert("", "end", values=(dibujos.NOMBRE_OP[op], f"T{p['T' + str(op)]:02d} · {p['n' + str(op)]}",
                                                 d["pasadas"], f"{d['corte']:.0f}", f"{d['min']:.1f}"))
            tc += d["corte"]; tt += d["min"]
        self.tabla.insert("", "end", values=("Total", "", "", f"{tc:.0f}", f"{tt:.1f}"))

    def guardar_txt(self):
        """Botón 2: pide dónde guardar y escribe el TXT de la macro ya verificada."""
        if self.estado["txt"] is None or self.estado["obsoleta"]:
            messagebox.showinfo("Guardar TXT", "Primero genera y verifica la macro.")
            return
        ruta = filedialog.asksaveasfilename(title="Guardar macro", defaultextension=".txt", initialfile=self.var_nombre.get() or "MacroRanurasT.txt",
                                            filetypes=[("Macro de código G", "*.txt"), ("Todos los archivos", "*.*")])
        if not ruta:
            return
        with open(ruta, "w", encoding="ascii", newline="\r\n") as f:        # ASCII y fin de línea de Windows (los controles Fanuc no aceptan acentos)
            f.write(self.estado["txt"])
        self._estado(f"✓ Guardado: {ruta}")
        self.msg(f"Archivo guardado: {ruta}")

    # ------------------------------------------------------------------
    # Vista 3D: paso, reproducción y cámara
    # ------------------------------------------------------------------
    def _etapa_sel(self):
        i = self.cmb_etapa.current()
        return OP_ETAPA[i][1] if 0 <= i < len(OP_ETAPA) else -1

    def _actualizar_3d(self):
        if not self.estado["moves"]:
            return
        try:
            esc = int(float(self.sp_esc.get()))
        except ValueError:
            esc = 2
        n = len(self.estado["moves"])
        self.vista3d.actualizar(self._paso, self._etapa_sel(), self.var_ruta.get(), max(1, min(6, esc)))
        self.lbl_paso.configure(text=f"Paso {self._paso} / {n}")
        self.canvas_3d.draw_idle()

    def _on_paso(self, valor):
        """El usuario movió el control deslizante."""
        if not self.estado["moves"]:
            return
        paso = int(round(float(valor)))
        if paso != self._paso:
            self._paso = paso
            self._actualizar_3d()

    def _ir_a_paso(self, paso):
        n = len(self.estado["moves"] or [])
        self._paso = max(0, min(int(paso), n))
        self.var_paso.set(self._paso)
        self._actualizar_3d()

    def reproducir(self):
        if not self.estado["moves"]:
            return
        if self._reproduciendo:
            self.pausar(); return
        if self._paso >= len(self.estado["moves"]):
            self._paso = 0
        self._reproduciendo = True
        self.btn_play.configure(text="Pausa")
        self._tick()

    def pausar(self):
        self._reproduciendo = False
        self.btn_play.configure(text="Reproducir")

    def _tick(self):
        if not self._reproduciendo:
            return
        salto = {"1x": 1, "2x": 2, "4x": 4, "8x": 8}.get(self.cmb_vel.get(), 2)
        n = len(self.estado["moves"])
        self._ir_a_paso(self._paso + salto)
        if self._paso >= n:
            self.pausar(); return
        self.root.after(60, self._tick)

    def _vista_camara(self, elev, azim):
        self.vista3d.vista(elev, azim)
        self.canvas_3d.draw_idle()

    # ------------------------------------------------------------------
    # Proyectos
    # ------------------------------------------------------------------
    def proyecto_a_dict(self):
        return {"nombre": self.var_proyecto.get(),
                "placa": {"L": self.wL.valor, "W": self.wW.valor, "T": self.wT.valor, "margen": self.wMar.valor, "piso_min": self.wPiso.valor},
                "ranura": {"A": self.wA.valor, "P": self.wP.valor, "H": self.wH.valor, "E": self.wE.valor, "N": self.wN.entero},
                "herramientas": {"op1": self.wEM.valor, "op2": self.wTS.valor, "op3": self.wCH.valor},
                "corte": {"material": self.wMat.valor, "rpm_maq": self.wRPMmaq.entero, "ap": self.wAp.valor,
                          "S1": self.wS1.entero, "F1": self.wF1.valor, "Fz1": self.wFz1.valor, "S2": self.wS2.entero, "F2": self.wF2.valor,
                          "S3": self.wS3.entero, "F3": self.wF3.valor, "Fz3": self.wFz3.valor},
                "patrones": {"pat1": self.wPat1.valor, "pat2": self.wPat2.valor, "pat3": self.wPat3.valor,
                             "sentido": self.wSentido.valor, "orden1": self.wOrden1.valor},
                "montaje": {"portaherramientas": self.wHold.valor, "vol1": self.wVol1.valor, "vol2": self.wVol2.valor, "vol3": self.wVol3.valor,
                            "vol_auto": self._vol_auto, "mordazas": bool(self.var_mord.get()), "mordaza_ancho": self.wMordAncho.valor,
                            "mordaza_sobresale": self.wMordSobre.valor},
                "maquina": {"recorrido_x": self.wRecX.valor, "recorrido_y": self.wRecY.valor, "recorrido_z": self.wRecZ.valor,
                            "rapido_mm_min": self.wRapido.valor, "cambio_herramienta_s": self.wCambio.valor, "tarifa_hora": self.wTarifa.valor}}

    def aplicar_proyecto(self, d):
        """Rellena el formulario con un proyecto. Devuelve la lista de avisos (datos faltantes, inválidos o ajustados)."""
        msgs = []
        g = lambda sec, k: d.get(sec, {}).get(k)
        def campo(w, sec, k, et):
            v = g(sec, k)
            if v is None:
                msgs.append(f"Falta «{et}»: se mantiene el valor actual."); return
            try:
                w.poner(v)
                if abs(w.valor - float(v)) > 1e-9:
                    msgs.append(f"{et}: {v:g} estaba fuera de rango, se ajustó a {w.valor:g}.")
            except (TypeError, ValueError):
                msgs.append(f"{et}: el valor «{v}» no es válido; se mantiene {w.valor:g}.")
        def lista(w, sec, k, et):
            v = g(sec, k)
            if v is None:
                msgs.append(f"Falta «{et}»: se mantiene la actual.")
            elif not w.poner(v):
                msgs.append(f"{et}: «{v}» no es una opción válida; se mantiene «{w.valor}».")
        self._silencio = True
        try:
            for w, k, et in ((self.wL, "L", "Longitud X"), (self.wW, "W", "Ancho Y"), (self.wMar, "margen", "Margen al borde"),
                             (self.wPiso, "piso_min", "Material bajo ranura")):
                campo(w, "placa", k, et)
            lista(self.wT, "placa", "T", "Espesor")
            lista(self.wA, "ranura", "A", "Ancho A")
            self._on_A()                                                     # A fija las listas de P, H, E y herramientas
            lista(self.wP, "ranura", "P", "Paso P")
            for w, k, et in ((self.wH, "H", "Profundidad H"), (self.wE, "E", "Chaflán E"), (self.wN, "N", "Número de ranuras")):
                campo(w, "ranura", k, et)
            self._on_H_E()
            for w, k, et in ((self.wPat1, "pat1", "Patrón Op1"), (self.wPat2, "pat2", "Patrón Op2"), (self.wPat3, "pat3", "Patrón Op3"),
                             (self.wSentido, "sentido", "Sentido"), (self.wOrden1, "orden1", "Orden Op1")):
                lista(w, "patrones", k, et)
            lista(self.wMat, "corte", "material", "Material")
            campo(self.wRPMmaq, "corte", "rpm_maq", "RPM de la máquina")
            campo(self.wAp, "corte", "ap", "Pasada en Z")
            for w, k, et in ((self.wEM, "op1", "Fresa de punta"), (self.wTS, "op2", "Fresa T"), (self.wCH, "op3", "Fresa de chaflán")):
                lista(w, "herramientas", k, et)
            self._aplicar_condiciones(reset=True)
            for op, (ks, kf) in {1: ("S1", "F1"), 2: ("S2", "F2"), 3: ("S3", "F3")}.items():
                wS, wF, _l = self._w_corte[op]
                campo(wS, "corte", ks, f"RPM Op{op}")
                self._on_rpm(op)(wS)                                         # reescala el avance según el rango de las RPM
                campo(wF, "corte", kf, f"Avance Op{op}")
                self._on_avance(op)(wF)
            campo(self.wFz1, "corte", "Fz1", "Penetración Op1"); campo(self.wFz3, "corte", "Fz3", "Penetración Op3")
            # Montaje y máquina (los proyectos anteriores a la fase 2 no los traen: se mantienen los valores actuales)
            if "montaje" in d:
                lista(self.wHold, "montaje", "portaherramientas", "Portaherramientas")
                self._vol_auto = bool(g("montaje", "vol_auto"))
                for w, k, et in ((self.wVol1, "vol1", "Voladizo Op1"), (self.wVol2, "vol2", "Voladizo Op2"), (self.wVol3, "vol3", "Voladizo Op3"),
                                 (self.wMordAncho, "mordaza_ancho", "Espesor de mordaza"), (self.wMordSobre, "mordaza_sobresale", "Sobresale de la mordaza")):
                    campo(w, "montaje", k, et)
                self.var_mord.set(bool(g("montaje", "mordazas")))
            if "maquina" in d:
                for w, k, et in ((self.wRecX, "recorrido_x", "Recorrido X"), (self.wRecY, "recorrido_y", "Recorrido Y"), (self.wRecZ, "recorrido_z", "Recorrido Z"),
                                 (self.wRapido, "rapido_mm_min", "Rápido"), (self.wCambio, "cambio_herramienta_s", "Cambio de herramienta"), (self.wTarifa, "tarifa_hora", "Tarifa")):
                    campo(w, "maquina", k, et)
            self.var_proyecto.set(d.get("nombre", self.var_proyecto.get()))
        finally:
            self._silencio = False
        self._actualizar_info(); self._redibujar_guia()
        if self.estado["txt"] is not None:
            self.estado["obsoleta"] = True
            for b in (self.btn_guardar_txt, self.btn_guardar_txt2):
                b.configure(state="disabled")
            self._estado("⚠ Se cargó un proyecto: vuelve a pulsar «Generar y verificar macro».")
        return msgs

    def guardar_proyecto(self):
        ruta = filedialog.asksaveasfilename(title="Guardar proyecto", defaultextension=".json", initialfile=(self.var_proyecto.get() or "ProyectoRanuras") + ".json",
                                            filetypes=[("Proyecto", "*.json"), ("Todos los archivos", "*.*")])
        if not ruta:
            return
        proyecto.guardar_json(ruta, self.proyecto_a_dict())
        self.msg(f"Proyecto guardado: {ruta}")

    def abrir_proyecto(self):
        ruta = filedialog.askopenfilename(title="Abrir proyecto", filetypes=[("Proyecto", "*.json"), ("Todos los archivos", "*.*")])
        if not ruta:
            return
        self.msg_limpiar()
        try:
            d, avisos = proyecto.cargar_json(ruta)
        except ValueError as e:
            self.msg(f"No se pudo abrir el proyecto: {e}"); return
        avisos += self.aplicar_proyecto(d)
        self.msg("Proyecto cargado. Pulsa «1. Generar y verificar macro» para ver el resultado.")
        for a in avisos: self.msg("  ! " + a)

    # ------------------------------------------------------------------
    # Tablas de datos
    # ------------------------------------------------------------------
    def abrir_carpeta_datos(self):
        carpeta = datos.carpeta_datos()
        try:
            if sys.platform.startswith("win"):
                os.startfile(carpeta)                                        # abre el Explorador de archivos
            else:
                subprocess.Popen(["xdg-open", carpeta])
        except Exception as e:
            messagebox.showinfo("Carpeta de datos", f"La carpeta de datos está en:\n{carpeta}\n\n({e})")

    def recargar_tablas(self):
        """Vuelve a leer los CSV (después de editarlos) y actualiza las listas."""
        try:
            datos.recargar()
        except datos.ErrorDatos as e:
            messagebox.showerror("Error en las tablas de datos", str(e) + "\n\nSe mantienen las tablas anteriores.")
            return
        self._cargar_listas_base()
        self._on_A()
        self._aplicar_condiciones(reset=True)
        self._recargar_montaje()
        self._invalidar()
        self.msg("Tablas recargadas (herramientas, materiales, portaherramientas y máquina).")
