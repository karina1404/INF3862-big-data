# Datos del proyecto · INF3862

Los datasets **no** van en GitHub (volumen y enunciado). Se descargan desde Canvas y se ubican en local.

## Cómo obtenerlos

1. En Canvas del curso INF3862, descargar el paquete `datos_proyecto_INF3862` (ZIP).
2. Descomprimirlo de modo que quede esta ruta relativa al repositorio:

```text
datos_proyecto_INF3862/datos_proyecto_INF3862/
  foodcom/
    recipes.parquet
    reviews.parquet
  wearable/
    dispositivos.csv
    comidas.csv
    sesiones.jsonl
    mediciones/AAAA-MM-DD/HH.jsonl.gz
    LEEME.md
  LEEME.md
```

3. Comprobar que existen `foodcom/recipes.parquet` y `wearable/dispositivos.csv`.

Fuente Food.com: [Food.com - Recipes and Reviews](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews) (Kaggle, CC0). Wearable: datos sintéticos del equipo docente.

## Muestra usada en E2

No hace falta cargar las 15,5 millones de mediciones de una vez. El notebook usa:

- **Mediciones:** lotes cuya carpeta de recepción está entre `2008-01-01` y `2008-01-14` (`wearable/mediciones/AAAA-MM-DD/HH.jsonl.gz`). Son unos 3,6 millones de filas crudas. Llegan también eventos de días anteriores (atrasados); el silver los guarda en la partición de `ts_medicion`.
- **Usuarios y relojes:** los 300 `AuthorId` de `wearable/dispositivos.csv`.
- **Comidas y sesiones:** el archivo completo (22 mil y 4,8 mil filas). El hecho analítico se recorta a la misma ventana.
- **Recetas:** el Parquet completo, pero solo las columnas de nutrición y nombre (la dimensión no copia ingredientes ni instrucciones).
- **Reseñas:** no entran al pipeline de E2. Q5 ordena por veces que el usuario ya cocinó la receta y por `AggregatedRating`, que ya viene en la receta.

Variable opcional: `DATOS_DIR` apuntando a la carpeta que contiene `foodcom/` y `wearable/`. Si no está definida, el código busca `datos_proyecto_INF3862/datos_proyecto_INF3862/` junto al repositorio.

## Muestra usada en E3

La misma ventana de mediciones (recepción del 1 al 14 de enero de 2008), las mismas comidas, sesiones, dispositivos y columnas de nutrición. El notebook de E3, además:

- deja una fila por `session_id` (hay copias idénticas en el JSONL);
- deja una sola comida cuando el mismo usuario, receta y porciones reaparecen con otro `comida_id` a menos de 60 segundos;
- asigna el día con `zona_horaria` del reloj, no con la medianoche UTC;
- arma una fila por comida para el modelo y evalúa las del 10 al 14 de enero.

## Cómo se relacionan

| Cruce | Relación |
|---|---|
| `dispositivos.AuthorId` | usuario de `reviews.AuthorId` |
| `comidas.AuthorId` | mismo usuario de Food.com |
| `comidas.RecipeId` | receta de `recipes.RecipeId` |
| `recipes.AuthorId` | **autor de la receta**, no quien la cocina |

## Volúmenes observados (entrega E1)

| Archivo | Filas / lotes | Tamaño |
|---|---|---|
| `recipes.parquet` | 522.517 recetas | 170 MB |
| `reviews.parquet` | 1.401.982 reseñas; 271.907 usuarios | 166 MB |
| `dispositivos.csv` | 315 relojes / 300 usuarios | 19 KB |
| `comidas.csv` | 22.106 comidas | 983 KB |
| `sesiones.jsonl` | 4.840 sesiones | 761 KB |
| `mediciones/*.jsonl.gz` | 15.540.132 mediciones; 1.449 lotes; 61 días (2007-12-16 a 2008-02-14) | 110 MB comprimido |
