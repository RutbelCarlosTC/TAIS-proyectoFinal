"""Genera las tablas de resultados del informe (Tablas 9 a 18) y las cifras que cita el texto.

Uso: python tablas_informe.py
Lee los CSV de resultados/ y escribe resultados/tablas_informe.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from qiskit.quantum_info import Statevector
from scipy.stats import binom

import grover_mutacion as gm

CARPETA = Path(__file__).parent / "resultados"
CONJUNTOS = ("C1", "C1p", "C2", "C3")
NOMBRE = {"C1": "C1", "C1p": "C1′", "C2": "C2", "C3": "C3"}
MUERTO = 0.90  # detectado en 90 o más de las 100 repeticiones
VIVO = 0.10    # detectado en 10 o menos


# ---------------------------------------------------------------------------
# Formato de los números como en el informe
# ---------------------------------------------------------------------------
def num(x, decimales=2):
    """Coma decimal y espacio de miles: 1234.5 -> "1 234,50"."""
    return f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",")


def pct(fraccion):
    """Fracción a porcentaje con dos decimales: 0.8057 -> "80,57"."""
    return num(100 * fraccion)


def entero(x):
    return f"{int(x):,}".replace(",", " ")


def plural(k, palabra):
    if k == 0:
        return ""
    return f"{k} {palabra}" if k == 1 else f"{k} {palabra}s"


# ---------------------------------------------------------------------------
# Selección de datos
# ---------------------------------------------------------------------------
def configuracion(df, conjunto, shots=1000, ruido=0.0, referencia="calibrada"):
    """Filas de una configuración. Sin más argumentos, la configuración base."""
    return df[(df.conjunto == conjunto) & (df.shots == shots) & (df.ruido == ruido)
              & (df.referencia == referencia)]


def veredictos(det):
    """Muertos, inestables y vivos entre los mutantes no equivalentes."""
    tasas = det[det.clase.isin(["observable", "herido"])].tasa_deteccion
    muertos = int((tasas >= MUERTO).sum())
    vivos = int((tasas <= VIVO).sum())
    return muertos, len(tasas) - muertos - vivos, vivos


def describir_clases(grupo):
    """Por ejemplo "2 equivalentes, 7 heridos"."""
    partes = [plural(int((grupo.clase == clase).sum()), clase)
              for clase in ("equivalente", "herido", "observable")]
    return ", ".join(p for p in partes if p)


# ---------------------------------------------------------------------------
# Tablas (la primera fila de cada una es el encabezado)
# ---------------------------------------------------------------------------
def tabla_conjuntos(det, ms):
    """Tabla 9 (PI1): efectividad de cada conjunto en la configuración base."""
    filas = [["Conjunto", "Casos con 2, 3 y 4 qubits", "Ejecuciones por repetición", "MS medio (%)",
              "Rango del MS (%)", "Muertos / inestables / vivos", "Falsas alarmas (%)"]]
    for c in CONJUNTOS:
        d, m = configuracion(det, c), configuracion(ms, c)
        casos = [len(gm.conjuntos_de_prueba(n)[c]) for n in gm.TAMANOS]
        ejecuciones = sum((9 * n + 1) * k for n, k in zip(gm.TAMANOS, casos))  # 9n mutantes + original
        muertos, inestables, vivos = veredictos(d)
        falsas = d[d.clase == "original"].tasa_deteccion.mean()
        filas.append([NOMBRE[c], ", ".join(map(str, casos)), entero(ejecuciones), pct(m.ms.mean()),
                      f"{pct(m.ms.min())}–{pct(m.ms.max())}", f"{muertos} / {inestables} / {vivos}",
                      pct(falsas)])
    return filas


def tabla_por_tamano(det):
    """Tabla 10 (PI1): mutantes no equivalentes muertos por conjunto y tamaño."""
    filas = [["Conjunto", "2 qubits (14)", "3 qubits (24)", "4 qubits (32)", "Total (70)"]]
    for c in CONJUNTOS:
        d = configuracion(det, c)
        por_tamano = [str(veredictos(d[d.n == n])[0]) for n in gm.TAMANOS]
        filas.append([NOMBRE[c]] + por_tamano + [str(veredictos(d)[0])])
    return filas


def tabla_exito(pob):
    """Tabla 11 (PI2): probabilidad exacta de éxito por operador, posición y tamaño."""
    filas = [["Operador y posición"] + [f"{n} qubits (original: {pct(gm.probabilidades(n, 0)[0])})"
                                        for n in gm.TAMANOS]]
    for g in gm.OPERADORES:
        for p in gm.POSICIONES:
            fila = [f"{g} en {p}"]
            for n in gm.TAMANOS:
                grupo = pob[(pob.puerta == g) & (pob.posicion == p) & (pob.n == n)]
                bajo, alto = grupo.exito_min.min(), grupo.exito_max.max()
                # Un solo valor si todos los qubits y objetivos dan lo mismo; si no, el rango.
                fila.append(pct(bajo) if 100 * (alto - bajo) < 0.005 else f"{pct(bajo)}–{pct(alto)}")
            filas.append(fila)
    return filas


def tabla_por_operador(det, pob):
    """Tabla 12 (PI2): mutantes muertos por operador, posición y conjunto."""
    filas = [["Operador y posición", "Mutantes", "C1", "C1′", "C2", "C3", "Clase exacta"]]
    for g in gm.OPERADORES:
        for p in gm.POSICIONES:
            grupo = pob[(pob.puerta == g) & (pob.posicion == p)]
            fila = [f"{g} en {p}", str(len(grupo))]
            for c in CONJUNTOS:
                d = configuracion(det, c)
                d = d[(d.puerta == g) & (d.posicion == p) & (d.clase != "equivalente")]
                fila.append(str(int((d.tasa_deteccion >= MUERTO).sum())))
            filas.append(fila + [describir_clases(grupo)])
    total = [str(veredictos(configuracion(det, c))[0]) for c in CONJUNTOS]
    filas.append(["Total", str(len(pob))] + total + [describir_clases(pob)])
    return filas


def tabla_clases(pob):
    """Tabla 13 (PI3): clasificación exacta de los 81 mutantes."""
    filas = [["Clase", "Criterio", "2 qubits", "3 qubits", "4 qubits", "Total", "Mutantes"]]
    descripcion = {
        "equivalente": ("Equivalente", "Mismo estado final que el original, salvo una fase global.",
                        "X en A (9) y Z en C con 2 qubits (2)."),
        "herido": ("Herido", "Estado final distinto, con las mismas probabilidades de salida para todo objetivo.",
                   "Z en C con 3 y 4 qubits."),
        "observable": ("Observable", "Cambia la probabilidad de éxito de al menos un objetivo.", "Los demás."),
    }
    for clase, (nombre, criterio, cuales) in descripcion.items():
        por_tamano = [str(int(((pob.clase == clase) & (pob.n == n)).sum())) for n in gm.TAMANOS]
        filas.append([nombre, criterio] + por_tamano + [str(int((pob.clase == clase).sum())), cuales])
    return filas


def tabla_vivos(det):
    """Tabla 14 (PI3): mutantes observables que un conjunto de un solo objetivo no mata."""
    filas = [["Conjunto", "Mutantes", "Caída en el objetivo (puntos)", "Tasa de detección (%)",
              "Potencia exacta (%)", "Veredicto"]]
    for c in ("C1", "C1p"):
        d = configuracion(det, c)
        d = d[(d.clase == "observable") & (d.tasa_deteccion < MUERTO)]
        for n in sorted(d.n.unique()):
            grupo = d[d.n == n]
            posiciones = " y ".join(sorted(grupo.posicion.unique()))
            fila = grupo.iloc[0]
            m = gm.Mutante(int(n), fila.puerta, fila.posicion, int(fila.qubit))
            t = gm.conjuntos_de_prueba(int(n))[c][0]  # el único objetivo del conjunto
            caida = gm.probabilidades(int(n), t)[t] - gm.probabilidades(int(n), t, m)[t]
            vivos = int((grupo.tasa_deteccion <= VIVO).sum())
            veredicto = ", ".join(x for x in (plural(vivos, "vivo"), plural(len(grupo) - vivos, "inestable")) if x)
            filas.append([NOMBRE[c], f"RY en {posiciones}, {n} qubits ({len(grupo)})", pct(caida),
                          f"{round(100 * grupo.tasa_deteccion.min())}–{round(100 * grupo.tasa_deteccion.max())}",
                          pct(grupo.potencia_exacta.mean()), veredicto])
    return filas


def tabla_ms_ruido(ms):
    """Tabla 15 (PI4): MS medio por conjunto, shots y ruido (referencia calibrada)."""
    filas = [["Conjunto", "Shots", "ε = 0", "ε = 0,01", "ε = 0,02", "ε = 0,05"]]
    for c in ("C1", "C2", "C3"):
        for shots in (100, 1000, 10000):
            fila = [NOMBRE[c], entero(shots)]
            for ruido in (0.0, 0.01, 0.02, 0.05):
                fila.append(pct(configuracion(ms, c, shots, ruido).ms.mean()))
            filas.append(fila)
    return filas


def tabla_falsas_alarmas(det):
    """Tabla 16 (PI4): falsas alarmas según la referencia (conjunto C2)."""
    filas = [["Referencia", "Shots", "ε = 0", "ε = 0,01", "ε = 0,02", "ε = 0,05"]]
    for referencia in ("ideal", "calibrada"):
        for shots in (100, 1000, 10000):
            fila = [referencia.capitalize(), entero(shots)]
            for ruido in (0.0, 0.01, 0.02, 0.05):
                ref = "calibrada" if ruido == 0 else referencia  # sin ruido solo se guardó una
                d = configuracion(det, "C2", shots, ruido, ref)
                fila.append(pct(d[d.clase == "original"].tasa_deteccion.mean()))
            filas.append(fila)
    return filas


def tabla_repetibilidad(det, ms):
    """Tabla 17 (PI4): variación del MS entre repeticiones y mutantes inestables (sin ruido)."""
    filas = [["Conjunto", "Shots", "Desviación estándar del MS (puntos)", "Rango del MS (%)", "Inestables"]]
    for c in ("C1", "C2", "C3"):
        for shots in (100, 1000, 10000):
            m = configuracion(ms, c, shots)
            filas.append([NOMBRE[c], entero(shots), pct(m.ms.std()), f"{pct(m.ms.min())}–{pct(m.ms.max())}",
                          str(veredictos(configuracion(det, c, shots))[1])])
    return filas


def potencia(shots, n, objetivos, m):
    """Potencia exacta de un conjunto para el mutante m, sin ruido."""
    alfa_caso = 0.05 / len(objetivos)
    p_ninguno = 1.0
    for t in objetivos:
        critico = gm.valor_critico(shots, float(gm.probabilidades(n, t)[t]), alfa_caso)
        p_ninguno *= 1 - binom.cdf(critico, shots, gm.probabilidades(n, t, m)[t])
    return 1 - p_ninguno


def shots_minimos(n, objetivos, m, meta, desde=1):
    """Menor número de shots con el que la potencia alcanza la meta."""
    shots = desde
    while potencia(shots, n, objetivos, m) < meta:
        shots += 1
    return shots


def tabla_shots_necesarios():
    """Tabla 18 (PI4): shots por caso para detectar los RY con potencia 0,80 y 0,95."""
    filas = [["Tamaño", "Conjunto", "Mutantes", "Potencia 0,80", "Potencia 0,95", "Shots totales para 0,95"]]
    for n in (3, 4):
        # Con C1, RY en B se comporta al revés que en A y C; con C2 y C3 todos igual.
        for c, grupos in (("C1", (("A y C", "A"), ("B", "B"))), ("C2", (("A, B y C", "A"),)),
                          ("C3", (("A, B y C", "A"),))):
            objetivos = gm.conjuntos_de_prueba(n)[c]
            for etiqueta, posicion in grupos:
                m = gm.Mutante(n, "RY", posicion, 0)
                s80 = shots_minimos(n, objetivos, m, 0.80)
                s95 = shots_minimos(n, objetivos, m, 0.95, desde=s80)
                filas.append([f"{n} qubits", NOMBRE[c], f"RY en {etiqueta}", entero(s80), entero(s95),
                              entero(s95 * len(objetivos))])
    return filas


# ---------------------------------------------------------------------------
# Cifras que el texto cita fuera de las tablas
# ---------------------------------------------------------------------------
def distancia_en_base_x(m):
    """Distancia de variación total entre original y mutante si se aplica H a todos los
    qubits antes de medir (medición en la base X). Mayor valor entre todos los objetivos."""
    mayor = 0.0
    for t in range(2**m.n):
        original, mutante = gm.construir_circuito(m.n, t), gm.construir_circuito(m.n, t, m)
        original.h(range(m.n))
        mutante.h(range(m.n))
        p, q = Statevector(original).probabilities(), Statevector(mutante).probabilities()
        mayor = max(mayor, 0.5 * np.abs(p - q).sum())
    return mayor


def comportamientos_distintos(pob):
    """Estados finales distintos entre los observables (cada grupo de duplicados cuenta una vez)."""
    total = 0
    for n in gm.TAMANOS:
        clase = dict(zip(pob[pob.n == n].mutante, pob[pob.n == n].clase))
        distintos = []
        for m in gm.generar_mutantes(n):
            if clase[m.id] != "observable":
                continue
            duplicado = any(all(gm.fidelidad(gm.estado(n, t, m), gm.estado(n, t, r)) > 1 - 1e-12
                                for t in range(2**n)) for r in distintos)
            if not duplicado:
                distintos.append(m)
        total += len(distintos)
    return total


def cifras_del_texto(pob, det):
    heridos = det[(det.clase == "herido") & (det.referencia == "calibrada")]
    originales = det[(det.clase == "original") & (det.referencia == "calibrada")]
    por_config = originales.groupby(["conjunto", "shots", "ruido"])
    ideal = det[(det.clase == "original") & (det.referencia == "ideal") & (det.shots == 1000) & (det.ruido == 0.01)]
    diferencia = (det.tasa_deteccion - det.potencia_exacta).abs()
    return {
        "mutantes por clase": pob.clase.value_counts().to_dict(),
        "mutantes que aumentan el éxito en algún objetivo": int(pob.aumenta_exito.sum()),
        "comportamientos distintos entre los observables": comportamientos_distintos(pob),
        "éxito calibrado del original, 3 qubits y ε = 0,02 (%)":
            pct(gm.probabilidad_acierto(gm.probabilidades(3, 0), 3, 0, 0.02)),
        "fidelidad mínima de los heridos por tamaño":
            {int(n): round(f, 4) for n, f in pob[pob.clase == "herido"].groupby("n").fidelidad_min.min().items()},
        "tasa de detección de los heridos, mínima y máxima (%)":
            [pct(heridos.tasa_deteccion.min()), pct(heridos.tasa_deteccion.max())],
        "potencia exacta máxima de los heridos (%)": pct(heridos.potencia_exacta.max()),
        "distancia en base X de los heridos": {n: round(float(distancia_en_base_x(gm.Mutante(n, "Z", "C", 0))), 4)
                                               for n in (3, 4)},
        "configuraciones con referencia calibrada": por_config.ngroups,
        "falsas alarmas observadas con referencia calibrada, mínima y máxima (%)":
            [pct(por_config.tasa_deteccion.mean().min()), pct(por_config.tasa_deteccion.mean().max())],
        "falsas alarmas exactas máximas con referencia calibrada (%)": pct(por_config.potencia_exacta.mean().max()),
        "falsas alarmas con referencia ideal, ε = 0,01 y 1 000 shots (%)":
            {NOMBRE[c]: pct(v) for c, v in ideal.groupby("conjunto").tasa_deteccion.mean().items()},
        "filas de detecciones": len(det),
        "diferencia media entre tasa simulada y potencia exacta (puntos)": num(100 * diferencia.mean()),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # para imprimir ε y ′ en la consola de Windows
    pob = pd.read_csv(CARPETA / "poblacion.csv")
    det = pd.read_csv(CARPETA / "detecciones.csv")
    ms = pd.read_csv(CARPETA / "puntaje_por_repeticion.csv")
    det = det.merge(pob[["n", "mutante", "clase"]], on=["n", "mutante"], how="left")
    det["clase"] = det["clase"].fillna("original")  # las filas del circuito original

    tablas = {
        "Tabla 9": tabla_conjuntos(det, ms),
        "Tabla 10": tabla_por_tamano(det),
        "Tabla 11": tabla_exito(pob),
        "Tabla 12": tabla_por_operador(det, pob),
        "Tabla 13": tabla_clases(pob),
        "Tabla 14": tabla_vivos(det),
        "Tabla 15": tabla_ms_ruido(ms),
        "Tabla 16": tabla_falsas_alarmas(det),
        "Tabla 17": tabla_repetibilidad(det, ms),
        "Tabla 18": tabla_shots_necesarios(),
    }
    cifras = cifras_del_texto(pob, det)
    (CARPETA / "tablas_informe.json").write_text(
        json.dumps({"tablas": tablas, "cifras": cifras}, ensure_ascii=False, indent=1), encoding="utf-8")

    for nombre, filas in tablas.items():
        print(f"\n{nombre}")
        for fila in filas:
            print("  " + " | ".join(fila))
    print("\nCifras del texto")
    for clave, valor in cifras.items():
        print(f"  {clave}: {valor}")


if __name__ == "__main__":
    main()
