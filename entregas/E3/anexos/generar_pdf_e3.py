"""Genera entregas/E3/informe.pdf a partir de anexos/resultados.json."""

from __future__ import annotations

import json
import re
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[3]
E3 = ROOT / "entregas" / "E3"
ANEXOS = E3 / "anexos"
AZUL = colors.HexColor("#1F4E79")
GRIS = colors.HexColor("#F4F6F8")
LINEA = colors.HexColor("#8AA0B8")


def n(valor, dec=0):
    if dec == 0:
        return f"{int(round(valor)):,}".replace(",", ".")
    texto = f"{valor:,.{dec}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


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
                         leading=11.4, alignment=TA_JUSTIFY, spaceAfter=4))
    s.add(ParagraphStyle("N", parent=s["Normal"], fontName="Times-Roman", fontSize=7.2,
                         leading=9.0))
    s.add(ParagraphStyle("Nh", parent=s["Normal"], fontName="Times-Bold", fontSize=7.0,
                         leading=8.6, alignment=TA_CENTER, textColor=colors.white))
    s.add(ParagraphStyle("Cap", parent=s["Normal"], fontName="Times-Italic", fontSize=8,
                         leading=10, alignment=TA_CENTER, spaceBefore=1, spaceAfter=4))
    return s


def P(text, st):
    return Paragraph(text, st)


def tabla(headers, rows, col_w, sty):
    data = [[P(h, sty["Nh"]) for h in headers]]
    data += [[P(str(c), sty["N"]) for c in row] for row in rows]
    t = Table(data, colWidths=col_w, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("GRID", (0, 0), (-1, -1), 0.3, LINEA),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS]),
    ]))
    return t


def diagrama(path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.6, 5.6))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 10.2)
    ax.axis("off")
    filas = [
        (9.0, "Fuentes", "Food.com, la app y los relojes"),
        (7.6, "Ingesta", "Transacción en PostgreSQL; lote horario del reloj a S3"),
        (6.2, "Almacenamiento", "PostgreSQL (OLTP) y S3 + Delta (bronze, silver, gold)"),
        (4.8, "Procesamiento", "Job diario con DuckDB, en una máquina"),
        (3.4, "DS / ML", "Tabla de modelamiento y regresión, versionadas en git"),
        (2.0, "Consumo", "App: ranking de la próxima comida con la banda de kcal"),
        (0.6, "Operación y gobierno", "Cron, reescritura sin duplicar, MAE semanal, accesos"),
    ]
    for y, capa, detalle in filas:
        ax.add_patch(FancyBboxPatch(
            (0.25, y), 2.9, 1.05, boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor="#1F4E79", edgecolor="#1F4E79", linewidth=0.6,
        ))
        ax.text(1.7, y + 0.52, capa, ha="center", va="center", fontsize=8, color="white")
        ax.add_patch(FancyBboxPatch(
            (3.35, y), 8.3, 1.05, boxstyle="round,pad=0.02,rounding_size=0.08",
            facecolor="#F4F6F8", edgecolor="#1F4E79", linewidth=0.8,
        ))
        ax.text(7.5, y + 0.52, detalle, ha="center", va="center", fontsize=8, color="#1F4E79")
    for i in range(len(filas) - 1):
        y_arriba = filas[i][0]
        y_abajo = filas[i + 1][0] + 1.05
        ax.add_patch(FancyArrowPatch(
            (7.5, y_arriba), (7.5, y_abajo),
            arrowstyle="-|>", mutation_scale=9, color="#1F4E79", lw=0.8,
        ))
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def construir():
    datos = json.loads((ANEXOS / "resultados.json").read_text(encoding="utf-8"))
    c = datos["calidad"]
    md = datos["modelado"]
    m = datos["metricas"]
    b = datos["benchmark"]
    e = datos["escala"]
    reglas = {r["id"]: r["afecta"] for r in c["reglas"]}
    archivos = re.search(r"Scanning Files:\s*(\d+/\d+)", b["explain_particion"])
    archivos = archivos.group(1) if archivos else "1 de las particiones"
    sty = styles()
    diagrama(ANEXOS / "arquitectura.png")
    doc = SimpleDocTemplate(
        str(E3 / "informe.pdf"),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
        title="INF3862 E3",
    )
    w = 18.2 * cm
    story = []
    story.append(P("INF3862 — Plataformas Big Data para Data Science", sty["Cover"]))
    story.append(P("Entrega 3 · Datos para modelamiento y arquitectura final", sty["Cover"]))
    story.append(P(
        "Estudiante: Karina Oportus · Magíster en Estadística. "
        "Caso: recomendar la próxima comida según el balance del día y el tipo de actividad. "
        f"Tabla de modelamiento construida en {n(datos['segundos'], 1)} s.",
        sty["Meta"],
    ))

    story.append(P("1. Lo esencial de la E1 y la E2", sty["H"]))
    story.append(P("Objetivo, fuentes y recepción (E1)", sty["H2"]))
    story.append(P(
        "<b>Producto.</b> A una persona que vinculó su reloj, la app le sugiere la próxima comida. "
        "La decisión que apoya es qué cocinar ahora. La banda de kcal sale del balance del día "
        "(kcal gastadas según el reloj menos kcal ya comidas). Después de correr o de fuerza, "
        "las recetas con al menos 20 g de proteína suben en el ranking. La sugerencia puede "
        "esperar al lote horario del reloj; un error de unas decenas de kcal no cambia la "
        "receta, un día partido o una sesión contada dos veces sí.",
        sty["B"],
    ))
    story.append(tabla(
        ["Fuente", "Un registro es", "Volumen del extracto", "Cómo llega"],
        [
            ["Recetas Food.com", "Una receta con nutrición y porciones", "522.517 recetas, ~170 MB Parquet",
             "Carga batch del catálogo. Columnas de lista."],
            ["Reseñas Food.com", "Una calificación de un usuario", "1.401.982 reseñas, 271.907 usuarios",
             "Batch. Sirven para estimar la escala; el ranking usa el rating ya agregado."],
            ["Mediciones del reloj", "Un punto de FC, pasos y kcal", "15,5 millones en 61 días, 110 MB gz",
             "Lote por sincronización (JSONL por hora de recepción). Dos esquemas, atrasos y reintentos."],
            ["Dispositivos, comidas, sesiones", "Un reloj, una comida, una actividad",
             "315 relojes / 300 usuarios; 22.106 comidas; 4.840 sesiones",
             "Transacción desde la app (comida, vínculo). Sesiones en JSONL."],
        ],
        [3.3 * cm, 4.0 * cm, 4.9 * cm, 6.0 * cm],
        sty,
    ))
    story.append(P("Tabla 1. Fuentes del caso. El crudo se interpreta al leer (schema-on-read).", sty["Cap"]))
    story.append(P("Modelo de datos (E1)", sty["H2"]))
    story.append(P(
        "<b>Operacional.</b> Relacional: usuario, receta, comida, dispositivo y sesión. La regla "
        "transaccional es un solo reloj activo por usuario: vincular uno nuevo desvincula el "
        "anterior en la misma transacción, porque dos relojes activos duplicarían pasos y kcal. "
        "Las mediciones no viven como filas calientes del OLTP: son append-only y de alta "
        "cardinalidad. La «kcal de hoy» de la app se sirve de un acumulado diario mantenido al "
        "ingerir el lote, no de una consulta analítica.",
        sty["B"],
    ))
    story.append(P(
        "<b>Analítico.</b> Lakehouse: el crudo en almacenamiento de objetos y el analítico en "
        "Parquet columnar. El hecho principal es <i>hecho_usuario_dia</i> (una fila por usuario y "
        "día, con kcal ingeridas y gastadas, pasos, minutos y tipo de actividad), con un hecho a "
        "grano comida y las dimensiones fecha, usuario, receta y actividad. La partición es por "
        "fecha, porque las consultas filtran ventanas de días.",
        sty["B"],
    ))
    story.append(P("Pipeline, calidad, formato y escala (E2)", sty["H2"]))
    story.append(P(
        "<b>ELT en capas.</b> El lote del reloj se guarda como llega (bronze, JSONL.gz), se "
        "limpia y unifica al leer en DuckDB (silver, Parquet particionado por fecha) y se "
        "publica el hecho y las dimensiones (gold). Se eligió ELT porque los dos modelos de reloj "
        "nombran distinto los mismos campos, la carpeta es la hora de recepción y no la del "
        "evento, y las reglas cambian: con el bronze intacto se reprocesa sin pedir el lote otra vez.",
        sty["B"],
    ))
    dag = ROOT / "entregas" / "E2" / "anexos" / "dag.png"
    if dag.exists():
        story.append(Image(str(dag), width=15.0 * cm, height=5.6 * cm))
        story.append(P(
            "Figura 1. DAG de la E2. El reloj entra cada hora; el gold cierra una vez al día "
            "y rehace los últimos 5 días de evento.",
            sty["Cap"],
        ))
    story.append(P(
        "<b>Idempotencia y calidad.</b> La medición queda en una fila por (device_id, ts_medicion), "
        "con la recepción más nueva, y la partición se borra y se reescribe: reintentar no duplica. "
        f"En la muestra eso saca {n(reglas['R3'])} reintentos. {n(reglas['R4'])} frecuencias "
        "cardíacas nulas se conservan, porque pasos y kcal siguen sumando; "
        f"{n(reglas['R8'])} mediciones llegan con más de 6 h de atraso y van a la partición de "
        "su evento. El watermark de 5 días cubre el atraso máximo medido (4,5 días).",
        sty["B"],
    ))
    story.append(P(
        "<b>Formato.</b> La misma agregación diaria lee "
        f"{n(b['bytes_csv'] / 1e6, 1)} MB en CSV ({n(b['csv_un_dia']['mediana_s'], 3)} s) y "
        f"{n(b['bytes_parquet'] / 1e6, 1)} MB en Parquet ({n(b['parquet_un_dia']['mediana_s'], 3)} s): "
        "el columnar solo descomprime las columnas pedidas. Con filtro de fecha, el silver "
        f"particionado abre {archivos} archivos y lee {n(b['bytes_particion_dia'] / 1e6, 1)} MB.",
        sty["B"],
    ))
    story.append(P(
        "<b>Escala.</b> Con los 271.907 usuarios de reseñas con reloj, el año serían unos "
        f"{n(e['un_anio_todos_los_usuarios']['parquet_gb'], 0)} GB de mediciones en Parquet; en el "
        f"escenario ×100, unos {n(e['por_cien']['parquet_gb'] / 1000, 0)} TB. Con 300 relojes, "
        "tres años caben en unos 2 GB y el pipeline termina en segundos en una máquina. La "
        "conclusión de la E2 fue «no todavía» para el procesamiento distribuido, y la arquitectura "
        "de esta entrega parte de ahí.",
        sty["B"],
    ))

    story.append(P("2. Qué cambia en esta entrega", sty["H"]))
    story.append(P(
        "El pipeline de la E3 es el de la E2 evolucionado (entregas/E3/src/e3_pipeline.py). La "
        "carpeta de la E2 queda como se evaluó. Hay tres correcciones de datos y un cambio de "
        "grano para el modelo. El hecho del día suma mediciones y comidas que todavía no ocurrieron "
        "cuando hay que recomendar; entrenar con esa fila filtraría el futuro. La fila del modelo "
        "es la comida, armada solo con lo ya conocido en ese instante.",
        sty["B"],
    ))
    story.append(P(
        f"<b>Sesiones (R13).</b> El JSONL trae copias idénticas del mismo session_id. Se descartan "
        f"{n(c['sesiones_duplicadas'])} y quedan {n(c['sesiones_silver'])}. Si se sumaran, los "
        "minutos de correr o de fuerza saldrían el doble y el bonus de proteína se activaría con "
        "una sesión fantasma.",
        sty["B"],
    ))
    story.append(P(
        f"<b>Comidas (R14).</b> Hay {n(c['comidas_repetidas'])} pares con el mismo usuario, la "
        "misma receta y las mismas porciones, otro comida_id, y entre 1 y 19 segundos de "
        "diferencia. Se conserva la primera; el umbral es 60 segundos. Cada una trae su propio id, "
        "por eso la E2 las contó como platos distintos y el balance sumaba esas kcal dos veces. "
        f"Quedan {n(c['comidas_silver'])} comidas en silver.",
        sty["B"],
    ))
    dl = c["dia_local_distinto_utc"]
    story.append(P(
        "<b>Día local (R15).</b> Los relojes están en America/New_York, Chicago, Denver y "
        "Los Ángeles. La E2 partía el día a la medianoche UTC, así que una comida a las 21:00 en "
        "Nueva York caía en el día siguiente. Ahora la fecha de la partición y del hecho es la "
        f"de la zona del reloj. Cambian de día {n(dl['mediciones'])} mediciones, "
        f"{n(dl['comidas'])} comidas y {n(dl['sesiones'])} sesiones. Las tres consultas de la E1 "
        "se rehacen sobre ese gold en el notebook.",
        sty["B"],
    ))

    story.append(P("3. Dataset para el objetivo", sty["H"]))
    story.append(P("¿Cuál es la unidad, la variable objetivo y las variables?", sty["H2"]))
    story.append(P(
        f"<b>Unidad:</b> una fila por comida ya deduplicada, con reloj y con porciones publicadas "
        f"en la receta. De las {n(md['comidas_en_ventana'])} comidas entre el 1 y el 14 de enero "
        f"de 2008 (día local) quedan {n(md['filas'])}. Se dejan fuera "
        f"{n(md['fuera_por_servings_imputado'])} cuya receta no trae porciones (la E2 las imputaba "
        f"a 1 para no anular el balance; esa imputación multiplica la receta entera y no es una "
        f"etiqueta) y {n(md['fuera_sin_kcal'])} sin calorías utilizables. La tabla queda en el "
        "gold, como gold/modelado.parquet.",
        sty["B"],
    ))
    story.append(P(
        "<b>Objetivo:</b> las kcal de la comida que la persona registra "
        "(porciones por calorías de la receta, dividido las porciones publicadas). No se predice "
        "el id de la receta. El número sirve para fijar la banda de la recomendación, que en la "
        "E2 quedó entre 150 y 750 kcal. El promedio de entrenamiento es "
        f"{n(m['kcal_media_train'], 1)} kcal.",
        sty["B"],
    ))
    story.append(tabla(
        ["Variable", "Tabla y transformación", "Disponible al recomendar"],
        [
            ["pasos_3h", "silver de mediciones: suma de pasos en las 3 horas previas a la comida.", "Sí. Es la ventana temporal."],
            ["kcal_reloj_3h", "silver de mediciones: suma de kcal en esas mismas 3 horas.", "Sí."],
            ["kcal_reloj_hoy", "silver de mediciones: kcal desde la medianoche local hasta la comida.", "Sí. No incluye el resto del día."],
            ["kcal_previas_hoy", "silver de comidas: suma de kcal de las comidas anteriores del mismo día local.", "Sí."],
            ["hora_local", "silver de comidas: hora de fecha_hora en la zona del reloj.", "Sí."],
            ["minutos_desde_sesion", "silver de sesiones: minutos desde la última sesión ya terminada. Sin sesión: 24 h.", "Sí."],
            ["es_correr_o_fuerza", "silver de sesiones: 1 si esa sesión fue correr o fuerza y terminó hace 6 h o menos.",
             f"Sí. {n(md['con_correr_o_fuerza'])} filas en la muestra."],
            ["kcal_media_pasada", "silver de comidas: promedio de las comidas anteriores del usuario. La primera usa el promedio de entrenamiento.", "Sí. Solo el pasado."],
        ],
        [3.3 * cm, 8.6 * cm, 6.3 * cm],
        sty,
    ))
    story.append(P(
        f"Tabla 2. Ocho variables. {n(md['con_ventana_3h'])} filas tienen medición en las 3 horas "
        "previas; si no hay, los pasos y las kcal de esa ventana quedan en cero.",
        sty["Cap"],
    ))
    story.append(P("Fuga, separación temporal y versión", sty["H2"]))
    story.append(P(
        "No entran a la fila la receta de esta comida, sus kcal, su proteína ni su rating: eso "
        "es lo que la persona está por elegir. Tampoco entra el hecho usuario-día de la E2, "
        "porque cierra el día con comidas y pasos posteriores. El promedio histórico se calcula "
        "con las comidas anteriores a esta fila, no con el futuro.",
        sty["B"],
    ))
    story.append(P(
        f"La separación es temporal, no aleatoria. Entran al ajuste las comidas con día local "
        f"anterior al {m['corte']} ({n(m['n_train'])} filas). La evaluación es del {m['corte']} "
        f"al 14 de enero ({n(m['n_test'])} filas). Los coeficientes no ven esas filas.",
        sty["B"],
    ))
    story.append(P(
        "Para rehacer este dataset en seis meses hacen falta los mismos archivos de Canvas, "
        "la ventana de recepción 2008-01-01 a 2008-01-14, el umbral de 60 segundos y el corte "
        f"{m['corte']}. El script entregas/E3/src/e3_pipeline.py fija esos tres números. "
        "En una corrida local, el Parquet de salida_e3/gold/modelado.parquet se regenera y no se "
        "versiona. En producción la misma tabla viviría en Delta o Iceberg, y la versión usada "
        "para entrenar (time travel a esa fecha) se guardaría junto al modelo. Hoy el identificador "
        "de versión es el commit de git más esas fechas de corte.",
        sty["B"],
    ))

    story.append(P("4. Modelo base y referencia trivial", sty["H"]))
    story.append(P(
        "El modelo es una regresión lineal por mínimos cuadrados, con las ocho variables "
        "estandarizadas con la media y el desvío del entrenamiento. La referencia trivial son "
        "dos promedios históricos: el promedio global del entrenamiento "
        f"({n(m['kcal_media_train'], 1)} kcal para todas las filas de evaluación) y el promedio "
        "de las comidas anteriores de ese usuario. No se eligió el modelo por el error. El "
        "resultado es que casi no mejora la referencia.",
        sty["B"],
    ))
    story.append(tabla(
        ["Predicción en evaluación", "MAE (kcal)"],
        [
            ["Promedio global del entrenamiento", n(m["mae_test_promedio_global"], 1)],
            ["Promedio histórico del usuario", n(m["mae_test_promedio_usuario"], 1)],
            ["Regresión lineal", n(m["mae_test_modelo"], 1)],
        ],
        [12.2 * cm, 6.0 * cm],
        sty,
    ))
    story.append(P(
        "Tabla 3. Error absoluto medio en las comidas del 10 al 14 de enero. "
        f"En entrenamiento el modelo tiene MAE {n(m['mae_train_modelo'], 1)}: no hay una brecha "
        "grande con la evaluación, así que no está memorizando la muestra.",
        sty["Cap"],
    ))
    story.append(Image(str(ANEXOS / "mae_test.png"), width=12.2 * cm, height=6.2 * cm))
    story.append(Spacer(1, 0.15 * cm))
    story.append(P("Figura 2. El modelo empata con predecir el promedio.", sty["Cap"]))
    top = m["coeficientes"][:3]
    story.append(P(
        f"La regresión baja el MAE de {n(m['mae_test_promedio_global'], 1)} a "
        f"{n(m['mae_test_modelo'], 1)} kcal. Es un empate: un plato típico de esta muestra "
        f"anda por las {n(m['kcal_media_train'], 0)} kcal y el error sigue siendo de ese orden. "
        f"El promedio del propio usuario sale peor ({n(m['mae_test_promedio_usuario'], 1)}), "
        "porque muchas personas tienen pocas comidas y ese promedio se mueve de más. "
        f"Los coeficientes más grandes, en desvíos del entrenamiento, son {top[0]['feature']} "
        f"({n(top[0]['coef_por_desvio'], 1)} kcal), {top[1]['feature']} "
        f"({n(top[1]['coef_por_desvio'], 1)}) y {top[2]['feature']} "
        f"({n(top[2]['coef_por_desvio'], 1)}). Correr o fuerza aparece en solo "
        f"{n(md['con_correr_o_fuerza'])} filas: no alcanza para afirmar que después de esa "
        "sesión la comida tenga más o menos kcal. El bonus de proteína de la E2 se mantiene "
        "como regla del producto, no como resultado de este ajuste.",
        sty["B"],
    ))
    story.append(P(
        "Consecuencia para el producto: la banda de la próxima comida sigue saliendo del "
        "balance (kcal del reloj menos kcal ya comidas, con el techo de 150 a 750 de la E2), "
        "no de esta regresión. El dataset queda listo para reentrenar cuando haya más historia. "
        "Publicar el modelo hoy no cambia la recomendación.",
        sty["B"],
    ))

    story.append(P("5. Arquitectura final", sty["H"]))
    story.append(Image(str(ANEXOS / "arquitectura.png"), width=16.4 * cm, height=12.1 * cm))
    story.append(P(
        "Figura 3. Capas de la arquitectura y la plataforma de cada una. "
        "La flecha es el camino de un dato, de la fuente a la recomendación.",
        sty["Cap"],
    ))
    story.append(tabla(
        ["Capa", "Alternativa", "Ventaja", "Desventaja"],
        [
            [
                "Almacenamiento operacional",
                "PostgreSQL, elegida",
                "Un solo reloj activo cabe en una transacción, con commit o rollback.",
                "Hay que administrar la base. A este volumen eso es un servicio pequeño.",
            ],
            [
                "Almacenamiento operacional",
                "MongoDB",
                "El documento del usuario acepta un campo nuevo sin migración.",
                "Dos relojes activos no se excluyen solos. La transacción de la E1 hay que simularla.",
            ],
            [
                "Almacenamiento analítico",
                "S3 + Delta, elegida",
                "El bronze queda como llega. El gold tiene time travel: la versión del modelo apunta a una fecha.",
                "El esquema de silver y gold, y el job que los escribe, los mantenemos nosotros.",
            ],
            [
                "Almacenamiento analítico",
                "BigQuery",
                "Se consulta en SQL sin operar la máquina del job.",
                "Con 300 relojes se paga un warehouse. La E2 mostró que el día cabe en una máquina. Se justifica cerca de los 272 mil relojes.",
            ],
            [
                "Procesamiento y modelo",
                "Cron en una VM + git, elegida",
                "Un job diario y un modelo que empata con el promedio. El commit y el corte identifican la versión.",
                "No hay una pantalla para comparar experimentos. Con un solo modelo no hace falta.",
            ],
            [
                "Procesamiento y modelo",
                "Airflow + MLflow",
                "El DAG queda declarado y cada entrenamiento queda registrado con sus métricas.",
                "Dos servicios más, para una corrida al día y un modelo que hoy no mejora el promedio.",
            ],
        ],
        [3.3 * cm, 3.5 * cm, 5.7 * cm, 5.7 * cm],
        sty,
    ))
    story.append(P(
        "Tabla 4. Tres capas, dos alternativas cada una, con ventaja, desventaja y la elegida.",
        sty["Cap"],
    ))
    story.append(P(
        "<b>Costo.</b> Decenas de dólares al mes: un PostgreSQL pequeño, S3 con pocos GB "
        "(tres años de estos 300 relojes son unos 2 GB) y una máquina que corre el job diario. "
        "Lo que mueve el costo es el número de relojes, no el catálogo. Cerca de los 272 mil "
        "usuarios de reseñas el año analítico anda por los 620 GB y el gasto pasa a cientos "
        "de dólares si se enciende un warehouse. Miles de dólares, con un clúster siempre "
        "prendido, no corresponden a este caso hoy.",
        sty["B"],
    ))
    story.append(P(
        "<b>Qué no entra todavía.</b> Spark, porque la E2 mostró que el día de 300 relojes "
        "se agrega en una máquina. Kafka, porque el reloj ya llega en lotes por hora y el "
        "atraso se resuelve rehaciendo los últimos 5 días. Una feature store: las ocho "
        "variables se calculan en el mismo job, no las pide un servicio online aparte. Un "
        "endpoint de modelo: la banda la calcula la app con el agregado del día, que vive en "
        "PostgreSQL para no barrer las mediciones en cada apertura.",
        sty["B"],
    ))

    story.append(P("6. Operación y gobierno", sty["H"]))
    story.append(P(
        "<b>Actualización.</b> Una comida o un cambio de reloj se ve en PostgreSQL al hacer "
        "commit. El reloj llega en un lote horario a S3. El job diario rehace el gold de los "
        "últimos 5 días (el atraso máximo medido en la E2 fue 4,5 días) y refresca la tabla "
        "de modelamiento. El dashboard de hoy no espera ese job: lee el acumulado del "
        "operacional. El modelo, si algún día se publica, usa la corrida de la noche anterior.",
        sty["B"],
    ))
    story.append(P(
        "<b>Recuperación.</b> Volver a correr un lote no duplica. La medición queda en una "
        "fila por (device_id, ts_medicion), conservando la recepción más nueva, y la partición "
        "del día se borra y se escribe de nuevo. La sesión queda en una fila por session_id. "
        "La comida repetida a menos de 60 segundos se queda con la primera. Si el job muere "
        "a la mitad, el reintento reemplaza la partición incompleta.",
        sty["B"],
    ))
    story.append(P(
        "<b>Trazabilidad.</b> Cada entrenamiento guarda el commit de git, el corte temporal, "
        "el umbral de 60 segundos y las métricas de la tabla 3. En producción se agrega la "
        "versión Delta o Iceberg de la tabla de modelamiento. Una predicción guarda esos dos "
        "identificadores: datos y modelo. Con eso se reconstruye la fila seis meses después.",
        sty["B"],
    ))
    story.append(P(
        "<b>Monitoreo.</b> Cada semana, MAE del modelo contra el promedio global en las "
        "comidas nuevas. Se reentrena si durante dos semanas el modelo no mejora ese promedio, "
        "o si cambia el mix (más relojes en otra zona, otra tasa de sesiones). Al lado se "
        "vigilan las señales de la E2: proporción de frecuencia cardíaca nula y atraso de los "
        "lotes. Esas no son el error del modelo, pero si se disparan la tabla de entrenamiento "
        "dejó de parecerse a la de esta entrega.",
        sty["B"],
    ))
    story.append(P(
        "<b>Accesos.</b> Pasos, kcal y frecuencia cardíaca son datos de salud. Cada persona "
        "ve solo los suyos. El entrenamiento usa AuthorId, sin nombre ni texto de reseña. "
        "Las recetas son públicas. Quien analiza calidad puede leer el silver de mediciones; "
        "el resto de la app no. El bronze no se abre desde la recomendación.",
        sty["B"],
    ))
    story.append(P(
        "<b>GenAI, no incluido.</b> Un asistente podría redactar la sugerencia recuperando "
        "el balance del día y las recetas que ya caen en la banda de kcal, sin inventar "
        "nutrición fuera del catálogo. Se evaluaría con un conjunto fijo de preguntas: si "
        "cita las kcal del día y si nombra una proteína que la receta no tiene. No hace falta "
        "para la recomendación actual, que es un ranking determinístico.",
        sty["B"],
    ))

    story.append(P("7. Coherencia y decisiones que cambian", sty["H"]))
    story.append(P(
        "El objetivo no cambió desde la E1, y cada pieza de esta entrega responde a él. El modelo "
        "operacional de la E1 sigue en PostgreSQL, con su regla de un solo reloj activo. El "
        "lakehouse de la E1 es el S3 con Delta de la arquitectura. El pipeline ELT de la E2 es el "
        "mismo job diario, ahora con las correcciones. La escala de la E2 justifica que no haya "
        "clúster.",
        sty["B"],
    ))
    story.append(tabla(
        ["Decisión", "Antes", "En la E3", "Por qué"],
        [
            ["Corte del día", "Medianoche UTC (E2)", "Zona del reloj",
             "A las 21:00 en Nueva York el día UTC ya es el siguiente y el balance de hoy quedaba partido."],
            ["Sesiones y comidas", "Cada fila contada (E2)", "Una por session_id; una de cada par a menos de 60 s",
             f"{n(c['sesiones_duplicadas'])} sesiones y {n(c['comidas_repetidas'])} comidas duplicaban minutos y kcal."],
            ["Grano para entrenar", "Usuario-día (E1)", "Comida",
             "El día cierra con comidas y pasos que todavía no ocurrieron al recomendar."],
            ["Porciones nulas", "Imputadas a 1 (E2)", "Fuera del modelo",
             "La imputación multiplica la receta entera; sirve para no anular el balance, no como etiqueta."],
            ["Banda de la recomendación", "Balance del día (E2)", "Se mantiene",
             "La regresión empata con el promedio; no cambia la sugerencia."],
        ],
        [3.2 * cm, 3.4 * cm, 4.1 * cm, 7.5 * cm],
        sty,
    ))
    story.append(P(
        "Tabla 5. Decisiones que cambian. El detalle está en decisiones.md, con fecha 2026-12-13.",
        sty["Cap"],
    ))
    doc.build(story)
    print(f"OK {E3 / 'informe.pdf'}")


if __name__ == "__main__":
    construir()
