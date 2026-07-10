# TABLERO KANBAN — OASIS BOT

**Marco de trabajo:** Scrumban (flujo continuo, sin sprints con fecha)
**Roadmap de referencia:** [desarrollo_tecnico.md](desarrollo_tecnico.md) (técnico, v1.2) y [negocio_arriendo_piezas.md](negocio_arriendo_piezas.md) (negocio)
**Última actualización:** 09-Jul-2026

---

## 📍 ESTADO ACTUAL

- **Fase activa:** Fase 0 — Formalización (PO, en paralelo, no consume WIP) + arranque técnico en dos colas paralelas
- **En curso (WIP):** F1.1 (Cola A, dev-oasis, código a-g listo, subtarea h pendiente) + F2.1 (Cola B, PO) — 2/2, WIP lleno
- **Próximo en cola:** ninguna tarjeta nueva por ahora (WIP lleno); al liberar cupo, siguiente de Cola A es **F1.2** (depende de F1.1 cerrada) — pero F1.1 no puede cerrarse hasta validación en vivo (h)
- **Bloqueos:** 🔴 F1.1 — subtarea h (validación en vivo contra cuenta Google real) bloqueada por F1.0 (kit de arranque del PO), aún en Backlog
- **Avance general:** 0/29 historias completadas (0%)

---

## ⚙️ MARCO DE TRABAJO

### Roles

| Rol | Quién |
| --- | --- |
| Product Owner | Gerson Cordero |
| Scrum Master | Agente `scrum-master` (Claude) |
| Equipo de desarrollo | Gerson + agente `dev-oasis` (Claude) |

### Reglas del flujo

- **Límite WIP:** máximo **2** tarjetas "En curso" simultáneas.
- **Dos colas paralelas:** el backlog técnico se organiza en **Cola A** (Datos y agente — Google/LLM) y **Cola B** (Canal y plataforma — Meta/Cloud Run/publicaciones). Se toma como máximo **una tarjeta activa por cola** (respeta el WIP global de 2); al cerrar una tarjeta se toma la siguiente de la misma cola. Fase 0 queda fuera de las colas (PO, no consume WIP).
  - **Orden Cola A:** F1.1 → F1.2 → F1.3 → F2.4 → F2.5 → F2.6 → F2.8 → F2.9 → F2.10 → F4.1 → F4.2 → F4.5
  - **Orden Cola B:** F2.1 → F2.2 → F2.3 → F1.4 → F1.6 → F2.7 → F1.5 → F3.2 → F3.1 → F4.3 → F4.4 → F4.6
  - **Convergencia entre colas:** F2.8 requiere F2.6 (A) **y** F2.7 (B) — única dependencia cruzada dura. F2.7 depende de F2.5 (A); F1.4 depende de F1.2 (A), que por calendario ya estará cerrada.
- **Pull, no push:** al cerrar una tarjeta se toma la siguiente de su cola según dependencias.
- **Cadencia de revisión:** al cierre de cada sesión de trabajo se registra el avance (skill `/avance`).
- **Estados de tarjeta:** ⬜ Backlog → 🔄 En curso → ✅ Hecho (también 🔴 Bloqueado, indicando el bloqueo).
- **Tablero breve:** cada tarjeta es una línea (ID + nombre + estado + cola + dependencia). El detalle de negocio/técnico vive en la sección del documento de diseño citada en la columna "Ref."; las notas y justificaciones extensas se agregan ahí, no en este archivo.

### Definición de Hecho (DoD)

Una tarjeta pasa a ✅ Hecho solo si:
1. Lo implementado corresponde a la sección referenciada en `Docs/desarrollo_tecnico.md` o `Docs/negocio_arriendo_piezas.md`, según la columna "Ref." (o la desviación quedó documentada y aceptada por el PO).
2. Si toca lógica del agente (tools, guard de seguridad, disponibilidad), hay al menos una prueba manual o automatizada que la ejercita.
3. Si toca infraestructura (Sheets, Calendar, Cloud Run, webhook), se validó en vivo — no basta con que el código compile.
4. El avance quedó registrado en la sección Registro de Avances.

---

## 🧱 FASE 0 — Formalización (PO, fuera de las colas, no consume WIP)

| ID | Historia | Estado | Dependencias | Ref. |
| --- | --- | --- | --- | --- |
| F0.1 | Inicio de actividades en el SII | ⬜ Backlog | — | negocio §2.1 |
| F0.2 | Registro en SERNATUR | ⬜ Backlog | — | negocio §2.2 |
| F0.3 | Patente municipal / Microempresa Familiar (MEF) | ⬜ Backlog | — | negocio §2.3 |
| F0.4 | Régimen tributario e IVA (requiere contador) | ⬜ Backlog | — | negocio §2.4 |

**Criterio de salida:** checklist de negocio §2.5 cerrado. Responsable: Product Owner (no ejecutable por `dev-oasis`).

## 🏗️ FASE 1 — Infraestructura Google y publicación

| ID | Historia | Estado | Cola | Dependencias | Ref. |
| --- | --- | --- | --- | --- | --- |
| F1.0 | Kit de arranque del PO — cuentas y credenciales (cuenta Google del negocio, GCP + facturación + `gcloud auth login`, autorización OAuth vía `scripts/authorize.py`, API keys LLM, cuentas Airbnb/Booking/Yapo/CompartoDepto) | ⬜ Backlog | — (PO, fuera de colas, no consume WIP) | — | técnico §3.5 |
| F1.1 | Script `setup_sheets.py`: crea BD - Arriendo de Piezas completa (hojas, encabezados, validaciones, protecciones) + `authorize.py` (flujo OAuth) | 🔄 En curso — código listo (a-g), validación en vivo (h) bloqueada por F1.0 | A | F1.0 (solo para validación en vivo) | técnico §3.2, §3.5 |
| F1.2 | Script `setup_calendars.py`: crea calendarios por pieza, ACL a la service account y escribe `id_calendario` en `Piezas` | ⬜ Backlog | A | F1.1 | técnico §3.3, §3.5 |
| F1.3 | Script `setup_gcp.sh`: habilitar APIs, service account, secretos | ⬜ Backlog | A | F1.0 | técnico §3.4, §3.5 |
| F1.4 | Publicación Airbnb (1 anuncio por pieza) + iCal (PO publica; el agente genera el pack de publicación; incluye paso manual: copiar direcciones secretas iCal) | ⬜ Backlog | B | F1.2 (Cola A, cerrada por calendario) | negocio §3.2, técnico §3.5 |
| F1.5 | Publicación Booking.com (PO publica; el agente genera el pack de publicación) | ⬜ Backlog | B | F1.4 | negocio §3.3, técnico §3.5 |
| F1.6 | Plataformas arriendo mensual (PO publica; el agente genera el pack de publicación) | ⬜ Backlog | B | — | negocio §3.4, técnico §3.5 |

## 🤖 FASE 2 — Agente de WhatsApp (Copiloto → Autónomo)

| ID | Historia | Estado | Cola | Dependencias | Ref. |
| --- | --- | --- | --- | --- | --- |
| F2.1 | Configuración WhatsApp Cloud API (Meta) | ⬜ Backlog | B | — | técnico §4.1 |
| F2.2 | Backend FastAPI en Cloud Run: webhook GET/POST + validación firma `X-Hub-Signature-256` + idempotencia (dedup por `message_id` en Firestore) | ⬜ Backlog | B | F2.1 | técnico §4.2 |
| F2.3 | Secret Manager (API keys, tokens) | ⬜ Backlog | B | F2.2 | técnico §4.2 |
| F2.4 | `google_service.py` — disponibilidad Calendar + escritura prereserva en Sheets + caché TTL ~5 min de Piezas/Politicas/FAQ | ⬜ Backlog | A | F1.3 | Componente 3, técnico §4.2 |
| F2.5 | `llm_service.py` — interfaz agnóstica Anthropic/DeepSeek + tools del agente + tope de gasto LLM diario | ⬜ Backlog | A | F2.4 | técnico §4.2, §4.3, §4.4 |
| F2.6 | Prompt caching (políticas/FAQ) | ⬜ Backlog | A | F2.5 | Componente 3 |
| F2.7 | `security_guard.py` — filtro de dirección exacta y confirmaciones automáticas | ⬜ Backlog | B | F2.5 (Cola A) | técnico §4.3 |
| F2.8 | Modo Copiloto A/B (Sonnet 5 / Haiku 4.5 / DeepSeek-V3 al WhatsApp del admin) | ⬜ Backlog | A | F2.6 (A) + F2.7 (B) — **convergencia de colas** | técnico §4.5 |
| F2.9 | Modo autónomo supervisado + reversión automática a Sonnet 5 | ⬜ Backlog | A | F2.8 | técnico §4.5 |
| F2.10 | Pruebas mínimas pre-producción + validación iCal | ⬜ Backlog | A | F2.9 | técnico §4.6 |

## 📣 FASE 3 — Difusión automática (posterior)

| ID | Historia | Estado | Cola | Dependencias | Ref. |
| --- | --- | --- | --- | --- | --- |
| F3.1 | Publicación automática Instagram/Facebook | ⬜ Backlog | B | F2.10 | técnico §5 |
| F3.2 | Métricas de ocupación (dashboard sobre `Metricas_Modelos`) | ⬜ Backlog | B | F2.9 | técnico §5 |

## 📈 FASE 4 — Crecimiento y administración: CRM + mini-ERP (no se inicia antes de cerrar F2.10)

| ID | Historia | Estado | Cola | Dependencias | Ref. |
| --- | --- | --- | --- | --- | --- |
| F4.1 | Hoja `Leads` + follow-up dentro de ventana 24 h | ⬜ Backlog | A | F2.10 | técnico §6.3 |
| F4.2 | Hoja `Clientes` + tool `ficha_cliente` + etiquetas de protección + consentimiento (Ley 21.719) | ⬜ Backlog | A | F4.1 | técnico §6.3, §6.5 |
| F4.3 | Agente administrador (persona por número autorizado) + hoja `Gastos` + reporte financiero automático | ⬜ Backlog | B | F2.10 | técnico §6.1, §6.2 |
| F4.4 | Renovaciones mensuales proactivas + control de pagos (`pagado_hasta`) | ⬜ Backlog | B | F4.3 | técnico §6.2, §6.3 |
| F4.5 | Post-estadía (encuesta + reseñas) + lista de espera | ⬜ Backlog | A | F4.2 | técnico §6.3 |
| F4.6 | Reactivación/campañas + reglas de precio + alerta de pieza fría | ⬜ Backlog | B | F4.4, F4.2 (consentimiento) | técnico §6.3, §6.4 |

---

## 📝 REGISTRO DE AVANCES

- **[09-Jul-2026]** Creación del tablero y harness de desarrollo (Product Owner).
- **[09-Jul-2026]** Documento técnico actualizado a v1.1: Fase 4 CRM + mini-ERP (§6), mejoras de robustez (§4.2), hojas Leads/Clientes/Gastos (Product Owner + dev-oasis).
- **[09-Jul-2026]** Backlog reestructurado en dos colas paralelas A/B con una tarjeta activa por cola, aprobado por el PO (Scrum Master).
- **[09-Jul-2026]** Alta de tarjetas F4.1–F4.6 (Fase 4); avance general pasa a 0/29 historias (Scrum Master).
- **[09-Jul-2026]** F1.1 — subtareas a-g completadas: esquema declarativo de hojas, creación de hojas/encabezados, validaciones de datos, protección de encabezados, siembra de valores por defecto, permiso Editor a service account, `authorize.py`/`oauth_negocio.py` (flujo OAuth) (dev-oasis).
- **[09-Jul-2026]** F1.1 — 20/20 pruebas automatizadas pasaron (`pytest tests/ -q`, mocks de Google API, sin red real); 4 módulos compilan sin errores (`py_compile`) (dev-oasis).
- **[09-Jul-2026]** F1.1 — nota de implementación añadida a técnico §3.5 (scopes OAuth y semántica de protección de encabezados) (dev-oasis).
- **[09-Jul-2026]** F1.1 permanece 🔄 En curso: subtarea h (validación en vivo) sigue bloqueada por F1.0, pendiente del Product Owner (Scrum Master).
