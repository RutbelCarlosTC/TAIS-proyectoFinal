"""Ejecuta el experimento completo en Qiskit Aer y guarda los resultados.

Uso:
    python ejecutar_experimento.py                    # semilla 2026, 100 repeticiones (unos 6 min)
    python ejecutar_experimento.py --repeticiones 5   # prueba rápida
    python ejecutar_experimento.py --semilla 2027     # otra semilla, para comparar

Pasos:
  1. Clasificar los 135 mutantes comparando su estado final con el del original (Aer, sin shots).
  2. Calibrar: ejecutar el original con 100 000 shots en cada nivel de ruido.
  3. Para cada número de shots y nivel de ruido, ejecutar 100 veces en Aer los 276 circuitos:
     las 138 variantes (135 mutantes y 3 originales) con los objetivos 0...0 y 1...1.
  4. Para cada referencia y conjunto de prueba, decidir en cada repetición si el conjunto
     detecta a cada circuito, y calcular el puntaje de mutación.
  5. Guardar los CSV en resultados/.
"""
import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
import qiskit
import qiskit_aer
import scipy

import grover_mutacion as gm

SHOTS = (100, 1000)
RUIDOS = (0.0, 0.01, 0.02, 0.05)
REFERENCIAS = ("calibrada", "ideal")
CONJUNTOS = ("C1", "C1p", "C2")
ALFA = 0.05                 # significancia de cada conjunto de prueba
REPETICIONES = 100
SEMILLA = 2026
SHOTS_CALIBRACION = 100_000


def variantes(n):
    """Los circuitos de un tamaño: el original (None) y sus 15n mutantes."""
    return [None] + gm.generar_mutantes(n)


def nombre(variante):
    return "original" if variante is None else variante.id


# ---------------------------------------------------------------------------
# Paso 1: clasificación exacta de los mutantes (sin shots)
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
        "n": m.n, "mutante": m.id, "operador": m.operador, "puerta": m.puerta,
        "posicion": m.posicion, "qubit": m.qubit, "clase": clase,
        "fidelidad_min": min(fidelidades), "exito_min": min(exitos), "exito_max": max(exitos),
        "caida_min": min(caidas), "caida_max": max(caidas),
        "aumenta_exito": min(caidas) < -1e-12,  # ¿mejora el éxito en algún objetivo?
    }


# ---------------------------------------------------------------------------
# Pasos 2 y 3: ejecuciones en Aer
# ---------------------------------------------------------------------------
def calibrar(n, objetivo, ruido, rng):
    """Éxito del original medido en Aer con muchos shots y el mismo ruido (referencia calibrada)."""
    simulador = gm.simulador(ruido)
    resultado = simulador.run(gm.circuito_medido(n, objetivo), shots=SHOTS_CALIBRACION,
                              seed_simulator=int(rng.integers(2**31))).result()
    return resultado.get_counts().get(gm.en_bits(objetivo, n), 0) / SHOTS_CALIBRACION


def ejecutar_en_aer(claves, shots, ruido, rng, repeticiones):
    """Ejecuta en Aer, `repeticiones` veces, los circuitos de `claves` (tuplas n, variante, objetivo).

    Cada repetición es una ejecución de todos los circuitos con `shots` shots.
    Devuelve aciertos[clave]: cuántos shots leyeron el objetivo, uno por repetición.
    """
    simulador = gm.simulador(ruido)
    circuitos = [gm.circuito_medido(n, t, v) for n, v, t in claves]
    aciertos = {clave: [] for clave in claves}
    for _ in range(repeticiones):
        semilla = int(rng.integers(2**31))  # cada repetición usa otros números aleatorios
        resultado = simulador.run(circuitos, shots=shots, seed_simulator=semilla).result()
        for i, (n, v, t) in enumerate(claves):
            conteos = resultado.get_counts(i)  # p. ej. {"101": 941, "001": 12, ...}
            aciertos[(n, v, t)].append(conteos.get(gm.en_bits(t, n), 0))
    return aciertos


# ---------------------------------------------------------------------------
# Paso 4: prueba de cada conjunto
# ---------------------------------------------------------------------------
def probar_conjunto(n, objetivos, aciertos, shots, p_referencia, alfa, repeticiones):
    """Veredicto del conjunto en cada repetición, para cada circuito de un tamaño.

    p_referencia[t] es el éxito del original con el que se comparan los aciertos del objetivo t.
    Devuelve veredictos[variante]: una lista con True en las repeticiones en que lo detecta.
    """
    alfa_caso = alfa / len(objetivos)  # corrección de Bonferroni
    criticos = {t: gm.valor_critico(shots, p_referencia[t], alfa_caso) for t in objetivos}

    veredictos = {}
    for v in variantes(n):
        veredictos[v] = []
        for r in range(repeticiones):
            # El conjunto detecta si al menos uno de sus casos tuvo pocos aciertos.
            detecta = any(aciertos[(n, v, t)][r] <= criticos[t] for t in objetivos)
            veredictos[v].append(detecta)
    return veredictos


# ---------------------------------------------------------------------------
# Experimento completo
# ---------------------------------------------------------------------------
def ejecutar(semilla=SEMILLA, repeticiones=REPETICIONES, lista_shots=SHOTS, ruidos=RUIDOS,
             referencias=REFERENCIAS, alfa=ALFA, avisar=print, tamanos=gm.TAMANOS):
    """Experimento completo. Con tamanos=(3,) ejecuta solo el registro de 3 qubits (lo usa el backend)."""
    inicio = time.perf_counter()
    poblacion = pd.DataFrame([clasificar_mutante(m) for n in tamanos for m in gm.generar_mutantes(n)])
    clase = {(f.n, f.mutante): f.clase for f in poblacion.itertuples()}
    no_equivalentes = [k for k, c in clase.items() if c != "equivalente"]
    observables = [k for k, c in clase.items() if c == "observable"]
    heridos = [k for k, c in clase.items() if c == "herido"]

    # Circuitos que se ejecutan: cada variante con los objetivos de C2, que incluyen los de C1 y C1′.
    claves = [(n, v, t) for n in tamanos for v in variantes(n) for t in gm.conjuntos_de_prueba(n)["C2"]]
    objetivos = sorted({(n, t) for n, _, t in claves})
    p_ideal = {(n, t): float(gm.probabilidades(n, t)[t]) for n, t in objetivos}
    rng = np.random.default_rng(semilla)  # de aquí salen todas las semillas de Aer

    filas_calibracion, filas_detecciones, filas_puntaje = [], [], []
    for ruido in ruidos:
        p_calibrada = {(n, t): calibrar(n, t, ruido, rng) for n, t in objetivos}
        for n, t in objetivos:
            filas_calibracion.append({"ruido": ruido, "n": n, "objetivo": t,
                                      "exito_ideal": p_ideal[(n, t)], "exito_calibrado": p_calibrada[(n, t)]})
        for shots in lista_shots:
            avisar(f"  ruido {ruido}, {shots} shots ({time.perf_counter() - inicio:.0f} s)")
            aciertos = ejecutar_en_aer(claves, shots, ruido, rng, repeticiones)
            for referencia in referencias:
                p_ref = p_calibrada if referencia == "calibrada" else p_ideal
                for conjunto in CONJUNTOS:
                    detectado = {}  # detectado[(n, nombre)] = veredictos por repetición
                    for n in tamanos:
                        casos = gm.conjuntos_de_prueba(n)[conjunto]
                        veredictos = probar_conjunto(n, casos, aciertos, shots,
                                                     {t: p_ref[(n, t)] for t in casos}, alfa, repeticiones)
                        for v in variantes(n):
                            detectado[(n, nombre(v))] = veredictos[v]
                            filas_detecciones.append({
                                "shots": shots, "ruido": ruido, "referencia": referencia,
                                "conjunto": conjunto, "n": n, "mutante": nombre(v),
                                "operador": "" if v is None else v.operador,
                                "puerta": "" if v is None else v.puerta,
                                "posicion": "" if v is None else v.posicion,
                                "qubit": -1 if v is None else v.qubit,
                                "detecciones": sum(veredictos[v]), "repeticiones": repeticiones,
                                "tasa_deteccion": sum(veredictos[v]) / repeticiones,
                            })
                    # Puntaje de mutación (MS) y falsas alarmas de cada repetición.
                    for r in range(repeticiones):
                        muertos = sum(detectado[k][r] for k in no_equivalentes)
                        muertos_observables = sum(detectado[k][r] for k in observables)
                        falsas_alarmas = sum(detectado[(n, "original")][r] for n in tamanos)
                        filas_puntaje.append({
                            "shots": shots, "ruido": ruido, "referencia": referencia,
                            "conjunto": conjunto, "repeticion": r, "muertos": muertos,
                            "muertos_observables": muertos_observables,
                            "ms": muertos / len(no_equivalentes),
                            # MS ampliado: los heridos cuentan como detectados, porque la
                            # comparación de estados (fidelidad) sí los distingue.
                            "ms_ampliado": (muertos_observables + len(heridos)) / len(no_equivalentes),
                            "falsas_alarmas": falsas_alarmas,
                        })
    return (poblacion, pd.DataFrame(filas_calibracion), pd.DataFrame(filas_detecciones),
            pd.DataFrame(filas_puntaje))


def main():
    parser = argparse.ArgumentParser(description="Experimento de mutación sobre Grover con Qiskit Aer")
    parser.add_argument("--semilla", type=int, default=SEMILLA)
    parser.add_argument("--repeticiones", type=int, default=REPETICIONES)
    parser.add_argument("--salida", default="resultados", help="carpeta de resultados")
    args = parser.parse_args()
    if not 1 <= args.repeticiones <= 100:
        raise SystemExit("Las repeticiones deben estar entre 1 y 100")

    print(f"Ejecutando en Qiskit Aer (semilla {args.semilla}, {args.repeticiones} repeticiones)")
    inicio = time.perf_counter()
    poblacion, calibracion, detecciones, puntaje = ejecutar(args.semilla, args.repeticiones)
    segundos = time.perf_counter() - inicio

    carpeta = Path(__file__).parent / args.salida
    carpeta.mkdir(exist_ok=True)
    poblacion.to_csv(carpeta / "poblacion.csv", index=False)
    calibracion.to_csv(carpeta / "calibracion.csv", index=False)
    detecciones.to_csv(carpeta / "detecciones.csv", index=False)
    puntaje.to_csv(carpeta / "puntaje_por_repeticion.csv", index=False)

    circuitos = sum(len(variantes(n)) * len(gm.conjuntos_de_prueba(n)["C2"]) for n in gm.TAMANOS)
    info = {
        "semilla": args.semilla, "repeticiones": args.repeticiones, "alfa": ALFA,
        "shots": list(SHOTS), "ruidos": list(RUIDOS), "referencias": list(REFERENCIAS),
        "conjuntos": list(CONJUNTOS), "mutantes": len(poblacion),
        "circuitos_por_repeticion": circuitos,
        "ejecuciones_en_aer": circuitos * len(SHOTS) * len(RUIDOS) * args.repeticiones,
        "shots_totales": circuitos * args.repeticiones * len(RUIDOS) * sum(SHOTS)
                         + len(calibracion) * SHOTS_CALIBRACION,
        "segundos": round(segundos, 1),
        "python": platform.python_version(), "qiskit": qiskit.__version__,
        "qiskit_aer": qiskit_aer.__version__, "numpy": np.__version__, "scipy": scipy.__version__,
        "pandas": pd.__version__, "sistema": platform.platform(),
    }
    (carpeta / "ejecucion.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
