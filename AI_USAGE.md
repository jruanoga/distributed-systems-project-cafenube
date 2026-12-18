# Uso de herramientas de IA

## Apoyo utilizado
Claude (Anthropic) me ayudó a generar el código del prototipo (API, libreta en Redis,
baristas, generador de ráfagas, demos y pruebas) y un borrador de la documentación. Una
primera versión resultó demasiado grande para lo que pide el escenario; la reduje a lo
esencial para poder explicar cada parte.

## Verificación propia
- [x] Ejecuté `make test` en mi computadora.
- [x] Corrí las demos y los números de `decisions/0001` son míos.
- [x] Probé con make-demo-recorrido un pedido nuevo, uno repetido y un conflicto.

## Decisiones que asumo
¿Por qué el cliente inventa el pedido_id?
Si lo generará el servidor y la respuesta se perdiera, el cliente no sabría su numero y al reintentar pedir se tomaría como un pedido nuevo.

¿Por qué se contesta 202 antes de preparar?
Preparar tarda segundos. Si la API esperara a que el café estuviera listo, el cliente haría timeout y reintentaría más, justo en el pico.

Elegí distribuido porqué el proceso único olvido 100 pedidos al reiniciar, y el distribuido no perdió ninguno en las pruebas hechas.
