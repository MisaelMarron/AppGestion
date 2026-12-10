# Evidencia de casos de pruebas de OperaStock

**Ejecución ampliada:** 10 de diciembre de 2026. **Entorno:** Python 3.12, Django 5.2.5 y SQLite temporal. La evaluación de políticas usa el historial generado de 365 días, del 5 de noviembre de 2025 al 4 de noviembre de 2026; no corresponde a registros empresariales.

## Resultado reproducible

`python evidencia_tesis/ejecutar.py` ejecuta `python manage.py test --verbosity 2` y conserva la salida completa en `resultados/ejecucion.txt`. La ejecución final contiene **85 pruebas satisfactorias, cero fallos y cero errores**. El código está en `tests.py`, `test_ampliacion.py`, `test_casos_integrales.py`, `test_cp10_escenarios.py`, `test_cp12_escenarios.py` e `inventario/tests.py`. Las láminas `captura_01_resumen.png` a `captura_04_cp09_cp12.png` se generan únicamente a partir de ese registro mediante `generar_capturas.py`; no son fotografías de la consola.

Los 12 casos CP-01 a CP-12 tienen pasos, entradas y resultados esperados y observados en el capítulo IV de la tesis. CP-09 a CP-12 están incorporados a las tablas de casos y de estado. Las capturas reales de las interfaces IU01–IU17 están en `interfaces/`. Las cinco láminas de resultados se incorporaron al apartado de anexos **Evidencia de casos de pruebas**.

## Evaluación de pronósticos en 365 días

El escenario generado para la evaluación comprendió del 5 de noviembre de 2025 al 4 de noviembre de 2026: 796 producciones, 5124 registros de consumo y 13 insumos. El script `scripts/02_generar_producciones.py` usa semilla 42 y permite generar el historial con `--dias 365`. No debe ejecutarse contra la base habitual del proyecto.

Para reproducirlo, cree una base de prueba separada mediante `OPERA_DB_PATH`, aplique las migraciones, cree un usuario administrador en esa base y ejecute en orden `scripts/01_cargar_datos_iniciales.py`, `scripts/02_generar_producciones.py --dias 365 --fecha-fin 2026-11-04` y `evidencia_tesis/evaluar_365.py`. El evaluador exige `OPERA_DB_PATH` y guarda el desglose en `resultados/evaluacion_365.json`. La fecha final explícita mantiene el mismo período cuando se ejecuta otro día.

El evaluador reserva el 20 % final de cada serie para prueba externa. Dentro del 80 % anterior divide de nuevo cronológicamente para elegir entre Holt-Winters, SARIMA, Random Forest y promedio móvil, reajusta el ganador solo con el tramo de entrenamiento externo y lo contrasta con el promedio móvil sobre los mismos días finales. En el escenario registrado, los 13 insumos fueron evaluables: 11 obtuvieron menor RMSE que la referencia y dos, mayor. La media de RMSE fue 0,8856 kg frente a 1,0510 kg. Se preservan los casos desfavorables y el desglose por insumo.

## Indicadores complementarios del pronóstico

Con la misma base aislada, ejecute `OPERA_DB_PATH=/ruta/a/tesis_demo_365.sqlite3 python evidencia_tesis/medir_indicadores.py`. El script usa los modelos seleccionados en `resultados/evaluacion_365.json`, recorta la serie al 4 de noviembre de 2026 para conservar la ventana evaluada y escribe `resultados/indicadores_365.json`. Reajusta cada ganador en el 80 % inicial, calcula R² sobre el 20 % final y mide el tiempo de un ajuste y de tres pronósticos consecutivos de 60 días. Informa la mediana de esos tres pronósticos para cada insumo.

En esta ejecución (Python 3.12.14, scikit-learn 1.9.1 y statsmodels 0.15.0), la mediana de R² externo fue 0,0048; cuatro de 13 valores fueron negativos y el rango fue −0,0473 a 0,5336. La mediana del tiempo de ajuste fue 99,83 ms (50,75 a 269,19 ms); la mediana de tiempo de pronóstico entre insumos fue 1,09 ms (0,84 a 305,27 ms). Los tiempos describen solo el cálculo local de esta ejecución; no incluyen red ni renderizado y pueden variar en otro equipo. El archivo JSON conserva los 13 resultados individuales y las tres repeticiones de pronóstico.

## Hallazgo corregido

La prueba `test_cp04_excluido_no_borra_consumo_valido_del_mismo_dia` reprodujo un defecto de preparación: al excluir un consumo, el proceso sustituía también el consumo válido del mismo día por una media. Se corrigió `preparar_filas` para sumar solo registros válidos e imputar únicamente días que contienen exclusivamente registros excluidos. La prueba pasó tras la corrección.

## CP-10: cuarenta escenarios adicionales

Se conservan los casos aritméticos básicos como controles y se añaden 40 escenarios con referencia independiente. La matriz cruza cuatro patrones (constante, semanal, creciente e intermitente), stocks de 0, 5, 50 y 500 kg y dos configuraciones de proveedor (plazo 1 o 7 días, cobertura 7 o 14 días, mínimos 5 o 25 kg y múltiplos 4 o 10 kg): 32 combinaciones. Otros ocho escenarios incluyen demanda nula, reservas, lotes vencidos, recepciones oportunas, tardías, atrasadas o en el límite de cobertura y horizonte insuficiente.

Los 40 escenarios coinciden con los resultados esperados de stock utilizable, seguridad, punto de reorden, objetivo, cantidad y fecha. Las cantidades observadas van de 0 a 300 kg. Las entradas de pronóstico son controladas; esta prueba verifica el cálculo de reposición, no el error del modelo. `resultados/cp10_escenarios.json` conserva las entradas y los valores esperados y observados de cada escenario.

Para reproducir y conservar el registro: `OPERA_CP10_OUTPUT=/ruta/absoluta/cp10_escenarios.json python evidencia_tesis/ejecutar.py`. Django usa una base temporal; no se altera el inventario habitual.

## CP-12: historial de 365 días y sensibilidad temporal

Ejecute `OPERA_DB_PATH=/ruta/tesis_demo_365.sqlite3 python evidencia_tesis/evaluar_politicas_365.py --fecha-fin 2026-11-04`. El script solo lee el historial. Se evaluaron 13 insumos en tres ventanas externas sucesivas: 40–60 %, 60–80 % y 80–100 % de cada serie; la selección se repite dentro del pasado de cada corte. Las series de insumos incorporados después son más cortas. El pronóstico queda fijado antes de cada tramo externo.

Cada corte compara cuatro condiciones: stock inicial de referencia, mitad de ese stock, doble de stock y doble de plazo. Dentro de cada par se mantienen iguales demanda, inventario inicial, proveedor, plazo, cobertura, MOQ, múltiplo, stock de seguridad y costos. La seguridad se calcula solo con el historial anterior. Son 13 × 3 × 4 = **156 comparaciones pareadas**, equivalentes a 312 trayectorias simuladas; no son 156 ensayos independientes.

En el último corte y condición de referencia, los costos simulados fueron **S/ 10 999,12** para el sistema y **S/ 10 956,68** para el promedio móvil: **S/ 42,44 más (0,39 %)**. Cinco insumos tuvieron menor costo y ocho mayor. Ambas políticas registraron **3 días de quiebre acumulados entre insumos** y una atención media de **99,31 %**. El inventario medio por insumo fue 33,66 frente a 32,04 kg y se emitieron 468 frente a 435 órdenes simuladas.

En las condiciones de referencia de los dos cortes anteriores, el costo disminuyó 2,68 % y 5,78 %. Al incluir las cuatro condiciones, las reducciones de esos cortes van de 2,57 % a 6,31 %; en el corte final hay incrementos de 0,02 % a 0,39 %. No existe una ventaja de costo uniforme ni se observó una reducción de quiebres frente a la referencia en estas condiciones.

El archivo `resultados/cp12_politicas_365.json` conserva todos los supuestos, selección interior, resultados por insumo, corte y condición, y la huella SHA-256 de las series. `cp12_ejecucion_365.txt` registra la ejecución. Los costos corresponden a los tramos externos, no a 365 días de compras. Los supuestos son precio del catálogo, costo de pedido 0, mantenimiento 0,02 por unidad y día y faltante 5 por unidad. El piloto empresarial continúa como trabajo futuro.

Los archivos de 120 días se conservan como evidencia histórica; no son la evaluación vigente de CP-12. La ampliación incorpora stock de seguridad común, además de más historia y cortes: por ello la diferencia con el resultado antiguo no puede atribuirse únicamente al número de días.
