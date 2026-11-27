"""Pestañas de la fase 2 y 3 de la ventana: montaje y sujeción, simulación del arranque, verificación y depurador de la macro,
tiempos y hoja de proceso (PDF). Se mezcla con la clase App (ver app.py)."""
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from .. import datos, montaje, simulacion, verificador, proceso
from ..config import DEFECTOS
from ..interprete import ejecutar_macro
from . import dibujos
from .app_widgets import Lista, Campo, caja

D = DEFECTOS


class MixinProceso:
    # ------------------------------------------------------------------
    # Montaje y sujeción (columna 4 de la pestaña Parámetros)
    # ------------------------------------------------------------------
    def _construir_montaje(self, c4):
        b = caja(c4, "Montaje (solo simulación y colisiones)")
        self.wHold = Lista(b, "Portaherramientas", 0, self._cambio_montaje, 30)
        self.wHold.opciones([(n, n) for n in montaje.nombres_portaherramientas()])
        self.wVol1 = Campo(b, "Voladizo Op1 (mm)", 1, 32, 5, 400, 1, 0, self._on_vol_manual)
        self.wVol2 = Campo(b, "Voladizo Op2 (mm)", 2, 32, 5, 400, 1, 0, self._on_vol_manual)
        self.wVol3 = Campo(b, "Voladizo Op3 (mm)", 3, 32, 5, 400, 1, 0, self._on_vol_manual)
        ttk.Label(b, text="Voladizo = largo desde la punta hasta el portaherramientas (se sugiere H + 10).", wraplength=300, justify="left").grid(row=4, column=0, columnspan=2, sticky="w", padx=4)
        self.var_mord = tk.BooleanVar(value=D["usar_mordazas"])
        ttk.Checkbutton(b, text="Revisar mordazas del tornillo (a los lados Y)", variable=self.var_mord, command=self._cambio_montaje).grid(row=5, column=0, columnspan=2, sticky="w", padx=4)
        self.wMordAncho = Campo(b, "Espesor de la mordaza (mm)", 6, D["mordaza_ancho"], 5, 100, 1, 0, self._cambio_montaje)
        self.wMordSobre = Campo(b, "Placa sobresale de la mordaza (mm)", 7, D["mordaza_sobresale"], 0, 100, 1, 0, self._cambio_montaje)
        b = caja(c4, "Máquina (tabla datos/maquina.csv)")
        m = datos.MAQUINA
        self.wRecX = Campo(b, "Recorrido X (mm)", 0, m["recorrido_x"], 50, 10000, 10, 0, self._cambio_montaje)
        self.wRecY = Campo(b, "Recorrido Y (mm)", 1, m["recorrido_y"], 50, 10000, 10, 0, self._cambio_montaje)
        self.wRecZ = Campo(b, "Recorrido Z (mm)", 2, m["recorrido_z"], 50, 10000, 10, 0, self._cambio_montaje)
        self.wRapido = Campo(b, "Rápido (mm/min)", 3, m["rapido_mm_min"], 100, 100000, 100, 0, self._cambio_montaje)
        self.wCambio = Campo(b, "Cambio de herramienta (s)", 4, m["cambio_herramienta_s"], 0, 300, 1, 0, self._cambio_montaje)
        self.wTarifa = Campo(b, "Tarifa de máquina por hora", 5, m["tarifa_hora"], 0, 100000, 1, 2, self._cambio_montaje)
        self._vol_auto = True

    def _recargar_montaje(self):
        """Actualiza la lista de portaherramientas y los datos de la máquina después de recargar las tablas."""
        self.wHold.opciones([(n, n) for n in montaje.nombres_portaherramientas()])
        m = datos.MAQUINA
        for w, k in ((self.wRecX, "recorrido_x"), (self.wRecY, "recorrido_y"), (self.wRecZ, "recorrido_z"), (self.wRapido, "rapido_mm_min"),
                     (self.wCambio, "cambio_herramienta_s"), (self.wTarifa, "tarifa_hora")):
            w.poner(m[k])

    def _on_vol_manual(self, *_):
        self._vol_auto = False
        self._cambio_montaje()

    def _actualizar_voladizo_auto(self):
        """Mientras el usuario no edite los voladizos, siguen a H (H + margen)."""
        if getattr(self, "_vol_auto", True):
            v = montaje.voladizo_sugerido(self.wH.valor)
            for w in (self.wVol1, self.wVol2, self.wVol3):
                w.poner(v)

    def _cambio_montaje(self, *_):
        self._invalidar()

    def _ctx(self):
        maq = dict(recorrido_x=self.wRecX.valor, recorrido_y=self.wRecY.valor, recorrido_z=self.wRecZ.valor, rapido_mm_min=self.wRapido.valor,
                   cambio_herramienta_s=self.wCambio.valor, tarifa_hora=self.wTarifa.valor)
        return montaje.contexto(self.wHold.valor, {1: self.wVol1.valor, 2: self.wVol2.valor, 3: self.wVol3.valor},
                                self.var_mord.get(), self.wMordAncho.valor, self.wMordSobre.valor, maq)

    # ------------------------------------------------------------------
    # Pestaña 6: simulación del arranque de material
    # ------------------------------------------------------------------
    def _construir_sim(self):
        top = ttk.Frame(self.tab_sim); top.pack(fill="x", padx=6, pady=4)
        ttk.Button(top, text="Inicio", width=7, command=lambda: self._sim_ir(0)).pack(side="left", padx=1)
        self.btn_play_sim = ttk.Button(top, text="Reproducir", width=12, command=self.sim_reproducir); self.btn_play_sim.pack(side="left", padx=1)
        ttk.Button(top, text="Fin", width=5, command=lambda: self._sim_ir(10 ** 9)).pack(side="left", padx=1)
        self.var_sim = tk.DoubleVar(value=0)
        self.sc_sim = ttk.Scale(top, from_=0, to=1, orient="horizontal", variable=self.var_sim, command=self._on_sim, length=420)
        self.sc_sim.pack(side="left", padx=8)
        self.lbl_sim = ttk.Label(top, text="Pasada 0 / 0", width=18); self.lbl_sim.pack(side="left")
        ttk.Label(top, text="Velocidad:").pack(side="left", padx=(10, 2))
        self.cmb_vel_sim = ttk.Combobox(top, values=["1x", "2x", "4x", "8x"], width=4, state="readonly"); self.cmb_vel_sim.set("2x"); self.cmb_vel_sim.pack(side="left")
        fila = ttk.Frame(self.tab_sim); fila.pack(fill="x", padx=6)
        self.var_s_obj = tk.BooleanVar(value=True); self.var_s_al = tk.BooleanVar(value=True); self.var_s_zoom = tk.BooleanVar(value=True)
        for texto, var in (("Mostrar geometría objetivo (línea discontinua)", self.var_s_obj), ("Mostrar sobrecorte y material sin arrancar", self.var_s_al),
                           ("Acercar a las ranuras", self.var_s_zoom)):
            ttk.Checkbutton(fila, text=texto, variable=var, command=self._dibujar_sim).pack(side="left", padx=6)
        self.fig_sim = Figure(figsize=(14, 6))
        self.canvas_sim = FigureCanvasTkAgg(self.fig_sim, master=self.tab_sim)
        self.canvas_sim.get_tk_widget().pack(fill="both", expand=True)
        self.fig_sim.text(0.5, 0.5, "Genera la macro (pestaña 1) para ver la simulación del arranque de material.", ha="center")
        self._sim_k = 0
        self._sim_play = False

    def _dibujar_sim(self):
        if self.sim is None:
            return
        n = len(self.sim.pasadas)
        dibujos.dibujar_simulacion(self.fig_sim, self.sim, self._sim_k, self.var_s_obj.get(), self.var_s_al.get(), self.var_s_zoom.get())
        self.lbl_sim.configure(text=f"Pasada {self._sim_k} / {n}")
        self.canvas_sim.draw_idle()

    def _on_sim(self, valor):
        if self.sim is None:
            return
        k = int(round(float(valor)))
        if k != self._sim_k:
            self._sim_k = k
            self._dibujar_sim()

    def _sim_ir(self, k):
        if self.sim is None:
            return
        self._sim_k = max(0, min(int(k), len(self.sim.pasadas)))
        self.var_sim.set(self._sim_k)
        self._dibujar_sim()

    def sim_reproducir(self):
        if self.sim is None:
            return
        if self._sim_play:
            self.sim_pausar(); return
        if self._sim_k >= len(self.sim.pasadas):
            self._sim_k = 0
        self._sim_play = True
        self.btn_play_sim.configure(text="Pausa")
        self._tick_sim()

    def sim_pausar(self):
        self._sim_play = False
        self.btn_play_sim.configure(text="Reproducir")

    def _tick_sim(self):
        if not self._sim_play:
            return
        salto = {"1x": 1, "2x": 2, "4x": 4, "8x": 8}.get(self.cmb_vel_sim.get(), 2)
        self._sim_ir(self._sim_k + salto)
        if self._sim_k >= len(self.sim.pasadas):
            self.sim_pausar(); return
        self.root.after(120, self._tick_sim)

    # ------------------------------------------------------------------
    # Pestaña 7: verificación y depurador
    # ------------------------------------------------------------------
    def _construir_ver(self):
        top = ttk.LabelFrame(self.tab_ver, text="Revisión del texto de la macro")
        top.pack(fill="x", padx=8, pady=6)
        cols = ("nivel", "linea", "texto")
        self.tv_issues = ttk.Treeview(top, columns=cols, show="headings", height=6)
        for c, t, w in (("nivel", "Nivel", 80), ("linea", "Línea", 70), ("texto", "Descripción", 1000)):
            self.tv_issues.heading(c, text=t); self.tv_issues.column(c, width=w, anchor="w")
        self.tv_issues.tag_configure("error", foreground="#b00020"); self.tv_issues.tag_configure("aviso", foreground="#b36b00")
        self.tv_issues.tag_configure("info", foreground="#1b7f3b")
        self.tv_issues.pack(fill="x", padx=6, pady=4)
        fila = ttk.Frame(top); fila.pack(fill="x", padx=6, pady=2)
        ttk.Button(fila, text="Abrir otro TXT para revisarlo...", command=self.abrir_txt_externo).pack(side="left")
        self.lbl_origen = ttk.Label(fila, text="Macro mostrada: la generada por el programa."); self.lbl_origen.pack(side="left", padx=10)
        dep = ttk.LabelFrame(self.tab_ver, text="Depurador paso a paso (cada paso ejecuta un bloque de la macro)")
        dep.pack(fill="both", expand=True, padx=8, pady=6)
        ctl = ttk.Frame(dep); ctl.pack(fill="x", padx=6, pady=4)
        ttk.Button(ctl, text="Inicio", width=7, command=lambda: self._dep_ir(0)).pack(side="left", padx=1)
        ttk.Button(ctl, text="< Atrás", width=8, command=lambda: self._dep_ir(self._dep_i - 1)).pack(side="left", padx=1)
        ttk.Button(ctl, text="Siguiente >", width=10, command=lambda: self._dep_ir(self._dep_i + 1)).pack(side="left", padx=1)
        ttk.Button(ctl, text="Fin", width=5, command=lambda: self._dep_ir(10 ** 9)).pack(side="left", padx=1)
        self.var_dep = tk.DoubleVar(value=0)
        self.sc_dep = ttk.Scale(ctl, from_=0, to=1, orient="horizontal", variable=self.var_dep, command=self._on_dep, length=420)
        self.sc_dep.pack(side="left", padx=8)
        self.lbl_dep = ttk.Label(ctl, text="Paso 0 / 0", width=18); self.lbl_dep.pack(side="left")
        self.var_sync3d = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctl, text="Mostrar este punto en la vista 3D", variable=self.var_sync3d).pack(side="left", padx=10)
        self.lbl_dep_info = ttk.Label(dep, text="", wraplength=1200, justify="left"); self.lbl_dep_info.pack(fill="x", padx=8)
        cuerpo = ttk.Frame(dep); cuerpo.pack(fill="both", expand=True, padx=6, pady=4)
        izq = ttk.Frame(cuerpo); izq.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(izq, orient="vertical")
        self.txt_dep = tk.Text(izq, wrap="none", font=("Consolas", 10), yscrollcommand=sb.set, height=16, state="disabled")
        sb.configure(command=self.txt_dep.yview); sb.pack(side="right", fill="y"); self.txt_dep.pack(side="left", fill="both", expand=True)
        self.txt_dep.tag_configure("act", background="#ffe58a")
        der = ttk.Frame(cuerpo); der.pack(side="left", fill="y", padx=(8, 0))
        ttk.Label(der, text="Variables de macro").pack(anchor="w")
        self.tv_vars = ttk.Treeview(der, columns=("var", "valor"), show="headings", height=16)
        self.tv_vars.heading("var", text="Variable"); self.tv_vars.heading("valor", text="Valor")
        self.tv_vars.column("var", width=80, anchor="w"); self.tv_vars.column("valor", width=130, anchor="w")
        self.tv_vars.tag_configure("cambio", background="#ffe58a")
        self.tv_vars.pack(fill="y")
        self._traza, self._dep_vars, self._dep_i = [], [], 0

    def _cargar_depurador(self, txt, origen):
        """Prepara el depurador y la revisión con el texto `txt` (la macro generada o un TXT externo)."""
        self.lbl_origen.configure(text=origen)
        maq = self._ctx()["maquina"]
        for it in self.tv_issues.get_children():
            self.tv_issues.delete(it)
        for r in verificador.verificar_macro(txt, maq):
            self.tv_issues.insert("", "end", values=({"error": "ERROR", "aviso": "AVISO", "info": "OK"}[r["nivel"]], r["linea"] or "-", r["texto"]), tags=(r["nivel"],))
        try:
            _m, self._traza = ejecutar_macro(txt, traza=True)
        except Exception as e:
            self._traza = []
            self.lbl_dep_info.configure(text=f"No se pudo ejecutar la macro paso a paso: {e}")
        self._dep_vars, acum = [], {}
        for t in self._traza:
            acum = dict(acum); acum.update(t["cambios"]); self._dep_vars.append(acum)
        self.txt_dep.configure(state="normal"); self.txt_dep.delete("1.0", "end")
        for i, l in enumerate(txt.splitlines(), 1):
            self.txt_dep.insert("end", f"{i:4d}  {l}\n")
        self.txt_dep.configure(state="disabled")
        self.sc_dep.configure(to=max(1, len(self._traza) - 1))
        self._dep_ir(0)

    def _on_dep(self, valor):
        i = int(round(float(valor)))
        if i != self._dep_i:
            self._dep_ir(i)

    def _dep_ir(self, i):
        if not self._traza:
            return
        i = max(0, min(int(i), len(self._traza) - 1))
        self._dep_i = i
        self.var_dep.set(i)
        t = self._traza[i]
        self.lbl_dep.configure(text=f"Paso {i + 1} / {len(self._traza)}")
        self.lbl_dep_info.configure(text=f"Línea {t['linea']}: {t['texto'].strip()}   →   {t['nota'] or 'sin movimiento'}   |   "
                                         f"posición X{t['pos'][0]:.2f} Y{t['pos'][1]:.2f} Z{t['pos'][2]:.2f}   |   modo G{t['g']}   |   Op{t['op']}")
        self.txt_dep.tag_remove("act", "1.0", "end")
        self.txt_dep.tag_add("act", f"{t['linea']}.0", f"{t['linea']}.end")
        self.txt_dep.see(f"{t['linea']}.0")
        for it in self.tv_vars.get_children():
            self.tv_vars.delete(it)
        for v, val in sorted(self._dep_vars[i].items()):
            self.tv_vars.insert("", "end", values=(f"#{v}", f"{val:g}"), tags=("cambio",) if v in t["cambios"] else ())
        if self.var_sync3d.get() and self.estado["moves"] and self._traza is self._traza_generada:
            self._ir_a_paso(t["mov"] + 1)

    def abrir_txt_externo(self):
        ruta = filedialog.askopenfilename(title="Abrir macro (TXT)", filetypes=[("Macro de código G", "*.txt"), ("Todos los archivos", "*.*")])
        if not ruta:
            return
        try:
            try:
                txt = open(ruta, encoding="utf-8").read()
            except UnicodeDecodeError:
                txt = open(ruta, encoding="cp1252").read()
        except Exception as e:
            messagebox.showerror("Abrir macro", str(e)); return
        self._cargar_depurador(txt, f"Macro mostrada: {os.path.basename(ruta)} (externa; la vista 3D no se modifica).")

    # ------------------------------------------------------------------
    # Pestaña 8: proceso (tiempos, alertas y PDF)
    # ------------------------------------------------------------------
    def _construir_proc(self):
        top = ttk.Frame(self.tab_proc); top.pack(fill="x", padx=8, pady=6)
        ttk.Button(top, text="Exportar hoja de proceso (PDF)...", command=self.exportar_pdf).pack(side="left")
        ttk.Label(top, text="Incluye pieza, herramientas y condiciones, procedimiento, alertas, gráficos y el texto de la macro.").pack(side="left", padx=10)
        tb = ttk.LabelFrame(self.tab_proc, text="Tiempo del ciclo (estimado)"); tb.pack(fill="x", padx=8, pady=6)
        cols = ("op", "corte", "rapido", "total")
        self.tv_tiempos = ttk.Treeview(tb, columns=cols, show="headings", height=6)
        for c, t, w in (("op", "Operación", 220), ("corte", "Corte (min)", 140), ("rapido", "Rápidos (min)", 140), ("total", "Total (min)", 140)):
            self.tv_tiempos.heading(c, text=t); self.tv_tiempos.column(c, width=w, anchor="w")
        self.tv_tiempos.pack(fill="x", padx=6, pady=4)
        self.lbl_tiempo_tot = ttk.Label(tb, text=""); self.lbl_tiempo_tot.pack(anchor="w", padx=8, pady=2)
        al = ttk.LabelFrame(self.tab_proc, text="Alertas de la simulación y colisiones"); al.pack(fill="both", expand=True, padx=8, pady=6)
        self.txt_alertas = tk.Text(al, height=12, wrap="word", state="disabled")
        self.txt_alertas.tag_configure("error", foreground="#b00020"); self.txt_alertas.tag_configure("aviso", foreground="#b36b00")
        self.txt_alertas.tag_configure("info", foreground="#1b7f3b")
        self.txt_alertas.pack(fill="both", expand=True, padx=6, pady=4)

    def _llenar_proceso(self):
        for it in self.tv_tiempos.get_children():
            self.tv_tiempos.delete(it)
        t = self.tiempo
        for op, d in sorted(t["ops"].items()):
            self.tv_tiempos.insert("", "end", values=(dibujos.NOMBRE_OP[op], f"{d['corte']:.1f}", f"{d['rapido']:.1f}", f"{d['corte'] + d['rapido']:.1f}"))
        self.tv_tiempos.insert("", "end", values=("Cambios de herramienta", "", "", f"{t['cambios']:.1f}"))
        self.tv_tiempos.insert("", "end", values=("TOTAL", "", "", f"{t['total']:.1f}"))
        self.lbl_tiempo_tot.configure(text=f"Tiempo total estimado: {t['total']:.1f} min" + (f" · costo de máquina: {t['costo']:.2f}" if t["costo"] is not None else ""))
        self.txt_alertas.configure(state="normal"); self.txt_alertas.delete("1.0", "end")
        for a in self.sim.alertas:
            self.txt_alertas.insert("end", {"error": "[ERROR] ", "aviso": "[AVISO] ", "info": "[OK] "}[a["nivel"]] + a["texto"] + "\n", a["nivel"])
        self.txt_alertas.configure(state="disabled")

    def exportar_pdf(self):
        if self.estado["txt"] is None or self.estado["obsoleta"]:
            messagebox.showinfo("Hoja de proceso", "Primero genera y verifica la macro."); return
        ruta = filedialog.asksaveasfilename(title="Guardar hoja de proceso", defaultextension=".pdf", initialfile="HojaDeProceso.pdf",
                                            filetypes=[("PDF", "*.pdf"), ("Todos los archivos", "*.*")])
        if not ruta:
            return
        p, moves, txt = self.estado["p"], self.estado["moves"], self.estado["txt"]
        figs = proceso.figuras_hoja(p, moves, txt, self.sim, self.tiempo, self.estado["ctx"], self.issues, dibujos)
        with open(ruta, "wb") as f:
            f.write(proceso.exportar_pdf(figs))
        self.msg(f"Hoja de proceso guardada: {ruta}")
        self._estado(f"✓ Hoja de proceso guardada: {ruta}")

    # ------------------------------------------------------------------
    # Análisis completo después de generar la macro
    # ------------------------------------------------------------------
    def _analizar(self, p, moves, txt):
        """Simulación del arranque, revisión de la macro, depurador y tiempos. Se llama desde generar()."""
        ctx = self._ctx()
        self.estado["ctx"] = ctx
        self.sim = simulacion.simular_arranque(p, moves, ctx)
        self.issues = verificador.verificar_macro(txt, ctx["maquina"])
        self.tiempo = proceso.tiempos(moves, ctx["maquina"])
        self._cargar_depurador(txt, "Macro mostrada: la generada por el programa.")
        self._traza_generada = self._traza
        self.sc_sim.configure(to=max(1, len(self.sim.pasadas)))
        self._sim_play = False
        self._sim_ir(len(self.sim.pasadas))
        self._llenar_proceso()
        errores = [a for a in self.sim.alertas if a["nivel"] == "error"]
        avisos = [a for a in self.sim.alertas if a["nivel"] == "aviso"]
        self.msg(f"\nSimulación del arranque: {len(errores)} error(es) y {len(avisos)} aviso(s) (ver pestañas 6 y 8).")
        for a in errores + avisos:
            self.msg("  ! " + a["texto"])
        malos = [r for r in self.issues if r["nivel"] == "error"]
        if malos:
            self.msg(f"Revisión del texto de la macro: {len(malos)} error(es) (ver pestaña 7).")
        self.msg(f"Tiempo total estimado del ciclo: {self.tiempo['total']:.1f} min.")
