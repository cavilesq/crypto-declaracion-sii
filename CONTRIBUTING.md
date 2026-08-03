# Contribuir

## Antes de abrir un issue o un pull request

**No subas tus exportaciones de Binance.** Contienen tu identificador de cuenta y el historial
completo de tus operaciones. Si necesitas ilustrar un problema, construye un CSV sintetico con
la estructura minima que lo reproduzca.

## Aportes especialmente utiles

1. **Tablas del Dolar Observado de otros anios.** El archivo `src/binance_fifo_cl/dolar_sii.py`
   solo cubre 2025 y 2026. Los valores se obtienen de sii.cl en la seccion de valores y fechas.
   Mantener el formato de diccionario anidado por mes y dia.

2. **Casos de prueba.** Tests con datos sinteticos que cubran escenarios especificos: permutas
   encadenadas, prestamos con multiples colaterales, liquidaciones parciales.

3. **Otros exchanges.** La logica FIFO y de conversion a pesos es reutilizable. Lo especifico de
   Binance esta en la carga de archivos y en el mapeo de nombres de operacion.

4. **Correcciones de calculo.** Si encuentras un evento mal tratado, describe el tipo de
   operacion, que hace el motor hoy y que deberia hacer, con el fundamento.

## Criterios metodologicos

Los criterios tributarios estan documentados en `docs/methodology.md`. Si propones cambiar uno,
argumenta con la norma o el pronunciamiento que lo sustenta. Varios criterios actuales no tienen
pronunciamiento expreso del SII y estan marcados como tales: mejorarlos con fundamento es
bienvenido.

## Estilo

Python siguiendo PEP 8, nombres en ingles, comentarios solo donde la logica no sea evidente.
