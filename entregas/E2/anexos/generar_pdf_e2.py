"""Genera entregas/E2/informe.pdf a partir de anexos/resultados.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[3]
E2 = ROOT / "entregas" / "E2"
ANEXOS = E2 / "anexos"
AZUL = colors.HexColor("#1F4E79")
GRIS = colors.HexColor("#F4F6F8")
LINEA = colors.HexColor("#8AA0B8")


def n(valor, dec=0):
    if valor is None:
        return "-"
    if dec == 0:
        return f"{int(round(valor)):,}".replace(",", ".")
    texto = f"{valor:,.{dec}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def mb(nbytes):
    return n(nbytes / 1e6, 1)


def styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("Cover", parent=s["Normal"], fontName="Times-Bold", fontSize=13,
                         leading=16, alignment=TA_CENTER, textColor=AZUL, spaceAfter=2))
    s.add(ParagraphStyle("Meta", parent=s["Normal"], fontName="Times-Italic", fontSize=8.5,
                         leading=11, alignment=TA_CENTER, spaceAfter=6))
    s.add(ParagraphStyle("H", parent=s["Normal"], fontName="Times-Bold", fontSize=11,
                         leading=13, textColor=AZUL, spaceBefore=8, spaceAfter=3))
    s.add(ParagraphStyle("H2", parent=s["Normal"], fontName="Times-Bold", fontSize=10,
                         leading=12, textColor=AZUL, spaceBefore=5, spaceAfter=2))
    s.add(ParagraphStyle("B", parent=s["Normal"], fontName="Times-Roman", fontSize=9,
                         leading=11.5, alignment=TA_JUSTIFY, spaceAfter=4))
    s.add(ParagraphStyle("N", parent=s["Normal"], fontName="Times-Roman", fontSize=7.3,
                         leading=9.1, alignment=TA_LEFT))
    s.add(ParagraphStyle("Nh", parent=s["Normal"], fontName="Times-Bold", fontSize=7.1,
                         leading=8.8, alignment=TA_CENTER, textColor=colors.white))
    s.add(ParagraphStyle("Cap", parent=s["Normal"], fontName="Times-Italic", fontSize=8,
                         leading=10, alignment=TA_CENTER, spaceBefore=1, spaceAfter=4))
    return s


def P(text, st):
    return Paragraph(text, st)


def tabla(headers, rows, col_w, sty):
    data = [[P(h, sty["Nh"]) for h in headers]]
    data += [[P(str(c), sty["N"]) for c in row] for row in rows]
    t = Table(data, colWidths=col_w, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("GRID", (0, 0), (-1, -1), 0.3, LINEA),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            cmds.append(("BACKGROUND", (0, i), (-1, i), GRIS))
    t.setStyle(TableStyle(cmds))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Times-Roman", 8)
    canvas.setFillColor(colors.HexColor("#666666"))
    canvas.drawString(1.5 * cm, 1.0 * cm, "INF3862 · E2 Ingesta y procesamiento · recetas y wearables")
    canvas.drawRightString(A4[0] - 1.5 * cm, 1.0 * cm, str(doc.page))
    canvas.restoreState()


def fig_dag(path: Path):
    fig, ax = plt.subplots(figsize=(10.6, 4.6))
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 4.6)
    ax.axis("off")
    fig.patch.set_facecolor("white")
    ax.text(5.3, 4.35, "DAG diario (micro-batch horario de mediciones + cierre del dia)",
            ha="center", fontsize=11, fontweight="bold", color="#1F4E79")

    def caja(x, y, w, h, titulo, sub, oscuro=False):
        fc = "#1F4E79" if oscuro else "#E8F0F7"
        tc = "white" if oscuro else "#1F4E79"
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.04",
                                    linewidth=1.05, edgecolor="#1F4E79", facecolor=fc))
        ax.text(x + w / 2, y + h * 0.64, titulo, ha="center", va="center", fontsize=7.4,
                fontweight="bold", color=tc)
        ax.text(x + w / 2, y + h * 0.28, sub, ha="center", va="center", fontsize=6.1, color=tc)

    def flecha(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=9,
                                     linewidth=1.0, color="#1F4E79"))

    caja(0.2, 3.15, 2.3, 0.85, "Lotes reloj", "cada hora de recepcion", False)
    caja(2.8, 3.15, 2.3, 0.85, "App y catalogo", "comidas, sesiones, recetas", False)
    caja(5.4, 3.15, 2.3, 0.85, "Parseo + R1-R8", "esquema, dup, rangos", True)
    caja(8.0, 3.15, 2.3, 0.85, "Silver Parquet", "particion fecha evento", True)
    caja(0.2, 1.55, 2.4, 0.85, "Comidas limpias", "R9-R12", True)
    caja(2.9, 1.55, 2.4, 0.85, "Dimensiones", "usuario, fecha, receta", True)
    caja(5.6, 1.55, 2.4, 0.85, "Hecho usuario-dia", "y hecho comida", True)
    caja(8.2, 1.55, 2.1, 0.85, "Q5 Q6 Q7", "ranking y balance", False)
    flecha(2.5, 3.55, 2.8, 3.55)
    flecha(5.1, 3.55, 5.4, 3.55)
    flecha(7.7, 3.55, 8.0, 3.55)
    flecha(1.4, 3.15, 1.4, 2.4)
    flecha(9.15, 3.15, 6.8, 2.4)
    flecha(2.6, 1.95, 2.9, 1.95)
    flecha(5.3, 1.95, 5.6, 1.95)
    flecha(8.0, 1.95, 8.2, 1.95)
    ax.text(5.3, 0.55,
            "Frecuencia: lotes cada hora; gold al cierre del dia, rehaciendo los dias de evento\n"
            "dentro del watermark (5 dias). Reintento de tarea: el refresh borra la particion y la vuelve a escribir.",
            ha="center", va="center", fontsize=7.2, color="#333333")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close()


def build(sty, datos, img):
    w = 18.2 * cm
    c = datos["calidad"]
    s = datos["silver"]
    g = datos["gold"]
    q = datos["consultas"]
    b = datos["benchmark"]
    e = datos["escala"]
    atraso = c["atraso_segundos"]
    story = []

    story.append(P("INF3862 — Plataformas Big Data para Data Science", sty["Cover"]))
    story.append(P("Entrega 2 · Ingesta, transformación y procesamiento", sty["Cover"]))
    story.append(P(
        "Estudiante: Karina Oportus · Magíster en Estadística. "
        "Caso: recomendar la próxima comida según el balance energético del día y el tipo de actividad. "
        f"Pipeline ejecutado en {n(datos['segundos'], 1)} s sobre la muestra.",
        sty["Meta"],
    ))

    story.append(P("1. Diseño del pipeline", sty["H"]))
    story.append(P("¿ETL o ELT?", sty["H2"]))
    story.append(P(
        "<b>ELT.</b> El archivo se guarda como llega y la transformación ocurre después, al leerlo. "
        "El caso no tiene un productor al que se le pueda imponer un esquema. Food.com entrega un "
        "Parquet ajeno; la app entrega CSV y JSONL; los relojes escriben dos dialectos en el mismo "
        "lote. En la muestra, "
        f"{n(c['por_esquema']['Pulso S'])} filas son Pulso S (<i>device_id</i>, <i>ts_medicion</i>, "
        f"<i>frecuencia_cardiaca</i>) y {n(c['por_esquema']['FitBand 2'])} son FitBand 2 "
        "(<i>dev</i>, <i>timestamp</i> en milisegundos, <i>fc</i>). Un ETL tendría que elegir columnas "
        "antes de abrir el gzip. Si el fabricante agrega un campo, o si una hora trae solo un modelo, "
        "el lote se rechaza en la puerta. En ELT el bronze acepta la línea con schema-on-read y el "
        "renombre vive en la limpieza, que ya unificó las "
        f"{n(c['por_esquema']['FitBand 2'])} filas de FitBand sin perder ninguna.",
        sty["B"],
    ))
    story.append(P(
        "Tampoco se puede transformar al recibir, porque la carpeta no es la fecha del evento. "
        "El path es la hora de <b>recepción</b>. En esta corrida, "
        f"{n(c['filas_otro_dia_evento'])} mediciones tienen la fecha del evento distinta de la carpeta, "
        f"y {n(next(r['afecta'] for r in c['reglas'] if r['id']=='R8'))} llegan con más de 6 h de atraso "
        f"(el máximo medido es {n(atraso['max']/86400, 1)} días). Además hay "
        f"{n(next(r['afecta'] for r in c['reglas'] if r['id']=='R3'))} reintentos de la misma clave "
        "(<i>device_id</i>, <i>ts_medicion</i>), a veces en otra hora. Un ETL que feche o deduplique "
        "al aterrizar o bien estampa el día de la carpeta, y el balance de Q5 cae en el día equivocado, "
        "o bien se queda con la primera copia y descarta la recepción más nueva. El ELT conserva el "
        "archivo y las dos marcas de tiempo. La limpieza decide después: quédate con la recepción "
        "más reciente, particiona por <i>ts_medicion</i> y marca el atraso. Reescribir esa regla no "
        "pide que el reloj reenvíe el lote.",
        sty["B"],
    ))
    story.append(P(
        "Las reglas tampoco están cerradas, y por eso el esquema se fija al publicar, no al recibir. "
        f"{n(next(r['afecta'] for r in c['reglas'] if r['id']=='R4'))} frecuencias cardíacas vienen nulas "
        "y la fila se conserva, porque pasos y kcal siguen sumando al déficit; "
        f"{n(next(r['afecta'] for r in c['reglas'] if r['id']=='R11'))} comidas usan una receta con porciones nulas o "
        "en cero y se imputan a 1 con una marca; "
        f"{n(next(r['afecta'] for r in c['reglas'] if r['id']=='R10'))} comidas no tienen receta y se "
        "descartan. La banda de Q5 ya cambió respecto de la E1. Si esa lógica viviera en el reloj o en "
        "la app que escribe el archivo, cada ajuste obligaría a reenviar lotes ya normalizados. Con ELT "
        "el bronze queda intacto y se reprocesa: esta muestra terminó en "
        f"{n(datos['segundos'], 1)} s y un segundo pase escribió la misma cantidad de filas en silver "
        f"({n(c['mediciones_silver'])}). Schema-on-write queda solo en silver y gold, porque la "
        "recomendación necesita una fila por usuario y día, con una sola lista de columnas, y no los "
        "dos JSON del reloj.",
        sty["B"],
    ))
    story.append(P("¿Qué contiene cada capa, en qué formato y quién la consume?", sty["H2"]))
    story.append(tabla(
        ["Capa", "Qué contiene", "Formato", "Quién la consume"],
        [
            ["Bronze:", "Lotes de recepción, CSV de la app y Parquet de Food.com, sin corregir.",
             "JSONL.gz, CSV, Parquet de origen", "El paso de limpieza. No se consulta desde la app."],
            ["Silver:", "Mediciones canónicas, comidas con nutrición, sesiones con usuario.",
             "Parquet. Mediciones particionadas por fecha de ts_medicion.",
             "La construcción del gold. Analista solo si depura calidad."],
            ["Gold:", "hecho_usuario_dia (1 fila por usuario y día UTC), hecho_comida, cuatro dimensiones.",
             "Parquet. El hecho diario particionado por fecha.",
             "Q5, Q6 y Q7. En E3, el dataset de modelamiento."],
        ],
        [2.0 * cm, 6.2 * cm, 4.6 * cm, 5.4 * cm],
        sty,
    ))
    story.append(P(
        "Tabla 1. Resumen de las tres capas:" 
        "Raw y bronze son el mismo sitio: el archivo tal como "
        "llegó. Abajo, qué es un registro en cada una y por qué no se consulta la capa anterior.",
        sty["Cap"],
    ))
    story.append(P(
        "<b>Bronze (crudo):</b> Un registro es lo que escribió el origen, sin renombrar ni deduplicar. "
        "En mediciones es una línea JSON: o el esquema Pulso S (<i>device_id</i>, <i>ts_medicion</i>, "
        "<i>frecuencia_cardiaca</i>, <i>pasos</i>, <i>calorias</i>) o el de FitBand 2 (<i>dev</i>, "
        "<i>timestamp</i> en milisegundos, <i>fc</i>, <i>steps</i>, <i>kcal</i>). El archivo es "
        "<font face='Courier'>mediciones/AAAA-MM-DD/HH.jsonl.gz</font>: la carpeta es la hora de "
        "<b>recepción</b>, no la de la medición. Al lado están <font face='Courier'>comidas.csv</font>, "
        "<font face='Courier'>dispositivos.csv</font>, <font face='Courier'>sesiones.jsonl</font> y el "
        "Parquet de recetas de Food.com, también sin corregir. Formato: JSONL.gz, CSV y Parquet de "
        "origen, schema-on-read. Lo consume solo el paso de limpieza. La app no lo lee: mezclaría dos "
        "esquemas y contaría dos veces un reintento. Se conserva para poder cambiar una regla y volver "
        "a procesar sin pedirle al reloj que reenvíe el lote.",
        sty["B"],
    ))
    story.append(P(
        "<b>Silver (limpio):</b> Un registro de medición ya es canónico: <i>device_id</i>, "
        "<i>ts_medicion</i>, <i>ts_recepcion</i>, <i>fc</i>, <i>pasos</i>, <i>calorias</i>, el modelo "
        "y la marca de llegada tardía. Los duplicados de la misma clave se fueron; la FC nula sigue "
        "ahí, porque pasos y kcal sirven para el balance. Una comida limpia trae la nutrición de la "
        "receta (kcal y proteína) y la marca si hubo que imputar las porciones publicadas. Una sesión "
        "limpia trae el usuario del reloj y los minutos. Formato: Parquet columnar. Las mediciones van "
        "particionadas por la fecha de <i>ts_medicion</i>, como se propuso en la E1; comidas, sesiones "
        "y dispositivos van en un Parquet cada uno porque son chicos. Lo consume la construcción del "
        "gold: Un analista puede abrirlo para revisar calidad. El ranking no: todavía son 3,5 millones "
        "de puntos, no una fila por usuario y día.",
        sty["B"],
    ))
    story.append(P(
        "<b>Gold (analítico):</b> El grano ya es el de la decisión. <i>hecho_usuario_dia</i>: una fila "
        "por usuario y día UTC, con kcal ingeridas, kcal del reloj, pasos, minutos, déficit y el tipo "
        "de actividad principal. <i>hecho_comida</i>: una fila por receta preparada en la ventana, con "
        "proteína y los pasos y kcal de las 3 horas previas. Las dimensiones son fecha, usuario, receta "
        "(sin las listas de ingredientes) y tipo de actividad. Formato: Parquet. El hecho diario va "
        "particionado por <i>fecha</i>; el resto, en un archivo. Lo consumen Q5 (el ranking de la "
        "próxima comida), Q6 (el balance semanal) y Q7 (proteína según el tipo de día). En E3, el "
        "dataset de modelamiento sale de aquí. La home de la app, que pide “kcal de hoy” en milisegundos, "
        "no barre este Parquet: usaría el acumulado del OLTP, alimentado con el mismo agregado.",
        sty["B"],
    ))
    story.append(P(
        "El operacional de la E1 (PostgreSQL, acumulado del día) no se implementa aquí: E2 es el "
        "camino analítico. Nadie salta de bronze a la consulta. Cada capa existe porque la anterior "
        "todavía no tiene el grano ni el esquema que el consumidor necesita.",
        sty["B"],
    ))
    story.append(P(
        "<b>Cómo se extrae y cómo se carga:</b> La llegada no es una API ni un "
        "aviso de cambio, es un archivo en carpeta (el JSONL.gz de cada hora, y un snapshot de comidas "
        "y sesiones). En la muestra la extracción es full: se releen las 14 carpetas. En operación "
        "sería incremental, con el punto de control en la última hora de recepción ya persistida. "
        "La carga del silver es batch y full sobre la partición del día de evento: se reemplaza el "
        "directorio. Repetirla no duplica el historial. Un append sí lo haría.",
        sty["B"],
    ))
    story.append(P(
        "<b>Qué tipo de transformación es cada paso:</b> Estandarizar los dos relojes a las mismas "
        "columnas y a UTC. Limpiar duplicados, nulos y rangos, sin tratar un vacío como cero: la FC "
        "nula se conserva y no se imputa. Derivar las kcal de la comida y el déficit. Cruzar con "
        "dispositivos y con el catálogo; si la receta no existe, la comida se descarta (el join no "
        "puede inventar nutrición). Resumir cambia el grano, de una medición a una fila por usuario "
        "y día: ese total ya no muestra cada latido, por eso <i>hecho_comida</i> guarda el grano fino "
        "y la ventana de 3 h.",
        sty["B"],
    ))

    story.append(P("¿Cuál es el DAG, de qué depende cada tarea y cada cuánto corre?", sty["H2"]))
    story.append(Image(str(img), width=w, height=w * 0.40))
    story.append(P(
        "Figura 1. Los lotes del reloj entran cada hora; el gold cierra una vez al día y rehace los días "
        "de evento dentro del watermark. Parseo y calidad dependen de que el lote haya aterrizado; "
        "el hecho usuario-día depende del silver y de las comidas limpias; Q5-Q7 dependen del gold. "
        "Airflow o Dagster solo coordinarían este grafo. El cálculo lo hace DuckDB.",
        sty["Cap"],
    ))
    story.append(P(
        "Si la carga falla a la mitad y se vuelve a ejecutar, ¿cómo se evita duplicar? "
        "¿Qué se hace con los registros que llegan tarde?",
        sty["H2"],
    ))
    story.append(P(
        f"<b>No se duplica.</b> La clave de una medición es (device_id, ts_medicion). Si el teléfono "
        f"reintenta el lote, la copia se descarta y se conserva la recepción más nueva. En la muestra "
        f"eso elimina {n(c['reglas'][2]['afecta'])} filas. Un segundo cálculo sobre el mismo bronze "
        f"devuelve el mismo cardinal ({n(c['mediciones_silver'])} = {n(c['cardinal_reproceso'])}). "
        f"El refresh borra el directorio de la partición y lo vuelve a escribir: no hace append. "
        f"Si la tarea muere a la mitad, el reintento reemplaza la partición incompleta en vez de "
        f"sumar otro archivo al lado.",
        sty["B"],
    ))
    story.append(P(
        f"<b>Atrasos:</b> La mediana de retraso es {n(atraso['p50'] / 3600, 1)} h, el percentil 95 "
        f"es {n(atraso['p95'] / 3600, 1)} h y el máximo es {n(atraso['max'] / 86400, 1)} días. "
        f"{n(c['reglas'][7]['afecta'])} filas llegan más de 6 h tarde y "
        f"{n(c['filas_otro_dia_evento'])} tienen fecha de evento distinta de la carpeta de recepción. "
        f"{n(c['mediciones_fuera_de_ventana'])} mediciones cargadas corresponden a días anteriores al "
        f"1 de enero (el lote de enero trae diciembre). Esas filas quedan en silver, en la partición "
        f"de su ts_medicion, y no entran al gold de la ventana. Por eso el watermark es de 5 días: "
        f"al cerrar el día D se reconstruyen las particiones de evento [D-5, D], que cubren el máximo "
        f"observado. Un append por carpeta de recepción habría contado dos veces el reintento y "
        f"habría dejado el atraso en el día equivocado.",
        sty["B"],
    ))

    story.append(P("2. Implementación", sty["H"]))
    story.append(P(
        "Notebook <font face='Courier'>entregas/E2/src/pipeline_e2.ipynb</font> y módulo "
        "<font face='Courier'>e2_pipeline.py</font>. Motor: DuckDB en local, no Spark. "
        "La muestra son los lotes recibidos del 2008-01-01 al 2008-01-14 (14 carpetas), los 300 "
        "usuarios con reloj, todas las comidas y sesiones del extracto, y las columnas de nutrición "
        "del catálogo. Las reseñas no entran: Q5 usa las veces que la persona ya cocinó la receta "
        "y el rating agregado, que ya está en la receta. Comando: "
        "<font face='Courier'>uv run python entregas/E2/src/e2_pipeline.py</font>.",
        sty["B"],
    ))
    story.append(P(
        "<b>Cómo obtener la muestra:</b> En Canvas, bajar el ZIP <font face='Courier'>datos_proyecto_INF3862</font> "
        "y dejarlo junto al repositorio, de modo que existan "
        "<font face='Courier'>datos_proyecto_INF3862/datos_proyecto_INF3862/foodcom/recipes.parquet</font> y "
        "<font face='Courier'>wearable/dispositivos.csv</font>. Esos archivos no van a git. El notebook lee solo "
        "las carpetas de mediciones del 2008-01-01 al 2008-01-14, más comidas, sesiones, dispositivos y las "
        "columnas de nutrición de las recetas. El mismo instructivo está en "
        "<font face='Courier'>datos/README.md</font> y en la primera celda del notebook.",
        sty["B"],
    ))
    story.append(P(
        "Leer de una vez el JSON de todo enero agotó la memoria de esta máquina (DuckDB informó "
        "12,5 GiB usados). El notebook carga <b>un día de recepción a la vez</b> e inserta en una "
        "tabla estrecha. Eso es el micro-batch del DAG, no un capricho de implementación. "
        f"El recorrido completo, incluida la medición de tiempos, tardó {n(datos['segundos'], 1)} s.",
        sty["B"],
    ))
    story.append(tabla(
        ["Objeto", "Filas", "Notas"],
        [
            ["Bronze mediciones", n(c["mediciones_bronze"]),
             f"Pulso S {n(c['por_esquema'].get('Pulso S', 0))}; FitBand 2 {n(c['por_esquema'].get('FitBand 2', 0))}."],
            ["Silver mediciones", n(c["mediciones_silver"]),
             f"{s['n_particiones']} particiones de fecha de evento, {mb(s['bytes'])} MB. Incluye el 30 y 31 dic."],
            ["Comidas silver", n(c["comidas_silver"]),
             f"De {n(c['comidas_raw'])} crudas. Se pierden las 48 huérfanas de catálogo."],
            ["Sesiones silver", n(c["sesiones_silver"]), "Las 4 840 pasan: intervalo válido y reloj conocido."],
            ["hecho_usuario_dia", n(g["hecho_usuario_dia"]),
             f"{n(g['usuarios_en_hecho'])} usuarios × días con señal, entre el 1 y el 14 ene."],
            ["hecho_comida", n(g["hecho_comida"]),
             f"{n(g['comidas_con_ventana_3h'])} tienen pasos y kcal de las 3 h previas."],
            ["dim_receta / dim_usuario", f"{n(g['dim_receta'])} / {n(g['dim_usuario'])}",
             "Receta sin listas de ingredientes. Usuario: un renglón por AuthorId."],
        ],
        [4.2 * cm, 3.2 * cm, 10.8 * cm],
        sty,
    ))
    story.append(Spacer(1, 3))
    story.append(P(
        "El déficit del día es la suma de kcal de las mediciones menos la suma de kcal de las comidas. "
        "No se le suman las kcal de la sesión: ese tramo ya está dentro de las mediciones (durante la "
        "sesión el reloj muestrea cada 10 s) y sumarlo duplicaría el gasto. La sesión sí elige el tipo "
        "de actividad del día, por los minutos de cada tipo. El día es UTC. La zona horaria queda en "
        "dim_usuario; pasar el corte a hora local partiría la partición definida en la E1.",
        sty["B"],
    ))

    story.append(P("3. Reglas de calidad", sty["H"]))
    story.append(P(
        "Cada cifra cuenta filas del bronze (o de comidas/sesiones) antes de publicar silver. "
        "Conservar no es lo mismo que ignorar: la FC nula y el atraso se cuentan y viajan marcados.",
        sty["B"],
    ))
    filas_reglas = []
    for regla in c["reglas"]:
        filas_reglas.append([regla["id"], regla["regla"], n(regla["afecta"]), regla["accion"]])
    story.append(tabla(
        ["#", "Regla", "Afecta", "Qué se hace"],
        filas_reglas,
        [1.1 * cm, 7.2 * cm, 2.2 * cm, 7.7 * cm],
        sty,
    ))
    story.append(Spacer(1, 3))
    story.append(P(
        f"Chequeos que no mueven filas y por eso no están en la tabla: ningún usuario tiene dos relojes "
        f"activos a la vez ({n(c['usuarios_con_dos_relojes_activos'])}); el nombre de esquema coincide "
        f"con el modelo del dispositivo ({n(c['esquema_distinto_del_modelo'])} desacuerdos); ninguna "
        f"sesión tiene fin anterior al inicio ni un device_id desconocido; la distancia nula fuera de "
        f"fuerza es {n(c['distancia_nula_no_fuerza'])}. La distancia nula <i>en</i> fuerza es esperable "
        f"y no se trata como error. Silver = bronze − duplicados "
        f"({n(c['mediciones_bronze'])} − {n(c['reglas'][2]['afecta'])} = {n(c['mediciones_silver'])}): "
        f"las otras reglas de medición marcan o anulan un campo, no tiran la fila, salvo que en esta "
        f"muestra no aparecieron negativos ni relojes desconocidos.",
        sty["B"],
    ))
    story.append(P(
        f"La imputación de servings (R11, {n(c['reglas'][10]['afecta'])} comidas) es la decisión más "
        f"frágil. El UPDATE de Q1 en la E1 haría <i>kcal + NULL</i> y anularía el acumulado del día. "
        f"Aquí se usa 1 porción publicada para poder sumar, y la marca <i>servings_imputado</i> queda "
        f"en el hecho comida para que E3 no la trate como dato observado.",
        sty["B"],
    ))

    story.append(P("4. Consultas analíticas sobre Parquet", sty["H"]))
    story.append(P(
        q["ajuste_q5"] + " Q6 y Q7 se ejecutan como en la E1, sobre la ventana de la muestra.",
        sty["B"],
    ))
    usuario = q["usuario_q5"][0]
    story.append(P(
        f"<b>Q5 · ranking de la próxima comida (objetivo de la E1).</b> Usuario {usuario['author_id']} "
        f"el {q['fecha_q5']}: actividad principal {usuario['tipo_actividad_principal']}, "
        f"{n(usuario['kcal_ingeridas'], 0)} kcal ingeridas, {n(usuario['kcal_gastadas_medicion'], 0)} kcal "
        f"del reloj, déficit {n(usuario['deficit_kcal'], 0)} kcal, {n(usuario['pasos'], 0)} pasos y "
        f"{n(usuario['n_comidas'])} comida ya registrada. El objetivo del plato queda en "
        f"{n(q['q5'][0]['objetivo_comida'], 0)} kcal. Bonus de proteína porque hizo fuerza y la receta "
        f"trae al menos 20 g.",
        sty["B"],
    ))
    story.append(tabla(
        ["Receta", "kcal", "Prot. g", "Bonus", "Veces"],
        [
            [fila["nombre"], n(fila["calorias"], 0), n(fila["proteina"], 1),
             str(int(fila["bonus_proteina"])), n(fila["veces"] or 0)]
            for fila in q["q5"]
        ],
        [10.6 * cm, 1.8 * cm, 2.0 * cm, 1.8 * cm, 2.0 * cm],
        sty,
    ))
    story.append(P(
        "Tabla 2. Top 10 de Q5. “Veces” es cuántas veces ese usuario ya preparó la receta en el extracto.",
        sty["Cap"],
    ))

    story.append(P(
        f"<b>Q6 · balance semanal.</b> La semana es la del lunes (date_trunc). El 1 de enero de 2008 "
        f"cae martes, así que la primera etiqueta es 2007-12-31 y cubre del 1 al 6 de enero. La semana "
        f"del 14 de enero tiene un solo día de la ventana: por eso sus totales son más bajos, no porque "
        f"la app se haya apagado. Abajo, el total de los 300 usuarios y el detalle de la persona de Q5.",
        sty["B"],
    ))
    story.append(tabla(
        ["Semana (lunes)", "kcal ingeridas", "kcal reloj", "Pasos", "Usuarios"],
        [
            [fila["semana"], n(fila["kcal_ingeridas"], 0), n(fila["kcal_gastadas"], 0),
             n(fila["pasos"], 0), n(fila["usuarios"])]
            for fila in q["q6_semanas"]
        ],
        [3.6 * cm, 3.6 * cm, 3.6 * cm, 3.7 * cm, 3.7 * cm],
        sty,
    ))
    story.append(Spacer(1, 4))
    story.append(tabla(
        ["Usuario", "Semana", "kcal in", "kcal reloj", "Pasos", "Minutos"],
        [
            [str(fila["author_id"]), fila["semana"], n(fila["kcal_ingeridas"], 0),
             n(fila["kcal_gastadas"], 0), n(fila["pasos"], 0), n(fila["minutos_actividad"], 0)]
            for fila in q["q6_usuario"]
        ],
        [3.0 * cm, 3.2 * cm, 3.0 * cm, 3.0 * cm, 3.0 * cm, 3.0 * cm],
        sty,
    ))
    story.append(P("Tablas 3 y 4. Q6 global y Q6 del usuario de Q5. Une hecho, dim_fecha y dim_usuario.", sty["Cap"]))

    q7 = {fila["grupo"]: fila for fila in q["q7"]}
    story.append(P(
        f"<b>Q7 · proteína de la comida en días cuyo tipo principal es correr, frente al resto.</b> "
        f"Correr: {n(q7['correr']['proteina_media_comida'], 1)} g por comida "
        f"(n = {n(q7['correr']['n'])}). Otro: {n(q7['otro']['proteina_media_comida'], 1)} g "
        f"(n = {n(q7['otro']['n'])}). Hay unos 13 g más en los días de correr. No es un efecto causal: "
        f"el tipo es el de más minutos del día, no necesariamente la sesión previa a esa comida, y "
        f"correr es una minoría de las comidas de la ventana. Sirve para ver que el cruce hecho_comida "
        f"× hecho_usuario_dia responde la pregunta de la E1.",
        sty["B"],
    ))

    story.append(P("5. Medición: CSV, Parquet y partición", sty["H"]))
    story.append(P(
        "Q6 sobre el hecho gold mira unos 4 mil renglones: ahí CSV y Parquet empatan y no enseñan nada. "
        "La consulta que se midió es la que <b>construye</b> esas medidas desde silver: suma de pasos, "
        "suma de kcal y promedio de FC por fecha, con las mismas cinco columnas en CSV y en un Parquet "
        "de un solo archivo. La poda se mide aparte, sobre el silver particionado (tiene más columnas, "
        "por eso pesa más que el Parquet angosto). Mediana de 5 ejecuciones, conexión nueva cada vez. "
        f"Filtro: fecha = {b['fecha_filtro']}.",
        sty["B"],
    ))
    story.append(tabla(
        ["Situación", "Tamaño en disco", "Mediana", "Qué lee"],
        [
            ["CSV, filtro de un día", f"{mb(b['bytes_csv'])} MB",
             f"{n(b['csv_un_dia']['mediana_s'], 3)} s",
             "El archivo entero: el filtro se aplica después de parsear la fila."],
            ["Parquet de un archivo, mismo filtro", f"{mb(b['bytes_parquet'])} MB",
             f"{n(b['parquet_un_dia']['mediana_s'], 3)} s",
             "Solo fecha, pasos, calorias y fc. El resto de la fila no se descomprime."],
            ["Parquet particionado, un día", f"{mb(b['bytes_particion_dia'])} MB ese día; {mb(b['bytes_parquet_particionado'])} MB total",
             f"{n(b['parquet_particionado_un_dia']['mediana_s'], 3)} s",
             "EXPLAIN: Scanning Files 1/16. Poda de la carpeta fecha=."],
            ["Parquet particionado, sin filtro", f"{mb(b['bytes_parquet_particionado'])} MB",
             f"{n(b['parquet_particionado_sin_filtro']['mediana_s'], 3)} s",
             "Las 16 particiones. Agrega todos los días, no solo el 7 de enero."],
        ],
        [4.4 * cm, 4.4 * cm, 2.2 * cm, 7.2 * cm],
        sty,
    ))
    story.append(Spacer(1, 3))
    relacion = b["csv_un_dia"]["mediana_s"] / b["parquet_un_dia"]["mediana_s"]
    relacion_bytes = b["bytes_csv"] / b["bytes_parquet"]
    story.append(P(
        f"El Parquet angosto pesa {n(relacion_bytes, 1)} veces menos que el CSV de las mismas columnas "
        f"({mb(b['bytes_csv'])} MB contra {mb(b['bytes_parquet'])} MB) y la consulta filtrada es "
        f"{n(relacion, 1)} veces más rápida ({n(b['csv_un_dia']['mediana_s'], 3)} s contra "
        f"{n(b['parquet_un_dia']['mediana_s'], 3)} s). Las dos cosas vienen del mismo mecanismo: "
        f"organización por columnas más compresión. Pasos y kcal son números chicos y repetidos; "
        f"el CSV guarda cada dígito como texto y, aunque la consulta no use device_id, igual lo lee. "
        f"El Parquet lee tres medidas y la fecha.",
        sty["B"],
    ))
    story.append(P(
        f"La poda se ve en el plan, no hay que inferirla del reloj: DuckDB reporta "
        f"<b>Scanning Files: 1/16</b> cuando el filtro es la columna de partición. Ese día pesa "
        f"{mb(b['bytes_particion_dia'])} MB de {mb(b['bytes_parquet_particionado'])} MB. El tiempo "
        f"baja de {n(b['parquet_particionado_sin_filtro']['mediana_s'], 3)} s a "
        f"{n(b['parquet_particionado_un_dia']['mediana_s'], 3)} s, menos de lo que sugerirían 16 "
        f"carpetas. Es coherente con el tamaño: 26 MB caben en la caché del sistema, así que el "
        f"costo fijo de abrir la consulta pesa más que el disco. Con el año completo del escenario "
        f"de la sección 6 (cientos de GB), la misma poda evita leer los días que la consulta no pide. "
        f"En esta muestra el argumento fuerte es el plan y los bytes, no el cronómetro.",
        sty["B"],
    ))
    story.append(P(
        "La diferencia se explica así. <b>Column pruning</b>: la consulta pide fecha, pasos, kcal "
        "y FC; el Parquet no descomprime el resto de la fila. <b>Predicate pushdown</b>: el filtro "
        "baja al lector y, como la columna es la partición, poda carpetas (el plan dice 1 de 16 "
        "archivos). Filtrar un archivo es narrow: cada parte se resuelve sola. El group-by por fecha "
        "sería wide, pero aquí la clave ya es la carpeta, así que casi no hay datos que reunir. "
        "Con 26 MB, coordinar executors costaría más que el cálculo. Por eso la medición está en "
        "DuckDB y no en un Spark local: el beneficio de repartir aparece cuando hay trabajo suficiente.",
        sty["B"],
    ))

    story.append(P("6. ¿Realmente necesitamos Big Data?", sty["H"]))
    story.append(P(
        "Si la app operara con todos los usuarios de Food.com con reloj, "
        "¿cuánto volumen habría a 1 año, a 3 años y en un escenario ×100?",
        sty["H2"],
    ))
    story.append(P(
        f"La cuenta no es un supuesto redondo: sale del extracto. Hay {n(15_540_132)} mediciones, "
        f"300 usuarios y 61 días, o sea {n(e['mediciones_por_usuario_dia_extracto'], 0)} filas por "
        f"usuario y día. Ese ritmo lo fija el reloj, no la cantidad de gente. Pulso S mide cada minuto "
        f"(1.440 puntos al día) y FitBand 2 cada cinco (288); en una sesión ambos bajan a 10 segundos. "
        f"El promedio de 849 queda entre esos dos muestreos, así que al sumar usuarios las filas crecen "
        f"en línea recta. El tamaño por fila tampoco se inventa: el silver de esta muestra pesa "
        f"{n(e['muestra_parquet_mb'], 1)} MB para {n(e['muestra_filas'])} filas, "
        f"{n(e['bytes_por_fila_parquet'], 1)} bytes por fila. El JSONL.gz del extracto da casi lo mismo "
        f"(110 MB / 15,5 millones). Si los {n(USUARIOS)} autores de reseñas tuvieran reloj y midieran "
        f"igual, el factor es {n(e['factor_vs_muestra_de_relojes'], 0)}×. Un año es ese ritmo por 365 días. "
        f"Tres años es el mismo ritmo por tres, sin cambiar el muestreo. ×100 multiplica el año: sería "
        f"una base más grande que Food.com, o medir todo el día cada pocos segundos en vez de cada "
        f"minuto. El catálogo de 522 mil recetas no entra: Q5 lo filtra por calorías y cabe en memoria. "
        f"Lo que crece es la medición.",
        sty["B"],
    ))
    story.append(tabla(
        ["Escenario", "Filas", "Filas / día", "Parquet"],
        [
            ["Muestra E2 (silver)", n(e["muestra_filas"]), "no aplica", f"{n(e['muestra_parquet_mb'], 1)} MB"],
            ["300 relojes, 3 años", n(15_540_132 / 61 * 365 * 3),
             n(15_540_132 / 61), f"{n((15_540_132 / 61 * 365 * 3) * e['bytes_por_fila_parquet'] / 1e9, 1)} GB"],
            ["Todos los usuarios Food.com, 1 año",
             n(e["un_anio_todos_los_usuarios"]["filas"]),
             n(e["un_anio_todos_los_usuarios"]["filas_por_dia"]),
             f"{n(e['un_anio_todos_los_usuarios']['parquet_gb'], 0)} GB"],
            ["Los mismos, 3 años",
             n(e["tres_anios_todos_los_usuarios"]["filas"]),
             n(e["tres_anios_todos_los_usuarios"]["filas_por_dia"]),
             f"{n(e['tres_anios_todos_los_usuarios']['parquet_gb'] / 1000, 2)} TB"],
            ["Ese año ×100",
             n(e["por_cien"]["filas"]),
             n(e["por_cien"]["filas_por_dia"]),
             f"{n(e['por_cien']['parquet_gb'] / 1000, 0)} TB"],
        ],
        [6.4 * cm, 3.6 * cm, 4.0 * cm, 4.2 * cm],
        sty,
    ))
    story.append(P(
        "Tabla 5. Volumen extrapolado. La fila de 300 relojes a 3 años es el mismo ritmo del extracto, "
        "sin sumar usuarios.",
        sty["Cap"],
    ))
    story.append(P(
        "¿El pipeline seguiría en una máquina? ¿En qué punto, y por qué recurso "
        "(memoria, disco o tiempo), dejaría de alcanzar?",
        sty["H2"],
    ))
    story.append(P(
        "<b>Hoy sí, y el tiempo no es el límite.</b> El notebook agregó "
        f"{n(e['muestra_filas'])} filas en {n(datos['segundos'], 1)} s y escribió "
        f"{n(e['muestra_parquet_mb'], 1)} MB. Tres años de estos mismos 300 relojes son unos 2 GB: "
        "caben en el disco de un portátil. Además la recomendación no vuelve a leer las mediciones. "
        "Q5 lee una fila de hecho_usuario_dia (en la muestra hay 4.139) y el catálogo. El volumen "
        "grande se reduce una vez, al armar el día, y la consulta del producto trabaja sobre ese resumen.",
        sty["B"],
    ))
    story.append(P(
        "<b>La memoria falla por cómo se lee, no porque ya haga falta un clúster.</b> Parsear el JSON "
        "de un mes entero no cupo en 12,5 GiB: el texto se infla al armar la tabla. Un día de recepción, "
        "unas 250 mil filas, sí cupo. El pipeline ya hace eso: carga un día y sigue. Con 300 usuarios "
        "ese bloque sigue siendo chico dentro de tres años. Más RAM en la misma máquina corre el límite. "
        "Repartir máquinas no es la respuesta a un JSON mal leído.",
        sty["B"],
    ))
    story.append(P(
        "<b>Con los 272 mil usuarios se acaban el disco y, en el día, la memoria.</b> Un día son unos "
        "231 millones de filas y ~1,7 GB de Parquet. Leer ese día en un disco sigue siendo cuestión de "
        "segundos, así que el tiempo de una pasada todavía no manda. Lo que no entra en 12 GB es el "
        "agregado si se hashea la fila cruda: ahí la memoria vuelca a disco y el tiempo recién entonces "
        "se dispara. El año son unos 620 GB: no caben en el disco de un portátil, aunque una máquina "
        "con disco de un par de TB podría guardarlos si sigue agregando por bloques. "
        "<b>×100 sí rompe el tiempo y el disco juntos.</b> El día pasa a unos 170 GB. A un par de "
        "cientos de MB por segundo, solo leerlo son decenas de minutos, y el año son unos 62 TB. "
        "Eso ya no cabe en un disco ni termina en un tiempo útil para cerrar el día. Ahí sí hace falta "
        "partir la lectura entre varias máquinas.",
        sty["B"],
    ))
    story.append(P(
        "Si el pipeline corriera en Spark, ¿qué operaciones provocarían shuffle "
        "y cómo se particionarían los datos para reducirlo?",
        sty["H2"],
    ))
    story.append(P(
        "Una operación hace shuffle solo si la clave que necesita no está junta en la misma partición. "
        "Unificar Pulso S y FitBand 2, filtrar pasos o kcal negativos y anular la frecuencia cardíaca "
        "fuera de 30-220 se deciden con la fila que ya está en la mano. No hay que ir a buscar otra.",
        sty["B"],
    ))
    story.append(P(
        "Tres pasos sí tienen que reunir filas que el archivo de recepción separó. (1) El distinct de "
        "(device_id, ts_medicion). El reintento del mismo punto puede caer en otra hora, y en la muestra "
        "fueron 81.846 copias: si cada hora vive en otra partición, las copias no se ven entre sí hasta "
        "juntarlas por esa clave. (2) El group-by de usuario y día. La carpeta es la hora de recepción, "
        "así que el día de una persona está partido en muchos archivos, y además puede haber cambiado "
        "de reloj. (3) La ventana de 3 horas de hecho_comida. Pide las mediciones de ese reloj entre "
        "t−3 h y t, y ese intervalo cruza la hora de recepción. dispositivos (315 filas), dim_fecha y "
        "dim_receta (15 MB) se copian enteras a cada proceso: mover esa tabla chica sale más barato que "
        "repartir los millones de mediciones para poder unirlas.",
        sty["B"],
    ))
    story.append(P(
        "<b>Cómo bajar ese shuffle.</b> Guardar el silver por device_id y, dentro, por fecha de medición. "
        "Así el reintento, la suma del día y la ventana de 3 horas caen en la misma partición y no viajan. "
        "Antes de enviar, cada partición ya suma: por la red sale una fila por reloj y día (a lo más "
        "272 mil al día en el escenario grande), no cada latido (231 millones). Pulso S mide cada minuto "
        "y FitBand 2 cada cinco, así que un Pulso trae unas cinco veces más filas; esa suma local se come "
        "el desbalance antes del intercambio. Solo quedaría un shuffle chico si un usuario tuvo dos relojes "
        "el mismo día y hay que sumar esos dos parciales.",
        sty["B"],
    ))
    story.append(P(
        "¿El caso justifica hoy procesamiento distribuido?",
        sty["H2"],
    ))
    story.append(P(
        "<b>No todavía.</b> El producto lee el hecho del día, no los 15 millones de puntos. Con 300 "
        "relojes ese hecho, y también el detalle, caben en un portátil: la corrida lo mostró en "
        f"{n(datos['segundos'], 1)} s. Distribuir hoy agregaría coordinar tareas para un volumen que "
        "una máquina ya termina. El clúster se justifica cuando la medición deje de caber en un disco "
        "o el día deje de poder agregarse en su memoria, es decir cerca de los 272 mil usuarios con "
        "reloj (~620 GB al año) y, con seguridad, en el ×100 (~62 TB). Mientras la base sea la de este "
        "extracto, la respuesta es no todavía.",
        sty["B"],
    ))

    story.append(P("7. Registro de decisiones", sty["H"]))
    story.append(P(
        "La tabla completa está en <font face='Courier'>decisiones.md</font>. Lo que esta entrega cambia "
        "respecto de la E1, y por qué: ELT en vez de transformar al recibir; DuckDB y no Spark; el déficit "
        "no suma las kcal de la sesión; el día queda en UTC; Q5 es por usuario y con techo de 750 kcal "
        "por plato; servings nulo se imputa a 1 y se marca; la idempotencia es clave de medición más "
        "reescritura de la partición, con watermark de 5 días. Ninguno de esos cambios abandona el "
        "objetivo (próxima comida según balance y tipo de actividad) ni el hecho usuario-día.",
        sty["B"],
    ))
    return story


USUARIOS = 271_907


def main():
    datos = json.loads((ANEXOS / "resultados.json").read_text(encoding="utf-8"))
    ANEXOS.mkdir(parents=True, exist_ok=True)
    img = ANEXOS / "dag.png"
    fig_dag(img)
    sty = styles()
    destino = E2 / "informe.pdf"
    doc = SimpleDocTemplate(
        str(destino),
        pagesize=A4,
        leftMargin=1.45 * cm,
        rightMargin=1.45 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.4 * cm,
        title="INF3862 E2 Ingesta y procesamiento",
        author="Karina Oportus",
    )
    doc.build(build(sty, datos, img), onFirstPage=footer, onLaterPages=footer)
    print(f"OK {destino} páginas={doc.page}")


if __name__ == "__main__":
    main()
