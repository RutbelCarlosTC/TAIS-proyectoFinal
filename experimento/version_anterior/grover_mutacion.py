"""Módulo del experimento: el algoritmo de Grover, sus mutantes y la prueba estadística.

Aquí está todo lo que define una ejecución (secciones 5.2.2 y 5.2.3 del informe):
  1. construir el circuito de Grover, original o con una puerta añadida (mutante);
  2. calcular sus probabilidades ideales con Statevector;
  3. añadir el ruido de lectura;
  4. decidir con una prueba binomial si un caso de prueba detecta al mutante.

Convención de Qiskit: el qubit 0 es el bit situado más a la derecha de la salida.
Por eso el bit q del objetivo t se obtiene con (t >> q) & 1.
"""
import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector
from scipy.stats import binom

TAMANOS = (2, 3, 4)            # qubits del registro
OPERADORES = ("X", "Z", "RY")  # puerta que se añade
POSICIONES = ("A", "B", "C")   # lugar donde se añade
ANGULO_RY = math.pi / 8        # RY gira el qubit 22,5° alrededor del eje Y


@dataclass(frozen=True)
class Mutante:
    """Un mutante de primer orden: una sola puerta adicional."""

    n: int          # tamaño del registro (2, 3 o 4 qubits)
    puerta: str     # "X", "Z" o "RY"
    posicion: str   # "A", "B" o "C"
    qubit: int      # qubit en el que se inserta la puerta

    @property
    def id(self):
        """Nombre legible, por ejemplo "RY@C-q0-n3"."""
        return f"{self.puerta}@{self.posicion}-q{self.qubit}-n{self.n}"


def iteraciones(n):
    """Iteraciones de Grover para un solo estado marcado: ⌊(π/4)·√N⌋, con N = 2^n."""
    return math.floor(math.pi / 4 * math.sqrt(2**n))


def generar_mutantes(n):
    """Los 9n mutantes de un tamaño: 3 puertas × 3 posiciones × n qubits."""
    mutantes = []
    for puerta in OPERADORES:
        for posicion in POSICIONES:
            for qubit in range(n):
                mutantes.append(Mutante(n, puerta, posicion, qubit))
    return mutantes


# ---------------------------------------------------------------------------
# 1. Construcción del circuito
# ---------------------------------------------------------------------------
def _z_multicontrolada(qc, n):
    """Cambia el signo del estado |11...1>: una X multicontrolada entre dos Hadamard."""
    qc.h(n - 1)
    qc.mcx(list(range(n - 1)), n - 1)
    qc.h(n - 1)


def _oraculo(qc, n, objetivo):
    """Cambia el signo de la amplitud del objetivo."""
    ceros = [q for q in range(n) if (objetivo >> q) & 1 == 0]
    if ceros:
        qc.x(ceros)  # convierte el objetivo en |11...1>
    _z_multicontrolada(qc, n)
    if ceros:
        qc.x(ceros)  # deshace el cambio


def _difusor(qc, n):
    """Inversión respecto de la media (reflexión sobre la superposición uniforme)."""
    qc.h(range(n))
    qc.x(range(n))
    _z_multicontrolada(qc, n)
    qc.x(range(n))
    qc.h(range(n))


def _insertar_puerta(qc, puerta, qubit):
    if puerta == "X":
        qc.x(qubit)
    elif puerta == "Z":
        qc.z(qubit)
    else:
        qc.ry(ANGULO_RY, qubit)


def construir_circuito(n, objetivo, mutante=None):
    """Circuito de Grover que busca `objetivo`. Con un mutante, añade su puerta.

    A: después de la preparación con Hadamard.
    B: después del primer oráculo (solo en la primera iteración).
    C: después del último difusor.
    """
    qc = QuantumCircuit(n)
    qc.h(range(n))  # superposición uniforme
    if mutante is not None and mutante.posicion == "A":
        _insertar_puerta(qc, mutante.puerta, mutante.qubit)
    for i in range(iteraciones(n)):
        _oraculo(qc, n, objetivo)
        if mutante is not None and mutante.posicion == "B" and i == 0:
            _insertar_puerta(qc, mutante.puerta, mutante.qubit)
        _difusor(qc, n)
    if mutante is not None and mutante.posicion == "C":
        _insertar_puerta(qc, mutante.puerta, mutante.qubit)
    return qc


# ---------------------------------------------------------------------------
# 2. Probabilidades ideales (sin ruido ni muestreo)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def estado(n, objetivo, mutante=None):
    """Vector de estado final: una amplitud compleja por salida.

    lru_cache guarda el resultado: cada circuito se simula una sola vez.
    """
    return Statevector(construir_circuito(n, objetivo, mutante)).data


def probabilidades(n, objetivo, mutante=None):
    """Probabilidad de cada salida: el módulo de su amplitud al cuadrado."""
    return np.abs(estado(n, objetivo, mutante)) ** 2


def fidelidad(a, b):
    """|<a|b>|². Vale 1 cuando los dos estados son iguales salvo una fase global."""
    return float(abs(np.vdot(a, b)) ** 2)


# ---------------------------------------------------------------------------
# 3. Ruido de lectura
# ---------------------------------------------------------------------------
def probabilidad_acierto(p, n, objetivo, ruido):
    """Probabilidad de leer el objetivo si cada bit se lee invertido con probabilidad `ruido`.

    Una salida x se lee como el objetivo cuando se invierten justo los d bits en que
    difieren (d = distancia de Hamming) y ninguno de los otros n - d:
        P(leer objetivo) = suma sobre x de  p(x) · ruido^d · (1 - ruido)^(n - d)
    """
    if ruido == 0:
        return float(p[objetivo])
    d = np.array([bin(x ^ objetivo).count("1") for x in range(2**n)])  # distancia de cada salida
    return float(np.sum(p * ruido**d * (1 - ruido) ** (n - d)))


# ---------------------------------------------------------------------------
# 4. Prueba estadística
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def valor_critico(shots, p_ref, alfa):
    """Mayor número de aciertos que la prueba considera una caída significativa.

    Si el circuito fuera el original, sus aciertos seguirían una binomial(shots, p_ref).
    El valor p de h aciertos es P(X <= h). El valor crítico es el mayor h cuyo valor p
    no supera alfa: un caso de prueba detecta al mutante cuando aciertos <= valor crítico.
    Devuelve -1 cuando ningún resultado es tan bajo (la prueba no puede detectar).
    """
    p_ref = min(max(p_ref, 0.0), 1.0)  # corrige redondeos como 1.0000000000000002
    # binom.ppf da el menor h con P(X <= h) >= alfa; el valor crítico es ese h o el anterior.
    h = int(binom.ppf(alfa, shots, p_ref))
    if binom.cdf(h, shots, p_ref) <= alfa:
        return h
    return h - 1


def conjuntos_de_prueba(n):
    """Objetivos que busca cada conjunto de prueba con un registro de n qubits."""
    todos_unos = 2**n - 1
    return {
        "C1": [0],                 # un objetivo: 0...0
        "C1p": [todos_unos],       # C1': un objetivo, 1...1
        "C2": [0, todos_unos],     # los dos objetivos complementarios
        "C3": list(range(2**n)),   # todos los objetivos
    }
