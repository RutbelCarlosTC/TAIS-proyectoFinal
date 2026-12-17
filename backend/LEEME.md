# Backend: API del experimento (FastAPI)

Servidor HTTP de la arquitectura del artículo: valida los parámetros, coordina la ejecución de cada tamaño con el núcleo de `../experimento` y responde en JSON.

## Ejecutar

```
pip install -r requirements.txt
uvicorn main:app --reload
```

- Página web (la carpeta `../frontend`): http://localhost:8000
- Documentación interactiva de la API (permite probar cada ruta desde el navegador): http://localhost:8000/docs

## Rutas

| Ruta | Qué devuelve |
|---|---|
| `GET /` | La página web de `../frontend` (archivos estáticos). |
| `GET /api/salud` | Si el servidor responde, y las versiones de Qiskit y Qiskit Aer. |
| `GET /api/configuracion` | Los niveles del diseño: tamaños, conjuntos, shots, ruidos, referencias y el máximo de repeticiones. |
| `GET /api/experimento/{n}?semilla=2026&repeticiones=10` | El experimento completo de `n` qubits (2, 3 o 4): clase de cada mutante (`poblacion`), referencia calibrada (`calibracion`), tasa de detección de cada circuito en cada configuración (`detecciones`) y muertos y MS de cada repetición (`puntaje`). |
| `GET /api/mutantes/{n}` | La lista de los 15n mutantes de ese tamaño. |
| `GET /api/circuito/{n}?mutante=<id>&objetivo=0` | El dibujo del circuito y las probabilidades exactas del original y del mutante, su fidelidad y su clase. `mutante=original` da el circuito sin cambios. |

Si un parámetro no es válido (un tamaño distinto de 2, 3 o 4, repeticiones fuera de 1 a 100, un mutante que no existe), la API responde con un error 422 o 404 y un mensaje.

## Cómo está hecho

Todo está en `main.py`, en unas 155 líneas:

1. Agrega la carpeta `../experimento` al camino de importación e importa `grover_mutacion` y `ejecutar_experimento`.
2. `experimento()` llama a `ejecutar(semilla, repeticiones, tamanos=(n,))`, la misma función que usa la línea de comandos, pero con un solo tamaño.
3. Las tablas de pandas se convierten en listas de diccionarios con `como_json()`.
4. Al final, `StaticFiles` sirve la carpeta `../frontend` en `/`, para desplegar página y API en un solo servicio.

Los estados finales que calcula Aer quedan en memoria (`lru_cache` en `grover_mutacion.estado`) mientras el servidor esté encendido, como describe el artículo.

## Variables de entorno (opcionales)

| Variable | Para qué | Valor por defecto |
|---|---|---|
| `ORIGENES_PERMITIDOS` | Otras páginas que pueden llamar a la API desde el navegador (CORS), por ejemplo si el frontend se publica en otro servidor. Varias se separan con comas. | `*` (cualquiera) |
| `REPETICIONES_MAX` | Máximo de repeticiones por solicitud. | `100` |
