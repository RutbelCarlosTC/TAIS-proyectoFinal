# Frontend: interfaz web del experimento

Página estática en HTML, CSS y JavaScript, sin compilación. Habla con el backend por HTTP.

## Ejecutar

Con el backend encendido en http://localhost:8000:

```
python -m http.server 5500
```

y se abre http://localhost:5500.

## Archivos

| Archivo | Qué contiene |
|---|---|
| `index.html` | La estructura de la página: formulario, filtros, tablas, gráficos e inspector. |
| `estilos.css` | Los estilos, con tema claro y oscuro. |
| `backend.js` | La URL pública del backend. En local queda vacía; Render la escribe al desplegar. |
| `config.js` | Elige la URL del backend (local o desplegada) y los valores iniciales del formulario. |
| `app.js` | La lógica: pide los datos, calcula las métricas y dibuja tablas y gráficos. |

## Qué hace la página

1. **Ejecutar el experimento.** Con la semilla y las repeticiones (1 a 100) del formulario, pide al backend los experimentos de 2, 3 y 4 qubits, uno tras otro, y muestra cada resultado al llegar. Si `EJECUTAR_AL_CARGAR` es `true`, empieza sola al abrir la página.
2. **Filtros.** Shots, ruido de lectura y referencia. Actúan sobre los resultados ya calculados, sin volver a ejecutar nada.
3. **Efectividad de los conjuntos.** MS medio, rango, MS ampliado, muertos, inestables y vivos, y falsas alarmas de C1, C1′ y C2.
4. **MS según el ruido.** Gráfico de líneas, con su tabla equivalente.
5. **Muertos por operador** y **detalle por mutante**, con su tasa de detección y su veredicto en cada conjunto.
6. **Inspector.** Para cualquier mutante y objetivo: el dibujo del circuito, las probabilidades exactas del original y del mutante y su fidelidad.
7. **Descargar CSV.** Todas las detecciones de la ejecución.

## Cómo se calculan las métricas (en `app.js`)

- **MS de una repetición:** se suman los muertos de los tres tamaños y se dividen entre los no equivalentes (124). El MS medio es el promedio de las repeticiones (`resumenConjunto`).
- **MS ampliado:** (observables muertos + heridos) ÷ no equivalentes.
- **Veredicto de un mutante:** muerto si su tasa de detección es de 90 % o más, vivo si es de 10 % o menos, inestable en otro caso (`veredicto`).
- **Falsas alarmas:** la tasa con que el conjunto declara defectuoso al circuito original, promediada entre los tamaños.

## Desplegar

Con el `render.yaml` de la raíz, Render publica esta carpeta como sitio estático y escribe la URL del backend en `backend.js` (ver `../README.md`). En otro hosting estático basta con poner la URL del backend en `backend.js` y publicar la carpeta tal como está.

Los gráficos usan Chart.js desde una CDN; si no carga, las mismas cifras siguen disponibles en "Ver como tabla".
