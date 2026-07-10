# Oasis_bot - Automatización del Negocio de Arriendo de Piezas

Oasis_bot es la solución tecnológica diseñada para formalizar, automatizar y potenciar la gestión de un negocio familiar de arriendo de habitaciones en Chile. El sistema maneja dos modalidades de arriendo:
1. **Arriendo diario** (alojamiento turístico similar a Airbnb/Booking).
2. **Arriendo mensual** (piezas amobladas para residentes a mediano y largo plazo).

---

## 🚀 Arquitectura del Proyecto

El sistema se rige bajo el principio de **costo operativo mensual mínimo (~$0 USD)** y **fuente única de verdad**, combinando servicios en la nube con herramientas de Google Workspace y base de datos de alto rendimiento.

```
                      ┌───────────────────────────────┐
                      │  GOOGLE SHEETS (info estática) │
                      │  Piezas · Políticas · FAQ ·    │
                      │  Reservas · Escalamientos      │
                      └──────────────┬────────────────┘
                                     │  lectura/escritura (API + service account)
                                     │
  ┌───────────────┐   iCal   ┌───────┴────────┐   iCal   ┌───────────────┐
  │    AIRBNB     │◄────────►│ GOOGLE CALENDAR│◄────────►│  BOOKING.COM  │
  │ (1 anuncio    │  bidire-  │ (1 calendario  │  bidire- │ (1 propiedad, │
  │  por pieza)   │  ccional  │  por pieza)    │  ccional │  N unidades)  │
  └───────────────┘          └───────┬────────┘          └───────────────┘
                                     │  freebusy / events
                                     │
                            ┌────────┴─────────┐
                            │  AGENTE (FastAPI │
                            │  en Cloud Run)   │◄────► [CLOUDFIRESTORE] (Historial)
                            │  LLM + Tools     │
                            └────────┬─────────┘
                                     │  webhook
                            ┌────────┴─────────┐
                            │ WhatsApp Cloud    │◄── interesados desde Marketplace,
                            │ API (Meta)        │    Yapo, CompartoDepto, Instagram
                            └───────────────────┘
```

### Componentes Técnicos Clave:
*   **Backend:** Python 3.12 + FastAPI desplegado serverless en **Google Cloud Run** con `min-instances=0` para asegurar costo cero en inactividad.
*   **Base de Datos Operativa:** **Google Sheets** (para la gestión y control manual de tarifas, FAQ, políticas y confirmación de reservas).
*   **Base de Datos de Sesiones (Historial de Chat):** **Cloud Firestore** (para guardar las últimas 20 interacciones de cada cliente y alimentar el contexto del LLM con mínima latencia).
*   **Gestión de Disponibilidad:** **Google Calendar** (un calendario por pieza integrado bidireccionalmente vía iCal con Airbnb y Booking.com).
*   **Motor de Inteligencia Artificial (LLM):** Arquitectura agnóstica configurable mediante variables de entorno (`LLM_PROVIDER`) que soporta:
    *   **Claude Sonnet 5** (mayor precisión lógica).
    *   **Claude Haiku 4.5** (rapidez y bajo costo mediante Prompt Caching).
    *   **DeepSeek-V3** (máximo ahorro económico).
*   **Canal de Clientes:** **WhatsApp Cloud API** de Meta.

---

## 🛠️ Roadmap de Implementación

1.  **Fase 0: Cimientos y Google Workspace:**
    *   Estructura de la planilla controladora en Google Sheets.
    *   Creación de calendarios por pieza en Google Calendar.
    *   Creación del proyecto en Google Cloud y configuración de credenciales de Service Account.
2.  **Fase 1: Webhook e Infraestructura del Servidor:**
    *   Desarrollo de los endpoints del webhook de WhatsApp.
    *   Configuración de Secret Manager en GCP.
    *   Despliegue inicial en Cloud Run.
3.  **Fase 2: Integración de Tools y Pruebas A/B (Copiloto):**
    *   Conexión de la lógica de disponibilidad en Calendar y escritura de reservas en Sheets.
    *   Integración del servicio de LLM agnóstico con Prompt Caching y reglas duras de seguridad.
    *   Pruebas A/B enviando las respuestas generadas por **Sonnet 5**, **Haiku 4.5** y **DeepSeek-V3** al WhatsApp del administrador para evaluar costos y precisión.
4.  **Fase 3: Modo Autónomo Supervisado y Lanzamiento:**
    *   Activación del bot en vivo en WhatsApp.
    *   Monitoreo diario de la telemetría en la hoja de métricas y de los escalamientos a humanos.

---

## 📄 Documentación del Proyecto

*   **Diseño técnico:** Arquitectura, modelo de datos, tools del agente y plan de pruebas en [desarrollo_tecnico.md](file:///c:/Users/gcordero/Documents/Github/Oasis_bot/Docs/desarrollo_tecnico.md).
*   **Contexto de negocio:** Detalle del negocio, flujos operativos y guías de formalización tributaria en [negocio_arriendo_piezas.md](file:///c:/Users/gcordero/Documents/Github/Oasis_bot/Docs/negocio_arriendo_piezas.md).
*   **Plan de Implementación Técnica:** Roadmap detallado y especificación de archivos modificados en [implementation_plan.md](file:///C:/Users/gcordero/.gemini/antigravity/brain/1fcfcc9e-5a2f-4b53-b289-a077d5e12ff7/implementation_plan.md).