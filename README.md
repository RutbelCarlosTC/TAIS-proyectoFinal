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

El backend y el frontend son proyectos separados: se ejecutan y se despliegan por separado, y solo se comunican por HTTP. El backend no copia el núcleo: lo importa desde `experimento/`.

## Ejecutar en local

Hacen falta dos terminales, una para cada proyecto.

**Terminal 1, backend** (queda en http://localhost:8000; la documentación de la API está en http://localhost:8000/docs):

```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

**Terminal 2, frontend** (queda en http://localhost:5500):

```
cd frontend
python -m http.server 5500
```

Luego se abre http://localhost:5500 en el navegador. Al abrirse, la página ejecuta el experimento con la semilla 2026 y 10 repeticiones; en una PC de escritorio tarda unos 40 segundos.

## Desplegar en internet

Se despliegan dos servicios: el backend en un servicio que ejecute Python y el frontend en un hosting de páginas estáticas. Antes hay que subir el proyecto a un repositorio de GitHub, con las tres carpetas.

### 1. Backend (por ejemplo, un Web Service de Render)

- Repositorio: el del proyecto, desde la raíz (el backend necesita la carpeta `experimento/`).
- Comando de instalación: `pip install -r backend/requirements.txt`
- Comando de inicio: `uvicorn main:app --app-dir backend --host 0.0.0.0 --port $PORT`
- Variables de entorno:
  - `PYTHON_VERSION` = `3.12.10`
  - `ORIGENES_PERMITIDOS` = la URL del frontend, por ejemplo `https://grover-mutacion.netlify.app` (así solo esa página puede usar la API desde el navegador).
  - `REPETICIONES_MAX` = `20` (opcional: limita cuánto puede pedir cada visitante).
- Para comprobarlo, se abre `https://<url-del-backend>/api/salud`.

### 2. Frontend (Netlify, GitHub Pages, Vercel o un Static Site de Render)

- En `frontend/config.js` se cambia `API_URL` por la URL pública del backend.
- Se publica la carpeta `frontend/` tal como está: no necesita compilarse.

### Tener en cuenta

- Los planes gratuitos tienen menos CPU que una PC y se duermen cuando nadie los usa: la primera solicitud después de un rato tarda más, y 100 repeticiones pueden tardar muchos minutos. Para una demostración conviene usar entre 10 y 20.
- La API no tiene inicio de sesión: cualquiera con la URL puede ejecutar experimentos. `REPETICIONES_MAX` limita el costo de cada solicitud.
- Si se despliega públicamente, conviene poner `EJECUTAR_AL_CARGAR = false` en `frontend/config.js`, para que cada visita no ejecute el experimento.
- Todo se simula con Qiskit Aer. Nunca se debe agregar un token de IBM Quantum al repositorio ni al servidor.
