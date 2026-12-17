// Configuración de la interfaz.

// Normalmente la página la sirve el mismo backend (en local en http://localhost:8000, o en Render),
// así que la API está en el mismo sitio y basta con pedir /api/...
// Solo si el frontend se publica en otro servidor, aquí va la URL del backend.
const URL_BACKEND = "";

// Si la página se sirve aparte con "python -m http.server 5500", el backend está en http://localhost:8000.
const PAGINA_APARTE = location.port === "5500" || location.protocol === "file:";
const API_URL = URL_BACKEND || (PAGINA_APARTE ? "http://localhost:8000" : "");

// ¿La página se abrió en la propia computadora?
const EN_LOCAL = ["localhost", "127.0.0.1", ""].includes(location.hostname);

// Como describe el artículo, en local la automatización comienza al cargar la interfaz.
// En el servidor gratuito (0,1 CPU) cada ejecución tarda minutos, así que allí empieza al
// presionar "Ejecutar", para que cada visita no ocupe el servidor.
const EJECUTAR_AL_CARGAR = EN_LOCAL;

// Valores iniciales del formulario.
const SEMILLA_INICIAL = 2026;
const REPETICIONES_INICIALES = EN_LOCAL ? 10 : 3;
