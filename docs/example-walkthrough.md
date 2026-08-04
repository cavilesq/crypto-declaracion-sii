# Paso a paso del algoritmo

Este documento sigue el motor sobre un caso real de 27 meses de operación, para que se entienda
qué hace en cada etapa y por qué. Se muestran volúmenes y estructura, no montos.

Perfil del caso: 25 archivos de exportación, 87.282 registros en el historial maestro, operativa
entre febrero de 2025 y mayo de 2026 con spot, conversiones, P2P contra pesos, futuros perpetuos
USD-M, préstamos flexibles con garantía, productos de rendimiento y bots de trading. La cuenta
cerró en cero.

## Etapa 0: qué entra

| Archivo | Registros | Para qué se usa |
|---|---:|---|
| Historial de transacciones (maestro) | 87.282 | Fuente primaria. Todos los movimientos de todas las cuentas |
| Historial de Convert | 793 | Precios efectivos de conversión y anclas de precio |
| Historiales Spot dedicados | 1.081 | Respaldo del maestro |
| Historial C2C/P2P | 189 | Precio efectivo en pesos de cada orden |
| Futuros dedicados | 35.884 | Respaldo del PnL de futuros |
| Bots de trading | 74.132 | Respaldo. Sus resultados ya vienen en el PnL del maestro |
| Préstamos dedicados | 1.346 | Préstamos, pagos, liquidación, ajustes de LTV |

El motor lee cinco de ellos. Los demás sirven como respaldo verificable ante un tercero.

## Etapa 1: normalizar el maestro

Se carga el historial maestro, se renombran las columnas a nombres estables (`user`, `time`,
`account`, `op`, `coin`, `change`, `remark`), se convierte la fecha a timestamp y el monto a
numérico, y se ordena cronológicamente.

**Primer control, antes de calcular nada.** Se suman todos los `change` agrupados por moneda. Si
la cuenta cerró en cero, cada moneda debe sumar cero. Si alguna no cierra, falta un archivo o la
exportación está incompleta, y no tiene sentido seguir.

En el caso: las 40 y tantas monedas cerraron en cero. Fuente validada.

## Etapa 2: construir la tabla de precios

El motor no consulta APIs de precios. Construye la tabla desde las propias operaciones del
usuario.

Recorre las operaciones spot del maestro agrupadas por timestamp. Cuando en un mismo instante hay
un `Transaction Buy` de una moneda y un `Transaction Spend` de una moneda estable, eso define un
precio: unidades estables entregadas dividido por unidades de moneda recibidas. Lo mismo con
`Transaction Sold` y `Transaction Revenue` en el sentido inverso.

Luego hace lo mismo con el archivo de Convert, que trae los montos como texto con la unidad
incluida (`0.05 BTC`), separando cantidad y símbolo.

Resultado: un diccionario `moneda -> [(timestamp, precio_en_dolares)]`, ordenado por tiempo.

Para consultar el precio de una moneda en un instante cualquiera, busca el ancla más cercana en
el tiempo para esa moneda. No interpola: usa el valor observado más próximo.

Por qué así y no con una API: los precios quedan atados a los que el propio contribuyente
observó al operar, el cálculo es reproducible años después sin depender de un servicio externo, y
no hay discrepancia entre el precio usado y el precio al que efectivamente se transó.

## Etapa 3: clasificar cada movimiento en un evento

El motor recorre el maestro y traduce cada operación de Binance a uno de siete tipos de evento
internos:

| Evento | Qué significa | Efecto en el inventario |
|---|---|---|
| `BUY` | Entra una moneda con costo | Crea un lote |
| `SELL` | Sale una moneda contra valor | Consume lotes, genera resultado |
| `DEPOSIT` | Entra en especie desde fuera | Crea lote a valor de mercado |
| `WITHDRAW_COST` | Sale hacia una billetera propia | Consume lotes sin generar resultado |
| `INCOME` | Renta gratuita | Crea lote a valor de mercado y reconoce ingreso |
| `FEE_COIN` | Comisión pagada en criptoactivos | Consume lotes, reconoce gasto |
| `PNL_USD` / `EXPENSE_USD` | Resultado o gasto en dólares | No toca inventario |

La traducción no es mecánica. Algunos ejemplos de decisiones que se toman aquí:

**Conversiones.** Una conversión de A a B genera dos eventos simultáneos: `SELL` de A por su
valor de mercado y `BUY` de B por ese mismo valor. Es una permuta, no un movimiento neutro.

**Movimientos internos.** Las suscripciones y rescates de productos de rendimiento, y las
transferencias de colateral, no generan eventos: no hay disposición. Pero sí participan en el
control de saldos de la etapa 1.

**Monedas estables.** No entran al inventario. Se tratan como caja en dólares. Si entraran, cada
movimiento generaría una diferencia de cambio ficticia contra sí misma.

**P2P.** Una compra P2P de moneda estable contra pesos no es una adquisición de inventario: es
un aporte de capital a la operativa. El resultado tributario aparece después, cuando esa moneda
estable se usa para comprar un criptoactivo que luego se enajena.

## Etapa 4: préstamos con garantía

Esta es la parte con más criterio involucrado.

**Interés.** El historial de pagos no separa capital de interés. El motor calcula el interés
total como la diferencia entre lo cancelado y lo prestado, y lo prorratea sobre cada cancelación
en proporción a su monto.

**Segundo control.** El total prestado debe igualar el total cancelado menos el interés. En el
caso, la conciliación cerró al centésimo sobre 375 préstamos y 174 pagos. Eso confirma que el
ciclo completo está capturado.

**Pagos en efectivo.** El pago sale de la caja en dólares. No hay disposición de criptoactivos.

**Pagos con colateral.** Aquí sí hay disposición: la plataforma liquida colateral para cancelar
deuda. El motor lo trata como `SELL` del colateral, siendo el valor de enajenación la deuda
cancelada, y estima las unidades consumidas dividiendo esa deuda por el precio de mercado del
momento.

**Liquidación forzada.** Mismo tratamiento, leyendo las filas con estado `LIQUIDATED` del archivo
dedicado. La comisión de seguro se reconoce como gasto.

**Tercer control.** Las unidades y deudas de la liquidación deben coincidir exactamente entre el
archivo dedicado y lo que el motor procesó. En el caso, coincidencia exacta sobre las dos
liquidaciones registradas.

## Etapa 5: futuros

Se filtran las operaciones de la cuenta de futuros por seis tipos: PnL realizado, comisiones,
funding, fondo de seguro, rebates de referidos y devoluciones de comisión de estrategias.

Las comisiones denominadas en monedas no estables se valorizan a mercado.

Se agrupa por día y se genera un `PNL_USD` por jornada con el neto. No se calcula posición por
posición: el resultado diario neto es la unidad de medida.

En el caso, 51.866 registros de comisión se colapsaron en unas 150 jornadas con resultado. Ese
volumen viene de los bots, que operan miles de veces al día, y explica por qué las comisiones
terminan siendo una partida relevante y no un detalle.

## Etapa 6: recorrer los eventos y aplicar FIFO

Los eventos se ordenan cronológicamente y se procesan uno por uno. El inventario es un
diccionario `moneda -> cola de lotes`, donde cada lote guarda cantidad, costo unitario en dólares
y fecha de adquisición.

En un `BUY`, `DEPOSIT` o `INCOME` se agrega un lote al final de la cola.

En un `SELL`, `WITHDRAW_COST` o `FEE_COIN` se consume desde el frente de la cola hasta cubrir la
cantidad. Por cada lote consumido se acumula costo en dólares y costo en pesos, este último
convertido al Dólar Observado de la fecha en que ese lote fue adquirido, no de la fecha de venta.
Ese detalle importa: el costo se arrastra al tipo de cambio histórico.

El resultado del evento es el valor de enajenación menos el costo acumulado, y se registra tanto
en dólares como en pesos.

Si la cola se agota antes de cubrir la cantidad, se emite una advertencia de sobreconsumo y se
crea un lote negativo. Estas advertencias hay que revisarlas: suelen indicar que falta un evento
de adquisición.

## Etapa 7: qué queda al final

Dos salidas. El detalle transaccional, con una fila por evento con resultado, y el inventario
residual con su costo FIFO.

En el caso, 1.977 filas de resultado y cuatro monedas con inventario residual.

**El inventario residual merece explicación.** El maestro cerró en cero para todas las monedas,
así que físicamente no queda nada. Pero el motor arrastró unidades sin consumir. La causa está en
la etapa 4: el motor estima las unidades de colateral consumidas al precio de mercado, mientras
que la plataforma las consume a su precio de ejecución interno, que incluye spread. La plataforma
consume más unidades de las que el modelo calcula.

Como la conciliación de préstamos cerró al centésimo, el ingreso por cancelación de deuda ya está
íntegramente reconocido: esas unidades salieron de la cuenta sin generar ingreso adicional. El
tratamiento que corresponde es reconocer su costo FIFO íntegro como pérdida, con ingreso cero.

**Sobre la imputación por ejercicio de ese ajuste.** Se puede prorratear según las unidades de
colateral consumidas por año, o instrumentar el motor para registrar la evolución del inventario
evento a evento y compararla contra el saldo real del ledger. La fecha en que se abre la brecha
indica el ejercicio. En el caso, ese análisis mostró que tres de las cuatro monedas formaron su
residuo íntegramente en el primer ejercicio.

**Lo que no se pudo hacer.** Reconstruir las unidades exactas consumidas en cada pago individual
no es viable con estas exportaciones: el colateral consumido se liquida dentro de la cuenta de
préstamo y nunca transita por el historial de spot, y las devoluciones vuelven mezcladas con los
rescates de productos de rendimiento. El total agregado sí es exacto, porque el inventario
residual es su medida directa.

## Etapa 8: el informe

El generador de informes toma las dos salidas y produce el PDF: resultado por tipo y ejercicio,
enajenaciones por moneda, composición bruta, inventario residual, controles de integridad,
metodología y criterios sin pronunciamiento expreso.

Ese PDF es lo que va al contador. El detalle transaccional y los archivos de origen son lo que va
al respaldo, para que cualquier tercero pueda reconstruir el cálculo.

## Cuarto control: razonabilidad económica

Fuera del motor, conviene sumar todo lo que ingresó a la plataforma (compras P2P, compras con
tarjeta, depósitos) y restar todo lo que salió (ventas P2P, retiros). Si la cuenta cerró en cero,
ese neto debería aproximarse al resultado calculado.

En el caso la diferencia fue de 2,9%, explicable porque los flujos en pesos se miden al precio
efectivo pactado en cada orden, mientras que el resultado tributario valoriza cada evento al
Dólar Observado de su fecha, y porque el momento de reconocimiento del resultado no coincide con
el momento del flujo.

Dos magnitudes calculadas por caminos independientes que convergen. Ese es el control final.
