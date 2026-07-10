---
name: planificar
description: Refina el backlog y selecciona el siguiente entregable del roadmap de desarrollo activo (Docs/TABLERO.md), sea cual sea. Usar cuando el usuario diga "qué tomamos ahora", "planifiquemos lo que sigue", "refinemos el backlog", al completar una tarjeta y necesitar la siguiente, o al cambiar de fase.
---

# Planificar el siguiente entregable

Delega al agente `scrum-master` (vía Agent tool) con este encargo:

1. Leer `Docs/TABLERO.md` y, si lo referencian, `Docs/desarrollo_tecnico.md` y/o `Docs/negocio_arriendo_piezas.md`, y verificar el estado real del WIP.
2. Proponer la(s) siguiente(s) tarjeta(s) a tomar, justificando con: prioridad de la fase activa, dependencias satisfechas (columna "Dependencias" del tablero), y si la tarjeta es de Fase 0 (responsabilidad del PO) o técnica (responsabilidad de `dev-oasis`).
3. Si la tarjeta elegida es grande, descomponerla en subtareas concretas dentro del tablero, manteniendo el esquema de IDs `F<fase>.<n>`.
4. Señalar bloqueos que impidan avanzar y quién debe resolverlos (Product Owner o Dev).

## Al recibir la respuesta del agente

- Presenta al usuario la recomendación con su justificación y pide confirmación para iniciar.
- Confirmada la tarjeta: si es técnica, ejecútala con el agente `dev-oasis`; si es de Fase 0 (formalización) o de negocio, entrégale al usuario las tareas/preguntas concretas que debe resolver como Product Owner.
