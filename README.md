# crypto-declaracion-sii

Motor de cálculo FIFO para declarar criptomonedas de Binance en Chile.

**Entra:** los CSV que exportas de tu cuenta de Binance.
**Sale:** tres informes en PDF listos para entregar, más el detalle transaccional que los respalda.

```
                            ┌─► resumen_declaracion.pdf     qué declarar
CSV de Binance ─► motor ────┼─► informe_tributario.pdf      cómo se calculó
                            ├─► informe_trazabilidad.pdf    de dónde salió cada peso
                            └─► results.csv, capital_flows.csv, final_inventory.csv
```

| Salida | Formato | Destinatario |
|---|---|---|
| `resumen_declaracion.pdf` | PDF, 2 págs | Para declarar: qué cifra va en cada ejercicio y qué falta decidir antes de presentar |
| `informe_tributario.pdf` | PDF, 3 págs | Para el contador: determinación completa, metodología y criterios adoptados |
| `informe_trazabilidad.pdf` | PDF, extensión variable | Para una fiscalización: cadena de fondos y anexo con order ID por movimiento |
| `results.csv` | CSV | Detalle transaccional: una fila por evento con resultado |
| `capital_flows.csv` | CSV | Entradas y salidas de valor con sus identificadores |
| `final_inventory.csv` | CSV | Inventario residual por moneda con su costo FIFO |

Procesa la operativa completa: spot, conversiones cripto-cripto, P2P contra pesos, futuros
perpetuos USD-M, préstamos flexibles con garantía, liquidaciones forzadas, productos de
rendimiento y bots de trading.

Nació de un caso real: reconstruir 87.282 registros de una operativa de 27 meses. No existía una
herramienta que hiciera esto para Chile.

**Esto es una calculadora, no asesoría tributaria.** Varios criterios que aplica no tienen
pronunciamiento expreso del SII y están declarados como tales dentro de los propios informes.
Valídalos con un contador antes de declarar.

## Qué produce

Una corrida genera **tres informes en PDF y tres archivos CSV**. Cada uno tiene un destinatario y
un propósito distinto.

### Los informes en PDF

**`resumen_declaracion.pdf`** — Para declarar. Es el documento que ordena las cifras que van a la
declaración anual de renta: el resultado a declarar por ejercicio comercial y año tributario, la
apertura de ese resultado por concepto, el inventario residual al cierre, y una lista de cinco
puntos que el contador debe resolver antes de presentar (régimen aplicable, clasificación de la
renta, tratamiento de futuros, baja del inventario residual y arrastre de pérdidas). Dos páginas.
Es el que se lee primero.

No asigna códigos de línea del formulario: dependen del régimen del contribuyente y de si opera
como persona natural o como empresa, así que esa asignación queda expresamente entregada al
contador.

**`informe_tributario.pdf`** — Para el contador. La determinación completa: resultado por tipo y
ejercicio, enajenaciones desglosadas por moneda, composición bruta separando operaciones con
utilidad de las con pérdida, inventario residual con su costo FIFO, los tres controles de
integridad, la metodología aplicada punto por punto, y los criterios adoptados que no tienen
pronunciamiento expreso del SII. Es el documento con el que un contador puede trabajar y decidir
si acepta los criterios.

**`informe_trazabilidad.pdf`** — Para una eventual fiscalización. Documenta la cadena de fondos:
qué entró a la cuenta y qué salió, valorizado al peso y separado por concepto y ejercicio; el
control de razonabilidad económica que cruza los flujos contra el resultado calculado por un
camino independiente; los controles de integridad que debe verificar quien revise; y un anexo con
el detalle movimiento por movimiento, incluyendo el order ID de cada orden P2P. Es el que
responde la pregunta "de dónde salió y a dónde fue cada peso".

### Los archivos CSV

| Archivo | Contenido | Para qué sirve |
|---|---|---|
| `results.csv` | Una fila por evento con resultado tributario: fecha, tipo, moneda, cantidad, resultado en USD y en CLP, y una nota que explica el origen del evento | El respaldo transaccional. Permite auditar cualquier cifra del informe hasta el evento que la originó |
| `capital_flows.csv` | Una fila por entrada o salida de valor de la cuenta, con su identificador cuando la plataforma lo entrega | Cruzar los movimientos contra cartolas bancarias y contra los archivos de origen |
| `final_inventory.csv` | Inventario residual por moneda con su costo FIFO en USD y CLP | Determinar el ajuste de cierre. Ver la sección de inventario residual más abajo |

### El paquete completo para declarar

Lo que se entrega al contador son los tres PDF, los tres CSV y **la carpeta de exportaciones
originales de Binance sin editar**. Con eso cualquier tercero, incluido un fiscalizador, puede
reconstruir el cálculo completo ejecutando el motor sobre los mismos archivos y llegar a las
mismas cifras.

Esa reproducibilidad es el punto: el informe no pide que le crean, permite verificarlo.

## Instalación

```bash
git clone https://github.com/cavilesq/crypto-declaracion-sii.git
cd crypto-declaracion-sii
pip install -r requirements.txt
```

Python 3.9 o superior. Requiere pandas, numpy y reportlab.

Con conexión a internet el motor baja el Dólar Observado directamente del SII, para cualquier año.
Sin conexión funciona igual con la tabla embebida, que cubre 2025 y parte de 2026. Los precios de
las criptomonedas nunca salen de internet: se reconstruyen desde tus propias operaciones.

## Uso

**Paso 1.** En Binance, ve a Wallet, Historial de transacciones, y exporta el historial completo
del período. Si usaste Convert, préstamos flexibles o futuros, exporta también esos historiales
dedicados.

**Paso 2.** Deja todos los CSV en una carpeta y ejecuta:

```bash
python -m binance_fifo_cl.engine -i ruta/a/tus/csv -o resultados \
    --entity "Mi Empresa SpA" --rut "77.123.456-7" --period "2025"
```

**Paso 3.** Revisa `resultados/resumen_declaracion.pdf` y entrega la carpeta completa a tu
contador, junto con los CSV originales de Binance.

Los tres parámetros de identificación son opcionales: solo se imprimen en la portada del informe.
Con `--no-report` se generan únicamente los CSV.

Para regenerar los informes sin recalcular:

```bash
python -m binance_fifo_cl.report -o resultados --entity "Mi Empresa SpA"
```

### Archivos que reconoce

Se detectan por nombre parcial, así que sirven tanto los exportados en español como en inglés.

| Archivo | Palabra clave en el nombre | Obligatorio |
|---|---|---|
| Historial de transacciones (maestro) | `transacciones` o `transaction` | Sí |
| Historial de órdenes Convert | `convert` | Sí |
| Historial de préstamos | `prestamos`, `loan-history` o `borrow` | Sí |
| Historial de pagos de préstamo | `pagos` o `repay` | Sí |
| Historial de liquidación | `liquidacion` o `liquidation` | No |

## Qué calcula

- Costeo FIFO por moneda, con las monedas estables excluidas del inventario y tratadas como caja
  en dólares
- Conversión a pesos con el Dólar Observado del SII de la fecha de cada operación, con el último
  valor publicado para días sin publicación
- Permutas cripto-cripto tratadas como enajenación a valor de mercado
- Resultado diario neto de futuros perpetuos USD-M: PnL realizado, comisiones, funding, fondo de
  seguro y rebates
- Préstamos flexibles: interés implícito prorrateado, pagos con colateral y liquidaciones
  forzadas tratadas como enajenación del colateral
- Ingresos gratuitos (airdrops, staking, distribuciones) a valor de mercado en la recepción
- Reconstrucción de precios intradía desde las propias operaciones contra monedas estables, sin
  APIs externas

El paso a paso completo del algoritmo, seguido sobre un caso real, está en
[docs/example-walkthrough.md](docs/example-walkthrough.md). El fundamento tributario de cada
criterio está en [docs/methodology.md](docs/methodology.md).

## El Dólar Observado

Toda cifra en pesos sale de multiplicar por el Dólar Observado que el SII publicó **ese día**. De
dónde sale ese valor:

1. **Del SII.** Al arrancar, el motor mira qué años tocan tus datos y baja la página del año desde
   `sii.cl/valores_y_fechas/dolar/dolar<AÑO>.htm`. Sirve para cualquier año, no solo los embebidos.
2. **De la caché local.** Lo bajado queda guardado. Un año cerrado no se vuelve a pedir nunca; el
   año en curso se refresca cada 24 horas.
3. **De la tabla embebida.** Si no hay red, se usa la tabla incluida en `dolar_sii.py` (2025 y
   parte de 2026).

Cada corrida imprime de dónde salió cada año:

```
=== DOLAR OBSERVADO (SII) ===
  2025: descargado del SII
  2026: cache local
```

**Si no hay valor para una fecha, el motor se detiene.** No estima, no arrastra el valor de otro
año, no sigue con un número aproximado. Un día sin publicación (fin de semana, feriado) toma el
último valor publicado, que es la regla correcta; pero un hueco de más de 10 días significa que la
tabla no cubre esa fecha, y ahí falla con un mensaje que dice qué año falta y de dónde bajarlo.

### Verificar que la lectura de la página del SII es correcta

El parser se cruza contra la tabla embebida: si lee mal la página, las cifras de 2025 no calzan y
la descarga se rechaza entera en vez de entregar valores erróneos.

Ese cruce ya está hecho contra la página real. La tabla que sirve el SII está guardada en
`tests/fixtures/sii-dolar2025.html` y la suite comprueba en cada corrida que el parser extrae de
ahí los 248 valores publicados de 2025, idénticos a los embebidos.

Para repetirlo contra el sitio en vivo, por si el formato cambia:

```bash
python -m binance_fifo_cl.dolar_sii --verify 2025
```

Otros comandos: `--refresh 2024` baja un año y lo deja en caché, `--show-cache` muestra qué hay
guardado. Con `--offline` el motor no toca la red; con `--refresh-dolar` ignora la caché y vuelve
a bajar todo.

## Antes de usar las cifras: tres controles

**Regla de oro.** La suma algebraica de todos los movimientos del historial maestro debe cerrar
en cero para cada moneda al final del período, si cerraste todas las posiciones. Si no cierra,
falta un archivo o el export está incompleto y el cálculo no sirve.

```python
import pandas as pd
m = pd.read_csv('tu_historial_maestro.csv', encoding='utf-8-sig')
m.columns = ['user','time','account','op','coin','change','remark']
m['change'] = pd.to_numeric(m['change'], errors='coerce')
print(m.groupby('coin')['change'].sum().round(8))
```

**Conciliación de préstamos.** El total prestado debe igualar el total cancelado menos el interés
implícito. El motor lo imprime al final de cada corrida.

**Razonabilidad económica.** Suma lo que ingresaste a la plataforma, resta lo que sacaste, y
compara contra el resultado calculado. Si la cuenta cerró en cero, ambas magnitudes deberían
converger. Diferencias del orden del 3% son normales por las distintas bases de valorización.

## Inventario residual: por qué aparece

Es normal que quede inventario residual aunque el historial maestro cierre en cero, sobre todo si
usaste préstamos con garantía. El motor estima las unidades de colateral consumidas al precio de
mercado del momento, mientras que la plataforma las consume a su precio de ejecución interno, que
incluye spread.

Si tu conciliación de préstamos cierra al centésimo, el ingreso por cancelación de deuda ya está
íntegramente reconocido y esas unidades salieron sin generar ingreso adicional. El tratamiento
razonable es reconocer su costo FIFO íntegro como pérdida, con ingreso cero. Está desarrollado en
[docs/methodology.md](docs/methodology.md), sección 9.

## Limitaciones conocidas

- Sin conexión a internet, el Dólar Observado disponible es el embebido: 2025 y parte de 2026.
  Fuera de ese rango el motor se detiene con un error, no estima. Ver la sección del Dólar
  Observado más arriba.
- Los precios intradía se reconstruyen desde tus propias operaciones. Si operaste una moneda solo
  contra otra moneda no estable, el precio se resuelve por proximidad temporal y puede tener
  error.
- El resultado de futuros se calcula por resultado diario neto de la cuenta, no posición por
  posición: no distingue entre margen aislado y cross, ni entre posiciones long y short. Eso no
  afecta el resultado tributario, que se captura completo desde el ledger, pero significa que la
  herramienta no sirve para análisis de rendimiento por posición.
- No procesa Coin-M Futures (futuros con margen en criptoactivo), opciones ni productos duales.
- Asume que las monedas estables valen exactamente un dólar.
- No resuelve la atribución tributaria: calcula el resultado de una cuenta, pero quién debe
  declararlo es una cuestión jurídica que depende de la titularidad y de los instrumentos que
  documenten el encargo.

## Contribuir

Aportes bienvenidos, en especial: mantener viva la lectura de la página del SII si cambia de
formato, soporte para otros exchanges y casos de prueba con datos sintéticos. Ver
[CONTRIBUTING.md](CONTRIBUTING.md).

Si encuentras un error de cálculo, abre un issue con el detalle del evento y el resultado
esperado. **No subas tus CSV:** contienen tu identificador de cuenta y tu historial completo.

## Licencia

MIT. Ver [LICENSE](LICENSE).
