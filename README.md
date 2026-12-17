# Sistema automatizado de pruebas de mutación sobre Grover

El proyecto tiene tres partes, cada una en su carpeta:

| Carpeta | Qué es | Tecnología |
|---|---|---|
| `experimento/` | Núcleo: circuitos de Grover, 135 mutantes, ejecución en Qiskit Aer y prueba estadística. También genera las tablas del informe por línea de comandos. | Python, Qiskit, Qiskit Aer |
| `backend/` | Servidor HTTP: valida los parámetros, ejecuta el experimento de un tamaño con el núcleo y responde en JSON. | FastAPI |
| `frontend/` | Interfaz web: pide los tamaños 2, 3 y 4 uno tras otro, muestra tablas y gráficos y permite descargar los datos en CSV. | HTML, CSS, JavaScript, Chart.js |

```
navegador (frontend)  --GET /api/experimento/2, /3, /4-->  backend (FastAPI)  -->  experimento/ (Qiskit Aer)
                      <----------- JSON por tamaño ------------
```

El backend y el frontend son proyectos separados y solo se comunican por HTTP. Para desplegarlos juntos, el backend también sirve la página de `frontend/`: la página queda en `/` y la API en `/api`, en el mismo servidor. El backend no copia el núcleo: lo importa desde `experimento/`.

## Ejecutar en local

Basta con encender el backend, que también sirve la página:

```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Luego se abre http://localhost:8000 en el navegador (la documentación de la API está en http://localhost:8000/docs). Al abrirse, la página ejecuta el experimento con la semilla 2026 y 10 repeticiones; en una PC de escritorio tarda unos 40 segundos.

Para trabajar en el frontend por separado, también se puede servir aparte con `python -m http.server 5500` desde `frontend/` (con el backend encendido) y abrir http://localhost:5500.

## Desplegar en internet

El proyecto se despliega en [Render](https://render.com) como **un solo servicio web gratuito** (`grover-mutacion`, 0,1 CPU y 512 MB), definido en [`render.yaml`](render.yaml). El mismo servicio responde la API y entrega la página.

Como el repositorio es público, no hace falta dar permisos de GitHub a Render ni ser dueño del repositorio.

### Opción A: con el Blueprint (recomendada)

1. Crear una cuenta en Render.
2. Abrir https://render.com/deploy?repo=https://github.com/RutbelCarlosTC/TAIS-proyectoFinal
3. Revisar que aparezca un servicio web con plan **Free** y aplicar.

### Opción B: a mano, como repositorio público

En el Dashboard de Render: **New > Web Service > Public Git Repository**, se pega `https://github.com/RutbelCarlosTC/TAIS-proyectoFinal` y se llena:

| Campo | Valor |
|---|---|
| Name | `grover-mutacion` |
| Region | Virginia (US East) |
| Branch | `main` |
| Language | Python 3 |
| Build Command | `pip install -r backend/requirements.txt` |
| Start Command | `uvicorn main:app --app-dir backend --host 0.0.0.0 --port $PORT` |
| Instance Type | Free |
| Environment Variables | `PYTHON_VERSION` = `3.12.10`, `OMP_NUM_THREADS` = `1`, `REPETICIONES_MAX` = `20` |
| Health Check Path (en *Advanced*) | `/api/salud` |

### Después de desplegar

- La primera compilación tarda varios minutos, porque instala Qiskit.
- La página queda en `https://grover-mutacion....onrender.com` y la comprobación del servidor en `/api/salud`.
- Si el servicio se creó desde el repositorio público, un `git push` **no** lo actualiza solo: hay que presionar **Manual Deploy > Deploy latest commit** en Render.

### Tener en cuenta

- El plan gratuito tiene 0,1 CPU: en el servidor, cada ejecución tarda varios minutos (con 3 repeticiones, alrededor de dos). Por eso, desplegada, la página no ejecuta nada al abrirse, empieza con 3 repeticiones y el backend acepta como máximo 20 (`REPETICIONES_MAX`).
- El servicio se duerme tras 15 minutos sin visitas; la primera solicitud después tarda alrededor de un minuto más.
- La API no tiene inicio de sesión: cualquiera con la URL puede ejecutar experimentos. `REPETICIONES_MAX` limita el costo de cada solicitud.
- Todo se simula con Qiskit Aer. Nunca se debe agregar un token de IBM Quantum al repositorio ni al servidor.
