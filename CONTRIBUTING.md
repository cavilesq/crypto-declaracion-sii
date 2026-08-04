# Contribuir

## Antes de abrir un issue o un pull request

**No subas tus exportaciones de Binance.** Contienen tu identificador de cuenta y el historial
completo de tus operaciones. Si necesitas ilustrar un problema, construye un CSV sintetico con
la estructura minima que lo reproduzca.

## Aportes especialmente utiles

1. **Lectura de la pagina del SII.** El Dolar Observado ya no depende de tablas cargadas a mano:
   `dolar_sii.py` baja el anio que haga falta desde
   `sii.cl/valores_y_fechas/dolar/dolar<ANIO>.htm`. Lo que sirve es mantener esa lectura viva:

   - Si el SII cambia el formato de la pagina, `python -m binance_fifo_cl.dolar_sii --verify 2025`
     lo detecta, porque cruza lo leido contra la tabla embebida de 2025. Un PR con el parser
     ajustado y el fixture `tests/fixtures/sii-dolar2025.html` actualizado es el aporte directo.
   - Fixtures de otros anios, guardados igual que ese, para cubrir variantes de formato antiguas.

   La tabla embebida en `dolar_sii.py` (2025 y parte de 2026) es solo el respaldo para correr sin
   conexion, y de paso el patron contra el que se valida el parser. Extenderla no es necesario
   para soportar un anio nuevo.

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
