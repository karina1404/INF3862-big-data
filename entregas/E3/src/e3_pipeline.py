"""Pipeline E3: el de la E2 (bronze → silver → gold) más la tabla de modelamiento.

ELT con DuckDB en local, sobre la misma muestra de la E2. Respecto de esa
entrega: una fila por session_id, una sola de las comidas repetidas a menos de
60 s, y el día en la zona del reloj en lugar del día UTC. El gold suma la tabla
de modelamiento (una fila por comida) y se entrena un modelo base.

Salida: salida_e3/ (no se versiona) y entregas/E3/anexos/resultados.json.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import date, timedelta
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SALIDA = ROOT / "salida_e3"
ANEXOS = ROOT / "entregas" / "E3" / "anexos"
RESULTADOS = ANEXOS / "resultados.json"

VENTANA_INICIO = date(2008, 1, 1)
VENTANA_FIN = date(2008, 1, 14)
# Día interior de la ventana: los lotes hasta el 14 alcanzan a cubrir atrasos
# de este día (el atraso máximo observado cabe en pocos días).
FECHA_Q5 = date(2008, 1, 7)
UMBRAL_ATRASO_S = 6 * 3600
# Dos registros de la misma comida llegan a 1-19 s; 60 s deja margen sin juntar dos platos reales.
UMBRAL_COMIDA_S = 60
# Evaluación: comidas del 10 al 14 de enero (día local). El ajuste solo ve el 1 al 9.
CORTE_MODELO = date(2008, 1, 10)
SIN_SESION_MIN = 24 * 60
FEATURES = [
    "pasos_3h",
    "kcal_reloj_3h",
    "hora_local",
    "kcal_previas_hoy",
    "kcal_reloj_hoy",
    "minutos_desde_sesion",
    "es_correr_o_fuerza",
    "kcal_media_pasada",
]

# Inventario del extracto completo (LEEME del curso / E1). Sirve para escalar,
# no para la muestra que procesa el notebook.
USUARIOS_RELOJ_EXTRACTO = 300
USUARIOS_FOODCOM = 271_907
MEDICIONES_EXTRACTO = 15_540_132
DIAS_EXTRACTO = 61


def resolver_datos() -> Path:
    """Ubica el paquete de Canvas sin subirlo al repositorio."""
    candidatos = []
    if os.environ.get("DATOS_DIR"):
        candidatos.append(Path(os.environ["DATOS_DIR"]))
    candidatos.append(ROOT / "datos_proyecto_INF3862" / "datos_proyecto_INF3862")
    for path in candidatos:
        if (path / "foodcom" / "recipes.parquet").exists() and (
            path / "wearable" / "dispositivos.csv"
        ).exists():
            return path
    buscados = "\n".join(f"  - {p}" for p in candidatos)
    raise FileNotFoundError(
        "No están los datos del curso. Descomprima el ZIP de Canvas o defina DATOS_DIR.\n"
        f"Rutas probadas:\n{buscados}"
    )


def _sql_path(path: Path) -> str:
    return path.as_posix().replace("'", "''")


def conectar() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute("SET threads = 4")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET memory_limit = '6GB'")
    return con


def dias_ventana() -> list[date]:
    n = (VENTANA_FIN - VENTANA_INICIO).days
    return [VENTANA_INICIO + timedelta(days=i) for i in range(n + 1)]


def muestra_cruda(datos: Path) -> dict:
    """Dos registros tal como llegan, uno por modelo de reloj."""
    import gzip

    med = datos / "wearable" / "mediciones" / "2008-01-02"
    pulso = None
    fitband = None
    for gz in sorted(med.glob("*.jsonl.gz")):
        with gzip.open(gz, "rt", encoding="utf-8") as handle:
            for line in handle:
                obj = json.loads(line)
                if pulso is None and "device_id" in obj:
                    pulso = obj
                if fitband is None and "dev" in obj:
                    fitband = obj
                if pulso and fitband:
                    return {"pulso_s": pulso, "fitband_2": fitband, "archivo_ejemplo": gz.name}
    return {"pulso_s": pulso, "fitband_2": fitband}


def cargar_referencias(con: duckdb.DuckDBPyConnection, datos: Path) -> None:
    recetas = _sql_path(datos / "foodcom" / "recipes.parquet")
    dispositivos = _sql_path(datos / "wearable" / "dispositivos.csv")
    comidas = _sql_path(datos / "wearable" / "comidas.csv")
    sesiones = _sql_path(datos / "wearable" / "sesiones.jsonl")

    con.execute(
        f"""
        CREATE OR REPLACE TABLE receta AS
        SELECT
            CAST(RecipeId AS BIGINT) AS recipe_id,
            Name AS nombre,
            RecipeCategory AS categoria,
            Calories AS calorias,
            ProteinContent AS proteina,
            CAST(RecipeServings AS INTEGER) AS servings,
            AggregatedRating AS rating,
            TotalTime AS tiempo_total
        FROM read_parquet('{recetas}')
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE dispositivo AS
        SELECT
            device_id,
            CAST(AuthorId AS BIGINT) AS author_id,
            modelo,
            TRY_CAST(fecha_vinculacion AS TIMESTAMPTZ) AS fecha_vinculacion,
            TRY_CAST(NULLIF(TRIM(fecha_desvinculacion), '') AS TIMESTAMPTZ) AS fecha_desvinculacion,
            zona_horaria
        FROM read_csv('{dispositivos}', header = true, all_varchar = true)
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE comida_raw AS
        SELECT
            comida_id,
            CAST(AuthorId AS BIGINT) AS author_id,
            TRY_CAST(RecipeId AS BIGINT) AS recipe_id,
            TRY_CAST(fecha_hora AS TIMESTAMPTZ) AS fecha_hora,
            TRY_CAST(porciones AS DOUBLE) AS porciones
        FROM read_csv('{comidas}', header = true, all_varchar = true)
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE sesion_raw AS
        SELECT
            session_id,
            device_id,
            tipo,
            TRY_CAST(inicio AS TIMESTAMPTZ) AS inicio,
            TRY_CAST(fin AS TIMESTAMPTZ) AS fin,
            TRY_CAST(distancia_km AS DOUBLE) AS distancia_km,
            TRY_CAST(calorias AS DOUBLE) AS calorias
        FROM read_json('{sesiones}', format = 'newline_delimited')
        """
    )


def _insertar_dia(con: duckdb.DuckDBPyConnection, dia: date, datos: Path) -> int:
    carpeta = datos / "wearable" / "mediciones" / dia.isoformat()
    archivos = sorted(carpeta.glob("*.jsonl.gz"))
    if not archivos:
        return 0
    glob = _sql_path(carpeta / "*.jsonl.gz")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP VIEW raw_dia AS
        SELECT *
        FROM read_json(
            '{glob}',
            format = 'newline_delimited',
            union_by_name = true,
            filename = true
        )
        """
    )
    cols = {row[0] for row in con.execute("DESCRIBE raw_dia").fetchall()}

    def presente(nombre: str, expr: str, tipo: str = "DOUBLE") -> str:
        if nombre not in cols:
            return f"NULL::{tipo}"
        return expr

    if "device_id" in cols and "dev" in cols:
        device = "COALESCE(device_id, dev)"
        modelo = "CASE WHEN device_id IS NOT NULL THEN 'Pulso S' ELSE 'FitBand 2' END"
    elif "device_id" in cols:
        device = "device_id"
        modelo = "'Pulso S'"
    elif "dev" in cols:
        device = "dev"
        modelo = "'FitBand 2'"
    else:
        device = "NULL"
        modelo = "NULL"

    if "ts_medicion" in cols and "timestamp" in cols:
        ts_med = """
            CASE
                WHEN ts_medicion IS NOT NULL THEN TRY_CAST(ts_medicion AS TIMESTAMPTZ)
                ELSE to_timestamp(TRY_CAST(timestamp AS DOUBLE) / 1000.0)
            END
        """
    elif "ts_medicion" in cols:
        ts_med = "TRY_CAST(ts_medicion AS TIMESTAMPTZ)"
    elif "timestamp" in cols:
        ts_med = "to_timestamp(TRY_CAST(timestamp AS DOUBLE) / 1000.0)"
    else:
        ts_med = "NULL::TIMESTAMPTZ"

    if "ts_recepcion" in cols and "received_at" in cols:
        ts_rec = "COALESCE(TRY_CAST(ts_recepcion AS TIMESTAMPTZ), TRY_CAST(received_at AS TIMESTAMPTZ))"
    elif "ts_recepcion" in cols:
        ts_rec = "TRY_CAST(ts_recepcion AS TIMESTAMPTZ)"
    elif "received_at" in cols:
        ts_rec = "TRY_CAST(received_at AS TIMESTAMPTZ)"
    else:
        ts_rec = "NULL::TIMESTAMPTZ"

    fc = presente("frecuencia_cardiaca", "TRY_CAST(frecuencia_cardiaca AS DOUBLE)")
    if "fc" in cols:
        fc_fb = "TRY_CAST(fc AS DOUBLE)"
        fc = f"COALESCE({fc}, {fc_fb})" if "frecuencia_cardiaca" in cols else fc_fb
    pasos = presente("pasos", "TRY_CAST(pasos AS DOUBLE)")
    if "steps" in cols:
        pasos_fb = "TRY_CAST(steps AS DOUBLE)"
        pasos = f"COALESCE({pasos}, {pasos_fb})" if "pasos" in cols else pasos_fb
    calorias = presente("calorias", "TRY_CAST(calorias AS DOUBLE)")
    if "kcal" in cols:
        kcal_fb = "TRY_CAST(kcal AS DOUBLE)"
        calorias = f"COALESCE({calorias}, {kcal_fb})" if "calorias" in cols else kcal_fb

    antes = con.execute("SELECT COUNT(*) FROM med_bronze").fetchone()[0]
    con.execute(
        f"""
        INSERT INTO med_bronze
        SELECT
            {device} AS device_id,
            {ts_med} AS ts_medicion,
            {ts_rec} AS ts_recepcion,
            {fc} AS fc,
            {pasos} AS pasos,
            {calorias} AS calorias,
            {modelo} AS modelo_esquema,
            filename AS archivo,
            CAST(regexp_extract(filename, '(\\d{{4}}-\\d{{2}}-\\d{{2}})', 1) AS DATE) AS fecha_recepcion_lote
        FROM raw_dia
        """
    )
    despues = con.execute("SELECT COUNT(*) FROM med_bronze").fetchone()[0]
    con.execute("DROP VIEW raw_dia")
    return int(despues - antes)


def cargar_mediciones(con: duckdb.DuckDBPyConnection, datos: Path) -> dict:
    """Carga día a día. Un mes de JSON de una vez agota la RAM de esta máquina."""
    con.execute(
        """
        CREATE OR REPLACE TABLE med_bronze (
            device_id VARCHAR,
            ts_medicion TIMESTAMPTZ,
            ts_recepcion TIMESTAMPTZ,
            fc DOUBLE,
            pasos DOUBLE,
            calorias DOUBLE,
            modelo_esquema VARCHAR,
            archivo VARCHAR,
            fecha_recepcion_lote DATE
        )
        """
    )
    por_dia = {}
    for dia in dias_ventana():
        n = _insertar_dia(con, dia, datos)
        por_dia[dia.isoformat()] = n
        print(f"  bronze {dia.isoformat()}: {n:,} filas")
    total = int(con.execute("SELECT COUNT(*) FROM med_bronze").fetchone()[0])
    return {"filas": total, "por_dia_recepcion": por_dia}


def _una(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    valor = con.execute(sql).fetchone()[0]
    return int(valor or 0)


def aplicar_calidad(con: duckdb.DuckDBPyConnection) -> dict:
    """Reglas explícitas. Cada cifra es cuántas filas toca la regla."""
    base = _una(con, "SELECT COUNT(*) FROM med_bronze")
    por_esquema = {
        row[0]: int(row[1])
        for row in con.execute(
            "SELECT modelo_esquema, COUNT(*) FROM med_bronze GROUP BY 1 ORDER BY 1"
        ).fetchall()
    }
    ts_nulo = _una(con, "SELECT COUNT(*) FROM med_bronze WHERE ts_medicion IS NULL OR device_id IS NULL")
    validas = "ts_medicion IS NOT NULL AND device_id IS NOT NULL"
    duplicados_extra = _una(
        con,
        f"""
        WITH c AS (
            SELECT COUNT(*) AS n
            FROM med_bronze
            WHERE {validas}
            GROUP BY device_id, ts_medicion
        )
        SELECT COALESCE(SUM(n - 1), 0) FROM c WHERE n > 1
        """,
    )
    fc_nula = _una(con, f"SELECT COUNT(*) FROM med_bronze WHERE {validas} AND fc IS NULL")
    fc_rango = _una(
        con,
        f"""
        SELECT COUNT(*) FROM med_bronze
        WHERE {validas} AND fc IS NOT NULL AND (fc < 30 OR fc > 220)
        """,
    )
    negativos = _una(
        con,
        f"""
        SELECT COUNT(*) FROM med_bronze
        WHERE {validas} AND (COALESCE(pasos, 0) < 0 OR COALESCE(calorias, 0) < 0)
        """,
    )
    huerfanas_device = _una(
        con,
        f"""
        SELECT COUNT(*) FROM med_bronze m
        WHERE {validas}
          AND m.device_id NOT IN (SELECT device_id FROM dispositivo)
        """,
    )
    atrasadas = _una(
        con,
        f"""
        SELECT COUNT(*) FROM med_bronze
        WHERE {validas}
          AND ts_recepcion IS NOT NULL
          AND epoch(ts_recepcion) - epoch(ts_medicion) > {UMBRAL_ATRASO_S}
        """,
    )
    otro_dia = _una(
        con,
        f"""
        SELECT COUNT(*) FROM med_bronze
        WHERE {validas}
          AND fecha_recepcion_lote IS DISTINCT FROM CAST(ts_medicion AS DATE)
        """,
    )
    esquema_distinto = _una(
        con,
        """
        SELECT COUNT(*)
        FROM med_bronze m
        JOIN dispositivo d USING (device_id)
        WHERE m.modelo_esquema IS DISTINCT FROM d.modelo
          AND m.ts_medicion IS NOT NULL
        """,
    )
    lag = con.execute(
        f"""
        SELECT
            MIN(epoch(ts_recepcion) - epoch(ts_medicion)),
            quantile_cont(epoch(ts_recepcion) - epoch(ts_medicion), 0.5),
            quantile_cont(epoch(ts_recepcion) - epoch(ts_medicion), 0.95),
            MAX(epoch(ts_recepcion) - epoch(ts_medicion))
        FROM med_bronze
        WHERE {validas} AND ts_recepcion IS NOT NULL
        """
    ).fetchone()

    # Silver de mediciones: se descarta lo inutilizable; FC nula y atraso se conservan.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE med_silver AS
        WITH base AS (
            SELECT
                m.*,
                CASE
                    WHEN m.fc IS NOT NULL AND (m.fc < 30 OR m.fc > 220) THEN NULL
                    ELSE m.fc
                END AS fc_limpia,
                epoch(m.ts_recepcion) - epoch(m.ts_medicion) > {UMBRAL_ATRASO_S} AS llegada_tardia,
                ROW_NUMBER() OVER (
                    PARTITION BY m.device_id, m.ts_medicion
                    ORDER BY m.ts_recepcion DESC NULLS LAST, m.archivo DESC
                ) AS rn
            FROM med_bronze m
            WHERE m.ts_medicion IS NOT NULL
              AND m.device_id IS NOT NULL
              AND COALESCE(m.pasos, 0) >= 0
              AND COALESCE(m.calorias, 0) >= 0
              AND m.device_id IN (SELECT device_id FROM dispositivo)
        )
        SELECT
            b.device_id,
            b.ts_medicion,
            b.ts_recepcion,
            b.fc_limpia AS fc,
            b.pasos,
            b.calorias,
            b.modelo_esquema,
            b.fecha_recepcion_lote,
            COALESCE(b.llegada_tardia, FALSE) AS llegada_tardia,
            CAST(timezone(d.zona_horaria, b.ts_medicion) AS DATE) AS fecha
        FROM base b
        JOIN dispositivo d ON d.device_id = b.device_id
        WHERE b.rn = 1
        """
    )
    silver_n = _una(con, "SELECT COUNT(*) FROM med_silver")

    # Segunda pasada: la misma transformación no duplica (idempotencia del paso).
    con.execute("CREATE OR REPLACE TABLE med_silver_2 AS SELECT * FROM med_silver")
    # Reaplicar desde bronze produce el mismo cardinal.
    n_reproceso = _una(
        con,
        """
        WITH base AS (
            SELECT device_id, ts_medicion
            FROM med_bronze m
            WHERE m.ts_medicion IS NOT NULL
              AND m.device_id IS NOT NULL
              AND COALESCE(m.pasos, 0) >= 0
              AND COALESCE(m.calorias, 0) >= 0
              AND m.device_id IN (SELECT device_id FROM dispositivo)
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY device_id, ts_medicion
                ORDER BY ts_recepcion DESC NULLS LAST, archivo DESC
            ) = 1
        )
        SELECT COUNT(*) FROM base
        """,
    )

    comidas_n = _una(con, "SELECT COUNT(*) FROM comida_raw")
    porciones_invalidas = _una(
        con, "SELECT COUNT(*) FROM comida_raw WHERE porciones IS NULL OR porciones <= 0"
    )
    comidas_huerfanas = _una(
        con,
        """
        SELECT COUNT(*) FROM comida_raw c
        ANTI JOIN receta r ON c.recipe_id = r.recipe_id
        WHERE c.porciones > 0
        """,
    )
    servings_imputados = _una(
        con,
        """
        SELECT COUNT(*)
        FROM comida_raw c
        JOIN receta r ON c.recipe_id = r.recipe_id
        WHERE c.porciones > 0
          AND (r.servings IS NULL OR r.servings <= 0)
        """,
    )
    calorias_no_positivas = _una(
        con,
        """
        SELECT COUNT(*)
        FROM comida_raw c
        JOIN receta r ON c.recipe_id = r.recipe_id
        WHERE c.porciones > 0
          AND (r.calorias IS NULL OR r.calorias <= 0)
        """,
    )
    usuarios_dos_relojes = _una(
        con,
        """
        SELECT COUNT(*) FROM (
            SELECT author_id
            FROM dispositivo
            WHERE fecha_desvinculacion IS NULL
            GROUP BY 1
            HAVING COUNT(*) > 1
        )
        """,
    )

    comidas_repetidas = _una(
        con,
        f"""
        WITH marcadas AS (
            SELECT
                fecha_hora,
                LAG(fecha_hora) OVER (
                    PARTITION BY author_id, recipe_id, porciones
                    ORDER BY fecha_hora, comida_id
                ) AS prev_ts
            FROM comida_raw
        )
        SELECT COUNT(*)
        FROM marcadas
        WHERE prev_ts IS NOT NULL
          AND epoch(fecha_hora) - epoch(prev_ts) <= {UMBRAL_COMIDA_S}
        """,
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE comida_silver AS
        WITH marcadas AS (
            SELECT
                c.*,
                LAG(c.fecha_hora) OVER (
                    PARTITION BY c.author_id, c.recipe_id, c.porciones
                    ORDER BY c.fecha_hora, c.comida_id
                ) AS prev_ts
            FROM comida_raw c
        ),
        una AS (
            SELECT * EXCLUDE (prev_ts)
            FROM marcadas
            WHERE prev_ts IS NULL
               OR epoch(fecha_hora) - epoch(prev_ts) > {UMBRAL_COMIDA_S}
        ),
        zona AS (
            SELECT
                u.comida_id,
                u.author_id,
                u.recipe_id,
                u.fecha_hora,
                u.porciones,
                COALESCE(
                    d.zona_horaria,
                    (
                        SELECT arg_max(z.zona_horaria, z.fecha_vinculacion)
                        FROM dispositivo z
                        WHERE z.author_id = u.author_id
                    )
                ) AS zona_horaria
            FROM una u
            LEFT JOIN dispositivo d
              ON d.author_id = u.author_id
             AND u.fecha_hora >= d.fecha_vinculacion
             AND (d.fecha_desvinculacion IS NULL OR u.fecha_hora < d.fecha_desvinculacion)
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY u.comida_id
                ORDER BY d.fecha_vinculacion DESC NULLS LAST
            ) = 1
        )
        SELECT
            c.comida_id,
            c.author_id,
            c.recipe_id,
            c.fecha_hora,
            c.zona_horaria,
            CAST(timezone(c.zona_horaria, c.fecha_hora) AS DATE) AS fecha,
            hour(timezone(c.zona_horaria, c.fecha_hora)) AS hora_local,
            c.porciones,
            CASE
                WHEN r.servings IS NULL OR r.servings <= 0 THEN 1
                ELSE r.servings
            END AS servings_eff,
            (r.servings IS NULL OR r.servings <= 0) AS servings_imputado,
            r.calorias AS calorias_porcion,
            r.proteina AS proteina_porcion,
            CASE
                WHEN r.calorias IS NULL OR r.calorias <= 0 THEN NULL
                ELSE c.porciones * r.calorias
                     / CASE WHEN r.servings IS NULL OR r.servings <= 0 THEN 1 ELSE r.servings END
            END AS kcal_ingesta,
            CASE
                WHEN r.proteina IS NULL THEN NULL
                ELSE c.porciones * r.proteina
                     / CASE WHEN r.servings IS NULL OR r.servings <= 0 THEN 1 ELSE r.servings END
            END AS proteina_g,
            (r.calorias IS NOT NULL AND r.calorias > 0) AS apta_balance
        FROM zona c
        JOIN receta r ON c.recipe_id = r.recipe_id
        WHERE c.porciones IS NOT NULL AND c.porciones > 0
        """
    )

    sesiones_n = _una(con, "SELECT COUNT(*) FROM sesion_raw")
    sesion_intervalo = _una(
        con,
        "SELECT COUNT(*) FROM sesion_raw WHERE fin IS NULL OR inicio IS NULL OR fin < inicio",
    )
    sesion_device = _una(
        con,
        """
        SELECT COUNT(*) FROM sesion_raw s
        ANTI JOIN dispositivo d ON s.device_id = d.device_id
        """,
    )
    dist_nula_no_fuerza = _una(
        con,
        """
        SELECT COUNT(*) FROM sesion_raw
        WHERE tipo IS DISTINCT FROM 'fuerza'
          AND distancia_km IS NULL
          AND fin >= inicio
        """,
    )
    sesiones_duplicadas = _una(
        con,
        """
        SELECT COALESCE(SUM(n - 1), 0)
        FROM (
            SELECT session_id, COUNT(*) AS n
            FROM sesion_raw
            GROUP BY 1
            HAVING COUNT(*) > 1
        )
        """,
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE sesion_silver AS
        SELECT
            s.session_id,
            s.device_id,
            d.author_id,
            s.tipo,
            s.inicio,
            s.fin,
            CAST(timezone(d.zona_horaria, s.inicio) AS DATE) AS fecha,
            s.distancia_km,
            s.calorias,
            date_diff('second', s.inicio, s.fin) / 60.0 AS minutos
        FROM sesion_raw s
        JOIN dispositivo d ON s.device_id = d.device_id
        WHERE s.fin IS NOT NULL AND s.inicio IS NOT NULL AND s.fin >= s.inicio
        QUALIFY ROW_NUMBER() OVER (PARTITION BY s.session_id ORDER BY s.inicio) = 1
        """
    )
    med_dia_local = _una(
        con, "SELECT COUNT(*) FROM med_silver WHERE fecha IS DISTINCT FROM CAST(ts_medicion AS DATE)"
    )
    comidas_dia_local = _una(
        con, "SELECT COUNT(*) FROM comida_silver WHERE fecha IS DISTINCT FROM CAST(fecha_hora AS DATE)"
    )
    sesiones_dia_local = _una(
        con, "SELECT COUNT(*) FROM sesion_silver WHERE fecha IS DISTINCT FROM CAST(inicio AS DATE)"
    )

    reglas = [
        {
            "id": "R1",
            "regla": "Unificar esquema: FitBand 2 usa dev, timestamp, fc, steps y kcal.",
            "afecta": int(por_esquema.get("FitBand 2", 0)),
            "detalle": por_esquema,
            "accion": "Se conserva la fila y se renombran columnas. Schema-on-read en bronze; schema-on-write en silver.",
        },
        {
            "id": "R2",
            "regla": "Timestamp de medición o device_id nulos (no se puede ubicar el evento).",
            "afecta": ts_nulo,
            "accion": "Se descarta.",
        },
        {
            "id": "R3",
            "regla": "Duplicado de reintento: misma clave (device_id, ts_medicion).",
            "afecta": duplicados_extra,
            "accion": "Se conserva la recepción más reciente y se descartan las copias.",
        },
        {
            "id": "R4",
            "regla": "Frecuencia cardíaca nula.",
            "afecta": fc_nula,
            "accion": "Se conserva la fila (pasos y kcal siguen siendo útiles). FC queda NULL.",
        },
        {
            "id": "R5",
            "regla": "Frecuencia cardíaca fuera de 30–220 lpm.",
            "afecta": fc_rango,
            "accion": "Se anula la FC y se conserva pasos y kcal.",
        },
        {
            "id": "R6",
            "regla": "Pasos o calorías negativos.",
            "afecta": negativos,
            "accion": "Se descarta.",
        },
        {
            "id": "R7",
            "regla": "device_id que no existe en dispositivos.",
            "afecta": huerfanas_device,
            "accion": "Se descarta: no hay usuario al cual atribuir el gasto.",
        },
        {
            "id": "R8",
            "regla": "Llegada tardía: recepción más de 6 h después de la medición.",
            "afecta": atrasadas,
            "accion": "Se conserva y se particiona por ts_medicion, no por la carpeta de recepción.",
        },
        {
            "id": "R9",
            "regla": "Comida con porciones nulas o ≤ 0.",
            "afecta": porciones_invalidas,
            "accion": "Se descarta.",
        },
        {
            "id": "R10",
            "regla": "Comida cuyo RecipeId no está en el catálogo.",
            "afecta": comidas_huerfanas,
            "accion": "Se descarta: no hay nutrición para el balance.",
        },
        {
            "id": "R11",
            "regla": "Receta con RecipeServings nulo o ≤ 0.",
            "afecta": servings_imputados,
            "accion": "Se imputa 1 porción publicada y se marca servings_imputado.",
        },
        {
            "id": "R12",
            "regla": "Receta con calorías nulas o ≤ 0.",
            "afecta": calorias_no_positivas,
            "accion": "La comida se conserva, pero no suma kcal al balance.",
        },
        {
            "id": "R13",
            "regla": "Sesión repetida: el mismo session_id aparece más de una vez (E3).",
            "afecta": sesiones_duplicadas,
            "accion": "Se conserva una fila. Las copias son idénticas; sumarlas duplica los minutos del día.",
        },
        {
            "id": "R14",
            "regla": "Comida repetida: mismo usuario, receta y porciones, otro comida_id, a menos de 60 s (E3).",
            "afecta": comidas_repetidas,
            "accion": "Se conserva la primera. El balance no suma esas kcal dos veces.",
        },
        {
            "id": "R15",
            "regla": "Día del evento en la zona del reloj, no la medianoche UTC (E3).",
            "afecta": med_dia_local + comidas_dia_local + sesiones_dia_local,
            "detalle": {
                "mediciones": med_dia_local,
                "comidas": comidas_dia_local,
                "sesiones": sesiones_dia_local,
            },
            "accion": "La fecha de la partición y del hecho es la local. Una comida a las 21:00 en Nueva York deja de caer en el día siguiente.",
        },
    ]
    return {
        "mediciones_bronze": base,
        "mediciones_silver": silver_n,
        "reproceso_mismo_cardinal": n_reproceso == silver_n,
        "cardinal_reproceso": n_reproceso,
        "por_esquema": por_esquema,
        "filas_otro_dia_evento": otro_dia,
        "esquema_distinto_del_modelo": esquema_distinto,
        "usuarios_con_dos_relojes_activos": usuarios_dos_relojes,
        "atraso_segundos": {
            "min": lag[0],
            "p50": lag[1],
            "p95": lag[2],
            "max": lag[3],
        },
        "comidas_raw": comidas_n,
        "comidas_silver": _una(con, "SELECT COUNT(*) FROM comida_silver"),
        "sesiones_raw": sesiones_n,
        "sesiones_silver": _una(con, "SELECT COUNT(*) FROM sesion_silver"),
        "sesiones_duplicadas": sesiones_duplicadas,
        "comidas_repetidas": comidas_repetidas,
        "dia_local_distinto_utc": {
            "mediciones": med_dia_local,
            "comidas": comidas_dia_local,
            "sesiones": sesiones_dia_local,
        },
        "sesion_intervalo_invalido": sesion_intervalo,
        "sesion_sin_dispositivo": sesion_device,
        "distancia_nula_no_fuerza": dist_nula_no_fuerza,
        "mediciones_fuera_de_ventana": _una(
            con,
            f"""
            SELECT COUNT(*) FROM med_silver
            WHERE fecha < DATE '{VENTANA_INICIO.isoformat()}'
               OR fecha > DATE '{VENTANA_FIN.isoformat()}'
            """,
        ),
        "reglas": reglas,
    }


def escribir_silver(con: duckdb.DuckDBPyConnection) -> dict:
    destino = SALIDA / "silver" / "mediciones"
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True, exist_ok=True)
    # Borrar y reescribir la partición deja el paso idempotente en un refresh completo.
    con.execute(
        f"""
        COPY (
            SELECT device_id, ts_medicion, ts_recepcion, fc, pasos, calorias,
                   modelo_esquema, fecha_recepcion_lote, llegada_tardia, fecha
            FROM med_silver
        )
        TO '{_sql_path(destino)}'
        (FORMAT PARQUET, PARTITION_BY (fecha), OVERWRITE_OR_IGNORE)
        """
    )
    for nombre, tabla in (
        ("dispositivos", "dispositivo"),
        ("comidas", "comida_silver"),
        ("sesiones", "sesion_silver"),
    ):
        path = SALIDA / "silver" / f"{nombre}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
        con.execute(f"COPY (SELECT * FROM {tabla}) TO '{_sql_path(path)}' (FORMAT PARQUET)")
    particiones = sorted(p.name for p in destino.iterdir() if p.is_dir())
    bytes_total = sum(p.stat().st_size for p in destino.rglob("*.parquet"))
    return {
        "directorio": str(destino.relative_to(ROOT)),
        "particiones": particiones,
        "n_particiones": len(particiones),
        "bytes": bytes_total,
        "filas": _una(con, "SELECT COUNT(*) FROM med_silver"),
    }


def construir_gold(con: duckdb.DuckDBPyConnection) -> dict:
    ini = VENTANA_INICIO.isoformat()
    fin = VENTANA_FIN.isoformat()

    con.execute(
        f"""
        CREATE OR REPLACE TABLE hecho_comida AS
        WITH ventana AS (
            SELECT
                c.comida_id,
                SUM(m.pasos) AS pasos_3h_previas,
                SUM(m.calorias) AS kcal_gastadas_3h_previas
            FROM comida_silver c
            JOIN dispositivo d ON d.author_id = c.author_id
            JOIN med_silver m
              ON m.device_id = d.device_id
             AND m.ts_medicion <= c.fecha_hora
             AND m.ts_medicion > c.fecha_hora - INTERVAL 3 HOUR
            WHERE c.fecha BETWEEN DATE '{ini}' AND DATE '{fin}'
            GROUP BY c.comida_id
        ),
        ultima AS (
            SELECT c.comida_id,
                   MIN(date_diff('minute', s.fin, c.fecha_hora)) AS minutos_desde_ultima_sesion
            FROM comida_silver c
            JOIN sesion_silver s
              ON s.author_id = c.author_id
             AND s.fin <= c.fecha_hora
            WHERE c.fecha BETWEEN DATE '{ini}' AND DATE '{fin}'
            GROUP BY c.comida_id
        )
        SELECT
            c.comida_id,
            c.author_id,
            c.recipe_id,
            c.fecha,
            c.fecha_hora,
            c.porciones,
            c.kcal_ingesta,
            c.proteina_g,
            c.servings_imputado,
            v.pasos_3h_previas,
            v.kcal_gastadas_3h_previas,
            u.minutos_desde_ultima_sesion
        FROM comida_silver c
        LEFT JOIN ventana v ON v.comida_id = c.comida_id
        LEFT JOIN ultima u ON u.comida_id = c.comida_id
        WHERE c.fecha BETWEEN DATE '{ini}' AND DATE '{fin}'
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE hecho_usuario_dia AS
        WITH med AS (
            SELECT d.author_id,
                   m.fecha,
                   SUM(m.pasos) AS pasos,
                   SUM(m.calorias) AS kcal_gastadas_medicion,
                   AVG(m.fc) AS fc_media,
                   COUNT(*) AS n_mediciones
            FROM med_silver m
            JOIN dispositivo d ON d.device_id = m.device_id
            WHERE m.fecha BETWEEN DATE '{ini}' AND DATE '{fin}'
            GROUP BY 1, 2
        ),
        com AS (
            SELECT author_id,
                   fecha,
                   SUM(CASE WHEN apta_balance THEN kcal_ingesta END) AS kcal_ingeridas,
                   COUNT(*) AS n_comidas,
                   arg_max(recipe_id, kcal_ingesta) AS recipe_id_modal
            FROM comida_silver
            WHERE fecha BETWEEN DATE '{ini}' AND DATE '{fin}'
            GROUP BY 1, 2
        ),
        ses_tipo AS (
            SELECT author_id, fecha, tipo, SUM(minutos) AS minutos, SUM(calorias) AS kcal
            FROM sesion_silver
            WHERE fecha BETWEEN DATE '{ini}' AND DATE '{fin}'
            GROUP BY 1, 2, 3
        ),
        ses AS (
            SELECT author_id,
                   fecha,
                   SUM(minutos) AS minutos_actividad,
                   SUM(kcal) AS kcal_gastadas_sesion,
                   COUNT(*) AS n_sesiones,
                   arg_max(tipo, minutos) AS tipo_actividad_principal
            FROM ses_tipo
            GROUP BY 1, 2
        ),
        llaves AS (
            SELECT author_id, fecha FROM med
            UNION
            SELECT author_id, fecha FROM com
            UNION
            SELECT author_id, fecha FROM ses
        )
        SELECT
            k.author_id,
            k.fecha,
            COALESCE(c.kcal_ingeridas, 0) AS kcal_ingeridas,
            COALESCE(m.kcal_gastadas_medicion, 0) AS kcal_gastadas_medicion,
            COALESCE(s.kcal_gastadas_sesion, 0) AS kcal_gastadas_sesion,
            COALESCE(m.pasos, 0) AS pasos,
            COALESCE(s.minutos_actividad, 0) AS minutos_actividad,
            COALESCE(c.n_comidas, 0) AS n_comidas,
            COALESCE(s.n_sesiones, 0) AS n_sesiones,
            m.fc_media,
            COALESCE(m.kcal_gastadas_medicion, 0) - COALESCE(c.kcal_ingeridas, 0) AS deficit_kcal,
            COALESCE(s.tipo_actividad_principal, 'sedentario') AS tipo_actividad_principal,
            c.recipe_id_modal,
            COALESCE(m.n_mediciones, 0) AS n_mediciones
        FROM llaves k
        LEFT JOIN med m USING (author_id, fecha)
        LEFT JOIN com c USING (author_id, fecha)
        LEFT JOIN ses s USING (author_id, fecha)
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE dim_fecha AS
        SELECT
            CAST(d AS DATE) AS fecha,
            date_trunc('week', d)::DATE AS semana,
            month(d) AS mes,
            dayofweek(d) IN (0, 6) AS fin_de_semana
        FROM generate_series(DATE '{ini}', DATE '{fin}', INTERVAL 1 DAY) t(d)
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_usuario AS
        SELECT
            author_id,
            arg_max(zona_horaria, fecha_vinculacion) AS zona_horaria,
            arg_max(modelo, CASE WHEN fecha_desvinculacion IS NULL THEN 1 ELSE 0 END) AS modelo_actual,
            MIN(fecha_vinculacion) AS fecha_alta_reloj,
            COUNT(*) AS n_relojes
        FROM dispositivo
        GROUP BY author_id
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_receta AS
        SELECT
            recipe_id,
            nombre,
            categoria,
            calorias,
            proteina,
            servings,
            rating,
            tiempo_total,
            (calorias IS NOT NULL AND calorias > 0 AND proteina IS NOT NULL) AS apta_recomendacion
        FROM receta
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_actividad AS
        SELECT * FROM (VALUES
            ('caminar', TRUE),
            ('correr', TRUE),
            ('bicicleta', TRUE),
            ('fuerza', FALSE),
            ('sedentario', FALSE)
        ) v(tipo, usa_distancia)
        """
    )

    gold = SALIDA / "gold"
    hecho_dir = gold / "hecho_usuario_dia"
    if hecho_dir.exists():
        shutil.rmtree(hecho_dir)
    hecho_dir.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"""
        COPY (SELECT * FROM hecho_usuario_dia)
        TO '{_sql_path(hecho_dir)}'
        (FORMAT PARQUET, PARTITION_BY (fecha), OVERWRITE_OR_IGNORE)
        """
    )
    for nombre in ("hecho_comida", "dim_fecha", "dim_usuario", "dim_receta", "dim_actividad"):
        path = gold / f"{nombre}.parquet"
        if path.exists():
            path.unlink()
        con.execute(f"COPY (SELECT * FROM {nombre}) TO '{_sql_path(path)}' (FORMAT PARQUET)")

    return {
        "hecho_usuario_dia": _una(con, "SELECT COUNT(*) FROM hecho_usuario_dia"),
        "hecho_comida": _una(con, "SELECT COUNT(*) FROM hecho_comida"),
        "dim_usuario": _una(con, "SELECT COUNT(*) FROM dim_usuario"),
        "dim_receta": _una(con, "SELECT COUNT(*) FROM dim_receta"),
        "dim_fecha": _una(con, "SELECT COUNT(*) FROM dim_fecha"),
        "dim_actividad": _una(con, "SELECT COUNT(*) FROM dim_actividad"),
        "bytes_hecho_usuario_dia": sum(p.stat().st_size for p in hecho_dir.rglob("*.parquet")),
        "bytes_dim_receta": (gold / "dim_receta.parquet").stat().st_size,
        "usuarios_en_hecho": _una(con, "SELECT COUNT(DISTINCT author_id) FROM hecho_usuario_dia"),
        "comidas_con_ventana_3h": _una(
            con, "SELECT COUNT(*) FROM hecho_comida WHERE pasos_3h_previas IS NOT NULL"
        ),
    }


def construir_modelado(con: duckdb.DuckDBPyConnection) -> dict:
    """Tabla de modelamiento en gold: una fila por comida, con lo conocido antes de comer."""
    ini = VENTANA_INICIO.isoformat()
    fin = VENTANA_FIN.isoformat()
    base = f"FROM comida_silver WHERE fecha BETWEEN DATE '{ini}' AND DATE '{fin}'"
    en_ventana = _una(con, f"SELECT COUNT(*) {base}")
    imputadas = _una(con, f"SELECT COUNT(*) {base} AND servings_imputado")
    sin_kcal = _una(con, f"SELECT COUNT(*) {base} AND NOT servings_imputado AND kcal_ingesta IS NULL")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE modelado AS
        WITH c AS (
            SELECT *
            {base}
              AND NOT servings_imputado
              AND kcal_ingesta IS NOT NULL
        ),
        prev AS (
            SELECT
                c.*,
                COALESCE(
                    SUM(kcal_ingesta) OVER (
                        PARTITION BY author_id, fecha
                        ORDER BY fecha_hora, comida_id
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    ),
                    0
                ) AS kcal_previas_hoy,
                AVG(kcal_ingesta) OVER (
                    PARTITION BY author_id
                    ORDER BY fecha_hora, comida_id
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ) AS kcal_media_pasada
            FROM c
        ),
        reloj AS (
            SELECT
                p.comida_id,
                SUM(m.pasos) FILTER (WHERE m.ts_medicion > p.fecha_hora - INTERVAL 3 HOUR) AS pasos_3h,
                SUM(m.calorias) FILTER (WHERE m.ts_medicion > p.fecha_hora - INTERVAL 3 HOUR) AS kcal_reloj_3h,
                SUM(m.calorias) FILTER (WHERE m.fecha = p.fecha) AS kcal_reloj_hoy
            FROM prev p
            JOIN dispositivo d ON d.author_id = p.author_id
            JOIN med_silver m
              ON m.device_id = d.device_id
             AND m.ts_medicion <= p.fecha_hora
             AND m.ts_medicion > p.fecha_hora - INTERVAL 30 HOUR
            GROUP BY p.comida_id
        ),
        ses AS (
            SELECT
                p.comida_id,
                arg_min(s.tipo, p.fecha_hora - s.fin) AS tipo_ultima,
                MIN(date_diff('minute', s.fin, p.fecha_hora)) AS minutos_desde_sesion
            FROM prev p
            JOIN sesion_silver s
              ON s.author_id = p.author_id
             AND s.fin <= p.fecha_hora
            GROUP BY p.comida_id
        )
        SELECT
            p.comida_id,
            p.author_id,
            p.fecha_hora,
            p.fecha,
            p.zona_horaria,
            p.hora_local,
            p.kcal_ingesta,
            p.kcal_previas_hoy,
            p.kcal_media_pasada,
            COALESCE(r.pasos_3h, 0) AS pasos_3h,
            COALESCE(r.kcal_reloj_3h, 0) AS kcal_reloj_3h,
            COALESCE(r.kcal_reloj_hoy, 0) AS kcal_reloj_hoy,
            r.pasos_3h IS NOT NULL AS tiene_ventana_3h,
            COALESCE(s.minutos_desde_sesion, {SIN_SESION_MIN}) AS minutos_desde_sesion,
            CASE
                WHEN s.minutos_desde_sesion <= 360 AND s.tipo_ultima IN ('correr', 'fuerza') THEN 1
                ELSE 0
            END AS es_correr_o_fuerza,
            p.fecha < DATE '{CORTE_MODELO.isoformat()}' AS es_entrenamiento
        FROM prev p
        LEFT JOIN reloj r ON r.comida_id = p.comida_id
        LEFT JOIN ses s ON s.comida_id = p.comida_id
        """
    )
    destino = SALIDA / "gold" / "modelado.parquet"
    if destino.exists():
        destino.unlink()
    con.execute(f"COPY (SELECT * FROM modelado ORDER BY fecha_hora, comida_id) TO '{_sql_path(destino)}' (FORMAT PARQUET)")
    return {
        "comidas_en_ventana": en_ventana,
        "fuera_por_servings_imputado": imputadas,
        "fuera_sin_kcal": sin_kcal,
        "filas": _una(con, "SELECT COUNT(*) FROM modelado"),
        "con_ventana_3h": _una(con, "SELECT COUNT(*) FROM modelado WHERE tiene_ventana_3h"),
        "con_correr_o_fuerza": _una(con, "SELECT COUNT(*) FROM modelado WHERE es_correr_o_fuerza = 1"),
        "parquet": str(destino.relative_to(ROOT)),
    }


def entrenar(con: duckdb.DuckDBPyConnection) -> dict:
    """Regresión lineal contra dos promedios históricos, con corte temporal."""
    df = pd.read_parquet(SALIDA / "gold" / "modelado.parquet")
    train = df["es_entrenamiento"].to_numpy(dtype=bool)
    test = ~train
    y = df["kcal_ingesta"].to_numpy(dtype=float)
    media_train = float(y[train].mean())
    X = df[FEATURES].to_numpy(dtype=float)
    idx_media = FEATURES.index("kcal_media_pasada")
    # La primera comida de cada usuario no tiene historia: usa el promedio del entrenamiento.
    X[:, idx_media] = np.where(np.isnan(X[:, idx_media]), media_train, X[:, idx_media])

    mu = X[train].mean(axis=0)
    sd = X[train].std(axis=0)
    sd[sd == 0] = 1.0
    A = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    beta, *_ = np.linalg.lstsq(A[train], y[train], rcond=None)
    pred = A @ beta

    def mae(mascara, estimado):
        return round(float(np.mean(np.abs(y[mascara] - estimado))), 1)

    coef = sorted(
        ({"feature": f, "coef_por_desvio": round(float(b), 2)} for f, b in zip(FEATURES, beta[1:])),
        key=lambda item: abs(item["coef_por_desvio"]),
        reverse=True,
    )
    metricas = {
        "corte": CORTE_MODELO.isoformat(),
        "n_train": int(train.sum()),
        "n_test": int(test.sum()),
        "kcal_media_train": round(media_train, 1),
        "mae_train_modelo": mae(train, pred[train]),
        "mae_test_modelo": mae(test, pred[test]),
        "mae_test_promedio_global": mae(test, media_train),
        "mae_test_promedio_usuario": mae(test, X[test, idx_media]),
        "coeficientes": coef,
        "features": FEATURES,
    }
    _grafico_mae(metricas)
    return metricas


def _grafico_mae(metricas: dict) -> None:
    etiquetas = ["Promedio\nglobal", "Promedio\ndel usuario", "Regresión\nlineal"]
    valores = [
        metricas["mae_test_promedio_global"],
        metricas["mae_test_promedio_usuario"],
        metricas["mae_test_modelo"],
    ]
    fig, ax = plt.subplots(figsize=(6.2, 3.2))
    barras = ax.bar(etiquetas, valores, color=["#8AA0B8", "#8AA0B8", "#1F4E79"], width=0.62)
    ax.set_ylabel("MAE en evaluación (kcal)")
    ax.set_title("Kcal de la comida: modelo contra el promedio histórico")
    for barra, valor in zip(barras, valores):
        ax.text(barra.get_x() + barra.get_width() / 2, barra.get_height() + 4, f"{valor:.0f}",
                ha="center", va="bottom", fontsize=9)
    ax.set_ylim(0, max(valores) * 1.18)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(ANEXOS / "mae_test.png", dpi=140)
    plt.close(fig)


def consultas(con: duckdb.DuckDBPyConnection) -> dict:
    fecha = FECHA_Q5.isoformat()
    usuario = con.execute(
        f"""
        SELECT author_id, deficit_kcal, tipo_actividad_principal,
               kcal_ingeridas, kcal_gastadas_medicion, pasos, n_comidas
        FROM hecho_usuario_dia
        WHERE fecha = DATE '{fecha}'
          AND tipo_actividad_principal IN ('correr', 'fuerza')
          AND n_comidas >= 1
          AND deficit_kcal BETWEEN 200 AND 900
        ORDER BY deficit_kcal DESC
        LIMIT 1
        """
    ).fetchdf()
    if usuario.empty:
        usuario = con.execute(
            f"""
            SELECT author_id, deficit_kcal, tipo_actividad_principal,
                   kcal_ingeridas, kcal_gastadas_medicion, pasos, n_comidas
            FROM hecho_usuario_dia
            WHERE fecha = DATE '{fecha}'
            ORDER BY deficit_kcal DESC
            LIMIT 1
            """
        ).fetchdf()
    if usuario.empty:
        raise RuntimeError(f"No hay hecho usuario-día para {fecha}")
    author_id = int(usuario.loc[0, "author_id"])

    # Q5 ajustada: un usuario. El SQL de E1 cruzaba el catálogo con todos los balances del día.
    q5 = con.execute(
        f"""
        WITH balance AS (
            SELECT author_id, kcal_ingeridas, kcal_gastadas_medicion AS kcal_gastadas,
                   deficit_kcal AS deficit, tipo_actividad_principal,
                   -- Un plato, no el déficit del día completo: si la persona aún no come,
                   -- el gasto del reloj (incluye reposo) infla la banda por encima de 1 000 kcal.
                   LEAST(GREATEST(deficit_kcal, 150), 750) AS objetivo_comida
            FROM hecho_usuario_dia
            WHERE fecha = DATE '{fecha}'
              AND author_id = {author_id}
        ),
        hist AS (
            SELECT recipe_id, COUNT(*) AS veces
            FROM comida_silver
            WHERE author_id = {author_id}
            GROUP BY 1
        )
        SELECT
            r.recipe_id,
            r.nombre,
            r.calorias,
            r.proteina,
            b.deficit,
            b.objetivo_comida,
            CASE
                WHEN b.tipo_actividad_principal IN ('correr', 'fuerza') AND r.proteina >= 20 THEN 1
                ELSE 0
            END AS bonus_proteina,
            h.veces,
            r.rating
        FROM dim_receta r
        CROSS JOIN balance b
        LEFT JOIN hist h ON h.recipe_id = r.recipe_id
        WHERE r.apta_recomendacion
          AND r.calorias BETWEEN b.objetivo_comida * 0.7 AND b.objetivo_comida * 1.3
        ORDER BY bonus_proteina DESC, h.veces DESC NULLS LAST, r.rating DESC NULLS LAST
        LIMIT 10
        """
    ).fetchdf()

    q6 = con.execute(
        f"""
        SELECT
            u.author_id,
            d.semana,
            SUM(f.kcal_ingeridas) AS kcal_ingeridas,
            SUM(f.kcal_gastadas_medicion) AS kcal_gastadas,
            SUM(f.pasos) AS pasos,
            SUM(f.minutos_actividad) AS minutos_actividad
        FROM hecho_usuario_dia f
        JOIN dim_fecha d ON d.fecha = f.fecha
        JOIN dim_usuario u ON u.author_id = f.author_id
        WHERE d.fecha BETWEEN DATE '{VENTANA_INICIO.isoformat()}' AND DATE '{VENTANA_FIN.isoformat()}'
          AND u.author_id = {author_id}
        GROUP BY u.author_id, d.semana
        ORDER BY d.semana
        """
    ).fetchdf()

    q6_global = con.execute(
        f"""
        SELECT
            d.semana,
            SUM(f.kcal_ingeridas) AS kcal_ingeridas,
            SUM(f.kcal_gastadas_medicion) AS kcal_gastadas,
            SUM(f.pasos) AS pasos,
            COUNT(DISTINCT f.author_id) AS usuarios
        FROM hecho_usuario_dia f
        JOIN dim_fecha d ON d.fecha = f.fecha
        WHERE f.fecha BETWEEN DATE '{VENTANA_INICIO.isoformat()}' AND DATE '{VENTANA_FIN.isoformat()}'
        GROUP BY d.semana
        ORDER BY d.semana
        """
    ).fetchdf()

    q7 = con.execute(
        f"""
        SELECT
            CASE
                WHEN f.tipo_actividad_principal = 'correr' THEN 'correr'
                ELSE 'otro'
            END AS grupo,
            AVG(c.proteina_g) AS proteina_media_comida,
            COUNT(*) AS n
        FROM hecho_comida c
        JOIN hecho_usuario_dia f
          ON f.author_id = c.author_id
         AND f.fecha = c.fecha
        WHERE c.fecha BETWEEN DATE '{VENTANA_INICIO.isoformat()}' AND DATE '{VENTANA_FIN.isoformat()}'
          AND c.proteina_g IS NOT NULL
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchdf()

    return {
        "fecha_q5": fecha,
        "usuario_q5": _frame(usuario),
        "q5": _frame(q5),
        "q6_usuario": _frame(q6),
        "q6_semanas": _frame(q6_global),
        "q7": _frame(q7),
        "ajuste_q5": (
            "Dos ajustes respecto de E1. (1) Q5 cruzaba el catálogo con todos los balances "
            f"del día; el producto es por persona, así que se filtra a author_id {author_id} "
            f"el {fecha}. (2) La banda 0,4–1,2 × déficit usa el gasto de todo el día, reloj "
            "incluido el reposo. Si todavía no hay comidas, el déficit supera 2 000 kcal y el "
            "ranking devuelve recetas de ese tamaño, no un plato. El objetivo de la próxima "
            "comida queda acotado a 150–750 kcal y la banda es 70–130 % de ese objetivo. "
            "El bonus de proteína (≥ 20 g tras correr o fuerza) se mantiene."
        ),
    }


def _frame(df: pd.DataFrame) -> list[dict]:
    copia = df.copy()
    for col in copia.columns:
        if pd.api.types.is_datetime64_any_dtype(copia[col]):
            copia[col] = copia[col].astype(str)
        elif str(copia[col].dtype).startswith("date"):
            copia[col] = copia[col].astype(str)
    return json.loads(copia.to_json(orient="records", double_precision=4))


def _bytes_de(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _medir(sql: str, repeticiones: int = 5) -> dict:
    tiempos = []
    for _ in range(repeticiones):
        con = duckdb.connect()
        con.execute("SET TimeZone = 'UTC'")
        con.execute("SET threads = 4")
        t0 = time.perf_counter()
        con.execute(sql).fetchall()
        tiempos.append(time.perf_counter() - t0)
        con.close()
    ordenados = sorted(tiempos)
    return {
        "tiempos_s": [round(t, 4) for t in tiempos],
        "mediana_s": round(ordenados[len(ordenados) // 2], 4),
        "min_s": round(ordenados[0], 4),
    }


def benchmark(con: duckdb.DuckDBPyConnection) -> dict:
    """Agregación que alimenta Q6: suma de pasos y kcal por fecha, sobre la muestra."""
    bench = SALIDA / "benchmark"
    if bench.exists():
        shutil.rmtree(bench)
    bench.mkdir(parents=True)
    csv_path = bench / "mediciones.csv"
    parquet_uno = bench / "mediciones.parquet"
    con.execute(
        f"""
        COPY (
            SELECT device_id, fecha, pasos, calorias, fc
            FROM med_silver
        ) TO '{_sql_path(csv_path)}' (HEADER, DELIMITER ',')
        """
    )
    con.execute(
        f"""
        COPY (
            SELECT device_id, fecha, pasos, calorias, fc
            FROM med_silver
        ) TO '{_sql_path(parquet_uno)}' (FORMAT PARQUET)
        """
    )
    particionado = _sql_path(SALIDA / "silver" / "mediciones")
    fecha = FECHA_Q5.isoformat()
    select = "SELECT fecha, SUM(pasos), SUM(calorias), AVG(fc), COUNT(*)"
    consulta_csv = f"""
        {select}
        FROM read_csv('{_sql_path(csv_path)}', header = true)
        WHERE fecha = DATE '{fecha}'
        GROUP BY 1
    """
    consulta_parquet = f"""
        {select}
        FROM read_parquet('{_sql_path(parquet_uno)}')
        WHERE fecha = DATE '{fecha}'
        GROUP BY 1
    """
    consulta_particion = f"""
        {select}
        FROM read_parquet('{particionado}/**/*.parquet', hive_partitioning = true)
        WHERE fecha = DATE '{fecha}'
        GROUP BY 1
    """
    consulta_sin_poda = f"""
        {select}
        FROM read_parquet('{particionado}/**/*.parquet', hive_partitioning = true)
        GROUP BY 1
    """
    dia_dir = SALIDA / "silver" / "mediciones" / f"fecha={fecha}"
    explicacion = con.execute(f"EXPLAIN {consulta_particion}").fetchone()[1]

    return {
        "consulta": (
            "Suma de pasos y kcal y promedio de FC por fecha. Es el scan que construye "
            "las medidas de Q6; el hecho gold ya agregado tiene pocos miles de filas y no "
            "mostraría la diferencia de formato."
        ),
        "fecha_filtro": fecha,
        "bytes_csv": csv_path.stat().st_size,
        "bytes_parquet": parquet_uno.stat().st_size,
        "bytes_parquet_particionado": _bytes_de(SALIDA / "silver" / "mediciones"),
        "bytes_particion_dia": _bytes_de(dia_dir) if dia_dir.exists() else 0,
        "filas": _una(con, "SELECT COUNT(*) FROM med_silver"),
        "csv_un_dia": _medir(consulta_csv),
        "parquet_un_dia": _medir(consulta_parquet),
        "parquet_particionado_un_dia": _medir(consulta_particion),
        "parquet_particionado_sin_filtro": _medir(consulta_sin_poda),
        "explain_particion": explicacion[:2500],
    }


def escala(silver: dict, benchmark_info: dict) -> dict:
    filas_muestra = silver["filas"]
    # Tamaño del silver completo (todas las columnas), no del Parquet angosto del benchmark.
    bytes_muestra = silver["bytes"]
    bytes_por_fila = bytes_muestra / filas_muestra if filas_muestra else 0
    por_usuario_dia = MEDICIONES_EXTRACTO / USUARIOS_RELOJ_EXTRACTO / DIAS_EXTRACTO
    factor_usuarios = USUARIOS_FOODCOM / USUARIOS_RELOJ_EXTRACTO

    def escenario(anios: float, multiplicador: float) -> dict:
        filas = por_usuario_dia * USUARIOS_FOODCOM * 365 * anios * multiplicador
        return {
            "filas": filas,
            "parquet_gb": filas * bytes_por_fila / 1e9,
            "filas_por_dia": por_usuario_dia * USUARIOS_FOODCOM * multiplicador,
        }

    return {
        "mediciones_por_usuario_dia_extracto": por_usuario_dia,
        "bytes_por_fila_parquet": bytes_por_fila,
        "factor_vs_muestra_de_relojes": factor_usuarios,
        "un_anio_todos_los_usuarios": escenario(1, 1),
        "tres_anios_todos_los_usuarios": escenario(3, 1),
        "por_cien": escenario(1, 100),
        "muestra_filas": filas_muestra,
        "muestra_parquet_mb": bytes_muestra / 1e6,
        "supuesto_x100": (
            "×100 multiplica el volumen de un año con todos los usuarios de Food.com "
            "con reloj (más muestreo, más historial o una base de usuarios mayor)."
        ),
    }


def ejecutar() -> dict:
    t0 = time.perf_counter()
    datos = resolver_datos()
    print(f"Datos: {datos}")
    SALIDA.mkdir(parents=True, exist_ok=True)
    ANEXOS.mkdir(parents=True, exist_ok=True)
    con = conectar()
    print("Referencias (catálogo, dispositivos, comidas, sesiones)…")
    cargar_referencias(con, datos)
    print("Mediciones crudas, un día de recepción a la vez…")
    bronze = cargar_mediciones(con, datos)
    print(f"Bronze mediciones: {bronze['filas']:,}")
    print("Reglas de calidad…")
    calidad = aplicar_calidad(con)
    print(f"Silver mediciones: {calidad['mediciones_silver']:,}")
    print("Escritura Parquet particionado…")
    silver = escribir_silver(con)
    print("Hechos y dimensiones…")
    gold = construir_gold(con)
    print("Tabla de modelamiento y modelo base…")
    modelado = construir_modelado(con)
    metricas = entrenar(con)
    print(
        f"MAE evaluación: regresión {metricas['mae_test_modelo']} | "
        f"promedio global {metricas['mae_test_promedio_global']} | "
        f"promedio del usuario {metricas['mae_test_promedio_usuario']}"
    )
    print("Consultas Q5–Q7…")
    consultas_out = consultas(con)
    print("Benchmark CSV vs Parquet y poda de partición…")
    bench = benchmark(con)
    esc = escala(silver, bench)
    resultado = {
        "datos": str(datos),
        "ventana_recepcion": [VENTANA_INICIO.isoformat(), VENTANA_FIN.isoformat()],
        "crudo": muestra_cruda(datos),
        "bronze": bronze,
        "calidad": calidad,
        "silver": silver,
        "gold": gold,
        "modelado": modelado,
        "metricas": metricas,
        "version": {
            "mediciones": f"lotes de recepción {VENTANA_INICIO} a {VENTANA_FIN}",
            "corte_evaluacion": CORTE_MODELO.isoformat(),
            "umbral_comida_repetida_s": UMBRAL_COMIDA_S,
        },
        "consultas": consultas_out,
        "benchmark": bench,
        "escala": esc,
        "segundos": round(time.perf_counter() - t0, 1),
    }
    RESULTADOS.write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"Listo en {resultado['segundos']} s → {RESULTADOS}")
    con.close()
    return resultado


if __name__ == "__main__":
    ejecutar()
