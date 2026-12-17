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

El proyecto se despliega en [Render](https://render.com) como dos servicios gratuitos, definidos en el archivo [`render.yaml`](render.yaml) (un *Blueprint*):

| Servicio | Qué es | Plan |
|---|---|---|
| `grover-mutacion-api` | El backend (FastAPI), con la carpeta `experimento/`. | Web Service gratuito (0,1 CPU, 512 MB) |
| `grover-mutacion-web` | El frontend, publicado como sitio estático. | Static Site gratuito |

### Pasos

1. Crear una cuenta en Render y conectar GitHub.
2. Abrir [New > Blueprint](https://dashboard.render.com/blueprint/new?repo=https%3A%2F%2Fgithub.com%2FRutbelCarlosTC%2FTAIS-proyectoFinal), elegir este repositorio y la rama `main`, revisar los dos servicios y aplicar.
3. Esperar a que los dos servicios terminen de desplegarse. El backend tarda más, porque instala Qiskit.
4. Abrir la URL del sitio estático (`https://grover-mutacion-web....onrender.com`).

No hay que copiar ninguna URL a mano. Al compilar el frontend, Render escribe la URL pública del backend en `frontend/backend.js` (variable `URL_BACKEND`, tomada de `RENDER_EXTERNAL_URL` del backend). En local ese archivo queda vacío y la página usa `http://localhost:8000`.

Para comprobar el backend por separado, se abre `https://<url-del-backend>/api/salud`.

### Tener en cuenta

- El plan gratuito tiene 0,1 CPU: en el servidor, cada ejecución tarda varios minutos (con 3 repeticiones, alrededor de dos). Por eso, desplegada, la página no ejecuta nada al abrirse, empieza con 3 repeticiones y el backend acepta como máximo 20 (`REPETICIONES_MAX`).
- El backend se duerme tras 15 minutos sin visitas; la primera solicitud después tarda alrededor de un minuto más.
- La API no tiene inicio de sesión: cualquiera con la URL puede ejecutar experimentos. Para que solo la página del proyecto pueda usarla desde el navegador, se define `ORIGENES_PERMITIDOS` en el backend con la URL del sitio estático.
- Cada `git push` a `main` vuelve a desplegar el servicio cuyos archivos cambiaron.
- Todo se simula con Qiskit Aer. Nunca se debe agregar un token de IBM Quantum al repositorio ni al servidor.
