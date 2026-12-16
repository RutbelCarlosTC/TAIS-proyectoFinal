"""Ejecuta el experimento completo y guarda los resultados (sección 5.2.4 del informe).

Uso:
    python ejecutar_experimento.py                    # semilla 2026, 100 repeticiones
    python ejecutar_experimento.py --semilla 2027     # otra semilla, para comparar

Pasos:
  1. Clasificar los 81 mutantes comparando su estado final con el del original.
  2. Para cada número de shots y nivel de ruido, simular 100 repeticiones de cada
     ejecución: los 84 circuitos (81 mutantes y 3 originales) con cada objetivo.
  3. Para cada referencia y cada conjunto de prueba, decidir en cada repetición si el
     conjunto detecta a cada circuito.
  4. Guardar poblacion.csv, detecciones.csv y puntaje_por_repeticion.csv.
"""
import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
import qiskit
import scipy
from scipy.stats import binom

import grover_mutacion as gm

SHOTS = (100, 1000, 10000)
RUIDOS = (0.0, 0.01, 0.02, 0.05)
REFERENCIAS = ("calibrada", "ideal")
CONJUNTOS = ("C1", "C1p", "C2", "C3")
ALFA = 0.05          # significancia de cada conjunto de prueba
REPETICIONES = 100
SEMILLA = 2026


def variantes(n):
    """Los circuitos de un tamaño: el original (None) y sus 9n mutantes."""
    return [None] + gm.generar_mutantes(n)


def nombre(variante):
    return "original" if variante is None else variante.id


# ---------------------------------------------------------------------------
# Paso 1: clasificación exacta de los mutantes (sin muestreo)
# ---------------------------------------------------------------------------
def clasificar_mutante(m):
    """Compara el mutante con el original en todos los objetivos."""
    mismo_estado = True            # ¿igual al original salvo una fase global?
    mismas_probabilidades = True   # ¿igual distribución de salida?
    fidelidades, exitos, caidas = [], [], []
    for t in range(2**m.n):
        p_original = gm.probabilidades(m.n, t)
        p_mutante = gm.probabilidades(m.n, t, m)
        f = gm.fidelidad(gm.estado(m.n, t), gm.estado(m.n, t, m))
        if f < 1 - 1e-12:
            mismo_estado = False
        if np.max(np.abs(p_original - p_mutante)) > 1e-12:
            mismas_probabilidades = False
        fidelidades.append(f)
        exitos.append(p_mutante[t])
        caidas.append(p_original[t] - p_mutante[t])

    if mismo_estado:
        clase = "equivalente"
    elif mismas_probabilidades:
        clase = "herido"
    else:
        clase = "observable"
    return {
        "n": m.n, "mutante": m.id, "puerta": m.puerta, "posicion": m.posicion, "qubit": m.qubit,
        "clase": clase, "fidelidad_min": min(fidelidades),
        "exito_min": min(exitos), "exito_max": max(exitos),
        "caida_min": min(caidas), "caida_max": max(caidas),
        "aumenta_exito": min(caidas) < -1e-12,  # ¿mejora el éxito en algún objetivo?
    }


# ---------------------------------------------------------------------------
# Paso 2: simulación de las ejecuciones
# ---------------------------------------------------------------------------
def simular_aciertos(n, shots, ruido, semilla, repeticiones):
    """Aciertos de cada ejecución en cada repetición.

    Devuelve un diccionario: aciertos[(variante, objetivo)] es un arreglo con un conteo
    por repetición. Cada conteo sigue una binomial(shots, p): de `shots` mediciones,
    cuántas leen el objetivo, donde p es la probabilidad de acierto con ruido.
    """
    # Cada tamaño, número de shots y nivel de ruido tiene su propio flujo de números
    # aleatorios, derivado de la semilla: así el resultado se puede reproducir.
    rng = np.random.default_rng(np.random.SeedSequence([semilla, n, shots, int(round(ruido * 10000))]))
    aciertos = {}
    for v in variantes(n):
        for t in range(2**n):
            p = gm.probabilidad_acierto(gm.probabilidades(n, t, v), n, t, ruido)
            aciertos[(v, t)] = rng.binomial(shots, p, size=repeticiones)
    return aciertos


# ---------------------------------------------------------------------------
# Paso 3: prueba de cada conjunto
# ---------------------------------------------------------------------------
def probabilidad_referencia(n, t, ruido, referencia):
    """Éxito del original contra el que se comparan los aciertos."""
    p_original = gm.probabilidades(n, t)
    if referencia == "ideal":
        return float(p_original[t])                          # sin ruido
    return gm.probabilidad_acierto(p_original, n, t, ruido)  # con el mismo ruido


def potencia_exacta(n, v, objetivos, criticos, shots, ruido):
    """Probabilidad teórica de que el conjunto detecte a la variante en una repetición.

    Un caso detecta si sus aciertos no superan el valor crítico: P(X <= crítico).
    El conjunto no detecta solo cuando no detecta ninguno de sus casos.
    """
    p_ninguno = 1.0
    for t in objetivos:
        p = gm.probabilidad_acierto(gm.probabilidades(n, t, v), n, t, ruido)
        p_ninguno *= 1 - binom.cdf(criticos[t], shots, p)
    return 1 - p_ninguno


def probar_conjunto(n, objetivos, aciertos, shots, ruido, referencia, alfa, repeticiones):
    """Veredicto del conjunto en cada repetición, para cada circuito de un tamaño.

    Devuelve dos diccionarios por variante: la lista de veredictos (True si detecta)
    y la potencia exacta.
    """
    alfa_caso = alfa / len(objetivos)  # corrección de Bonferroni
    criticos = {}
    for t in objetivos:
        p_ref = probabilidad_referencia(n, t, ruido, referencia)
        criticos[t] = gm.valor_critico(shots, p_ref, alfa_caso)

    veredictos, potencias = {}, {}
    for v in variantes(n):
        veredictos[v] = []
        for r in range(repeticiones):
            # El conjunto detecta si al menos uno de sus casos tuvo pocos aciertos.
            detecta = any(aciertos[(v, t)][r] <= criticos[t] for t in objetivos)
            veredictos[v].append(detecta)
        potencias[v] = potencia_exacta(n, v, objetivos, criticos, shots, ruido)
    return veredictos, potencias


# ---------------------------------------------------------------------------
# Experimento completo
# ---------------------------------------------------------------------------
def ejecutar(semilla=SEMILLA, repeticiones=REPETICIONES, lista_shots=SHOTS, ruidos=RUIDOS,
             referencias=REFERENCIAS, alfa=ALFA):
    poblacion = pd.DataFrame([clasificar_mutante(m) for n in gm.TAMANOS for m in gm.generar_mutantes(n)])
    no_equivalentes = [(f.n, f.mutante) for f in poblacion.itertuples() if f.clase != "equivalente"]
    observables = [(f.n, f.mutante) for f in poblacion.itertuples() if f.clase == "observable"]

    filas_detecciones, filas_puntaje = [], []
    for shots in lista_shots:
        for ruido in ruidos:
            # Las mismas ejecuciones se usan para todos los conjuntos y referencias.
            aciertos = {n: simular_aciertos(n, shots, ruido, semilla, repeticiones) for n in gm.TAMANOS}
            for referencia in referencias:
                if ruido == 0 and referencia == "ideal":
                    continue  # sin ruido, las dos referencias son iguales
                for conjunto in CONJUNTOS:
                    detectado = {}  # detectado[(n, nombre)] = veredictos por repetición
                    for n in gm.TAMANOS:
                        objetivos = gm.conjuntos_de_prueba(n)[conjunto]
                        veredictos, potencias = probar_conjunto(
                            n, objetivos, aciertos[n], shots, ruido, referencia, alfa, repeticiones)
                        for v in variantes(n):
                            detectado[(n, nombre(v))] = veredictos[v]
                            filas_detecciones.append({
                                "shots": shots, "ruido": ruido, "referencia": referencia,
                                "conjunto": conjunto, "n": n, "mutante": nombre(v),
                                "puerta": "" if v is None else v.puerta,
                                "posicion": "" if v is None else v.posicion,
                                "qubit": -1 if v is None else v.qubit,
                                "detecciones": sum(veredictos[v]), "repeticiones": repeticiones,
                                "tasa_deteccion": sum(veredictos[v]) / repeticiones,
                                "potencia_exacta": potencias[v],
                            })
                    # Puntaje de mutación (MS) y falsas alarmas de cada repetición.
                    for r in range(repeticiones):
                        muertos = sum(detectado[k][r] for k in no_equivalentes)
                        muertos_observables = sum(detectado[k][r] for k in observables)
                        falsas_alarmas = sum(detectado[(n, "original")][r] for n in gm.TAMANOS)
                        filas_puntaje.append({
                            "shots": shots, "ruido": ruido, "referencia": referencia,
                            "conjunto": conjunto, "repeticion": r, "muertos": muertos,
                            "ms": muertos / len(no_equivalentes),
                            "ms_observables": muertos_observables / len(observables),
                            "falsas_alarmas": falsas_alarmas,
                        })
    return poblacion, pd.DataFrame(filas_detecciones), pd.DataFrame(filas_puntaje)


def main():
    parser = argparse.ArgumentParser(description="Experimento de mutación sobre Grover")
    parser.add_argument("--semilla", type=int, default=SEMILLA)
    parser.add_argument("--repeticiones", type=int, default=REPETICIONES)
    parser.add_argument("--salida", default="resultados", help="carpeta de resultados")
    args = parser.parse_args()
    if not 1 <= args.repeticiones <= 100:
        raise SystemExit("Las repeticiones deben estar entre 1 y 100")

    inicio = time.perf_counter()
    poblacion, detecciones, puntaje = ejecutar(args.semilla, args.repeticiones)
    segundos = time.perf_counter() - inicio

    carpeta = Path(__file__).parent / args.salida
    carpeta.mkdir(exist_ok=True)
    poblacion.to_csv(carpeta / "poblacion.csv", index=False)
    detecciones.to_csv(carpeta / "detecciones.csv", index=False)
    puntaje.to_csv(carpeta / "puntaje_por_repeticion.csv", index=False)

    circuitos = sum(len(variantes(n)) * 2**n for n in gm.TAMANOS)  # 84 variantes por objetivo
    info = {
        "semilla": args.semilla, "repeticiones": args.repeticiones, "alfa": ALFA,
        "shots": list(SHOTS), "ruidos": list(RUIDOS), "referencias": list(REFERENCIAS),
        "circuitos": circuitos,
        "ejecuciones": circuitos * len(SHOTS) * len(RUIDOS) * args.repeticiones,
        "shots_totales": circuitos * args.repeticiones * len(RUIDOS) * sum(SHOTS),
        "segundos": round(segundos, 1),
        "python": platform.python_version(), "qiskit": qiskit.__version__,
        "numpy": np.__version__, "scipy": scipy.__version__, "pandas": pd.__version__,
        "sistema": platform.platform(),
    }
    (carpeta / "ejecucion.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
