"""Comprobaciones del montaje (sección 5.2.4 del informe).

1. El éxito del original coincide con la fórmula sen²((2k + 1)θ).
2. Las probabilidades de Qiskit coinciden con una simulación hecha a mano.
3. El muestreo binomial coincide con medir disparo a disparo e invertir bits.
4. Con la misma semilla se obtienen los mismos resultados.
"""
import math

import numpy as np
from qiskit.primitives import StatevectorSampler

import ejecutar_experimento as ex
import grover_mutacion as gm

# Matrices 2x2 de las puertas que se insertan.
c, s = math.cos(gm.ANGULO_RY / 2), math.sin(gm.ANGULO_RY / 2)
PUERTAS = {
    "X": np.array([[0, 1], [1, 0]]),
    "Z": np.array([[1, 0], [0, -1]]),
    "RY": np.array([[c, -s], [s, c]]),
}


def exito_teorico(n):
    """sen²((2k + 1)θ), con sen θ = 1/√N."""
    k = gm.iteraciones(n)
    theta = math.asin(1 / math.sqrt(2**n))
    return math.sin((2 * k + 1) * theta) ** 2


def aplicar_puerta(psi, U, q):
    """Aplica la matriz 2x2 U al qubit q, recorriendo los pares de estados que difieren en q."""
    nuevo = psi.copy()
    for x in range(len(psi)):
        if (x >> q) & 1 == 0:      # x tiene el bit q en 0...
            y = x | (1 << q)       # ...y y es el mismo estado con el bit q en 1
            nuevo[x] = U[0, 0] * psi[x] + U[0, 1] * psi[y]
            nuevo[y] = U[1, 0] * psi[x] + U[1, 1] * psi[y]
    return nuevo


def simular_a_mano(n, t, m):
    """Grover escrito directamente sobre el vector de amplitudes, sin Qiskit."""
    N = 2**n
    psi = np.full(N, 1 / math.sqrt(N), dtype=complex)  # superposición uniforme
    if m is not None and m.posicion == "A":
        psi = aplicar_puerta(psi, PUERTAS[m.puerta], m.qubit)
    for i in range(gm.iteraciones(n)):
        psi[t] = -psi[t]                                # oráculo: cambia el signo del objetivo
        if m is not None and m.posicion == "B" and i == 0:
            psi = aplicar_puerta(psi, PUERTAS[m.puerta], m.qubit)
        psi = 2 * psi.mean() - psi                      # difusor: inversión respecto de la media
    if m is not None and m.posicion == "C":
        psi = aplicar_puerta(psi, PUERTAS[m.puerta], m.qubit)
    return np.abs(psi) ** 2


def aciertos_disparo_a_disparo(n, t, m, ruido, shots, repeticiones, semilla):
    """Mide el circuito shot a shot con Qiskit, invierte cada bit leído con probabilidad
    `ruido` y cuenta cuántas lecturas son el objetivo. Devuelve un conteo por repetición."""
    qc = gm.construir_circuito(n, t, m)
    qc.measure_all()
    rng = np.random.default_rng(semilla)
    sampler = StatevectorSampler(seed=rng)  # con un generador, cada repetición es distinta
    resultados = sampler.run([qc] * repeticiones, shots=shots).result()
    conteos = []
    for resultado in resultados:
        aciertos = 0
        for bits in resultado.data.meas.get_bitstrings():  # una cadena por shot, p. ej. "101"
            x = int(bits, 2)
            for q in range(n):
                if rng.random() < ruido:  # el bit q se lee invertido
                    x ^= 1 << q
            if x == t:
                aciertos += 1
        conteos.append(aciertos)
    return np.array(conteos)


def main():
    print("1) Éxito del original: Qiskit frente a la fórmula")
    for n in gm.TAMANOS:
        print(f"   {n} qubits: {gm.probabilidades(n, 0)[0]:.6f}  {exito_teorico(n):.6f}")

    print("2) Qiskit frente a la simulación a mano (81 mutantes, 3 originales, todos los objetivos)")
    diferencia = 0.0
    for n in gm.TAMANOS:
        for v in ex.variantes(n):
            for t in range(2**n):
                d = np.max(np.abs(gm.probabilidades(n, t, v) - simular_a_mano(n, t, v)))
                diferencia = max(diferencia, d)
    print(f"   diferencia máxima = {diferencia:.2e}")

    print("3) Modelo binomial frente a disparo a disparo (1000 shots, 300 repeticiones)")
    casos = [
        (2, 3, None, 0.01),
        (3, 0, None, 0.02),
        (3, 7, gm.Mutante(3, "RY", "C", 0), 0.02),
        (4, 5, gm.Mutante(4, "X", "B", 1), 0.05),
        (3, 0, gm.Mutante(3, "RY", "A", 2), 0.0),
    ]
    for n, t, m, ruido in casos:
        p = gm.probabilidad_acierto(gm.probabilidades(n, t, m), n, t, ruido)
        aciertos = aciertos_disparo_a_disparo(n, t, m, ruido, 1000, 300, 2026)
        esperado = 1000 * p
        varianza = 1000 * p * (1 - p)
        z = (aciertos.mean() - esperado) / math.sqrt(varianza / len(aciertos))  # errores estándar
        print(f"   {ex.nombre(m):12s} ruido={ruido}: media={aciertos.mean():.2f} "
              f"esperado={esperado:.2f} z={z:+.2f}")

    print("4) Reproducibilidad de la configuración base (1000 shots, sin ruido)")
    base = dict(repeticiones=100, lista_shots=(1000,), ruidos=(0.0,), referencias=("calibrada",))
    a = ex.ejecutar(2026, **base)[1]
    b = ex.ejecutar(2026, **base)[1]
    print(f"   misma semilla, resultados idénticos: {a.equals(b)}")
    puntaje = ex.ejecutar(2027, **base)[2].groupby("conjunto")["ms"].mean()
    print("   MS medio con la semilla 2027:", {k: round(100 * v, 2) for k, v in puntaje.items()})


if __name__ == "__main__":
    main()
