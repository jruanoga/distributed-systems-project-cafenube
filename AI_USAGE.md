# Uso de herramientas de IA

## Apoyo utilizado
Claude (Anthropic) me ayudó a generar el código del prototipo (API, libreta en Redis,
baristas, generador de ráfagas, demos y pruebas) y un borrador de la documentación. Una
primera versión resultó demasiado grande para lo que pide el escenario; la reduje a lo
esencial para poder explicar cada parte.

## Verificación propia
<!-- Completar con lo que hiciste tú. Ejemplos: -->
- [ ] Ejecuté `make test` en mi computadora.
- [ ] Corrí las demos y los números de `decisions/0001` son míos.
- [ ] Leí `libreta.py` y puedo explicar por qué revisar y anotar va en un solo paso.
- [ ] Probé con `curl` un pedido nuevo, uno repetido y un conflicto.

## Decisiones que asumo
<!-- Con tus palabras: por qué el cliente inventa el pedido_id, por qué se contesta 202
antes de preparar y por qué elegiste distribuido aunque sea más lento. -->
