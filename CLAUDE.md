# CLAUDE.md

Esta guía orienta a Claude Code al trabajar en este repositorio.

## Información importante

- **Idioma del proyecto**: Español — todo el código, comentarios, documentación y comunicación deben ser en español.
- **Comunicación**: Responder siempre en español.

## Descripción del proyecto

**Oasis Bot** automatiza la gestión de un negocio familiar de arriendo de piezas en Chile (arriendo diario tipo Airbnb/Booking y arriendo mensual). Un agente de WhatsApp (LLM) responde consultas de disponibilidad y genera prereservas, apoyado en Google Sheets (fuente de verdad operativa) y Google Calendar (disponibilidad, sincronizado con Airbnb/Booking vía iCal). Principio rector: costo operativo mensual ≈ $0 USD.

El diseño vive en dos documentos separados dentro de `Docs/`:

- [`Docs/desarrollo_tecnico.md`](Docs/desarrollo_tecnico.md) — arquitectura, modelo de datos, tools del agente, system prompt, plan de pruebas A/B y riesgos técnicos. Léelo antes de implementar cualquier historia técnica — es la fuente de verdad técnica.
- [`Docs/negocio_arriendo_piezas.md`](Docs/negocio_arriendo_piezas.md) — formalización tributaria (SII/SERNATUR/patente), publicación en plataformas (Airbnb/Booking/Yapo/CompartoDepto), operación diaria y roadmap comercial. Es la fuente de verdad de negocio (responsabilidad del Product Owner).

## Gestión del desarrollo (harness Scrumban)

El desarrollo se gestiona con un tablero Kanban breve en [`Docs/TABLERO.md`](Docs/TABLERO.md) (una fila por historia; las notas extensas van al documento de diseño, no al tablero):

- **Agente `scrum-master`**: único que edita `Docs/TABLERO.md`. Gestiona estados de tarjeta, WIP, Definición de Hecho y registro de avances.
- **Agente `dev-oasis`**: implementa las historias técnicas del tablero para este stack (FastAPI + Google Workspace + WhatsApp Cloud API + LLM agnóstico).
- **Skills**:
  - `/planificar` — propone la siguiente tarjeta a tomar.
  - `/avance` — registra en el tablero el trabajo completado en la sesión.
  - `/estado-proyecto` — resumen ejecutivo de solo lectura del estado del roadmap.
- **Hooks**: al iniciar sesión se inyecta el estado actual del tablero; tras cada edición de `Docs/TABLERO.md` se valida que conserve su estructura mínima.

Las tarjetas de Fase 0 (formalización SII/SERNATUR/patente municipal) son responsabilidad del Product Owner, no de `dev-oasis` — no bloquean el desarrollo técnico de Fase 1/2.

## Stack técnico

- **Backend**: Python 3.12 + FastAPI, serverless en Google Cloud Run (`min-instances=0`).
- **Datos operativos**: Google Sheets (Piezas, Políticas, FAQ, Reservas, Escalamientos, Métricas). Historial de chat en Cloud Firestore.
- **Disponibilidad**: Google Calendar por pieza, sincronizado vía iCal con Airbnb y Booking.com.
- **LLM**: agnóstico vía `LLM_PROVIDER` (Claude Sonnet 5, Claude Haiku 4.5, DeepSeek-V3), con prompt caching y un `security_guard` que filtra direcciones exactas y confirmaciones automáticas antes de enviar a WhatsApp.
- **Canal**: WhatsApp Cloud API (Meta).

## Próximos pasos

Ejecuta `/estado-proyecto` para ver la fase activa y las próximas tarjetas, o `/planificar` para decidir qué tomar ahora.
