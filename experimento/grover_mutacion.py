"""Módulo del experimento: el algoritmo de Grover, sus mutantes y la prueba estadística.

Aquí está todo lo que define una ejecución:
  1. construir el circuito de Grover, original o con un error introducido (mutante);
  2. ejecutarlo en Qiskit Aer: el estado exacto, o shots con ruido de lectura;
  3. decidir con una prueba binomial si un caso de prueba detecta al mutante.

Convención de Qiskit: el qubit 0 es el bit situado más a la derecha de la salida.
Por eso el bit q del objetivo t se obtiene con (t >> q) & 1.
"""
import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator
from qiskit_aer.noise import NoiseModel, ReadoutError
from scipy.stats import binom

TAMANOS = (2, 3, 4)                                     # qubits del registro
OPERADORES = ("adicion", "eliminacion", "sustitucion")  # tipo de error que se introduce
POSICIONES = ("A", "B", "C")   # A: preparación, B: primer oráculo, C: último difusor
PUERTAS_ADICION = ("X", "Z", "RY")                      # compuertas que se añaden
ANGULO_RY = math.pi / 8                                 # RY gira el qubit 22,5° alrededor del eje Y

# Compuerta que quita la eliminación y compuerta que pone la sustitución en cada posición:
#   A y C: la Hadamard del qubit se quita, o se cambia por una X.
#   B: el qubit deja de formar parte de la Z multicontrolada del oráculo (se quita un control),
#      o esa Z multicontrolada se cambia por una X multicontrolada que actúa sobre el qubit.
QUITADA = {"A": "H", "B": "MCZ", "C": "H"}
PUESTA = {"A": "X", "B": "MCX", "C": "X"}


@dataclass(frozen=True)
class Mutante:
    """Un mutante de primer orden: un solo cambio en una compuerta del circuito."""

    n: int          # tamaño del registro (2, 3 o 4 qubits)
    operador: str   # "adicion", "eliminacion" o "sustitucion"
    posicion: str   # "A", "B" o "C"
    qubit: int      # qubit afectado
    puerta: str     # compuerta añadida (X, Z, RY), quitada (H, MCZ) o puesta en su lugar (X, MCX)

    @property
    def id(self):
        """Nombre legible, por ejemplo "adicion-RY@C-q0-n3" o "eliminacion-H@A-q1-n4"."""
        return f"{self.operador}-{self.puerta}@{self.posicion}-q{self.qubit}-n{self.n}"


def iteraciones(n):
    """Iteraciones de Grover para un solo estado marcado: ⌊(π/4)·√N⌋, con N = 2^n."""
    return math.floor(math.pi / 4 * math.sqrt(2**n))


def generar_mutantes(n):
    """Los 15n mutantes de un tamaño: 9n de adición, 3n de eliminación y 3n de sustitución."""
    mutantes = []
    for posicion in POSICIONES:
        for qubit in range(n):
            for puerta in PUERTAS_ADICION:
                mutantes.append(Mutante(n, "adicion", posicion, qubit, puerta))
    for posicion in POSICIONES:
        for qubit in range(n):
            mutantes.append(Mutante(n, "eliminacion", posicion, qubit, QUITADA[posicion]))
    for posicion in POSICIONES:
        for qubit in range(n):
            mutantes.append(Mutante(n, "sustitucion", posicion, qubit, PUESTA[posicion]))
    return mutantes


# ---------------------------------------------------------------------------
# 1. Construcción del circuito
# ---------------------------------------------------------------------------
def _toca(mutante, operador, posicion, qubit=None):
    """¿El mutante aplica `operador` en `posicion` (y en `qubit`, si se indica)?"""
    if mutante is None or mutante.operador != operador or mutante.posicion != posicion:
        return False
    return qubit is None or mutante.qubit == qubit


def _hadamard(qc, qubit, posicion, mutante):
    """Pone la H del qubit. Un mutante de esta posición puede quitarla o cambiarla por X."""
    if _toca(mutante, "eliminacion", posicion, qubit):
        return              # eliminación: la H no se pone
    if _toca(mutante, "sustitucion", posicion, qubit):
        qc.x(qubit)         # sustitución: X en lugar de H
    else:
        qc.h(qubit)


def _z_multicontrolada(qc, qubits):
    """Cambia el signo cuando todos los `qubits` valen 1: una X multicontrolada entre dos H."""
    *controles, ultimo = qubits
    qc.h(ultimo)
    if controles:
        qc.mcx(controles, ultimo)
    else:
        qc.x(ultimo)        # sin controles queda H·X·H = Z
    qc.h(ultimo)


def _oraculo(qc, n, objetivo, mutante):
    """Cambia el signo de la amplitud del objetivo. Un mutante de B lo altera."""
    ceros = [q for q in range(n) if (objetivo >> q) & 1 == 0]
    if ceros:
        qc.x(ceros)  # convierte el objetivo en |11...1>
    todos = list(range(n))
    if _toca(mutante, "eliminacion", "B"):
        otros = [q for q in todos if q != mutante.qubit]
        _z_multicontrolada(qc, otros)          # falta un qubit en la Z multicontrolada
    elif _toca(mutante, "sustitucion", "B"):
        otros = [q for q in todos if q != mutante.qubit]
        qc.mcx(otros, mutante.qubit)           # X multicontrolada en lugar de la Z
    else:
        _z_multicontrolada(qc, todos)
    if ceros:
        qc.x(ceros)  # deshace el cambio


def _difusor(qc, n, mutante):
    """Inversión respecto de la media. Un mutante de C altera la H final de un qubit."""
    qc.h(range(n))
    qc.x(range(n))
    _z_multicontrolada(qc, list(range(n)))
    qc.x(range(n))
    for q in range(n):
        _hadamard(qc, q, "C", mutante)


def _adicion(qc, posicion, mutante):
    """Si el mutante es de adición en esta posición, añade su compuerta."""
    if not _toca(mutante, "adicion", posicion):
        return
    if mutante.puerta == "X":
        qc.x(mutante.qubit)
    elif mutante.puerta == "Z":
        qc.z(mutante.qubit)
    else:
        qc.ry(ANGULO_RY, mutante.qubit)


def construir_circuito(n, objetivo, mutante=None):
    """Circuito de Grover que busca `objetivo`. Con un mutante, introduce su error.

    A: la preparación (las H iniciales); la adición va justo después.
    B: el primer oráculo; la adición va justo después.
    C: el último difusor (sus H finales); la adición va justo después.
    """
    qc = QuantumCircuit(n)
    r = iteraciones(n)
    for q in range(n):                        # preparación: superposición uniforme
        _hadamard(qc, q, "A", mutante)
    _adicion(qc, "A", mutante)
    for i in range(r):
        primera, ultima = (i == 0), (i == r - 1)
        _oraculo(qc, n, objetivo, mutante if primera else None)   # B: solo el primer oráculo
        if primera:
            _adicion(qc, "B", mutante)
        _difusor(qc, n, mutante if ultima else None)              # C: solo el último difusor
    _adicion(qc, "C", mutante)
    return qc


# ---------------------------------------------------------------------------
# 2. Ejecución en Qiskit Aer
# ---------------------------------------------------------------------------
SIMULADOR_EXACTO = AerSimulator(method="statevector")


def estado_final(qc):
    """Vector de estado al final del circuito, calculado con Aer: una amplitud por salida."""
    qc = qc.copy()
    qc.save_statevector()
    return np.asarray(SIMULADOR_EXACTO.run(qc).result().get_statevector())


@lru_cache(maxsize=None)
def estado(n, objetivo, mutante=None):
    """Estado final de un circuito. lru_cache guarda el resultado: cada uno se simula una vez."""
    return estado_final(construir_circuito(n, objetivo, mutante))


def probabilidades(n, objetivo, mutante=None):
    """Probabilidad de cada salida: el módulo de su amplitud al cuadrado."""
    return np.abs(estado(n, objetivo, mutante)) ** 2


def fidelidad(a, b):
    """|<a|b>|². Vale 1 cuando los dos estados son iguales salvo una fase global."""
    return float(abs(np.vdot(a, b)) ** 2)


def simulador(ruido):
    """AerSimulator con ruido de lectura: cada bit medido se lee invertido con probabilidad `ruido`."""
    if ruido == 0:
        return AerSimulator(method="statevector")
    modelo = NoiseModel()
    modelo.add_all_qubit_readout_error(ReadoutError([[1 - ruido, ruido], [ruido, 1 - ruido]]))
    return AerSimulator(method="statevector", noise_model=modelo)


def circuito_medido(n, objetivo, mutante=None):
    """El circuito con la medición de todos los qubits al final, listo para ejecutar con shots."""
    qc = construir_circuito(n, objetivo, mutante)
    qc.measure_all()
    return qc


def en_bits(objetivo, n):
    """El objetivo como aparece en los conteos de Qiskit: 5 con 3 qubits es "101"."""
    return format(objetivo, f"0{n}b")


# ---------------------------------------------------------------------------
# 3. Prueba estadística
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
    }
