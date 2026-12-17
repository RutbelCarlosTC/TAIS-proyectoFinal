// Configuración de la interfaz.

// ¿La página se abrió en la propia computadora? (servidor local o archivo abierto directamente)
const EN_LOCAL = ["localhost", "127.0.0.1", ""].includes(location.hostname);

// Dirección del backend (FastAPI): en local, http://localhost:8000; desplegado, la URL que
// Render escribe en backend.js. Para usar otro servidor, basta con cambiar URL_BACKEND en backend.js.
const API_URL = EN_LOCAL || !URL_BACKEND ? "http://localhost:8000" : URL_BACKEND;

// Como describe el artículo, en local la automatización comienza al cargar la interfaz.
// En el servidor gratuito (0,1 CPU) cada ejecución tarda minutos, así que allí empieza al
// presionar "Ejecutar", para que cada visita no ocupe el servidor.
const EJECUTAR_AL_CARGAR = EN_LOCAL;

// Valores iniciales del formulario.
const SEMILLA_INICIAL = 2026;
const REPETICIONES_INICIALES = EN_LOCAL ? 10 : 3;
