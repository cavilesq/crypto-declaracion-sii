# Changelog

## 1.4.0

Cambio principal: el Dolar Observado se toma del SII para cualquier anio, y ninguna fecha sin
valor publicado pasa en silencio.

### Corregido

- `dolar()` devolvia un valor incorrecto sin avisar para fechas fuera del rango embebido. Una
  fecha de 2024 recibia el dolar del 2 de enero de 2025, y una de 2027 el ultimo de 2026, en
  ambos casos sin ninguna senal en la salida. Ahora levanta `DolarUnavailable` indicando que anio
  falta y de donde bajarlo.
- El arrastre del ultimo valor publicado quedo acotado a `MAX_STALE_DAYS` (10 dias). Cubre fines
  de semana y feriados; un hueco mayor significa tabla incompleta y ahora falla.

### Agregado

- Descarga del Dolar Observado desde `sii.cl/valores_y_fechas/dolar/dolar<ANIO>.htm`, con un
  parser que acepta las dos orientaciones de la tabla y el formato numerico chileno.
- Validacion cruzada contra la tabla embebida: si un anio descargado no coincide en los valores
  compartidos, la descarga se rechaza entera. Un cambio de formato en la pagina del SII falla de
  forma visible en vez de producir cifras erroneas.
- Cache en disco por anio. Un anio cerrado no se vuelve a pedir; el anio en curso se refresca cada
  24 horas. Ubicacion configurable con `CRYPTO_DECLARACION_SII_CACHE`.
- Parametros `--offline` y `--refresh-dolar` en el motor.
- CLI propia de `dolar_sii`: `--verify ANIO` cruza la pagina del SII contra la tabla embebida,
  `--refresh ANIO` la deja en cache, `--show-cache` lista lo guardado.
- Cada corrida imprime el origen de cada anio: SII, cache o tabla embebida.
- Tests de `report.py`, que hasta ahora no tenia ninguno: los tres PDF se construyen, son PDF
  validos y se pueden reconstruir sin recalcular.
- `tests/fixtures/sii-dolar2025.html`: la tabla real servida por el SII, guardada como fixture. El
  parser se prueba contra la pagina verdadera, no contra una reconstruccion. Extrae los 248
  valores publicados de 2025 identicos a los embebidos.
- Tests del parser, del cruce contra la tabla embebida y de los limites de `dolar()`. La suite
  pasa de 6 a 40 casos y no toca la red.

### Cambiado

- El motor resuelve los anios necesarios al inicio de la corrida, antes de convertir nada.
- Soportar un anio nuevo ya no requiere cargar su tabla a mano. `CONTRIBUTING.md` y el README
  pedian eso como primer aporte; ahora piden mantener viva la lectura de la pagina del SII, con el
  fixture actualizado si cambia el formato. La tabla embebida queda como respaldo sin conexion y
  como patron de validacion del parser.
- `docs/methodology.md` describia el arrastre del ultimo valor publicado sin su limite. Documenta
  el corte a diez dias y que fuera de ahi el motor se detiene, que es el comportamiento real.

## 1.3.0

Cambio principal: el flujo llega hasta los documentos que se entregan. Antes la salida eran dos
CSV; ahora son tres informes en PDF mas tres CSV de respaldo.

### Agregado

- `resumen_declaracion.pdf`: cifras a declarar por ejercicio comercial y anio tributario,
  apertura del resultado, inventario residual y los cinco puntos que debe resolver el contador
  antes de presentar. No asigna codigos de linea del formulario: dependen del regimen del
  contribuyente, por lo que esa decision queda entregada al contador.
- `informe_tributario.pdf`: determinacion completa con resultado por tipo y ejercicio,
  enajenaciones por moneda, composicion bruta, controles de integridad, metodologia y criterios
  adoptados sin pronunciamiento expreso del SII.
- `informe_trazabilidad.pdf`: cadena de fondos valorizada al peso por concepto y ejercicio,
  control de razonabilidad economica, controles de integridad y anexo con el detalle movimiento
  por movimiento incluyendo order ID.
- `capital_flows.csv`: entradas y salidas de valor de la cuenta con sus identificadores.
- Modulo `report.py` con las tres funciones de construccion y su propia CLI.
- Calculo de flujos de capital en el motor: P2P, compras con medios de pago bancarios, depositos
  y retiros on-chain, valorizados al peso.
- Parametros `--entity`, `--rut` y `--period` para la portada de los informes.
- Parametro `--no-report` para generar solo los CSV.
- `docs/example-walkthrough.md`: las ocho etapas del algoritmo seguidas sobre un caso real, sin
  montos.
- Deteccion del archivo C2C/P2P por patron de nombre.
- Dependencia de reportlab.

### Corregido

- Las celdas de tabla con texto largo se cortaban sin hacer salto de linea.
- El texto del control de razonabilidad ahora indica que, cuando la brecha supera el 3%, la
  causa habitual es el inventario residual pendiente de baja.
- README: la limitacion "no cubre margen aislado" era incorrecta. El motor procesa la cuenta
  USD-M completa sin importar el modo de margen; lo que no hace es analisis por posicion
  individual. Se documenta ademas que Coin-M Futures queda fuera del alcance.

### Cambiado

- Proyecto renombrado a `crypto-declaracion-sii`. El paquete Python sigue siendo
  `binance_fifo_cl` para no romper imports.
- README reescrito: la salida queda explicita en el encabezado, con tabla de destinatarios.

## 1.1.0

- Primer generador de informe en PDF.
- Documentacion del algoritmo paso a paso.

## 1.0.0

- Motor de calculo FIFO con reglas tributarias chilenas.
- Deteccion de archivos por patron de nombre.
- Liquidaciones leidas desde el archivo dedicado.
- Tests con datos sinteticos y CI.
