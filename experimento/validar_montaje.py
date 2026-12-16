"""Comprobaciones del montaje (sección 5.2.4 del informe).

1. El éxito del original coincide con la fórmula sen²((2k + 1)θ).
2. Las probabilidades de Aer coinciden con una simulación hecha a mano, sin Qiskit,
   para los 135 mutantes, los 3 originales y todos los objetivos.
3. El ruido de lectura de Aer coincide con la fórmula P = Σ p(x)·ε^d·(1 − ε)^(n − d),
   y los aciertos de cada ejecución varían como una binomial.
4. Con la misma semilla se obtienen los mismos resultados.
"""
import math

import numpy as np

import ejecutar_experimento as ex
import grover_mutacion as gm

# Matrices 2x2 de las compuertas de un qubit.
c, s = math.cos(gm.ANGULO_RY / 2), math.sin(gm.ANGULO_RY / 2)
H = np.array([[1, 1], [1, -1]]) / math.sqrt(2)
X = np.array([[0, 1], [1, 0]])
PUERTAS = {"X": X, "Z": np.array([[1, 0], [0, -1]]), "RY": np.array([[c, -s], [s, c]])}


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


def es(m, operador, posicion):
    return m is not None and m.operador == operador and m.posicion == posicion


def cambiar_h(psi, m, posicion):
    """Eliminación o sustitución de la H de un qubit (posiciones A y C).

    Como H·H = I, quitar la H equivale a aplicar otra H después de la capa completa,
    y cambiarla por X equivale a aplicar H y después X.
    """
    if es(m, "eliminacion", posicion) or es(m, "sustitucion", posicion):
        psi = aplicar_puerta(psi, H, m.qubit)
        if m.operador == "sustitucion":
            psi = aplicar_puerta(psi, X, m.qubit)
    return psi


def oraculo_a_mano(psi, t, m):
    """Cambia el signo del objetivo. Un mutante de B afecta también al vecino t con el bit q invertido."""
    psi = psi.copy()
    vecino = t ^ (1 << m.qubit) if m is not None else None
    if es(m, "eliminacion", "B"):      # sin el control q se marcan el objetivo y su vecino
        psi[t], psi[vecino] = -psi[t], -psi[vecino]
    elif es(m, "sustitucion", "B"):    # la X multicontrolada intercambia sus amplitudes
        psi[t], psi[vecino] = psi[vecino], psi[t]
    else:
        psi[t] = -psi[t]
    return psi


def simular_a_mano(n, t, m):
    """Grover escrito directamente sobre el vector de amplitudes, sin Qiskit."""
    N = 2**n
    r = gm.iteraciones(n)
    psi = np.full(N, 1 / math.sqrt(N), dtype=complex)  # capa completa de H
    psi = cambiar_h(psi, m, "A")
    if es(m, "adicion", "A"):
        psi = aplicar_puerta(psi, PUERTAS[m.puerta], m.qubit)
    for i in range(r):
        psi = oraculo_a_mano(psi, t, m if i == 0 else None)
        if i == 0 and es(m, "adicion", "B"):
            psi = aplicar_puerta(psi, PUERTAS[m.puerta], m.qubit)
        psi = 2 * psi.mean() - psi                     # difusor: inversión respecto de la media
        if i == r - 1:
            psi = cambiar_h(psi, m, "C")
    if es(m, "adicion", "C"):
        psi = aplicar_puerta(psi, PUERTAS[m.puerta], m.qubit)
    return np.abs(psi) ** 2


def probabilidad_con_ruido(p, n, objetivo, ruido):
    """Probabilidad de leer el objetivo si cada bit se lee invertido con probabilidad `ruido`.

    Una salida x se lee como el objetivo cuando se invierten justo los d bits en que difieren
    (d = distancia de Hamming) y ninguno de los otros n - d.
    """
    d = np.array([bin(x ^ objetivo).count("1") for x in range(2**n)])
    return float(np.sum(p * ruido**d * (1 - ruido) ** (n - d)))


def main():
    print("1) Éxito del original: Aer frente a la fórmula")
    for n in gm.TAMANOS:
        print(f"   {n} qubits: {gm.probabilidades(n, 0)[0]:.6f}  {exito_teorico(n):.6f}")

    print("2) Aer frente a la simulación a mano (135 mutantes, 3 originales, todos los objetivos)")
    diferencia = 0.0
    for n in gm.TAMANOS:
        for v in ex.variantes(n):
            for t in range(2**n):
                d = np.max(np.abs(gm.probabilidades(n, t, v) - simular_a_mano(n, t, v)))
                diferencia = max(diferencia, d)
    print(f"   diferencia máxima = {diferencia:.2e}")

    print("3) Ruido de lectura de Aer frente a la fórmula (1000 shots, 300 ejecuciones)")
    casos = [
        (2, 3, None, 0.01),
        (3, 0, None, 0.02),
        (3, 7, gm.Mutante(3, "adicion", "C", 0, "RY"), 0.02),
        (4, 5, gm.Mutante(4, "eliminacion", "B", 1, "MCZ"), 0.05),
        (4, 15, gm.Mutante(4, "sustitucion", "A", 2, "X"), 0.05),
    ]
    for n, t, m, ruido in casos:
        p = probabilidad_con_ruido(gm.probabilidades(n, t, m), n, t, ruido)
        qc = gm.circuito_medido(n, t, m)
        resultado = gm.simulador(ruido).run([qc] * 300, shots=1000, seed_simulator=2026).result()
        aciertos = np.array([resultado.get_counts(i).get(gm.en_bits(t, n), 0) for i in range(300)])
        esperado, desviacion = 1000 * p, math.sqrt(1000 * p * (1 - p))
        z = (aciertos.mean() - esperado) / (desviacion / math.sqrt(len(aciertos)))  # errores estándar
        print(f"   {ex.nombre(m):28s} ruido={ruido}: media={aciertos.mean():7.2f} esperado={esperado:7.2f} "
              f"z={z:+.2f} | desviación {aciertos.std():5.2f} (binomial: {desviacion:5.2f})")

    print("4) Reproducibilidad (1000 shots, sin ruido, 20 repeticiones)")
    base = dict(repeticiones=20, lista_shots=(1000,), ruidos=(0.0,), referencias=("calibrada",),
                avisar=lambda texto: None)
    a = ex.ejecutar(2026, **base)[2]
    b = ex.ejecutar(2026, **base)[2]
    print(f"   misma semilla, resultados idénticos: {a.equals(b)}")
    puntaje = ex.ejecutar(2027, **base)[3].groupby("conjunto")["ms"].mean()
    print("   MS medio con la semilla 2027:", {k: round(100 * v, 2) for k, v in puntaje.items()})


if __name__ == "__main__":
    main()
