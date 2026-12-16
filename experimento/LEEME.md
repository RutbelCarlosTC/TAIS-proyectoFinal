# Experimento: pruebas de mutación sobre Grover con Qiskit Aer

## Requisitos

```
pip install qiskit qiskit-aer numpy scipy pandas
```

## Cómo ejecutarlo

```
python ejecutar_experimento.py   # ejecuta todo en Qiskit Aer y guarda los CSV en resultados/ (unos 6 min)
python tablas_informe.py         # genera las tablas y las cifras del informe
python validar_montaje.py        # comprobaciones del montaje
```

Para una prueba rápida: `python ejecutar_experimento.py --repeticiones 5 --salida prueba`.
Con la misma semilla (2026) los resultados son siempre los mismos.

## Qué hace

1. Construye Grover con 2, 3 y 4 qubits y 135 mutantes. Cada mutante tiene un solo cambio:

   | Operador | A: preparación | B: primer oráculo | C: último difusor |
   |---|---|---|---|
   | Adición (9n) | añade X, Z o RY después de las H | añade X, Z o RY después del oráculo | añade X, Z o RY al final |
   | Eliminación (3n) | quita la H del qubit | quita el qubit de la Z multicontrolada | quita la última H del qubit |
   | Sustitución (3n) | cambia la H por X | cambia la Z multicontrolada por una X multicontrolada sobre el qubit | cambia la última H por X |

2. Ejecuta cada circuito en Qiskit Aer:
   - sin shots (método statevector), para comparar probabilidades y fidelidad y clasificar cada mutante en equivalente, herido u observable;
   - con 100 o 1 000 shots y ruido de lectura de 0; 0,01; 0,02 o 0,05, cien veces cada uno.
3. Cada conjunto de prueba (C1 busca 0…0, C1′ busca 1…1 y C2 busca los dos) decide con una prueba binomial si detecta al mutante. El mutante muere si se detecta en 90 o más de las 100 repeticiones y sigue vivo si se detecta en 10 o menos.
4. Calcula el puntaje de mutación (MS = muertos / no equivalentes) y el MS ampliado, que además cuenta a los heridos, porque la comparación de estados (fidelidad) sí los distingue.

## Orden de lectura

1. **grover_mutacion.py**: el circuito, los mutantes, la ejecución en Aer y la prueba estadística.
2. **ejecutar_experimento.py**: cómo se recorren todas las combinaciones.
3. **tablas_informe.py**: cómo los resultados se convierten en las tablas del informe.
4. **validar_montaje.py**: cómo se comprobó que el montaje es correcto.

## Dónde está cada concepto

| Concepto | Función |
|---|---|
| Circuito de Grover: preparación, oráculo y difusor | `construir_circuito`, `_oraculo`, `_difusor` |
| Mutantes de adición, eliminación y sustitución | `Mutante`, `generar_mutantes`, `_adicion`, `_hadamard`, `_oraculo` |
| Estado exacto con Aer (sin shots) | `estado_final`, `estado`, `probabilidades` |
| Ejecución con shots y ruido de lectura en Aer | `simulador`, `circuito_medido`, `ejecutar_en_aer` |
| Equivalente, herido u observable | `clasificar_mutante` |
| Referencia calibrada | `calibrar` |
| Prueba binomial y valor crítico | `valor_critico` |
| Corrección de Bonferroni y veredicto del conjunto | `probar_conjunto` |
| Puntaje de mutación (MS), MS ampliado y falsas alarmas | `ejecutar`, bloque "Puntaje de mutación" |

## Archivos de resultados

- `poblacion.csv`: clase de cada mutante y su probabilidad de éxito exacta.
- `calibracion.csv`: éxito del original sin ruido y medido con ruido (referencia calibrada).
- `detecciones.csv`: en cuántas de las 100 repeticiones cada conjunto detectó a cada circuito.
- `puntaje_por_repeticion.csv`: muertos (todos y solo observables), MS, MS ampliado y falsas alarmas de cada repetición.
- `ejecucion.json`: configuración, versiones y duración de la ejecución.
- `tablas_informe.json`: las tablas y cifras del informe.

## Versión anterior

`version_anterior/` guarda la versión con 81 mutantes (solo adición) y muestreo binomial, junto con sus resultados. El informe y el artículo ya describen la versión actual.

## Uso desde la interfaz web

El backend (`../backend`) importa este módulo y llama a `ejecutar(semilla, repeticiones, tamanos=(n,))` para ejecutar un solo tamaño por solicitud. Ver `../README.md`.
