# Backend (`app/`) — Proyecto Oasis Bot

Código del backend real (FastAPI en Cloud Run, §4.2 de
[`Docs/desarrollo_tecnico.md`](../Docs/desarrollo_tecnico.md)). Se
distingue de `scripts/`, que solo contiene el aprovisionamiento único de
infraestructura (Sheets/Calendar/GCP) hecho con el OAuth de la cuenta del
negocio.

## Layout

| Archivo | Qué hace | Historia |
| --- | --- | --- |
| `cache.py` | `CacheTTL`: caché en memoria con expiración por tiempo, genérica (no depende de Sheets/Calendar). La usa `google_service.py` para `Piezas`/`Politicas`/`FAQ` (§4.2). | F2.4 |
| `google_service.py` | `GoogleService`: capa de acceso a Google Sheets/Calendar con la **service account** (§3.4). Implementa el acceso a datos de las tools 1-4 de §4.3 (`consultar_disponibilidad`, `info_pieza`, `obtener_politicas_y_faq`, `crear_prereserva`) y la escritura/lectura de telemetría (`registrar_metrica_modelo`/`obtener_metricas_modelos`, F2.11). No conoce nada de LLM ni de WhatsApp. | F2.4, F2.11 |
| `llm_service.py` | Interfaz agnóstica de proveedor LLM (`ProveedorLLM`: `ProveedorAnthropic`/`ProveedorDeepSeek`, seleccionable por `LLM_PROVIDER`), tools del agente (§4.3, puntos 1-5, vía `EjecutorTools` que delega en `GoogleService`), system prompt parametrizable (§4.4) y tope de gasto LLM diario (§4.2, `ContadorGastoDiario`: `ContadorGastoDiarioMemoria` para desarrollo, `ContadorGastoDiarioFirestore` para producción, F2.11). Orquestador: `AgenteLLM`, que ahora también integra el filtro de `security_guard.py` vía el parámetro opcional `filtrar_respuesta` (F2.11, resuelve el `TODO(F2.7)`). | F2.5, F2.11 |
| `security_guard.py` | `GuardiaSeguridad`: filtro determinístico de salida (dirección exacta desde `Politicas.direccion_exacta`, confirmaciones indebidas de reserva) antes de enviar cualquier respuesta a WhatsApp (§4.3, "Regla de oro"). Standalone: no depende de `main.py`/webhook; se conecta a `AgenteLLM` vía `filtrar_respuesta=guardia.filtrar_respuesta` (F2.11). | F2.7 |
| `copiloto_ab.py` | `ModoCopilotoAB`: genera, para el mismo mensaje/historial, las 3 respuestas de Claude Sonnet 5 / Claude Haiku 4.5 / DeepSeek-V3 (§4.5), con telemetría (latencia/tokens/costo) de cada una. `crear_agentes_comparativa_ab()` arma los 3 `AgenteLLM` (uno por modelo) sobre el mismo `GoogleService`. Punto de extensión `notificar_callback` (por defecto loguea, `TODO(F2.2)` para el envío real al WhatsApp del admin). `registrar_metricas_en_sheets()`/`notificar_con_metricas()` (F2.11) conectan la escritura real en `Metricas_Modelos`, sin activarse por defecto. | F2.8, F2.11 |
| `modo_autonomo.py` | `ModoAutonomoSupervisado`: responde de verdad y de forma autónoma con UN modelo (el "modelo óptimo validado", por defecto Claude Haiku 4.5), pasa cada respuesta por `security_guard.py` (F2.7) antes de considerarla final, y activa una reversión automática y persistente a Claude Sonnet 5 (`EstadoCircuitoAutonomo`) cuando el modelo primario acumula fallos consecutivos (error de proveedor o bloqueo del guard). `crear_agentes_modo_autonomo()` arma el par primario/respaldo reutilizando `MODELOS_COMPARATIVA_AB` (F2.8). `registrar_metrica_resultado_autonomo()` (F2.11) escribe la telemetría en `Metricas_Modelos`. | F2.9 |

## Próximos módulos (no implementados todavía, layout previsto)

- `main.py` — app FastAPI, endpoints `GET/POST /webhook`, validación de
  firma `X-Hub-Signature-256`, idempotencia por `message_id` en Firestore
  (§4.2). **F2.2.** Cuando exista, debe construir `AgenteLLM(...,
  filtrar_respuesta=GuardiaSeguridad(direccion_exacta=...).filtrar_respuesta)`
  (`security_guard.py`, F2.7; wiring resuelto en F2.11 -- ver más abajo)
  antes de enviar el texto a WhatsApp. Durante la fase de Copiloto A/B
  (§4.5, F2.8), el destino de `ComparacionCopilotoAB.resumen_texto()` (o un
  formato equivalente) es el WhatsApp del administrador, no del cliente --
  `copiloto_ab.py` deja marcado `TODO(F2.2)` en el punto exacto donde
  conectar ese envío real. `main.py` es también quien debe pasar
  `GOOGLE_SERVICE_ACCOUNT_KEY_JSON`/`GOOGLE_SPREADSHEET_ID` (ya usados por
  `GoogleService`, F2.4) y, para el tope de gasto en producción, construir
  `AgenteLLM(..., contador_gasto=ContadorGastoDiarioFirestore())` (F2.11)
  en vez de la implementación en memoria.

## `copiloto_ab.py` (F2.8) — decisiones de diseño

- **Los 3 modelos de la comparativa** (§4.5, cita literal): Claude Sonnet 5
  y Claude Haiku 4.5 (mismo proveedor `anthropic`, distinto `modelo`) y
  DeepSeek-V3 (`deepseek`). `crear_agentes_comparativa_ab()` instancia un
  `AgenteLLM` por modelo (`MODELOS_COMPARATIVA_AB`), todos apuntando al
  mismo `GoogleService` (mismos datos de Piezas/Politicas/FAQ/
  disponibilidad -- las tools de lectura son idempotentes y ya están
  cacheadas con TTL ~5 min, F2.4).
- **`simular_prereserva=True` en los 3 `EjecutorTools`** (extensión aditiva
  de `EjecutorTools`, F2.8): como las 3 respuestas se generan sobre la
  MISMA conversación, si el LLM decide invocar `crear_prereserva`,
  ejecutarla de verdad 3 veces crearía 3 eventos de Calendar y 3 filas
  duplicadas en `Reservas` para una sola consulta del cliente. Caso borde
  no cubierto explícitamente por el documento técnico -- se decidió
  simular esa tool específica durante la comparativa (el resto de las
  tools, de solo lectura, se ejecutan de verdad). Cuando F2.9 (modo
  autónomo supervisado) reemplace la comparativa por un único modelo
  respondiendo de verdad, ese modelo debe usar `EjecutorTools` sin este
  flag (comportamiento normal, por defecto `False`).
- **`AgenteLLM.procesar_mensaje_detallado()`** (extensión aditiva de
  `AgenteLLM`, F2.8): mismo ciclo de tool-calling que `procesar_mensaje`
  (que ahora es un envoltorio delgado sobre este método, sin cambios de
  comportamiento para quien ya lo usaba), pero devuelve un
  `ResultadoProcesamientoLLM` con texto + telemetría acumulada (modelo,
  tokens de entrada/salida/caché, costo estimado, latencia total vía
  `time.perf_counter`, iteraciones del tool-loop) -- necesaria para
  registrar `latencia_segundos | tokens_entrada | tokens_salida |
  costo_usd` de cada modelo (§3.2, columnas de `Metricas_Modelos`).
- **`ModoCopilotoAB.procesar()`** ejecuta los 3 agentes de forma
  SECUENCIAL, no en hilos/asyncio -- decisión deliberada de esta tarjeta
  (más simple de razonar/depurar, sin condiciones de carrera sobre
  `GoogleService`/caché; Cloud Run con `min-instances=0` no impone un
  requisito estricto de paralelismo real para mensajes de WhatsApp). Si
  la latencia total se vuelve un problema, paralelizar es un cambio
  interno de ese método, sin tocar la interfaz pública. Una falla
  inesperada de un modelo específico no aborta la comparación completa:
  se registra como `error` en su propia `RespuestaComparativa` y los otros
  2 modelos siguen su curso normal.
- **`notificar_callback`** (mismo patrón que `notificar_callback` de
  `GoogleService.crear_prereserva`, F2.4, y `escalar_callback` de
  `EjecutorTools`/`GuardiaSeguridad`, F2.5/F2.7): por defecto
  (`notificar_por_log`) registra la comparación completa con `logging`
  (visible en consola local y en logs de Cloud Run). **Pendiente
  explícito `TODO(F2.2)`**: el envío real al WhatsApp del administrador
  (§4.5) depende del webhook/envío de WhatsApp Cloud API, que sigue en
  Backlog (bloqueado por pasos manuales del PO, cuenta Meta for
  Developers) -- cuando exista, se pasa un `notificar_callback` que arme
  y envíe el mensaje real en vez de (o además de) loguear.
- **Pendiente explícito `Metricas_Modelos`**: la hoja (§3.2) no tiene
  todavía un método de escritura en `GoogleService` -- fuera de alcance de
  F2.4 y de esta tarjeta. `ComparacionCopilotoAB`/`RespuestaComparativa`
  ya traen todos los campos necesarios para esa fila; conectar la
  escritura real es agregar `GoogleService.registrar_metrica_modelo(...)`
  y llamarlo desde un `notificar_callback` (o un callback adicional) en
  una tarjeta posterior.

Estos módulos importarán `from app.google_service import GoogleService`
(o funciones sueltas de `app.cache`) en vez de reimplementar acceso a
Sheets/Calendar. `llm_service.py` y `security_guard.py` ya siguen esa
convención (`security_guard.py` no importa `GoogleService` directamente,
pero su atajo `crear_guardia_desde_politicas` está pensado para recibir el
dict `politicas` que devuelve `GoogleService.obtener_politicas_y_faq()`).

## `llm_service.py` (F2.5) — decisiones de diseño

- **Interfaz agnóstica**: `ProveedorLLM` (clase base abstracta) define un
  único método `invocar(system_prompt, mensajes, tools) -> RespuestaLLM`
  en un formato neutro de mensajes/tools. `ProveedorAnthropic` (Claude
  Sonnet 5 y Claude Haiku 4.5, mismo SDK `anthropic`, distinto `modelo`) y
  `ProveedorDeepSeek` (SDK `openai` apuntando a `https://api.deepseek.com`)
  traducen ese formato neutro al suyo. `crear_proveedor_llm()` selecciona
  la implementación según `LLM_PROVIDER` (o un nombre explícito, pensado
  para que F2.8 pueda instanciar los 3 proveedores a la vez sin depender
  de la variable de entorno). Los clientes de los SDKs son inyectables,
  así las pruebas no hacen red ni requieren API keys reales.
- **Tools (§4.3, puntos 1-5)**: `TOOLS_AGENTE` las define en un formato
  neutro (JSON-schema); `EjecutorTools` delega la ejecución real en
  `GoogleService` para los puntos 1-4. `escalar_a_humano` (punto 5) queda
  con un `escalar_callback` inyectable, mismo patrón que
  `notificar_callback` de `GoogleService.crear_prereserva` (F2.4) —
  todavía no hay envío de WhatsApp (F2.2) ni escritura en `Escalamientos`.
- **Tope de gasto LLM diario (§4.2)**: interfaz `ContadorGastoDiario`
  (`costo_acumulado_hoy()` / `registrar_costo()`); única implementación
  disponible es `ContadorGastoDiarioMemoria` (en memoria del proceso, se
  reinicia solo al cambiar de día). No sirve para producción en Cloud Run
  con `min-instances=0` (cada instancia fría parte en cero) — la
  implementación con Firestore es un pendiente explícito de
  infraestructura, se conecta por la misma interfaz sin tocar `AgenteLLM`.
  Al superarse `TOPE_GASTO_LLM_DIARIO_USD` (env var, default `1.0`),
  `AgenteLLM.procesar_mensaje` deja de invocar al LLM y devuelve un
  mensaje fijo, sin lanzar excepción.
- **System prompt (§4.4)**: `SYSTEM_PROMPT_BASE` es el borrador base
  literal, con `[nombre del alojamiento]`/`[comuna]` convertidos en
  placeholders de `str.format`; `ConfiguracionAgente.desde_entorno()` los
  toma de `NOMBRE_ALOJAMIENTO`/`COMUNA_ALOJAMIENTO`.
- **Fuera de alcance de F2.5** (a propósito): el filtro de
  `security_guard.py` (F2.7) sobre el texto de salida, y el modo Copiloto
  A/B en paralelo hacia el WhatsApp del admin (F2.8) — la interfaz de
  proveedor ya está diseñada para que ese paralelismo sea trivial de
  agregar.

## `security_guard.py` (F2.7) — decisiones de diseño

- **Interfaz mínima**: `GuardiaSeguridad.filtrar_respuesta(texto) -> str`
  recibe el texto de respuesta del agente y devuelve el texto final a
  enviar (el original si pasó los filtros, o un mensaje fijo de
  reemplazo). `evaluar(texto) -> ResultadoFiltro` expone además si se
  bloqueó y el motivo, útil para logging/telemetría futura.
- **Fuente de verdad de la dirección exacta**: el valor real de
  `Politicas.direccion_exacta` (comparación literal, case-insensitive,
  tolerante a espacios repetidos) -- deliberadamente NO un regex genérico
  de detección de direcciones. `ubicacion_referencial` nunca se filtra
  (el system prompt, §4.4 regla 3, sí puede mencionarla).
- **Caso borde (documentado también en el documento técnico, nota F2.7)**:
  el valor semilla de `direccion_exacta` en `scripts/esquema_sheets.py`
  ("solo se entrega con reserva confirmada") es texto instructivo, no una
  dirección real. `GuardiaSeguridad` lo reconoce
  (`VALOR_PLACEHOLDER_DIRECCION_EXACTA`) y lo trata como "sin dirección
  configurada todavía" -- si no, se bloquearía cualquier mensaje legítimo
  que repita esa política. El filtro de dirección se activa solo cuando el
  PO cargue la dirección real de cada pieza.
- **Confirmaciones indebidas**: lista acotada de patrones literales en
  español chileno (ej. "reserva confirmada", "confirmo tu reserva") -- red
  de seguridad para cuando el LLM falla la regla 2 del system prompt
  (§4.4), no un clasificador de intención. Una prereserva ("creé tu
  prereserva...") no dispara el filtro.
- **Callback de escalamiento inyectable**: mismo patrón que
  `notificar_callback` (`GoogleService.crear_prereserva`, F2.4) y
  `escalar_callback` (`EjecutorTools`, F2.5). Se invoca con
  `(motivo, texto_original)` en ambos casos de bloqueo; no requiere
  callback para funcionar (bloquea igual, solo no notifica a nadie).
- **Pendiente explícito**: la integración real con
  `AgenteLLM.procesar_mensaje` (el `TODO(F2.7)` de `llm_service.py`) NO se
  hizo en esta tarjeta -- se conecta cuando exista el webhook (F2.2) o en
  una integración explícita posterior, junto con la fuente real de
  `direccion_exacta` (vía `GoogleService.obtener_politicas_y_faq()`).

## `modo_autonomo.py` (F2.9) — decisiones de diseño

- **Un solo modelo respondiendo de verdad**: a diferencia de
  `copiloto_ab.py` (F2.8, compara 3 modelos y nunca responde al cliente),
  aquí `crear_agentes_modo_autonomo()` arma un par `(agente_primario,
  agente_respaldo)` reutilizando `MODELOS_COMPARATIVA_AB` (F2.8) — el
  primario es configurable (`CLAVE_MODELO_PRIMARIO_DEFECTO =
  "claude_haiku_4_5"`), el respaldo queda fijo en Claude Sonnet 5 por
  diseño explícito del título de la tarjeta ("reversión automática a
  Sonnet 5"). `EjecutorTools` NO usa `simular_prereserva` — el modo
  autónomo escribe prereservas reales, es el punto central de "autónomo
  para consulta y prereserva" (§4.5 punto 3).
- **`security_guard.py` (F2.7) integrado de punta a punta**: cada
  respuesta pasa por `GuardiaSeguridad.evaluar` antes de considerarse
  final — a diferencia de `AgenteLLM.procesar_mensaje`, que deja el
  `TODO(F2.7)` para cuando exista el webhook (F2.2), aquí sí se conecta
  porque el modo autónomo es la primera vez que una respuesta podría
  llegar al cliente sin revisión humana previa.
- **"Reversión automática a Sonnet 5" — mecanismo (caso borde no cubierto
  en detalle por técnico §4.5, decisión documentada también ahí)**:
  - Cuenta como fallo del modelo primario: error de proveedor
    (`resultado_llm.texto == RESPUESTA_ERROR_LLM`, F2.5) o bloqueo del
    guard (`ResultadoFiltro.bloqueado`). NO cuenta: tope de gasto diario
    (corte de costo deliberado, revertir a un modelo más caro sería
    contraproducente) ni que el modelo invoque `escalar_a_humano` (es el
    comportamiento correcto ante baja confianza).
  - `EstadoCircuitoAutonomo` es un disyuntor con umbral configurable
    (`umbral_fallos_consecutivos`, por defecto 2) sobre fallos
    CONSECUTIVOS — un éxito resetea el contador, así un error transitorio
    aislado no tumba el modelo primario más económico.
  - La reversión, una vez activada, es persistente: no vuelve sola al
    primario en el siguiente mensaje exitoso del respaldo — requiere
    `reiniciar_circuito()` manual (pensado para los dueños, que "revisan
    la hoja Escalamientos y la tabla de telemetría a diario", §4.5 punto
    2).
  - El mensaje que disparó el fallo NO se reintenta con Sonnet 5 — se
    responde con el texto de reemplazo ya seguro (`RESPUESTA_ERROR_LLM` o
    el mensaje fijo de `GuardiaSeguridad`); la reversión rige desde el
    próximo mensaje. Evita el riesgo de reejecutar `crear_prereserva` (ya
    real, no simulada como en F2.8) dos veces para el mismo mensaje.
- **`notificar_reversion_callback`** (mismo patrón que
  `notificar_callback`/`escalar_callback` de F2.4/F2.5/F2.7/F2.8): por
  defecto (`notificar_reversion_por_log`) solo registra con `logging`.
  **Pendiente explícito `TODO(F2.2)`**: el envío real al WhatsApp del
  admin depende del webhook, bloqueado por el PO.
- **Pendiente explícito `Metricas_Modelos`**: igual que F2.8,
  `ResultadoAutonomo.resultado_llm` ya trae todos los campos que necesita
  la hoja (§3.2); falta `GoogleService.registrar_metrica_modelo(...)`.
- **"Toda prereserva escala" / "baja confianza escala" (§4.5 punto 2)**:
  no reinventados por esta tarjeta — ya cubiertos por el
  `notificar_callback` de `GoogleService.crear_prereserva` (F2.4, se
  dispara en cada prereserva real) y el `escalar_callback` de
  `EjecutorTools` (F2.5, se dispara cuando el LLM invoca
  `escalar_a_humano`); `crear_agentes_modo_autonomo()` solo los conecta.

## F2.11 — cierre de pendientes técnicos (`filtrar_respuesta`, Firestore, `Metricas_Modelos`)

Tarjeta de cierre técnico (Docs/TABLERO.md), sin dependencias de
Meta/WhatsApp -- resuelve 3 pendientes explícitos dejados por F2.5/F2.7/F2.8/F2.9:

- **`AgenteLLM.procesar_mensaje` / `TODO(F2.7)` resuelto**: nuevo parámetro
  opcional de constructor `filtrar_respuesta: Callable[[str], str] | None`
  (`app/llm_service.py`). Si se entrega, el texto final (incluso los
  mensajes fijos de error/tope de gasto, inofensivos para el filtro) pasa
  por él antes de devolverse. Deliberadamente un callable neutro, NO un
  import directo de `GuardiaSeguridad` -- mismo nivel de desacoplamiento
  que `obtener_contenido_cacheable` (F2.6). Conectar la guardia real es
  una línea: `AgenteLLM(..., filtrar_respuesta=GuardiaSeguridad(
  direccion_exacta=politicas["direccion_exacta"]).filtrar_respuesta)`.
  **Fallo cerrado**: si el callable lanza una excepción, se responde con
  el mensaje fijo `RESPUESTA_ERROR_LLM` -- a diferencia de
  `obtener_contenido_cacheable` (fallar abierto es seguro ahí, es solo una
  optimización de caché), un filtro de seguridad que falla NUNCA debe
  dejar pasar el texto sin examinar.
- **`ContadorGastoDiarioFirestore`** (`app/llm_service.py`): implementación
  real de `ContadorGastoDiario` respaldada por Cloud Firestore, apta para
  Cloud Run con `min-instances=0` (contador compartido entre instancias,
  a diferencia de `ContadorGastoDiarioMemoria`). Un documento por día
  (colección `gasto_llm_diario`, id = fecha ISO) con incremento atómico
  (`firestore.Increment`, inyectable vía `fabrica_incremento` para
  pruebas sin SDK real) -- evita perder incrementos por solicitudes
  concurrentes de distintas instancias de Cloud Run escribiendo el mismo
  día. **Fallo abierto** ante errores de Firestore (red, permisos): tanto
  `costo_acumulado_hoy()` como `registrar_costo()` capturan cualquier
  excepción, la registran con `logging.warning` y siguen sin romper la
  conversación -- decisión consciente (caso borde no cubierto por técnico
  §4.2): se prioriza que el bot de WhatsApp siga respondiendo (aunque
  temporalmente sin protección de tope de gasto) sobre bloquear toda la
  conversación por una falla transitoria de infraestructura de
  telemetría. `google-cloud-firestore` pasa de comentado a dependencia
  real en `requirements.txt`.
- **`GoogleService.registrar_metrica_modelo(...)` / `obtener_metricas_modelos()`**
  (`app/google_service.py`): cierra el `TODO(Metricas_Modelos)` dejado por
  F2.8/F2.9. Escribe/lee la hoja `Metricas_Modelos` (§3.2: `fecha |
  telefono | modelo_usado | latencia_segundos | tokens_entrada |
  tokens_salida | costo_usd | notas`). Sin caché TTL (a diferencia de
  Piezas/Politicas/FAQ): crece con cada conversación y su consumo previsto
  (F5.12, panel "Gasto LLM por modelo" del dashboard) necesita datos
  frescos. `copiloto_ab.py` gana `registrar_metricas_en_sheets()` (una
  fila por cada una de las 3 `RespuestaComparativa`, incluidas las que
  fallaron) y `notificar_con_metricas()` (compone esa escritura con
  cualquier `notificar_callback`); `modo_autonomo.py` gana
  `registrar_metrica_resultado_autonomo()`. Ninguna de las dos se activa
  por defecto en `ModoCopilotoAB`/`ModoAutonomoSupervisado` -- son wiring
  explícito para quien conecte el flujo real (F2.2), no cambian el
  comportamiento ya probado de F2.8/F2.9.

**Pendiente explícito, fuera de alcance de F2.11**: no hay validación en
vivo contra un proyecto Firestore real ni contra el spreadsheet real (sin
credenciales disponibles en este entorno) -- las 3 piezas están cubiertas
por pruebas automatizadas con dobles de prueba (`tests/test_llm_service.py`,
`tests/test_google_service.py`, `tests/test_copiloto_ab.py`,
`tests/test_modo_autonomo.py`), sin red ni credenciales reales. La
validación en vivo queda para cuando F2.2 (webhook real) conecte estos
módulos con credenciales de producción.

## Credenciales (service account, §3.4)

`GoogleService` NO usa el OAuth de la cuenta del negocio (eso es solo
para `scripts/`). Carga la service account del proyecto por una de estas
dos vías (ver `obtener_credenciales_service_account()`):

1. **`GOOGLE_SERVICE_ACCOUNT_KEY_JSON`** — contenido JSON completo de la
   clave, como variable de entorno. Es la forma en que Cloud Run monta un
   secreto de Secret Manager como env var; en producción correspondería
   al secreto `GOOGLE_SERVICE_ACCOUNT_KEY` que crea `setup_gcp.sh`
   (F1.3). El wiring real de Cloud Run (montar el secreto así) es parte
   de una tarjeta de despliegue futura, no de F2.4.
2. **`GOOGLE_APPLICATION_CREDENTIALS`** — ruta a un archivo JSON local con
   la clave (convención estándar de las librerías de Google). Pensada
   para desarrollo local, sin tocar Secret Manager.

Además, `GOOGLE_SPREADSHEET_ID` debe apuntar al ID del spreadsheet
`BD - Arriendo de Piezas` (o pasarse explícitamente como
`GoogleService(spreadsheet_id=...)`).

Ninguna credencial se hardcodea ni se commitea (regla del proyecto).

## Caché (§4.2)

`Piezas`, `Politicas` y `FAQ` se leen con TTL ~5 minutos (`CacheTTL`,
`ttl_segundos_cache` en el constructor de `GoogleService`, 300 s por
defecto). `Reservas` **nunca** se cachea: se escribe en cada prereserva y
`crear_prereserva` siempre re-verifica disponibilidad en Calendar en
tiempo real antes de escribir (evita condición de carrera con otra
prereserva concurrente).

## Notas de diseño dejadas en `Docs/desarrollo_tecnico.md`

- **`tarifa_temporada_alta` no se aplica todavía** en
  `consultar_disponibilidad`/`crear_prereserva`: el documento técnico dice
  que "los meses de temporada alta se definen en `Politicas`", pero el
  esquema de esa hoja (`scripts/esquema_sheets.py`) no tiene ese campo.
  Es una decisión de negocio pendiente (qué meses, cómo se listan), no de
  código — ver la nota de implementación en el documento técnico.

## Ejecutar las pruebas

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

Las pruebas de `google_service.py` usan dobles de prueba hechos a mano
que replican la interfaz encadenada de `googleapiclient`
(`.spreadsheets().values().get(...).execute()`,
`.freebusy().query(...).execute()`, etc.), inyectados vía
`GoogleService(sheets_service=..., calendar_service=...)`. No hay red ni
credenciales reales involucradas.
