"""Generador de la macro FANUC Macro B (texto del programa)."""


# ============================================================
# GENERADOR DE LA MACRO (FANUC Macro B) - PARTE 1: encabezado, variables y cálculos
# ============================================================
# La macro se arma como una lista de líneas de texto. Cada función de esta y la siguiente celda
# devuelve un bloque; generar_macro() los une. Para cambiar el texto de la macro, edita el bloque correspondiente.
# Reglas de formato Fanuc: los comentarios van entre paréntesis SIN paréntesis anidados, en MAYÚSCULAS y sin acentos.

def _f(x):
    """Número con punto decimal para Fanuc: 300 -> '300.', 16.5 -> '16.5'."""
    t = f"{x:.4f}".rstrip("0")
    return t if "." in t else t + "."

def _bloque_encabezado(p):
    """Inicio del programa (%) y comentarios con el origen y las herramientas usadas."""
    v = ["%",
         "(MACRO RANURAS EN T - ISO 299)",
         "(ORIGEN X0 Y0 = CENTRO DE LA PLACA, Z0 = CARA SUPERIOR)",
         "(RANURAS PASANTES A LO LARGO DE X, PATRON ZIG-ZAG)"]
    for k, desc in (("n1", "FRESA DE PUNTA"), ("n2", "FRESA T"), ("n3", "FRESA DE CHAFLAN")):
        if p.get(k):                                   # n1, n2, n3 = Libref de cada herramienta
            v.append(f"(OP{k[1]} {desc} {p[k]} T{p['T' + k[1]]})")   # Libref y número de herramienta
    return v

def _bloque_variables(p):
    """Variables #501-#524: son los datos que el control lee (se pueden editar en el TXT sin regenerar).
    Cada fila: (número de variable, valor, descripción, ¿es entero?)"""
    datos = [
        (501, p["L"],   "LONGITUD PLACA EJE X EN mm", 0),
        (502, p["W"],   "ANCHO PLACA EJE Y EN mm", 0),
        (503, p["T"],   "ESPESOR PLACA EN mm", 0),
        (504, p["A"],   "ANCHO RANURA A EN mm", 0),
        (505, p["B"],   "ANCHO ENSANCHE B EN mm", 0),
        (506, p["C"],   "ALTURA ENSANCHE C EN mm", 0),
        (507, p["H"],   "PROFUNDIDAD TOTAL RANURA H EN mm", 0),
        (508, p["P"],   "PASO ENTRE RANURAS P EN mm", 0),
        (509, p["N"],   "NUMERO DE RANURAS", 1),
        (510, p["D1"],  "OP1 DIAMETRO FRESA DE PUNTA EN mm", 0),
        (511, p["ap"],  "OP1 PROFUNDIDAD DE PASADA EN mm", 0),
        (512, p["S1"],  "OP1 RPM", 1),
        (513, p["F1"],  "OP1 AVANCE DE CORTE EN mm/min", 0),
        (514, p["Fz1"], "OP1 AVANCE DE PENETRACION EN mm/min", 0),
        (515, p["B"],   "OP2 DIAMETRO FRESA T IGUAL A B EN mm", 0),
        (516, p["t2"],  "OP2 ESPESOR FRESA T EN mm", 0),
        (517, p["S2"],  "OP2 RPM", 1),
        (518, p["F2"],  "OP2 AVANCE DE CORTE EN mm/min", 0),
        (519, p["E"],   "OP3 CHAFLAN E A 45 GRADOS EN mm", 0),
        (520, p["D3"],  "OP3 DIAMETRO MAXIMO FRESA DE CHAFLAN EN mm", 0),
        (521, p["dt3"], "OP3 DIAMETRO DE PUNTA FRESA DE CHAFLAN EN mm", 0),
        (522, p["S3"],  "OP3 RPM", 1),
        (523, p["F3"],  "OP3 AVANCE DE CORTE EN mm/min", 0),
        (524, p["Fz3"], "OP3 AVANCE DE PENETRACION EN mm/min", 0),
    ]
    v = ["(Definicion de variables)"]
    for n, val, desc, entero in datos:
        v.append(f"(#{n}={desc})")
        v.append(f"#{n}={int(round(val))}" if entero else f"#{n}={_f(val)}")
    return v

def _bloque_calculos():
    """Cálculos previos que hace el control con las variables."""
    return ["(Operaciones matematicas)",
            "#100=[#501/2]+[#510/2]+5",     # X de entrada/salida de la fresa de punta: fuera de la placa (+5 mm de holgura)
            "#101=[#501/2]+[#515/2]+5",     # idem para la fresa T
            "#110=[1-#509]*#508/2",         # Y de la primera ranura (las N ranuras quedan simétricas respecto a Y0)
            "#170=[#501/2]+[#520/2]+5"]     # idem para la fresa de chaflán

def _bloque_inicio_maquina():
    """Estado inicial del control: cancela ciclos/compensaciones, plano XY, coordenadas absolutas y G54.
    Las líneas que empiezan con / son de salto opcional (como en tu macro de planeado)."""
    return ["(Cabecera)",
            "G80G40G94G17",
            "/G91G28Z0",
            "/G28X0Y0",
            "G90G54"]

# ============================================================
# GENERADOR DE LA MACRO - PARTE 2: las tres operaciones y el cierre
# ============================================================
# PATRONES DE CORTE (se eligen en el formulario y llegan aquí en el diccionario p):
#   pat1, pat2, pat3 : "zigzag"  = el sentido de corte se invierte en cada pasada (sin retornos en vacío)
#                      "uni"     = siempre el mismo sentido: al terminar cada pasada se sube en el aire y se vuelve
#   sentido          : "concordancia" u "oposicion" en las pasadas que cortan UNA sola pared (chaflán y fresa de punta
#                      menor que A). Con husillo a la derecha (M3) hay concordancia si la pared queda a la izquierda
#                      del sentido de avance. En el ranurado a todo el ancho no hay diferencia.
#   orden1           : "ranura" = cada ranura completa antes de pasar a la siguiente; "nivel" = nivel por nivel en todas.
# Las variables de la macro: #130 sentido de la pasada (+1 empieza en +X, -1 en -X), #132 signo del desfase radial.
# Las etiquetas N10..N240 de los saltos GOTO deben ser únicas en todo el programa.

def _s0(p):
    """Valor inicial de #130 (de qué lado de la placa empieza la primera pasada)."""
    return -1 if p.get("sentido", "oposicion") == "concordancia" else 1

def _bloque_op1(p):
    """OPERACIÓN 1: ranura recta (ancho A, profundidad H) con fresa de punta, en pasadas de igual profundidad."""
    zig = p.get("pat1", "zigzag") == "zigzag"
    por_nivel = p.get("orden1", "ranura") == "nivel"
    v = [
        "(OPERACION 1 - RANURA RECTA CON FRESA DE PUNTA)",
        f"M6T{int(p['T1']):02d}",                  # cambio de herramienta (número T de la biblioteca)
        "G0X0.Y0.",
        f"G43H{int(p['H1']):02d}Z20.M3S#512",      # offset de longitud H (= T), sube a Z20 y arranca el husillo
        "M8",                                      # refrigerante
        "#120=FUP[#507/#511]",                     # número de pasadas en Z (redondeado hacia arriba)
        "#121=#507/#120",                          # profundidad real de cada pasada (iguales)
        "#122=0",                                  # desfase radial (0 = una sola pasada por nivel)
        "#123=1",                                  # número de pasadas radiales por nivel
        "IF[[#504-#510]LT.1]GOTO10",               # si la fresa tiene casi el ancho A, basta una pasada
        "#122=[#504-#510]/2",                      # si es menor que A: dos pasadas desplazadas +/- este valor
        "#123=2",
        f"N10#130={_s0(p)}",                       # sentido inicial (depende de concordancia/oposición)
        "#132=1",                                  # signo del desfase radial
    ]
    # --- Bucles: ranuras / niveles en Z / pasadas radiales (el orden de anidación depende de orden1)
    if por_nivel:
        v += ["#141=0", "N30#141=#141+1", "#142=#141*#121",              # nivel actual y su profundidad
              "#131=0", "N20#140=#110+#131*#508",                        # ranura actual (Y de su eje)
              "#143=0", "N40#143=#143+1"]                                # pasada radial actual
    else:
        v += ["#131=0", "N20#140=#110+#131*#508",                        # ranura actual (Y de su eje)
              "#141=0", "N30#141=#141+1", "#142=#141*#121",              # nivel actual y su profundidad
              "#143=0", "N40#143=#143+1"]                                # pasada radial actual
    # --- Una pasada: entrada fuera de la placa, penetración en el aire y corte a lo largo de toda la placa
    v += [
        "#144=#140+#132*#122",                     # Y de esta pasada
        "#133=#130*#100",                          # X de entrada (fuera de la placa)
        "G0X#133Y#144",
        "G0Z2.",
        "G1Z-#142F#514",                           # penetración en el aire, fuera de la placa
        "G1X-#133F#513",                           # corte a lo largo de toda la placa
        "#130=-#130" if zig else "G0Z2.",          # zig-zag: invierte el sentido / unidireccional: sube para volver
        "#132=-#132",
        "IF[#143LT#123]GOTO40",                    # ¿faltan pasadas radiales?
    ]
    if por_nivel:
        v += ["#131=#131+1", "IF[#131LT#509]GOTO20",                     # ¿faltan ranuras en este nivel?
              "IF[#141LT#120]GOTO30",                                    # ¿faltan niveles?
              "G0Z20."]
    else:
        v += ["IF[#141LT#120]GOTO30",                                    # ¿faltan niveles en Z?
              "G0Z20.",
              "#131=#131+1",
              "IF[#131LT#509]GOTO20"]                                    # ¿faltan ranuras?
    return v

def _bloque_op2(p):
    """OPERACIÓN 2: ensanche inferior (ancho B = diámetro de la fresa T, altura C) en 1 o varios niveles."""
    zig = p.get("pat2", "zigzag") == "zigzag"
    return [
        "(OPERACION 2 - ENSANCHE EN T CON FRESA PARA RANURA T)",
        "(LONGITUD DE HERRAMIENTA MEDIDA EN LA CARA INFERIOR DE LA FRESA)",
        "M5", "M9", "G91G28Z0", "G90",             # detiene husillo y refrigerante, sube a cambio de herramienta
        f"M6T{int(p['T2']):02d}",
        "G0X0.Y0.",
        f"G43H{int(p['H2']):02d}Z20.M3S#517",
        "M8",
        "#150=#506-#516",                          # C - espesor de la fresa: lo que falta cubrir en altura
        "#152=1",                                  # número de niveles en Z
        "#153=0",                                  # paso entre niveles
        "IF[#150LT.05]GOTO110",                    # si la fresa cubre C, un solo nivel
        "#152=FUP[#150/#516]+1",
        "#153=#150/[#152-1]",
        "N110#130=1",
        "#131=0",
        "N120#140=#110+#131*#508",
        "#141=0",
        "N130#141=#141+1",
        "#145=#141*#153-#153-#507",                # Z de la cara inferior de la fresa en este nivel
        "#133=#130*#101",
        "G0X#133Y#140",
        "G0Z#145",
        "G1X-#133F#518",                           # corte del ensanche a lo largo de la placa
        "#130=-#130" if zig else "G0Z20.",         # zig-zag: invierte el sentido / unidireccional: sube para volver
        "IF[#141LT#152]GOTO130",
        "G0Z20.",
        "#131=#131+1",
        "IF[#131LT#509]GOTO120",
    ]

def _bloque_op3(p):
    """OPERACIÓN 3: chaflán E a 45° en el borde superior del cuello. Una pasada centrada si la fresa es lo bastante
    ancha (r0 = A/2+E); si no, dos pasadas desplazadas, una por cada borde."""
    zig = p.get("pat3", "zigzag") == "zigzag"
    return [
        "(OPERACION 3 - CHAFLAN E A 45 GRADOS EN EL BORDE DE LA RANURA)",
        "(LONGITUD DE HERRAMIENTA MEDIDA EN LA PUNTA DE LA FRESA DE CHAFLAN)",
        "M5", "M9", "G91G28Z0", "G90",
        f"M6T{int(p['T3']):02d}",
        "G0X0.Y0.",
        f"G43H{int(p['H3']):02d}Z20.M3S#522",
        "M8",
        "#160=[#504/2]+#519",                      # radio necesario en la superficie: A/2 + E
        "#161=#520/2",                             # radio máximo de la fresa
        "#162=#160",
        "IF[#160LE#161]GOTO210",
        "#162=#161",                               # r0 = el menor de los dos
        "N210#163=#160-#162",                      # desfase del eje de la fresa respecto al eje de la ranura
        "#164=2",                                  # número de pasadas
        "IF[#163GE.05]GOTO220",
        "#163=0",
        "#164=1",
        "N220#165=#162-[#521/2]",                  # profundidad de la punta (Z negativo): r0 - radio de la punta
        f"#130={_s0(p)}",                          # sentido inicial (concordancia/oposición)
        "#132=1",
        "#131=0",
        "N230#140=#110+#131*#508",
        "#143=0",
        "N240#143=#143+1",
        "#144=#140+#132*#163",
        "#133=#130*#170",
        "G0X#133Y#144",
        "G0Z2.",
        "G1Z-#165F#524",
        "G1X-#133F#523",
        "#130=-#130" if zig else "G0Z2.",          # zig-zag: invierte el sentido / unidireccional: sube para volver
        "#132=-#132",
        "IF[#143LT#164]GOTO240",
        "G0Z20.",
        "#131=#131+1",
        "IF[#131LT#509]GOTO230",
    ]

def _bloque_cierre():
    """Fin del programa: detiene husillo y refrigerante, sube, vuelve a X0 Y0 y termina (M30)."""
    return ["(Cierre)", "M5", "G91G28Z0M9", "G90", "G0X0.Y0.", "M30", "%"]

# ============================================================
# GENERADOR DE LA MACRO - PARTE 3: ensamblado
# ============================================================
def generar_macro(p):
    """Devuelve el texto completo de la macro para el diccionario de parámetros p.
    Para agregar o quitar una operación, agrega o quita su bloque en esta lista."""
    bloques = (_bloque_encabezado(p) + _bloque_variables(p) + _bloque_calculos() + _bloque_inicio_maquina()
               + _bloque_op1(p) + _bloque_op2(p) + _bloque_op3(p) + _bloque_cierre())
    return "\n".join(bloques) + "\n"
