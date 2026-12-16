// Configuración de la interfaz. Es lo único que se cambia al desplegar.

// Dirección del backend (FastAPI). En local: http://localhost:8000.
// Al desplegar, poner la URL pública del backend, por ejemplo "https://grover-api.onrender.com".
const API_URL = "http://localhost:8000";

// Como describe el artículo, la automatización comienza al cargar la interfaz.
const EJECUTAR_AL_CARGAR = true;

// Valores iniciales del formulario.
const SEMILLA_INICIAL = 2026;
const REPETICIONES_INICIALES = 10;
