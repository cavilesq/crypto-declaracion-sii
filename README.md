# binance-fifo-cl

Motor de cálculo FIFO para exportaciones de Binance, con las reglas tributarias chilenas.

Toma los archivos CSV que Binance entrega al solicitar el historial de la cuenta y produce el
resultado tributario por ejercicio en pesos chilenos, con el detalle transaccional completo y
reproducible.

Nació de un caso real: reconstruir 87.282 registros de una operativa de 27 meses que incluía
spot, conversiones, P2P, futuros perpetuos, préstamos con garantía y bots de trading. No
encontré ninguna herramienta que hiciera esto para Chile, así que la escribí. La publico por si
le sirve a alguien más.

**Esto es una calculadora, no asesoría tributaria.** Los criterios que aplica están documentados
en [docs/methodology.md](docs/methodology.md) y varios de ellos no tienen pronunciamiento
expreso del SII. Valídalos con un contador antes de declarar.

## Qué hace

- Costeo FIFO por moneda, con las monedas estables excluidas del inventario y tratadas como caja
  en dólares
- Conversión a pesos con el Dólar Observado del SII de la fecha de cada operación
- Permutas cripto-cripto tratadas como enajenación a valor de mercado
- Resultado diario neto de futuros perpetuos USD-M (PnL realizado, comisiones, funding, fondo de
  seguro y rebates)
- Préstamos flexibles: interés implícito prorrateado, pagos con colateral y liquidaciones
  forzadas tratadas como enajenación del colateral
- Ingresos gratuitos (airdrops, staking, distribuciones) a valor de mercado en la recepción
- Reconstrucción de precios intradía desde las propias operaciones contra monedas estables,
  sin depender de APIs externas de precios

## Instalación

```bash
git clone https://github.com/cavilesq/crypto-declaracion-sii.git
cd crypto-declaracion-sii
pip install -r requirements.txt
```

Requiere Python 3.9 o superior, pandas y numpy. No necesita conexión a internet: la tabla del
Dólar Observado va embebida.

## Uso

1. En Binance, ve a Wallet, Historial de transacciones, y exporta el historial completo del
   período. Si usaste Convert, préstamos flexibles o futuros, exporta también esos historiales
   dedicados.

2. Deja todos los CSV en una carpeta y ejecuta:

```bash
python -m binance_fifo_cl.engine -i ruta/a/tus/csv -o resultados
```

Los archivos se detectan por nombre parcial, así que sirven tanto los exportados en español como
en inglés. Los que reconoce:

| Archivo | Palabra clave en el nombre | Obligatorio |
|---|---|---|
| Historial de transacciones (maestro) | `transacciones` o `transaction` | Sí |
| Historial de órdenes Convert | `convert` | Sí |
| Historial de préstamos | `prestamos`, `loan-history` o `borrow` | Sí |
| Historial de pagos de préstamo | `pagos` o `repay` | Sí |
| Historial de liquidación | `liquidacion` o `liquidation` | No |

## Salida

En la carpeta de resultados:

- `results.csv`: una fila por evento con resultado tributario, con fecha, tipo, moneda, cantidad,
  resultado en USD y en CLP, y una nota que explica el origen del evento
- `final_inventory.csv`: inventario residual por moneda con su costo FIFO

Y por consola, el cuadro de resultado por tipo y ejercicio, el total por año, el interés
implícito de los préstamos y las advertencias de sobreconsumo de inventario.

## Verificar que el cálculo está bien

Tres controles que conviene correr siempre. El primero es el más importante:

**Regla de oro.** La suma algebraica de todos los movimientos del historial maestro debe cerrar
en cero para cada moneda al final del período, si cerraste todas las posiciones. Si no cierra,
falta un archivo o el export está incompleto.

```python
import pandas as pd
m = pd.read_csv('tu_historial_maestro.csv', encoding='utf-8-sig')
m.columns = ['user','time','account','op','coin','change','remark']
m['change'] = pd.to_numeric(m['change'], errors='coerce')
print(m.groupby('coin')['change'].sum().round(8))
```

**Conciliación de préstamos.** El total prestado debe igualar el total cancelado menos el
interés implícito. El motor lo imprime al final de la corrida.

**Razonabilidad económica.** Suma lo que ingresaste a la plataforma, resta lo que sacaste, y
compara contra el resultado calculado. Si la cuenta cerró en cero, ambas magnitudes deberían
quedar cerca. Diferencias del orden del 3% son normales por las distintas bases de valorización.

## Inventario residual

Es normal que quede inventario residual aunque el historial maestro cierre en cero, sobre todo
si usaste préstamos con garantía. El motor estima las unidades de colateral consumidas al precio
de mercado del momento, mientras que la plataforma las consume a su precio de ejecución interno.
Esa diferencia deja unidades huérfanas.

Si tu conciliación de préstamos cierra al centésimo, el ingreso por cancelación de deuda ya está
íntegramente reconocido y esas unidades salieron sin generar ingreso adicional. En ese caso el
tratamiento razonable es reconocer su costo FIFO íntegro como pérdida, con ingreso cero. Está
explicado en [docs/methodology.md](docs/methodology.md).

## Limitaciones conocidas

- La tabla del Dólar Observado cubre 2025 y 2026. Para otros años hay que extender
  `dolar_sii.py` con los valores publicados por el SII.
- Los precios intradía se reconstruyen desde tus propias operaciones. Si operaste una moneda
  solo contra otra moneda no estable, el precio se resuelve por el ancla más cercana en el
  tiempo, lo que introduce error.
- Los futuros se calculan por resultado diario neto, no posición por posición.
- No cubre margen aislado, opciones ni productos duales.
- Asume que las monedas estables valen exactamente un dólar.

## Contribuir

Los aportes son bienvenidos, en especial: tablas del Dólar Observado de otros años, soporte para
otros exchanges, y casos de prueba con datos sintéticos. Ver [CONTRIBUTING.md](CONTRIBUTING.md).

Si encuentras un error de cálculo, abre un issue con el detalle del evento y el resultado
esperado. No subas tus CSV: contienen tu identificador de cuenta y tu historial completo.

## Licencia

MIT. Ver [LICENSE](LICENSE).
