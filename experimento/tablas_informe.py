"""Genera las tablas de resultados del informe y las cifras que cita el texto.

Uso: python tablas_informe.py
Lee los CSV de resultados/ y escribe resultados/tablas_informe.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binom

import ejecutar_experimento as ex
import grover_mutacion as gm

CARPETA = Path(__file__).parent / "resultados"
NOMBRE = {"C1": "C1", "C1p": "C1′", "C2": "C2"}
OPERADOR = {"adicion": "Adición", "eliminacion": "Eliminación", "sustitucion": "Sustitución"}
# Filas de las tablas por operador: (operador, compuerta añadida); None = todas las del operador.
GRUPOS = (("adicion", "X"), ("adicion", "Z"), ("adicion", "RY"), ("eliminacion", None), ("sustitucion", None))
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


def rango(bajo, alto):
    """Un solo valor si los dos coinciden; si no, "bajo–alto"."""
    return pct(bajo) if 100 * (alto - bajo) < 0.005 else f"{pct(bajo)}–{pct(alto)}"


def etiqueta(operador, puerta=None, posicion=None):
    """Por ejemplo "Adición de RY en C" o "Eliminación en B"."""
    texto = OPERADOR[operador] + (f" de {puerta}" if puerta else "")
    return texto + (f" en {posicion}" if posicion else "")


# ---------------------------------------------------------------------------
# Selección de datos
# ---------------------------------------------------------------------------
def configuracion(df, conjunto, shots=1000, ruido=0.0, referencia="calibrada"):
    """Filas de una configuración. Sin más argumentos, la configuración base."""
    return df[(df.conjunto == conjunto) & (df.shots == shots) & (df.ruido == ruido)
              & (df.referencia == referencia)]


def del_grupo(df, operador, puerta=None, posicion=None):
    """Filas de un operador, y si se indican, de una compuerta y una posición."""
    filtro = df.operador == operador
    if puerta:
        filtro &= df.puerta == puerta
    if posicion:
        filtro &= df.posicion == posicion
    return df[filtro]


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


def describir_mutantes(grupo):
    """Por ejemplo "Adición de X en A (9); Adición de Z en C, 2 qubits (2)"."""
    partes = []
    for (operador, puerta, posicion), filas in grupo.groupby(["operador", "puerta", "posicion"], sort=False):
        texto = etiqueta(operador, puerta if operador == "adicion" else None, posicion)
        tamanos = sorted(filas.n.unique())
        if len(tamanos) < len(gm.TAMANOS):
            texto += ", " + " y ".join(map(str, tamanos)) + " qubits"
        partes.append(f"{texto} ({len(filas)})")
    return "; ".join(partes)


def mutante(fila):
    """El Mutante de una fila de poblacion.csv o detecciones.csv."""
    return gm.Mutante(int(fila.n), fila.operador, fila.posicion, int(fila.qubit), fila.puerta)


def caida_en(m, objetivos):
    """Mayor caída del éxito (original menos mutante) entre los objetivos de un conjunto."""
    return max(gm.probabilidades(m.n, t)[t] - gm.probabilidades(m.n, t, m)[t] for t in objetivos)


# ---------------------------------------------------------------------------
# Tablas (la primera fila de cada una es el encabezado)
# ---------------------------------------------------------------------------
def tabla_conjuntos(det, ms):
    """PI1: efectividad de cada conjunto en la configuración base."""
    filas = [["Conjunto", "Casos con 2, 3 y 4 qubits", "Ejecuciones por repetición", "MS medio (%)",
              "Rango del MS (%)", "MS ampliado medio (%)", "Muertos / inestables / vivos",
              "Falsas alarmas (%)"]]
    for c in ex.CONJUNTOS:
        d, m = configuracion(det, c), configuracion(ms, c)
        casos = [len(gm.conjuntos_de_prueba(n)[c]) for n in gm.TAMANOS]
        ejecuciones = sum(len(ex.variantes(n)) * k for n, k in zip(gm.TAMANOS, casos))
        muertos, inestables, vivos = veredictos(d)
        falsas = d[d.clase == "original"].tasa_deteccion.mean()
        filas.append([NOMBRE[c], ", ".join(map(str, casos)), entero(ejecuciones), pct(m.ms.mean()),
                      f"{pct(m.ms.min())}–{pct(m.ms.max())}", pct(m.ms_ampliado.mean()),
                      f"{muertos} / {inestables} / {vivos}", pct(falsas)])
    return filas


def tabla_por_tamano(det, pob):
    """PI1: mutantes no equivalentes muertos por conjunto y tamaño."""
    no_eq = pob[pob.clase != "equivalente"]
    filas = [["Conjunto"] + [f"{n} qubits ({(no_eq.n == n).sum()})" for n in gm.TAMANOS]
             + [f"Total ({len(no_eq)})"]]
    for c in ex.CONJUNTOS:
        d = configuracion(det, c)
        filas.append([NOMBRE[c]] + [str(veredictos(d[d.n == n])[0]) for n in gm.TAMANOS]
                     + [str(veredictos(d)[0])])
    return filas


def tabla_exito(pob):
    """PI2: probabilidad exacta de éxito por operador, posición y tamaño."""
    filas = [["Operador y posición"] + [f"{n} qubits (original: {pct(gm.probabilidades(n, 0)[0])})"
                                        for n in gm.TAMANOS]]
    for operador, puerta in GRUPOS:
        for p in gm.POSICIONES:
            fila = [etiqueta(operador, puerta, p)]
            for n in gm.TAMANOS:
                grupo = del_grupo(pob, operador, puerta, p)
                grupo = grupo[grupo.n == n]
                fila.append(rango(grupo.exito_min.min(), grupo.exito_max.max()))
            filas.append(fila)
    return filas


def tabla_por_operador(det, pob):
    """PI2: mutantes muertos por operador, posición y conjunto (configuración base)."""
    filas = [["Operador y posición", "Mutantes"] + [NOMBRE[c] for c in ex.CONJUNTOS] + ["Clase exacta"]]
    for operador, puerta in GRUPOS:
        for p in gm.POSICIONES:
            grupo = del_grupo(pob, operador, puerta, p)
            fila = [etiqueta(operador, puerta, p), str(len(grupo))]
            for c in ex.CONJUNTOS:
                d = del_grupo(configuracion(det, c), operador, puerta, p)
                fila.append(str(veredictos(d)[0]))
            filas.append(fila + [describir_clases(grupo)])
    total = [str(veredictos(configuracion(det, c))[0]) for c in ex.CONJUNTOS]
    filas.append(["Total", str(len(pob))] + total + [describir_clases(pob)])
    return filas


def tabla_ms_por_operador(det, pob):
    """PI2: porcentaje de mutantes no equivalentes muertos por operador (configuración base)."""
    filas = [["Operador", "Mutantes no equivalentes"] + [f"Muertos con {NOMBRE[c]}" for c in ex.CONJUNTOS]]
    for operador in list(gm.OPERADORES) + [None]:
        grupo = pob if operador is None else del_grupo(pob, operador)
        total = int((grupo.clase != "equivalente").sum())
        fila = ["Total" if operador is None else OPERADOR[operador], str(total)]
        for c in ex.CONJUNTOS:
            d = configuracion(det, c)
            d = d if operador is None else del_grupo(d, operador)
            muertos = veredictos(d)[0]
            fila.append(f"{muertos} ({pct(muertos / total)} %)")
        filas.append(fila)
    return filas


def tabla_clases(pob):
    """PI3: clasificación exacta de los mutantes."""
    filas = [["Clase", "Criterio"] + [f"{n} qubits" for n in gm.TAMANOS] + ["Total", "Mutantes"]]
    criterios = {
        "equivalente": "Mismo estado final que el original, salvo una fase global.",
        "herido": "Estado final distinto, con las mismas probabilidades de salida para todo objetivo.",
        "observable": "Cambia la probabilidad de alguna salida en al menos un objetivo.",
    }
    for clase, criterio in criterios.items():
        grupo = pob[pob.clase == clase]
        cuales = "Los demás." if clase == "observable" else describir_mutantes(grupo)
        filas.append([clase.capitalize(), criterio] + [str(int((grupo.n == n).sum())) for n in gm.TAMANOS]
                     + [str(len(grupo)), cuales])
    return filas


def tabla_no_muertos(det):
    """PI3: mutantes observables que un conjunto no mata en la configuración base."""
    filas = [["Conjunto", "Mutantes", "Caída en los objetivos (puntos)", "Tasa de detección (%)", "Veredicto"]]
    for c in ex.CONJUNTOS:
        d = configuracion(det, c)
        d = d[(d.clase == "observable") & (d.tasa_deteccion < MUERTO)]
        for (n, operador, puerta, posicion), grupo in d.groupby(["n", "operador", "puerta", "posicion"]):
            objetivos = gm.conjuntos_de_prueba(int(n))[c]
            caidas = [caida_en(mutante(f), objetivos) for f in grupo.itertuples()]
            vivos = int((grupo.tasa_deteccion <= VIVO).sum())
            veredicto = ", ".join(x for x in (plural(vivos, "vivo"), plural(len(grupo) - vivos, "inestable")) if x)
            baja, alta = round(100 * grupo.tasa_deteccion.min()), round(100 * grupo.tasa_deteccion.max())
            filas.append([NOMBRE[c], f"{etiqueta(operador, puerta if operador == 'adicion' else None, posicion)}, "
                                     f"{n} qubits ({len(grupo)})",
                          rango(min(caidas), max(caidas)), str(baja) if baja == alta else f"{baja}–{alta}",
                          veredicto])
    return filas


def tabla_ms_ruido(ms):
    """PI4: MS medio por conjunto, shots y ruido (referencia calibrada)."""
    filas = [["Conjunto", "Shots"] + [f"ε = {num(r, 2)}" if r else "ε = 0" for r in ex.RUIDOS]]
    for c in ex.CONJUNTOS:
        for shots in ex.SHOTS:
            fila = [NOMBRE[c], entero(shots)]
            for ruido in ex.RUIDOS:
                fila.append(pct(configuracion(ms, c, shots, ruido).ms.mean()))
            filas.append(fila)
    return filas


def tabla_falsas_alarmas(det):
    """PI4: falsas alarmas según la referencia (conjunto C2)."""
    filas = [["Referencia", "Shots"] + [f"ε = {num(r, 2)}" if r else "ε = 0" for r in ex.RUIDOS]]
    for referencia in ("ideal", "calibrada"):
        for shots in ex.SHOTS:
            fila = [referencia.capitalize(), entero(shots)]
            for ruido in ex.RUIDOS:
                d = configuracion(det, "C2", shots, ruido, referencia)
                fila.append(pct(d[d.clase == "original"].tasa_deteccion.mean()))
            filas.append(fila)
    return filas


def tabla_repetibilidad(det, ms):
    """PI4: variación del MS entre repeticiones y mutantes inestables (sin ruido)."""
    filas = [["Conjunto", "Shots", "Desviación estándar del MS (puntos)", "Rango del MS (%)", "Inestables"]]
    for c in ex.CONJUNTOS:
        for shots in ex.SHOTS:
            m = configuracion(ms, c, shots)
            filas.append([NOMBRE[c], entero(shots), pct(m.ms.std()), f"{pct(m.ms.min())}–{pct(m.ms.max())}",
                          str(veredictos(configuracion(det, c, shots))[1])])
    return filas


def potencia(shots, n, objetivos, m):
    """Probabilidad exacta de que el conjunto detecte al mutante m, sin ruido."""
    alfa_caso = ex.ALFA / len(objetivos)
    p_ninguno = 1.0
    for t in objetivos:
        critico = gm.valor_critico(shots, float(gm.probabilidades(n, t)[t]), alfa_caso)
        p_ninguno *= 1 - binom.cdf(critico, shots, gm.probabilidades(n, t, m)[t])
    return 1 - p_ninguno


def shots_necesarios(n, objetivos, m, meta, tope=1_000_000):
    """Shots con los que la potencia alcanza la meta (búsqueda binaria). None si pasa del tope."""
    alto = 1
    while potencia(alto, n, objetivos, m) < meta:
        alto *= 2
        if alto > tope:
            return None
    bajo = alto // 2
    while alto - bajo > 1:
        medio = (bajo + alto) // 2
        if potencia(medio, n, objetivos, m) >= meta:
            alto = medio
        else:
            bajo = medio
    return alto


def tabla_shots_necesarios(det):
    """PI4: shots por caso para detectar, con potencia 0,80 y 0,95, a los observables que no mueren
    con 1 000 shots (cálculo exacto, sin ruido; el peor mutante de cada grupo)."""
    filas = [["Conjunto", "Mutantes", "Potencia 0,80", "Potencia 0,95", "Shots totales para 0,95"]]
    for c in ex.CONJUNTOS:
        d = configuracion(det, c)
        d = d[(d.clase == "observable") & (d.tasa_deteccion < MUERTO)]
        for (n, operador, puerta, posicion), grupo in d.groupby(["n", "operador", "puerta", "posicion"]):
            objetivos = gm.conjuntos_de_prueba(int(n))[c]
            nombre = (f"{etiqueta(operador, puerta if operador == 'adicion' else None, posicion)}, "
                      f"{n} qubits ({len(grupo)})")
            mutantes = [mutante(f) for f in grupo.itertuples()]
            if max(caida_en(m, objetivos) for m in mutantes) <= 0:
                filas.append([NOMBRE[c], nombre, "No detectable", "No detectable", "—"])
                continue
            s80 = [shots_necesarios(int(n), objetivos, m, 0.80) for m in mutantes]
            s95 = [shots_necesarios(int(n), objetivos, m, 0.95) for m in mutantes]
            if None in s80 or None in s95:
                filas.append([NOMBRE[c], nombre, "Más de 1 000 000", "Más de 1 000 000", "—"])
                continue
            filas.append([NOMBRE[c], nombre, entero(max(s80)), entero(max(s95)),
                          entero(max(s95) * len(objetivos))])
    return filas


# ---------------------------------------------------------------------------
# Cifras que el texto cita fuera de las tablas
# ---------------------------------------------------------------------------
def distancia_en_base_x(m):
    """Distancia de variación total entre original y mutante si se aplica H a todos los
    qubits antes de medir (medición en la base X). Mayor valor entre todos los objetivos."""
    mayor = 0.0
    for t in range(2**m.n):
        original, mutado = gm.construir_circuito(m.n, t), gm.construir_circuito(m.n, t, m)
        original.h(range(m.n))
        mutado.h(range(m.n))
        p = np.abs(gm.estado_final(original)) ** 2
        q = np.abs(gm.estado_final(mutado)) ** 2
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


def cifras_del_texto(pob, cal, det, ms):
    heridos = det[(det.clase == "herido") & (det.referencia == "calibrada")]
    originales = det[(det.clase == "original") & (det.referencia == "calibrada")]
    por_config = originales.groupby(["conjunto", "shots", "ruido"]).tasa_deteccion.mean()
    ideal = det[(det.clase == "original") & (det.referencia == "ideal") & (det.shots == 1000) & (det.ruido == 0.01)]
    base = ms[(ms.shots == 1000) & (ms.ruido == 0.0) & (ms.referencia == "calibrada")]
    calibrado = cal[(cal.n == 3) & (cal.objetivo == 0) & (cal.ruido == 0.02)].exito_calibrado.iloc[0]
    return {
        "mutantes por operador": pob.operador.value_counts().to_dict(),
        "mutantes por clase": pob.clase.value_counts().to_dict(),
        "mutantes por operador y clase": {f"{o} / {c}": int(k) for (o, c), k
                                          in pob.groupby(["operador", "clase"]).size().items()},
        "mutantes que aumentan el éxito en algún objetivo": int(pob.aumenta_exito.sum()),
        "comportamientos distintos entre los observables": comportamientos_distintos(pob),
        "éxito calibrado del original, 3 qubits, objetivo 000 y ε = 0,02 (%)": pct(calibrado),
        "fidelidad mínima de los heridos por tamaño":
            {int(n): round(f, 4) for n, f in pob[pob.clase == "herido"].groupby("n").fidelidad_min.min().items()},
        "tasa de detección de los heridos, mínima y máxima (%)":
            [pct(heridos.tasa_deteccion.min()), pct(heridos.tasa_deteccion.max())],
        "distancia en base X de los heridos, mayor por tamaño":
            {int(n): round(float(max(distancia_en_base_x(mutante(f)) for f in grupo.itertuples())), 4)
             for n, grupo in pob[pob.clase == "herido"].groupby("n")},
        "configuraciones con referencia calibrada": len(por_config),
        "falsas alarmas con referencia calibrada, mínima y máxima (%)": [pct(por_config.min()), pct(por_config.max())],
        "falsas alarmas con referencia ideal, ε = 0,01 y 1 000 shots (%)":
            {NOMBRE[c]: pct(v) for c, v in ideal.groupby("conjunto").tasa_deteccion.mean().items()},
        "MS ampliado medio en la configuración base (%)":
            {NOMBRE[c]: pct(v) for c, v in base.groupby("conjunto").ms_ampliado.mean().items()},
        "filas de detecciones": len(det),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # para imprimir ε y ′ en la consola de Windows
    pob = pd.read_csv(CARPETA / "poblacion.csv")
    cal = pd.read_csv(CARPETA / "calibracion.csv")
    det = pd.read_csv(CARPETA / "detecciones.csv")
    ms = pd.read_csv(CARPETA / "puntaje_por_repeticion.csv")
    det = det.merge(pob[["n", "mutante", "clase"]], on=["n", "mutante"], how="left")
    det["clase"] = det["clase"].fillna("original")  # las filas del circuito original

    tablas = {
        "PI1: conjuntos de prueba": tabla_conjuntos(det, ms),
        "PI1: muertos por tamaño": tabla_por_tamano(det, pob),
        "PI2: éxito exacto por operador y posición": tabla_exito(pob),
        "PI2: muertos por operador y posición": tabla_por_operador(det, pob),
        "PI2: muertos por operador": tabla_ms_por_operador(det, pob),
        "PI3: clases exactas": tabla_clases(pob),
        "PI3: observables que no mueren": tabla_no_muertos(det),
        "PI4: MS por shots y ruido": tabla_ms_ruido(ms),
        "PI4: falsas alarmas por referencia": tabla_falsas_alarmas(det),
        "PI4: repetibilidad": tabla_repetibilidad(det, ms),
        "PI4: shots necesarios": tabla_shots_necesarios(det),
    }
    cifras = cifras_del_texto(pob, cal, det, ms)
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
