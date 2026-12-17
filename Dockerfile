# Imagen del proyecto completo: el backend (FastAPI), los dos módulos del núcleo que usa
# y la página de frontend/. Render exige imágenes para linux/amd64, así que se construye con:
#   docker build --platform=linux/amd64 -t <usuario>/grover-mutacion:latest .
FROM python:3.12-slim

# OMP_NUM_THREADS=1: en el plan gratuito (0,1 CPU) Qiskit Aer va mejor con un solo hilo.
# REPETICIONES_MAX: máximo de repeticiones por solicitud. PORT: Render usa 10000 por defecto.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    REPETICIONES_MAX=20 \
    PORT=10000

WORKDIR /app

# Primero las dependencias: si solo cambia el código, Docker reutiliza esta capa.
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY experimento/grover_mutacion.py experimento/ejecutar_experimento.py experimento/
COPY backend/main.py backend/
COPY frontend/ frontend/

EXPOSE 10000
# sh -c para leer $PORT; exec para que uvicorn reciba directamente la señal de apagado.
CMD ["sh", "-c", "exec uvicorn main:app --app-dir backend --host 0.0.0.0 --port $PORT"]
