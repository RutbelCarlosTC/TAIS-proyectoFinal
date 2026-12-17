// Interfaz del experimento de mutación sobre Grover.
// 1. Pide al backend los experimentos de 2, 3 y 4 qubits, uno tras otro.
// 2. Clasifica los mutantes (muerto, inestable o vivo) y agrupa las métricas.
// 3. Los filtros (shots, ruido, referencia) operan sobre los resultados ya calculados.

const TAMANOS = [2, 3, 4];
const CONJUNTOS = ["C1", "C1p", "C2"];
const NOMBRE_CONJUNTO = { C1: "C1 (0…0)", C1p: "C1′ (1…1)", C2: "C2 (0…0 y 1…1)" };
const NOMBRE_CORTO = { C1: "C1", C1p: "C1′", C2: "C2" };
const OPERADORES = ["adicion", "eliminacion", "sustitucion"];
const NOMBRE_OPERADOR = { adicion: "Adición", eliminacion: "Eliminación", sustitucion: "Sustitución" };
const RUIDOS = [0, 0.01, 0.02, 0.05];
const MUERTO = 0.9; // detectado en el 90 % o más de las repeticiones
const VIVO = 0.1;   // detectado en el 10 % o menos

const resultados = {};     // resultados[n] = respuesta del backend para n qubits
let ejecucion = null;      // semilla y repeticiones de los resultados que se muestran
let graficoRuido = null;
let graficoProbabilidades = null;
let ultimoCircuito = null; // última respuesta del inspector

// ---------------------------------------------------------------------------
// Utilidades
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);

function decimal(x, decimales = 2) {
  return x.toFixed(decimales).replace(".", ",");
}

function porcentaje(fraccion) {
  return decimal(100 * fraccion);
}

function media(valores) {
  return valores.reduce((a, b) => a + b, 0) / valores.length;
}

function colorCss(variable) {
  return getComputedStyle(document.documentElement).getPropertyValue(variable).trim();
}

// Celda alineada a la derecha, para números.
function num(texto) {
  return { texto, clase: "num" };
}

// Llena una tabla. Cada celda es un texto o un objeto { texto, clase }.
// Se usa textContent (nunca innerHTML) para insertar los textos.
function llenarTabla(tabla, encabezados, filas) {
  tabla.replaceChildren();
  const cabecera = tabla.createTHead().insertRow();
  for (const e of encabezados) {
    const th = document.createElement("th");
    th.textContent = typeof e === "string" ? e : e.texto;
    if (e.clase) th.className = e.clase;
    cabecera.appendChild(th);
  }
  const cuerpo = tabla.createTBody();
  for (const fila of filas) {
    const tr = cuerpo.insertRow();
    for (const c of fila) {
      const td = tr.insertCell();
      td.textContent = typeof c === "string" ? c : c.texto;
      if (c.clase) td.className = c.clase;
    }
  }
}

function tablaVacia(tabla, mensaje) {
  tabla.replaceChildren();
  const td = tabla.createTBody().insertRow().insertCell();
  td.textContent = mensaje;
  td.className = "vacio";
}

// Nombre legible de un mutante a partir de sus campos (operador, puerta, posición y qubit).
function nombreMutante(m) {
  const q = m.qubit;
  if (m.operador === "adicion") return `Adición de ${m.puerta} en ${m.posicion}, qubit ${q}`;
  if (m.operador === "eliminacion") {
    return m.posicion === "B"
      ? `Eliminación del qubit ${q} de la Z multicontrolada (B)`
      : `Eliminación de la H del qubit ${q} en ${m.posicion}`;
  }
  return m.posicion === "B"
    ? `Sustitución de la Z multicontrolada por X multicontrolada sobre el qubit ${q} (B)`
    : `Sustitución de la H del qubit ${q} por X en ${m.posicion}`;
}

async function pedirJson(ruta) {
  const respuesta = await fetch(`${API_URL}${ruta}`);
  if (!respuesta.ok) throw new Error(`el servidor respondió ${respuesta.status}`);
  return respuesta.json();
}

function motivoError(error) {
  // fetch lanza TypeError cuando no hay conexión con el servidor.
  return error instanceof TypeError ? `no se pudo conectar con el servidor en ${API_URL || location.origin}` : error.message;
}

// ---------------------------------------------------------------------------
// Datos recibidos y cálculos
// ---------------------------------------------------------------------------
function tamanosListos() {
  return TAMANOS.filter((n) => resultados[n]);
}

// Junta las filas de un tipo ("poblacion", "detecciones" o "puntaje") de todos los tamaños recibidos.
function todas(tipo) {
  return tamanosListos().flatMap((n) => resultados[n][tipo]);
}

function filtros() {
  return {
    shots: Number($("filtro-shots").value),
    ruido: Number($("filtro-ruido").value),
    referencia: $("filtro-referencia").value,
  };
}

function enConfiguracion(fila, f) {
  return fila.shots === f.shots && fila.ruido === f.ruido && fila.referencia === f.referencia;
}

// clase["3|adicion-X@A-q0-n3"] = "equivalente", "herido" u "observable"
function clasesDeMutantes() {
  const clase = {};
  for (const m of todas("poblacion")) clase[`${m.n}|${m.mutante}`] = m.clase;
  return clase;
}

function veredicto(tasa) {
  if (tasa >= MUERTO) return "muerto";
  if (tasa <= VIVO) return "vivo";
  return "inestable";
}

// Resumen de un conjunto en una configuración: MS, MS ampliado, veredictos y falsas alarmas.
function resumenConjunto(conjunto, f) {
  const poblacion = todas("poblacion");
  const noEquivalentes = poblacion.filter((m) => m.clase !== "equivalente").length;
  const heridos = poblacion.filter((m) => m.clase === "herido").length;

  // MS de cada repetición: se suman los muertos de todos los tamaños.
  const porRepeticion = {};
  for (const fila of todas("puntaje")) {
    if (fila.conjunto !== conjunto || !enConfiguracion(fila, f)) continue;
    if (!porRepeticion[fila.repeticion]) porRepeticion[fila.repeticion] = { muertos: 0, observables: 0 };
    porRepeticion[fila.repeticion].muertos += fila.muertos;
    porRepeticion[fila.repeticion].observables += fila.muertos_observables;
  }
  const repeticiones = Object.values(porRepeticion);
  const ms = repeticiones.map((r) => r.muertos / noEquivalentes);
  // MS ampliado: los heridos cuentan como detectados, porque la fidelidad sí los distingue.
  const msAmpliado = repeticiones.map((r) => (r.observables + heridos) / noEquivalentes);

  // Veredicto de cada mutante no equivalente y falsas alarmas del circuito original.
  const clase = clasesDeMutantes();
  const cuenta = { muerto: 0, inestable: 0, vivo: 0 };
  const falsas = [];
  for (const d of todas("detecciones")) {
    if (d.conjunto !== conjunto || !enConfiguracion(d, f)) continue;
    if (d.mutante === "original") falsas.push(d.tasa_deteccion);
    else if (clase[`${d.n}|${d.mutante}`] !== "equivalente") cuenta[veredicto(d.tasa_deteccion)] += 1;
  }
  return {
    ms: media(ms), msMin: Math.min(...ms), msMax: Math.max(...ms), msAmpliado: media(msAmpliado),
    muertos: cuenta.muerto, inestables: cuenta.inestable, vivos: cuenta.vivo, falsas: media(falsas),
  };
}

// ---------------------------------------------------------------------------
// Presentación de resultados
// ---------------------------------------------------------------------------
function mostrarConjuntos(f) {
  const filas = CONJUNTOS.map((c) => {
    const r = resumenConjunto(c, f);
    return [
      NOMBRE_CONJUNTO[c],
      num(porcentaje(r.ms)),
      num(`${porcentaje(r.msMin)}–${porcentaje(r.msMax)}`),
      num(porcentaje(r.msAmpliado)),
      num(`${r.muertos} / ${r.inestables} / ${r.vivos}`),
      num(porcentaje(r.falsas)),
    ];
  });
  llenarTabla($("tabla-conjuntos"), ["Conjunto", num("MS medio (%)"), num("Rango del MS (%)"),
    num("MS ampliado (%)"), num("Muertos / inestables / vivos"), num("Falsas alarmas (%)")], filas);
}

function textoRuido(ruido) {
  return decimal(ruido, ruido === 0 ? 0 : 2);
}

function mostrarGraficoRuido(f) {
  // MS medio de cada conjunto en los cuatro niveles de ruido (shots y referencia del filtro).
  const series = CONJUNTOS.map((c) => RUIDOS.map((ruido) => 100 * resumenConjunto(c, { ...f, ruido }).ms));

  // La misma información como tabla.
  llenarTabla($("tabla-ruido"), ["Conjunto", ...RUIDOS.map((r) => num(`ε = ${textoRuido(r)}`))],
    CONJUNTOS.map((c, i) => [NOMBRE_CONJUNTO[c], ...series[i].map((v) => num(decimal(v)))]));

  if (typeof Chart === "undefined") return; // sin Chart.js queda la tabla
  const texto2 = colorCss("--texto-2");
  const cuadricula = colorCss("--cuadricula");
  const datos = {
    datasets: CONJUNTOS.map((c, i) => ({
      label: NOMBRE_CONJUNTO[c],
      data: RUIDOS.map((ruido, k) => ({ x: ruido, y: series[i][k] })),
      borderColor: colorCss(`--serie-${i + 1}`),
      backgroundColor: colorCss(`--serie-${i + 1}`),
      borderWidth: 2,
      pointRadius: 4,
      pointHoverRadius: 6,
      pointBorderColor: colorCss("--superficie"),
      pointBorderWidth: 2,
    })),
  };
  const opciones = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false }, // un solo cuadro con los tres conjuntos
    scales: {
      x: {
        type: "linear", min: 0, max: 0.05,
        title: { display: true, text: "Ruido de lectura ε", color: texto2 },
        ticks: { stepSize: 0.01, color: texto2, callback: (v) => textoRuido(v) },
        grid: { color: cuadricula },
      },
      y: {
        title: { display: true, text: "MS medio (%)", color: texto2 },
        ticks: { color: texto2, callback: (v) => decimal(v, Number.isInteger(v) ? 0 : 1) },
        grid: { color: cuadricula },
      },
    },
    plugins: {
      legend: { labels: { color: texto2, usePointStyle: true, pointStyle: "line" } },
      tooltip: {
        callbacks: {
          title: (items) => `ε = ${textoRuido(items[0].parsed.x)}`,
          label: (item) => `${item.dataset.label}: ${decimal(item.parsed.y)} %`,
        },
      },
    },
  };
  if (graficoRuido) graficoRuido.destroy();
  graficoRuido = new Chart($("grafico-ruido"), { type: "line", data: datos, options: opciones });
}

function mostrarOperadores(f) {
  const clase = clasesDeMutantes();
  // Filas de detección de los mutantes no equivalentes en la configuración elegida.
  const detecciones = todas("detecciones").filter((d) =>
    d.mutante !== "original" && enConfiguracion(d, f) && clase[`${d.n}|${d.mutante}`] !== "equivalente");

  const filas = [...OPERADORES, "total"].map((op) => {
    const delOperador = detecciones.filter((d) => op === "total" || d.operador === op);
    const total = delOperador.filter((d) => d.conjunto === "C1").length; // cada mutante aparece una vez por conjunto
    const celdas = CONJUNTOS.map((c) => {
      const muertos = delOperador.filter((d) => d.conjunto === c && d.tasa_deteccion >= MUERTO).length;
      return num(`${muertos} (${decimal((100 * muertos) / total, 1)} %)`);
    });
    return [op === "total" ? "Total" : NOMBRE_OPERADOR[op], num(String(total)), ...celdas];
  });
  llenarTabla($("tabla-operadores"),
    ["Operador", num("No equivalentes"), ...CONJUNTOS.map((c) => num(`Muertos con ${NOMBRE_CORTO[c]}`))], filas);
}

function rangoExito(m) {
  const bajo = porcentaje(m.exito_min);
  const alto = porcentaje(m.exito_max);
  return bajo === alto ? bajo : `${bajo}–${alto}`;
}

function mostrarMutantes(f) {
  const n = $("tabla-n").value;
  const operador = $("tabla-operador").value;
  const claseElegida = $("tabla-clase").value;

  // tasa["3|adicion-X@A-q0-n3|C2"] = tasa de detección en la configuración elegida
  const tasa = {};
  for (const d of todas("detecciones")) {
    if (enConfiguracion(d, f)) tasa[`${d.n}|${d.mutante}|${d.conjunto}`] = d.tasa_deteccion;
  }

  const filas = todas("poblacion")
    .filter((m) => (!n || m.n === Number(n)) && (!operador || m.operador === operador)
      && (!claseElegida || m.clase === claseElegida))
    .map((m) => [
      { texto: nombreMutante(m), clase: "ancho" },
      num(String(m.n)),
      m.clase,
      num(rangoExito(m)),
      ...CONJUNTOS.map((c) => {
        const t = tasa[`${m.n}|${m.mutante}|${c}`];
        const estado = m.clase === "equivalente" ? "equivalente" : veredicto(t);
        return num(`${decimal(100 * t, 0)} % · ${estado}`);
      }),
    ]);

  if (filas.length === 0) {
    tablaVacia($("tabla-mutantes"), "Ningún mutante cumple los filtros.");
    return;
  }
  llenarTabla($("tabla-mutantes"),
    ["Mutante", num("Qubits"), "Clase", num("Éxito exacto (%)"), ...CONJUNTOS.map((c) => num(NOMBRE_CORTO[c]))], filas);
}

function actualizarVista() {
  const listos = tamanosListos();
  $("boton-csv").disabled = listos.length === 0;
  if (listos.length === 0) {
    for (const id of ["tabla-conjuntos", "tabla-ruido", "tabla-operadores", "tabla-mutantes"]) {
      tablaVacia($(id), "Todavía no hay resultados.");
    }
    return;
  }
  const faltan = TAMANOS.filter((n) => !resultados[n]);
  $("estado-resultados").textContent =
    `Semilla ${ejecucion.semilla}, ${ejecucion.repeticiones} repeticiones. Tamaños incluidos: ${listos.join(", ")} qubits`
    + (faltan.length ? ` (faltan ${faltan.join(" y ")}).` : ".");

  const f = filtros();
  mostrarConjuntos(f);
  mostrarGraficoRuido(f);
  mostrarOperadores(f);
  mostrarMutantes(f);
}

// Descarga todas las detecciones (todas las configuraciones) como CSV.
function descargarCsv() {
  const clase = clasesDeMutantes();
  const columnas = ["n", "mutante", "clase", "operador", "puerta", "posicion", "qubit", "conjunto",
    "shots", "ruido", "referencia", "detecciones", "repeticiones", "tasa_deteccion"];
  const lineas = [columnas.join(",")];
  for (const d of todas("detecciones")) {
    const fila = { ...d, clase: d.mutante === "original" ? "original" : clase[`${d.n}|${d.mutante}`] };
    lineas.push(columnas.map((c) => fila[c]).join(","));
  }
  const archivo = new Blob([lineas.join("\n")], { type: "text/csv;charset=utf-8" });
  const enlace = document.createElement("a");
  enlace.href = URL.createObjectURL(archivo);
  enlace.download = `detecciones_semilla${ejecucion.semilla}_rep${ejecucion.repeticiones}.csv`;
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
}

// ---------------------------------------------------------------------------
// Ejecución: tres solicitudes al servidor, una por tamaño
// ---------------------------------------------------------------------------
function crearProgreso() {
  for (const n of TAMANOS) {
    const li = document.createElement("li");
    li.id = `progreso-${n}`;
    $("progreso").appendChild(li);
    marcar(n, "pendiente");
  }
}

function marcar(n, texto, esError = false) {
  const li = $(`progreso-${n}`);
  li.textContent = `${n} qubits: ${texto}`;
  li.className = esError ? "error" : "";
}

async function ejecutarExperimento(evento) {
  if (evento) evento.preventDefault();
  const semilla = Number($("semilla").value);
  const repeticiones = Number($("repeticiones").value);
  $("boton-ejecutar").disabled = true;
  $("resultados").classList.add("cargando"); // los resultados anteriores se atenúan mientras tanto
  for (const n of TAMANOS) marcar(n, "pendiente");

  let primera = true;
  for (const n of TAMANOS) {
    marcar(n, "ejecutando…");
    try {
      const datos = await pedirJson(`/api/experimento/${n}?semilla=${semilla}&repeticiones=${repeticiones}`);
      if (primera) {
        // Llegó el primer tamaño de la nueva ejecución: se descartan los resultados anteriores.
        for (const k of TAMANOS) delete resultados[k];
        ejecucion = { semilla, repeticiones };
        $("resultados").classList.remove("cargando");
        primera = false;
      }
      resultados[n] = datos;
      marcar(n, `listo en ${decimal(datos.segundos, 1)} s`);
      actualizarVista();
    } catch (error) {
      marcar(n, `error: ${motivoError(error)}`, true);
      break;
    }
  }
  $("resultados").classList.remove("cargando");
  $("boton-ejecutar").disabled = false;
}

// ---------------------------------------------------------------------------
// Inspector de un mutante
// ---------------------------------------------------------------------------
async function cargarMutantes() {
  const n = Number($("insp-n").value);
  const lista = await pedirJson(`/api/mutantes/${n}`);
  const mutante = $("insp-mutante");
  mutante.replaceChildren(new Option("Original (sin mutación)", "original"));
  for (const m of lista) mutante.add(new Option(nombreMutante(m), m.id));
  const objetivo = $("insp-objetivo");
  objetivo.replaceChildren();
  for (let t = 0; t < 2 ** n; t++) objetivo.add(new Option(t.toString(2).padStart(n, "0"), String(t)));
}

async function inspeccionar() {
  const n = $("insp-n").value;
  const mutante = encodeURIComponent($("insp-mutante").value);
  const objetivo = $("insp-objetivo").value;
  try {
    ultimoCircuito = await pedirJson(`/api/circuito/${n}?mutante=${mutante}&objetivo=${objetivo}`);
    mostrarCircuito(ultimoCircuito);
  } catch (error) {
    $("insp-dibujo").textContent = `No se pudo calcular: ${motivoError(error)}.`;
  }
}

function mostrarCircuito(c) {
  const datos = [
    ["Clase", c.clase],
    ["Éxito del original", `${porcentaje(c.exito_original)} %`],
    ["Éxito del mutante", `${porcentaje(c.exito_mutante)} %`],
    ["Fidelidad", decimal(c.fidelidad, 4)],
  ];
  const lista = $("insp-datos");
  lista.replaceChildren();
  for (const [nombre, valor] of datos) {
    const bloque = document.createElement("div");
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = nombre;
    dd.textContent = valor;
    bloque.append(dt, dd);
    lista.appendChild(bloque);
  }
  $("insp-dibujo").textContent = c.dibujo;

  llenarTabla($("tabla-probabilidades"), ["Salida", num("Original (%)"), num("Mutante (%)")],
    c.salidas.map((s, i) => [s === c.objetivo ? `${s} (objetivo)` : s,
      num(porcentaje(c.prob_original[i])), num(porcentaje(c.prob_mutante[i]))]));

  if (typeof Chart === "undefined") return;
  const texto2 = colorCss("--texto-2");
  const cuadricula = colorCss("--cuadricula");
  const serie = (nombre, valores, variable) => ({
    label: nombre,
    data: valores.map((p) => 100 * p),
    backgroundColor: colorCss(variable),
    borderRadius: 4,        // extremo redondeado, base recta sobre el eje
    borderSkipped: "start",
    maxBarThickness: 24,
    barPercentage: 0.85,
    categoryPercentage: 0.7,
  });
  const datos2 = {
    labels: c.salidas,
    datasets: [serie("Original", c.prob_original, "--serie-1"), serie("Mutante", c.prob_mutante, "--serie-2")],
  };
  const opciones = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    scales: {
      x: {
        title: { display: true, text: `Salida medida (objetivo ${c.objetivo})`, color: texto2 },
        ticks: { color: texto2 },
        grid: { display: false },
      },
      y: {
        min: 0, max: 100,
        title: { display: true, text: "Probabilidad (%)", color: texto2 },
        ticks: { color: texto2 },
        grid: { color: cuadricula },
      },
    },
    plugins: {
      legend: { labels: { color: texto2 } },
      tooltip: { callbacks: { label: (item) => `${item.dataset.label}: ${decimal(item.parsed.y)} %` } },
    },
  };
  if (graficoProbabilidades) graficoProbabilidades.destroy();
  graficoProbabilidades = new Chart($("grafico-probabilidades"), { type: "bar", data: datos2, options: opciones });
}

// ---------------------------------------------------------------------------
// Inicio
// ---------------------------------------------------------------------------
async function iniciar() {
  $("semilla").value = SEMILLA_INICIAL;
  $("repeticiones").value = REPETICIONES_INICIALES;
  crearProgreso();
  actualizarVista();

  $("form-ejecucion").addEventListener("submit", ejecutarExperimento);
  for (const id of ["filtro-shots", "filtro-ruido", "filtro-referencia", "tabla-n", "tabla-operador", "tabla-clase"]) {
    $(id).addEventListener("change", actualizarVista);
  }
  $("boton-csv").addEventListener("click", descargarCsv);
  $("insp-n").addEventListener("change", async () => {
    await cargarMutantes();
    inspeccionar();
  });
  $("insp-mutante").addEventListener("change", inspeccionar);
  $("insp-objetivo").addEventListener("change", inspeccionar);

  // Al cambiar entre tema claro y oscuro, los gráficos se redibujan con los colores nuevos.
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    actualizarVista();
    if (ultimoCircuito) mostrarCircuito(ultimoCircuito);
  });

  try {
    await cargarMutantes();
    await inspeccionar();
  } catch (error) {
    $("insp-dibujo").textContent = `No se pudo cargar el inspector: ${motivoError(error)}.`;
  }
  if (EJECUTAR_AL_CARGAR) ejecutarExperimento();
}

iniciar();
