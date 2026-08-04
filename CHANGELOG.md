# Changelog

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
