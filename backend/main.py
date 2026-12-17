"""Servidor HTTP del experimento (FastAPI).

Recibe los parámetros de la interfaz web, los valida, ejecuta el experimento de un tamaño
de registro con el módulo de ../experimento y responde en JSON. La interfaz pide los
tamaños 2, 3 y 4 uno tras otro, como describe la arquitectura del artículo.

Además sirve la página de ../frontend en la raíz (/), para que los dos proyectos puedan
desplegarse juntos en un solo servicio. La API está en /api.

Ejecutar en local (desde la carpeta backend/):
    uvicorn main:app --reload
Página: http://localhost:8000    Documentación interactiva de la API: http://localhost:8000/docs
"""
import json
import os
import sys
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

# El núcleo del experimento está en ../experimento; se agrega esa carpeta para poder importarlo.
CARPETA_EXPERIMENTO = Path(__file__).resolve().parent.parent / "experimento"
CARPETA_FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
sys.path.insert(0, str(CARPETA_EXPERIMENTO))

import ejecutar_experimento as ex  # noqa: E402
import grover_mutacion as gm  # noqa: E402

# Límite de repeticiones por solicitud. Al desplegar puede bajarse con la variable de entorno.
REPETICIONES_MAX = int(os.environ.get("REPETICIONES_MAX", "100"))

app = FastAPI(
    title="API del experimento de mutación sobre Grover",
    description="Ejecuta en Qiskit Aer los mutantes de Grover de un tamaño y devuelve los resultados.",
    version="1.0",
)

# Páginas que pueden llamar a la API desde el navegador. En local se permite cualquiera;
# al desplegar, ORIGENES_PERMITIDOS debe tener la URL del frontend (varias, separadas por comas).
ORIGENES = [o.strip() for o in os.environ.get("ORIGENES_PERMITIDOS", "*").split(",")]
app.add_middleware(CORSMiddleware, allow_origins=ORIGENES, allow_methods=["GET"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1000)  # comprime las respuestas grandes


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def validar_tamano(n):
    if n not in gm.TAMANOS:
        raise HTTPException(status_code=422, detail=f"El tamaño debe ser uno de {list(gm.TAMANOS)}")


def buscar_mutante(n, identificador):
    """El Mutante cuyo id es `identificador`, o None para el circuito original."""
    if identificador == "original":
        return None
    for m in gm.generar_mutantes(n):
        if m.id == identificador:
            return m
    raise HTTPException(status_code=404, detail=f"No existe el mutante {identificador} con {n} qubits")


def como_json(tabla):
    """Convierte una tabla de pandas en una lista de diccionarios para responder en JSON."""
    return json.loads(tabla.to_json(orient="records"))


def describir(m):
    return {"id": m.id, "operador": m.operador, "posicion": m.posicion, "qubit": m.qubit, "puerta": m.puerta}


# ---------------------------------------------------------------------------
# Rutas de la API
# ---------------------------------------------------------------------------
@app.get("/api/salud")
def salud():
    """Comprueba que el servidor responde y muestra las versiones de Qiskit."""
    import qiskit
    import qiskit_aer
    return {"estado": "ok", "qiskit": qiskit.__version__, "qiskit_aer": qiskit_aer.__version__}


@app.get("/api/configuracion")
def configuracion():
    """Niveles fijos del diseño experimental, para que la interfaz arme sus filtros."""
    return {
        "tamanos": list(gm.TAMANOS), "operadores": list(gm.OPERADORES), "posiciones": list(gm.POSICIONES),
        "conjuntos": list(ex.CONJUNTOS), "shots": list(ex.SHOTS), "ruidos": list(ex.RUIDOS),
        "referencias": list(ex.REFERENCIAS), "alfa": ex.ALFA, "semilla": ex.SEMILLA,
        "repeticiones_max": REPETICIONES_MAX,
    }


@app.get("/api/experimento/{n}")
def experimento(n: int,
                semilla: int = Query(ex.SEMILLA, ge=0, le=2**31 - 1, description="Semilla de las ejecuciones"),
                repeticiones: int = Query(10, ge=1, le=REPETICIONES_MAX, description="Repeticiones por configuración")):
    """Ejecuta el experimento completo de un tamaño: todas las combinaciones de shots, ruido y referencia."""
    validar_tamano(n)
    inicio = time.perf_counter()
    poblacion, calibracion, detecciones, puntaje = ex.ejecutar(
        semilla, repeticiones, avisar=lambda texto: None, tamanos=(n,))
    return {
        "n": n, "semilla": semilla, "repeticiones": repeticiones,
        "segundos": round(time.perf_counter() - inicio, 1),
        "poblacion": como_json(poblacion),        # clase de cada mutante (equivalente, herido, observable)
        "calibracion": como_json(calibracion),    # éxito del original sin ruido y calibrado con ruido
        "detecciones": como_json(detecciones),    # tasa de detección de cada circuito en cada configuración
        "puntaje": como_json(puntaje),            # muertos y MS de cada repetición
    }


@app.get("/api/mutantes/{n}")
def mutantes(n: int):
    """Lista de los 15n mutantes de un tamaño."""
    validar_tamano(n)
    return [describir(m) for m in gm.generar_mutantes(n)]


@app.get("/api/circuito/{n}")
def circuito(n: int, mutante: str = "original", objetivo: int = Query(0, ge=0)):
    """Dibujo del circuito y probabilidades exactas (vector de estado de Aer) del original y del mutante."""
    validar_tamano(n)
    if objetivo >= 2**n:
        raise HTTPException(status_code=422, detail=f"Con {n} qubits el objetivo va de 0 a {2**n - 1}")
    m = buscar_mutante(n, mutante)
    original = gm.probabilidades(n, objetivo)
    mutado = gm.probabilidades(n, objetivo, m)
    return {
        "n": n,
        "objetivo": gm.en_bits(objetivo, n),
        "mutante": None if m is None else describir(m),
        "clase": "original" if m is None else ex.clasificar_mutante(m)["clase"],
        "dibujo": str(gm.construir_circuito(n, objetivo, m).draw(output="text", fold=-1)),
        "salidas": [gm.en_bits(x, n) for x in range(2**n)],
        "prob_original": [float(p) for p in original],
        "prob_mutante": [float(p) for p in mutado],
        "exito_original": float(original[objetivo]),
        "exito_mutante": float(mutado[objetivo]),
        "fidelidad": gm.fidelidad(gm.estado(n, objetivo), gm.estado(n, objetivo, m)),
    }


# ---------------------------------------------------------------------------
# Página web
# ---------------------------------------------------------------------------
# La carpeta ../frontend se sirve en la raíz. Va al final para que las rutas /api tengan prioridad.
if CARPETA_FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=CARPETA_FRONTEND, html=True), name="frontend")
