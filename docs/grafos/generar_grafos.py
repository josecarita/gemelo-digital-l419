"""Grafos dirigidos de razonamiento lógico (EC3) — Gemelo Digital L419.

Cada grafo: Recomendación --mitiga--> Causa --provoca--> EVENTO --produce--> Efecto
El evento es el incumplimiento de una condición de operación ligada a un requisito
de alto nivel (SR). Debajo del evento se indica cómo lo detecta el sistema.
Uso:  python generar_grafos.py   (genera G1..G9 en PNG en esta carpeta)
"""
import re
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(__file__).parent
C = {
    "rec": ("#e8f5e9", "#2e7d32"),
    "cau": ("#fff3e0", "#e65100"),
    "evt": ("#ffebee", "#c62828"),
    "efe": ("#ede7f6", "#4527a0"),
    "det": ("#e3f2fd", "#1565c0"),
}
plt.rcParams["font.family"] = "DejaVu Sans"
P = 0.009  # pad del borde redondeado


def box(ax, x, y, w, h, text, kind, size=9, bold=False, wrap=30):
    fc, ec = C[kind]
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.008,rounding_size=0.012",
                                fc=fc, ec=ec, lw=1.4 if kind != "evt" else 2.2))
    text = re.sub(r" (°C|%|ppm|lx|min|W|HR)\b", " \\1", text)
    txt = "\n".join(textwrap.wrap(text, wrap)).replace(" ", " ")
    ax.text(x, y, txt, ha="center", va="center", fontsize=size, color="#212121",
            fontweight="bold" if bold else "normal", linespacing=1.15)


def arrow(ax, p, q, color, style="-", lw=1.2):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=11, color=color,
                                 lw=lw, linestyle=style, shrinkA=0, shrinkB=0))


def grafo(fname, titulo, evento, deteccion, filas, efectos):
    """filas: [(recomendacion, causa)], efectos: [efecto]."""
    n = max(len(filas), len(efectos))
    H = 0.9 + n * 0.95
    fig = plt.figure(figsize=(13, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.text(0.01, H - 0.28, titulo, fontsize=12.5, fontweight="bold", color="#212121", va="center")
    top = H - 0.75
    for x, t, k in [(0.115, "Recomendación (mitiga)", "rec"), (0.37, "Causa", "cau"),
                    (0.625, "Evento (violación)", "evt"), (0.875, "Efecto / consecuencia", "efe")]:
        ax.text(x, top + 0.05, t, ha="center", fontsize=9.5, fontweight="bold", color=C[k][1])
    ys = lambda k, m: top - 0.55 - k * ((top - 0.6 - 0.45) / max(m - 1, 1)) if m > 1 else (top - 0.45) / 2 + 0.2
    bw, bh = 0.205, 0.62
    ey = (top - 0.55 + 0.45) / 2 + 0.1
    box(ax, 0.625, ey + 0.32, 0.215, 0.95, evento, "evt", size=10, bold=True, wrap=26)
    box(ax, 0.625, ey - 0.62, 0.215, 0.78, deteccion, "det", size=8, wrap=34)
    arrow(ax, (0.625, ey - 0.23), (0.625, ey - 0.13), C["det"][1], style="--")
    ax.text(0.632, ey - 0.18, "detecta", fontsize=7, color=C["det"][1], va="center")
    for k, (rec, cau) in enumerate(filas):
        y = ys(k, len(filas))
        box(ax, 0.115, y, bw, bh, rec, "rec", size=8.5)
        box(ax, 0.37, y, bw, bh, cau, "cau", size=8.5)
        arrow(ax, (0.115 + bw / 2 + P, y), (0.37 - bw / 2 - P, y), C["rec"][1], style="--")
        arrow(ax, (0.37 + bw / 2 + P, y), (0.625 - 0.1075 - P, ey + 0.32), C["cau"][1])
    for k, efe in enumerate(efectos):
        y = ys(k, len(efectos))
        box(ax, 0.875, y, bw, bh, efe, "efe", size=8.5)
        arrow(ax, (0.625 + 0.1075 + P, ey + 0.32), (0.875 - bw / 2 - P, y), C["efe"][1])
    fig.savefig(OUT / fname, dpi=170, facecolor="white")
    plt.close(fig)
    print("OK", fname)


GRAFOS = [
    ("G1_temperatura.png", "G1 · SR-01 Confort térmico — Temperatura",
     "Temperatura del salón viola el rango de confort (< 20 °C o > 26 °C)",
     "Nodo 7 Ambiente (BME280): temp_c fuera de 20–26 °C → anomalía TEMP_FUERA_CONFORT; "
     "si varía > 1,5 °C en 5 min → CAMBIO_RAPIDO_TEMP",
     [("Encender o ajustar el aire acondicionado (22–24 °C)", "Climatización apagada, en falla o mal configurada"),
      ("Abrir ventanas o la puerta para renovar el aire", "Ventilación del salón inadecuada"),
      ("Reducir el aforo o trasladar la clase a un aula mayor", "Alta ocupación (≈ 100 W de calor por persona)"),
      ("Cerrar persianas en horas de sol", "Temperatura exterior alta o radiación solar por las ventanas"),
      ("Apagar computadoras y proyector sin uso", "Equipos encendidos que disipan calor")],
     ["Ocupantes somnolientos y con menor concentración",
      "Malestar térmico; riesgo de golpe de calor en casos extremos",
      "Frío e incomodidad si T < 20 °C",
      "Quejas de usuarios y peor evaluación del servicio (SR-06)",
      "Mayor consumo de climatización"]),
    ("G2_humedad.png", "G2 · SR-01 Confort térmico — Humedad relativa",
     "Humedad relativa del salón supera el máximo operacional (> 70 % HR)",
     "Nodo 7 Ambiente (BME280): hum_pct > 70 % → anomalía HUMEDAD_ALTA (se apaga bajo 65 %)",
     [("Ventilar o usar el aire acondicionado en modo seco", "Ventilación insuficiente con aula ocupada (respiración)"),
      ("Cerrar ventanas durante garúa o neblina", "Humedad exterior alta (clima de Lima, garúa)"),
      ("Revisar techo, tuberías y ventanas", "Filtración o fuga de agua"),
      ("Mantener el aire acondicionado en servicio", "Climatización apagada (no deshumidifica)")],
     ["Sensación de bochorno y menor confort",
      "Condensación, moho y malos olores",
      "Riesgo de daño a equipos electrónicos y mobiliario",
      "Proliferación de ácaros y alergias"]),
    ("G3_co2.png", "G3 · SR-02 Calidad del aire — Concentración de CO₂",
     "Concentración de CO₂ viola el límite de ventilación (≥ 1000 ppm alerta, ≥ 1500 ppm crítico)",
     "Nodo 1 CO₂ (MH-Z1911A): co2_ppm ≥ 1000 → CO2_ALERTA_VENTILACION; ≥ 1500 → CO2_CRITICO; "
     "subida > 300 ppm en 30 s → CO2_PICO_RAPIDO",
     [("Abrir ventanas y puerta; hacer pausas de ventilación", "Puerta y ventanas cerradas: poca renovación de aire"),
      ("Controlar el aforo según el tamaño del aula", "Alta ocupación del salón"),
      ("Programar pausas en clases largas", "Clase prolongada sin pausas"),
      ("Mantenimiento del sistema de extracción o ventilación", "Extracción o ventilación mecánica en falla")],
     ["Somnolencia, dolor de cabeza y fatiga",
      "Menor rendimiento cognitivo y de aprendizaje",
      "Mayor riesgo de contagio de enfermedades respiratorias",
      "Percepción de aire viciado"]),
    ("G4_gas_humo.png", "G4 · SR-04 / REQ-19 Seguridad — Humo y gases combustibles",
     "Presencia de humo o gas combustible en el salón",
     "Nodo 3 Gas (MQ-2): Rs/R0 cae respecto al aire limpio o salida digital DO = 1 → anomalía GAS_DETECTADO",
     [("Cortar la energía del aula y revisar instalaciones", "Cortocircuito o recalentamiento de cables y equipos"),
      ("Evacuar y avisar a seguridad y bomberos", "Inicio de incendio"),
      ("Cerrar la fuente y ventilar el ambiente", "Fuga de gas (balón o red cercana)"),
      ("Verificar en sitio antes de escalar la alarma", "Aerosoles o humo de cigarrillo (falsa alarma)")],
     ["Riesgo de intoxicación o asfixia de los ocupantes",
      "Incendio con daños a personas y equipos",
      "Evacuación del piso e interrupción de clases",
      "Falsas alarmas que restan confianza al sistema"]),
    ("G5_iluminacion.png", "G5 · SR-03 Iluminación — Iluminancia sobre la mesa",
     "Iluminancia sobre las mesas por debajo del mínimo (< 300 lx)",
     "Nodo 4 Luz (BH1750): lux_mesa_est = lux × 0,482 < 300 lx → anomalía ILUMINACION_BAJA; "
     "cambio brusco → luces_cambio = ±1",
     [("Encender las luces del aula", "Luces apagadas con el aula en uso"),
      ("Reemplazar lámparas fundidas o con parpadeo", "Luminarias fundidas o degradadas"),
      ("Abrir persianas o cortinas", "Persianas cerradas"),
      ("Planificar iluminación artificial al atardecer", "Luz natural insuficiente (tarde, noche o nublado)"),
      ("Limpieza periódica de luminarias", "Luminarias sucias")],
     ["Fatiga visual y dolor de cabeza",
      "Baja legibilidad de pizarra y documentos",
      "Menor productividad y atención",
      "Riesgo de tropiezos al circular"]),
    ("G6_ocupacion.png", "G6 · SR-05 Disponibilidad y ocupación — Aforo",
     "Ocupación del salón supera el aforo, o el aula está ocupada fuera de horario",
     "Nodo 5 Conteo (MLX90640): ocupacion_est = Σ entradas − Σ salidas comparada con el aforo y el horario "
     "de reservas; cruces dudosos → CONTEO_CORREGIDO",
     [("Trasladar la clase a un aula de mayor capacidad", "Más asistentes que la capacidad del aula"),
      ("Registrar las actividades en el sistema de reservas", "Evento o actividad no programada"),
      ("Corregir la programación de aulas", "Error de reserva o cruce de horarios"),
      ("Verificar con seguridad el uso fuera de horario", "Ingreso no autorizado fuera de horario")],
     ["Sube el CO₂ (G3), la temperatura (G1) y el ruido (G7)",
      "Evacuación más lenta ante una emergencia",
      "Incomodidad y menor calidad de la clase",
      "Aula figura como ocupada y no disponible para otros"]),
    ("G7_ruido.png", "G7 · SR-06 Evaluación del servicio — Ruido",
     "Nivel de ruido sostenido o impulsivo viola el máximo para dictar clase",
     "Nodo 2 Audio (INMP441): Leq alto sostenido → RUIDO_FUERTE_SOSTENIDO; pico súbito → RUIDO_IMPACTO; "
     "tono estable → RUIDO_MECANICO_CONSTANTE",
     [("Cerrar puerta y ventanas ante ruido exterior", "Ruido exterior (obras, tráfico, pasillo)"),
      ("Mantenimiento del aire acondicionado y el proyector", "Equipos con ruido mecánico (ventiladores, compresor)"),
      ("Usar micrófono y acordar normas de convivencia", "Conversaciones simultáneas con alta ocupación"),
      ("Revisar el cierre de puertas y el mobiliario", "Impactos: portazos o caída de objetos")],
     ["Baja inteligibilidad de la voz del docente",
      "Fatiga, estrés y distracción de los estudiantes",
      "Molestias a las aulas vecinas",
      "Peor evaluación del servicio del aula"]),
    ("G8_puerta.png", "G8 · SR-04 Accesos — Estado de la puerta",
     "Puerta abierta de forma prolongada (> 10 min) o abierta fuera de horario",
     "Nodo 6 Puerta (KY-024 + imán): campo_raw > 1800 → abierta; abierta > 10 min → "
     "PUERTA_ABIERTA_PROLONGADA; se cruza con horario y ocupación",
     [("Cerrar la puerta al salir y colocar recordatorio", "Olvido al salir del aula"),
      ("Usar ventanas para ventilar en lugar de la puerta", "Puerta abierta para ventilar"),
      ("Reparar la cerradura o el brazo cierrapuertas", "Cerradura o cierrapuertas dañado"),
      ("Ronda de seguridad y control de llaves", "Acceso no autorizado")],
     ["Pérdida de climatización (G1) y entrada de ruido (G7)",
      "Riesgo de robo de equipos",
      "Acceso de personas no autorizadas",
      "Registro de seguridad incompleto"]),
]


def integrado():
    """G9: relaciones entre eventos (cómo una causa común dispara varias violaciones)."""
    fig = plt.figure(figsize=(13, 6.2))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 6.2)
    ax.axis("off")
    ax.text(0.01, 5.92, "G9 · Grafo integrado: causas comunes que disparan varios eventos", fontsize=12.5,
            fontweight="bold", color="#212121", va="center")
    causas = {"ocu": (0.13, 4.6, "Alta ocupación del aula"),
              "ven": (0.13, 3.15, "Ventilación inadecuada (puerta y ventanas cerradas)"),
              "pta": (0.13, 1.7, "Puerta abierta prolongada"),
              "luz": (0.13, 0.55, "Luces apagadas o fundidas")}
    eventos = {"co2": (0.5, 5.15, "CO₂ ≥ 1000 ppm (G3)"), "tmp": (0.5, 4.15, "Temperatura fuera de 20–26 °C (G1)"),
               "hum": (0.5, 3.15, "Humedad > 70 % HR (G2)"), "rui": (0.5, 2.15, "Ruido sostenido alto (G7)"),
               "lux": (0.5, 0.75, "Iluminancia < 300 lx (G5)")}
    efectos = {"som": (0.86, 4.6, "Somnolencia y menor rendimiento"), "inc": (0.86, 3.15, "Incomodidad y quejas (SR-06)"),
               "voz": (0.86, 1.95, "Baja inteligibilidad de la clase"), "vis": (0.86, 0.75, "Fatiga visual")}
    for d, k in [(causas, "cau"), (eventos, "evt"), (efectos, "efe")]:
        for x, y, t in d.values():
            box(ax, x, y, 0.22, 0.68, t, k, size=9, bold=(k == "evt"), wrap=28)
    L = [("ocu", "co2"), ("ocu", "tmp"), ("ocu", "hum"), ("ocu", "rui"), ("ven", "co2"), ("ven", "tmp"),
         ("ven", "hum"), ("pta", "tmp"), ("pta", "rui"), ("luz", "lux")]
    for a, c in L:
        xa, ya, _ = causas[a]
        xc, yc, _ = eventos[c]
        arrow(ax, (xa + 0.11 + P, ya), (xc - 0.11 - P, yc), C["cau"][1])
    E = [("co2", "som"), ("tmp", "som"), ("tmp", "inc"), ("hum", "inc"), ("rui", "voz"), ("rui", "inc"), ("lux", "vis")]
    for a, c in E:
        xa, ya, _ = eventos[a]
        xc, yc, _ = efectos[c]
        arrow(ax, (xa + 0.11 + P, ya), (xc - 0.11 - P, yc), C["efe"][1])
    ax.text(0.13, 5.55, "Causa", ha="center", fontsize=9.5, fontweight="bold", color=C["cau"][1])
    ax.text(0.5, 5.62, "Evento (violación)", ha="center", fontsize=9.5, fontweight="bold", color=C["evt"][1])
    ax.text(0.86, 5.55, "Efecto", ha="center", fontsize=9.5, fontweight="bold", color=C["efe"][1])
    fig.savefig(OUT / "G9_integrado.png", dpi=170, facecolor="white")
    plt.close(fig)
    print("OK G9_integrado.png")


if __name__ == "__main__":
    for g in GRAFOS:
        grafo(*g)
    integrado()
