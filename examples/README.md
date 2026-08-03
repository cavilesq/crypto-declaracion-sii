# Ejemplos

La carpeta `tests/fixtures` contiene CSV sinteticos minimos con la estructura que espera el
motor. Sirven como referencia del formato y para verificar que la instalacion funciona:

```bash
python -m binance_fifo_cl.engine -i tests/fixtures -o /tmp/salida
```

Esos archivos no contienen datos reales de ninguna cuenta.

## Formato esperado

**Historial de transacciones (maestro).** Siete columnas: identificador de usuario, fecha UTC,
cuenta, operacion, moneda, variacion y observacion. Es la fuente primaria: contiene todos los
movimientos de todas las cuentas.

**Historial de Convert.** Diez columnas. Las de cantidad vienen como texto con la unidad
incluida, por ejemplo `0.05 BTC`, y el motor las separa.

**Historial de prestamos.** Siete columnas: fecha, moneda prestada, monto, moneda de colateral,
monto de colateral, LTV inicial y estado.

**Historial de pagos.** Siete columnas: fecha de reembolso, moneda prestada, pago total, deuda
restante, moneda de colateral, retorno de garantia y estado.

**Historial de liquidacion.** Once columnas. Opcional: solo existe si hubo liquidaciones
forzadas. El motor lee las filas con estado LIQUIDATED.
