# Anexos E3

| Archivo | Qué es |
|---|---|
| [`resultados.json`](resultados.json) | Cifras de la última ejecución: reglas de calidad (con R13 a R15), gold, tabla de modelamiento, error del modelo, consultas y escala |
| [`mae_test.png`](mae_test.png) | Figura del informe: MAE del modelo contra los dos promedios |
| [`arquitectura.png`](arquitectura.png) | Diagrama de la arquitectura final |
| [`generar_pdf_e3.py`](generar_pdf_e3.py) | Regenera `entregas/E3/informe.pdf` |

El Parquet no se versiona. Al correr el notebook, silver y gold quedan en `salida_e3/` y la tabla de modelamiento en `salida_e3/gold/modelado.parquet`.
