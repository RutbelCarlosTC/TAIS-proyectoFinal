# Experimento: pruebas de mutación sobre Grover

## Cómo ejecutarlo

```
python ejecutar_experimento.py   # simula todo y guarda los CSV en resultados/ (unos 4 s)
python tablas_informe.py         # genera las Tablas 9 a 18 y las cifras del texto
python validar_montaje.py        # comprobaciones de la sección 5.2.4
```

Con la misma semilla (2026) los resultados son siempre los mismos.

## Orden de lectura

1. **grover_mutacion.py**: qué es una ejecución (secciones 5.2.2 y 5.2.3).
2. **ejecutar_experimento.py**: cómo se recorren todas las combinaciones (sección 5.2.4).
3. **tablas_informe.py**: cómo los resultados se convierten en las tablas de la sección 6.
4. **validar_montaje.py**: cómo se comprobó que la simulación es correcta.

## Dónde está cada concepto

| Concepto del informe | Función |
|---|---|
| Circuito de Grover: preparación, oráculo y difusor | `construir_circuito`, `_oraculo`, `_difusor` |
| Mutante: una puerta X, Z o RY en A, B o C | `Mutante`, `generar_mutantes`, `_insertar_puerta` |
| Probabilidades ideales con Statevector | `estado`, `probabilidades` |
| Ruido de lectura | `probabilidad_acierto` |
| Prueba binomial y valor crítico | `valor_critico` |
| Corrección de Bonferroni y veredicto del conjunto | `probar_conjunto` |
| Shots y repeticiones | `simular_aciertos` |
| Equivalente, herido u observable | `clasificar_mutante` |
| Puntaje de mutación (MS) y falsas alarmas | `ejecutar`, bloque "Puntaje de mutación" |
| Potencia exacta | `potencia_exacta` |

## Archivos de resultados

- `poblacion.csv`: clase de cada mutante y su probabilidad de éxito exacta.
- `detecciones.csv`: en cuántas de las 100 repeticiones cada conjunto detectó a cada circuito.
- `puntaje_por_repeticion.csv`: MS y falsas alarmas de cada repetición.
- `tablas_informe.json`: las tablas y cifras del informe, tal como aparecen en él.
