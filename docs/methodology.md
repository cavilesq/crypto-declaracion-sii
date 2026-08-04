# Metodología

Este documento explica qué hace el motor con cada tipo de operación y en qué se apoya. Está
escrito pensando en que un contador pueda revisarlo y decidir si acepta los criterios.

Las referencias normativas corresponden a Chile y fueron verificadas contra fuentes oficiales.
Donde no existe pronunciamiento del Servicio de Impuestos Internos se dice explícitamente.

## 1. Conversión a pesos chilenos

Cada operación se convierte al Dólar Observado publicado por el SII para la fecha específica de
la operación. Los días sin publicación (fines de semana y feriados) se resuelven aplicando el
último valor publicado.

Ese arrastre está acotado a diez días corridos. Un hueco mayor no es un feriado: significa que la
tabla no cubre esa fecha, y en ese caso el motor se detiene con un error en lugar de convertir a
un tipo de cambio que no corresponde al período.

Se asume paridad de uno a uno entre las monedas estables y el dólar.

**Estado:** no se ha identificado pronunciamiento del SII que fije el tipo de cambio aplicable a
operaciones en criptoactivos ni sobre la paridad de las monedas estables. El criterio es
razonable y verificable, pero no tiene respaldo normativo expreso.

## 2. Costeo FIFO

Cada adquisición crea un lote con cantidad, costo unitario en dólares y fecha. Cada enajenación
consume lotes en orden de antigüedad. El resultado es el valor de enajenación menos el costo de
los lotes consumidos.

Las monedas estables se excluyen del inventario FIFO y se tratan como caja en dólares. Si se
incluyeran, cada movimiento de moneda estable generaría un resultado ficticio por diferencia de
cambio contra sí misma.

**Base:** artículo 30 de la Ley sobre Impuesto a la Renta. El Oficio SII N° 979 de 2022 confirma
que para quien determina renta efectiva con contabilidad completa aplica FIFO, o costo promedio
ponderado cuando no es posible identificar la unidad enajenada.

## 3. Permutas entre criptoactivos

Una conversión de una moneda a otra se trata como dos operaciones simultáneas: enajenación de la
moneda entregada a valor de mercado y adquisición de la moneda recibida por ese mismo valor.

**Base:** Oficios SII N° 963 de 2018 y N° 979 de 2022.

## 4. Reconstrucción de precios

El motor no consulta APIs externas de precios. Construye una tabla de precios desde las propias
operaciones del usuario contra monedas estables, y para cada evento sin precio directo usa el
ancla más cercana en el tiempo para esa moneda.

Ventajas: no depende de servicios externos, es reproducible años después, y usa los precios a
los que efectivamente operó el contribuyente.

Limitación: si una moneda se operó solo contra otra moneda no estable, el precio se resuelve por
proximidad temporal y puede tener error. Los eventos afectados quedan identificables en la
columna de notas del archivo de resultados.

## 5. Ingresos gratuitos

Airdrops, intereses de productos de rendimiento, distribuciones y equivalentes ingresan al
inventario a valor de mercado del momento de la recepción, reconociendo ingreso por ese monto.

**Base:** Oficio SII N° 2208 de 2022 para rendimientos de staking. Cuando la operación no implica
enajenación, la renta se clasifica en el artículo 20 número 2 de la Ley sobre Impuesto a la
Renta.

## 6. Movimientos internos

Las suscripciones y rescates de productos de rendimiento, y las transferencias de colateral hacia
y desde la cuenta de préstamos, son movimientos internos: no generan resultado y no se tratan
como enajenación. Sí deben incluirse en el cálculo de saldos para que la verificación de
integridad cierre.

## 7. Futuros perpetuos

Se calcula el resultado neto diario de la cuenta de futuros, sumando el PnL realizado, las
comisiones, el funding, el fondo de seguro y los rebates, y se convierte a pesos al Dólar
Observado de cada día.

Las comisiones denominadas en monedas no estables se valorizan a mercado.

**Estado:** el tratamiento tributario de estos contratos admite discusión. Pueden considerarse
bajo el régimen general del artículo 20 número 5 de la LIR o bajo la Ley N° 20.544 sobre
instrumentos derivados. El Oficio SII N° 767 de 2023 asimila los contratos por diferencia a los
forwards del artículo 2 de esa ley, lo que sugiere que el régimen de derivados podría ser
aplicable. Si se opta por la Ley 20.544, la no presentación oportuna de las declaraciones juradas
1820 y 1829 impide deducir las pérdidas del derivado. Esta es una decisión que corresponde al
contador.

**Alcance.** El cálculo toma la cuenta USD-M Futures completa tal como viene en el ledger, sin
distinguir el modo de margen: las posiciones con margen aislado y con margen cruzado se agregan
por igual al resultado diario. Esa agregación no omite ningún movimiento del período, pero
tampoco permite atribuir resultado a una posición individual.

Coin-M Futures, es decir los contratos con margen denominado en criptoactivo, queda fuera del
alcance: el motor lee únicamente los movimientos de la cuenta USD-M Futures.

## 8. Préstamos con garantía en criptoactivos

**Interés.** El historial de pagos no separa capital de interés. El motor calcula el interés
total como la diferencia entre lo cancelado y lo prestado, y lo prorratea sobre cada cancelación
según su monto.

**Pagos con colateral.** Cuando la deuda se paga consumiendo el colateral, se trata como
enajenación de las unidades de colateral consumidas, siendo el valor de enajenación la deuda
cancelada. Las unidades se estiman dividiendo la deuda cancelada por el precio de mercado del
momento.

**Liquidación forzada.** Mismo tratamiento: enajenación del colateral liquidado, con la deuda
cancelada como valor de enajenación. La comisión de seguro se reconoce como gasto.

**Estado:** no se ha identificado pronunciamiento del SII sobre el tratamiento de préstamos con
garantía en criptoactivos ni sobre si la liquidación forzada del colateral constituye
enajenación. El criterio se sostiene por analogía con el Oficio N° 979 de 2022, que trata la
permuta como enajenación: en ambos casos hay una disposición de criptoactivos a cambio de un
valor económico.

## 9. Inventario residual y su tratamiento

Al cierre puede quedar inventario residual con costo asignado, aunque el historial maestro cierre
en cero para todas las monedas.

El origen está en los pagos con colateral: el motor estima las unidades consumidas al precio de
mercado del momento, mientras que la plataforma las consume a su precio de ejecución interno, que
incluye un spread. La plataforma consume más unidades de las que el modelo estima.

Si la conciliación del préstamo cierra exactamente, el ingreso por cancelación de deuda ya está
íntegramente reconocido en el cálculo, y esas unidades residuales salieron de la cuenta sin
generar ingreso adicional. En ese caso corresponde reconocer su costo FIFO íntegro como pérdida,
con ingreso cero.

Para imputarlo por ejercicio hay dos alternativas. La primera es prorratear según las unidades de
colateral consumidas de cada moneda en cada año. La segunda, más precisa, es instrumentar el
motor para registrar la evolución del inventario evento a evento y comparar contra el saldo real
del ledger: la fecha en que se abre la brecha indica el ejercicio al que corresponde el residuo.

**Nota sobre la reconstrucción pago por pago.** Intentar determinar las unidades exactas
consumidas en cada pago individual no es viable con las exportaciones actuales de Binance,
porque el colateral consumido se liquida dentro de la cuenta de préstamo y nunca transita por el
historial de spot. Las devoluciones de colateral, además, vuelven mezcladas con los rescates de
productos de rendimiento. El total agregado sí es determinable con exactitud, porque el
inventario residual es su medida directa.

## 10. Corrección monetaria

No se aplica. El régimen Pro Pyme General del artículo 14 letra D número 3 de la LIR está
liberado de corrección monetaria. Si el contribuyente tributa bajo el régimen general del
artículo 14 letra A, corresponde aplicarla y este motor no la calcula.

## 11. Verificación de integridad

Tres controles independientes que conviene correr siempre.

**Saldo cero por moneda.** La suma algebraica de todos los movimientos del historial maestro debe
cerrar en cero para cada moneda al final del período, si todas las posiciones se cerraron. Si no
cierra, falta un archivo o el export está incompleto. Este control es el más importante porque
valida la fuente antes de validar el cálculo.

**Conciliación de préstamos.** El total prestado debe igualar el total cancelado menos el interés
implícito. El motor lo imprime al final de cada corrida.

**Razonabilidad económica.** El valor neto ingresado a la plataforma menos el retirado debería
aproximarse al resultado calculado, si la cuenta cerró en cero. Diferencias del orden del 3% son
esperables por las distintas bases de valorización: los flujos en pesos se miden al precio
efectivo pactado, mientras que el resultado tributario valoriza cada evento al Dólar Observado de
su fecha.

## 12. Lo que este motor no resuelve

La atribución tributaria. Si la cuenta está a nombre de una persona natural pero se opera por
cuenta de una sociedad, la radicación de los resultados en esa sociedad depende del instrumento
jurídico que documente el encargo, no del cálculo. No se ha identificado pronunciamiento del SII
ni jurisprudencia sobre ese supuesto específico.

El motor calcula. Quién declara el resultado es una pregunta legal.
