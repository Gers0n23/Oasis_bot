# Web App de gestión (`webapp/`) — Proyecto Oasis Bot

Código de la Web App de Fase 5 (Docs/desarrollo_tecnico.md §6.7), la
"máscara" con la que los dueños dejan de editar `BD - Arriendo de
Piezas` directamente. Se distingue de `app/` (backend FastAPI del
agente de WhatsApp, Fase 2) y de `scripts/` (aprovisionamiento único de
infraestructura): esta carpeta es el proyecto de **Google Apps Script
(HTML Service)** decidido en técnico §6.7 (no AppSheet), **container-bound**
al spreadsheet `BD - Arriendo de Piezas` (decisión del PO, 11-Jul-2026),
sincronizado con `clasp` (`clasp push`) una vez que el PO cree el vínculo
real desde el spreadsheet — todavía no se ha ejecutado ese paso manual
(ver "Pendiente de aprovisionamiento — pasos manuales del PO" más abajo).

## Historia F5.1 — Sistema de estilo "El Oasis"

Ref.: técnico §6.7 ("Decisión de diseño"). Es la tarjeta bloqueante:
"ninguna pantalla definitiva se construye antes de que ese sistema esté
listo". F5.2 (mockups de palitos) corre en paralelo sin bloquear ni ser
bloqueada por esta.

| Archivo | Qué hace |
| --- | --- |
| `appsscript.json` | Manifiesto del proyecto Apps Script (runtime V8, zona horaria `America/Santiago`, `webapp.access: ANYONE` + `executeAs: USER_DEPLOYING`). |
| `Estilos.html` | **Única fuente de verdad** de los tokens de diseño (color, tipografía, espaciado, radios, sombras) como variables CSS (`:root`), más las clases de los componentes base (botones, campos de formulario, badges de estado, tarjetas, tablas, alertas, layout de navegación, sidebar/topbar/tab-bar responsive). Se incluye en cada página con `incluir('Estilos')`. |
| `Codigo.gs` | `doGet(peticion)` valida acceso con `verificarAcceso_()` (lista blanca `CORREOS_AUTORIZADOS`) antes de servir cualquier pantalla; deniega sirviendo `Acceso.html` (página de "Acceso no autorizado" con la identidad visual de la marca) si la cuenta no está en la lista. `incluir(nombreArchivo)` es el helper estándar de Apps Script para componer plantillas HTML desde varios archivos (patrón oficial de Google, reutilizable por F5.3+). |
| `Acceso.html` | Pantalla de acceso no autorizado, con la misma identidad visual del proyecto de diseño (tarjeta con logo hoja + panel lateral café) — equivalente funcional de la pantalla "00 — Acceso e inicio" del mockup. No lleva botón "Ingresar con Google" porque Apps Script ya resolvió el login antes de llegar aquí; ofrece un enlace para cambiar de cuenta. |
| `GuiaDeEstilo.html` | Página viva que renderiza todos los tokens y componentes base — es la validación visual del sistema (ver captura verificada más abajo) y sirve de referencia para quien construya F5.3-F5.7. |

### Decisiones de diseño

- **Paleta y patrones tomados 1:1 del proyecto de diseño Claude Design**
  ("Plataforma de arriendo de propiedades" — `El Oasis - Vistas.dc.html`):
  verde de marca `#2E8B45`, acento café `#6B4230` (botones "documento",
  avatar, panel lateral de la pantalla de acceso), dorado de aviso
  `#C99A46` (contador de pendientes, notificaciones), sobre fondo crema
  `#F3F1EC`/superficies blancas. **Corrige una decisión anterior de esta
  misma tarjeta** que había optado por una paleta terracota/Inter propia
  de Claude.ai en vez de la paleta específica definida para "El Oasis"
  — el PO pidió alinear 1:1 con el proyecto de diseño real, incluyendo
  layout (sidebar + topbar + tab-bar inferior en móvil) y la pantalla de
  acceso. No hay dependencia de una librería de componentes de terceros
  más allá de iconos (lucide, vía CDN, costo $0) y tipografía (Google
  Fonts, costo $0) — mantiene el principio rector de costo operativo ≈
  $0 y el control total sobre integridad de datos que motivó elegir
  Apps Script en vez de AppSheet.
- **Tipografía**: Outfit (texto general) + JetBrains Mono (montos, IDs,
  columnas técnicas), cargadas vía `<link>` a Google Fonts en
  `Estilos.html` (única dependencia de red externa del sistema de
  diseño, igual que los íconos lucide) — con fallback a fuentes de
  sistema si la red falla.
- **Layout responsive sin JS**: en escritorio (&gt; 860px) la navegación
  es un sidebar fijo (`.oasis-nav`); bajo 860px se oculta y se
  reemplaza por una cabecera compacta (`.oasis-topbar-movil`) y una
  tab-bar inferior fija (`.oasis-tabbar`), replicando el patrón de
  escritorio/móvil del mockup de referencia. Los tres bloques viven
  siempre en `Navegacion.html`; el cambio es puramente CSS
  (`@media (max-width: 860px)`), sin duplicar markup por JS.
- **Colores de estado atados al modelo de datos real**: los badges
  (`--color-exito`/`--color-advertencia`/`--color-error`/`--color-info`/
  `--color-neutro`) están pensados para los valores reales de `estado`
  documentados en técnico §3 (Reservas: `prereserva`/`confirmada`/
  `finalizada`/`cancelada`; Piezas: `activa`/`mantención`/`inactiva`;
  Leads: `nuevo`/`cotizo`/`en_espera`/`prereservo`/`perdido`) para que
  el mismo color signifique lo mismo en toda la app (evita que F5.4 y
  F5.6 inventen su propia paleta de estados).
- **Nomenclatura en español**: todas las variables CSS, clases (prefijo
  `oasis-`) y funciones de Apps Script están en español, siguiendo la
  convención del proyecto (CLAUDE.md).
- **`incluir()` en vez de un bundler**: Apps Script HTML Service no
  soporta un pipeline de build (webpack/vite); el patrón oficial de
  Google para reusar CSS/JS entre páginas es `HtmlService.
  createHtmlOutputFromFile(...).getContent()` insertado con
  `<?!= ... ?>` dentro de una plantilla evaluada
  (`createTemplateFromFile(...).evaluate()`). Es la opción más simple
  y de costo $0 consistente con el principio rector del proyecto.

### Decisiones del PO (11-Jul-2026)

El PO resolvió las dos decisiones que técnico §6.7 dejaba abiertas, pero
una de las dos (permisos de acceso) resultó tener una restricción técnica
real de Apps Script que no estaba prevista y que **no se puede cerrar sin
que el PO elija explícitamente una opción** — se documenta abajo en vez
de decidirse aquí unilateralmente.

1. **Vínculo del proyecto: *container-bound* al spreadsheet** `BD -
   Arriendo de Piezas` (no standalone) — **sin conflicto, implementable
   tal cual se pidió**. Consecuencia en código: `Codigo.gs` puede usar
   `SpreadsheetApp.getActiveSpreadsheet()` en vez de `openById(ID)`
   cuando F5.3 empiece a leer/escribir Sheets — no se necesita guardar
   ni versionar el ID del spreadsheet en el repo. Ver pasos manuales más
   abajo.

2. **Permisos de acceso: cada dueño con su propia cuenta Google
   personal** (no una cuenta compartida) — **decisión tomada por el PO:
   Opción A** (`webapp.access: ANYONE` a nivel de despliegue + lista
   blanca de correos verificada en código). El manifiesto de Apps
   Script (`appsscript.json`, bloque `webapp`) solo acepta 4 valores de
   `access`: `MYSELF`, `DOMAIN`, `ANYONE` o `ANYONE_ANONYMOUS`. No existe
   un quinto valor tipo "lista específica de cuentas @gmail.com" a nivel
   de manifiesto/despliegue — es una limitación real de la plataforma,
   no una omisión de este código. Las alternativas descartadas antes de
   llegar a esta decisión:
   - `DOMAIN`: requiere Google Workspace. El negocio **no tiene**
     dominio Workspace (técnico §3.1/§3.5 registra una cuenta Google
     *personal* del negocio, no corporativa) — descartado.
   - "Compartir el despliegue explícitamente con cada cuenta @gmail.com
     personal": Apps Script permite compartir el **código fuente del
     proyecto** (botón "Compartir" del editor, como un Doc) con cuentas
     específicas, pero eso da acceso de *edición del script*, no acceso
     de *ejecución* de la Web App desplegada — no resuelve "cada dueño
     entra y usa la app". No hay, en la interfaz de despliegue de Apps
     Script, una lista de cuentas individuales autorizadas a *ejecutar*
     un Web App fuera de un dominio Workspace.
   - `MYSELF`: bajo `executeAs: USER_DEPLOYING`, significa que
     **únicamente la cuenta que hizo el despliegue puede abrir la URL**
     — ningún otro dueño podría entrar, ni siquiera con su propia cuenta
     personal. Seguro, pero no cumple el requisito de negocio.
   - **Opción B (Workspace de bajo costo)**: migrar la cuenta del
     negocio (o los correos de los dueños) a **Google Workspace
     Individual / Business Starter** habilitaría `webapp.access: DOMAIN`
     de forma nativa, sin depender de código, pero tiene costo mensual y
     rompe el principio rector de costo operativo ≈ $0 — descartada por
     el PO en favor de la Opción A.

   **Cómo funciona la protección (Opción A, ya implementada):**
   - `appsscript.json` usa `webapp.access: "ANYONE"` — cualquier cuenta
     Google autenticada puede *intentar* abrir la URL desplegada (se
     necesita que el usuario esté autenticado, no anónimo, para que
     `Session.getActiveUser().getEmail()` pueda leer su correo; por eso
     es `ANYONE` y no `ANYONE_ANONYMOUS`).
   - `Codigo.gs` filtra en código: `doGet` llama a `verificarAcceso_()`
     antes de servir cualquier contenido. Esa función compara
     `Session.getActiveUser().getEmail()` contra la constante
     `CORREOS_AUTORIZADOS` (array al inicio de `Codigo.gs`, fácil de
     editar desde el propio editor de Apps Script). Si el correo no está
     en la lista — o la lista está vacía — se deniega el acceso
     (fail-closed) y se muestra una página de "Acceso no autorizado" en
     vez de la Guía de Estilo.
   - **Qué falta**: `CORREOS_AUTORIZADOS` ya trae el correo del PO
     (`gerson.cordero.x@gmail.com`) como primera entrada. El resto de los
     dueños lo agrega el propio PO manualmente — directamente en el
     editor de Apps Script una vez desplegado el proyecto container-bound
     (paso 3 más abajo), no en este repo — es un dato de negocio que
     dev-oasis no debe inventar.

### Pendiente de aprovisionamiento — pasos manuales del PO (fuera de alcance de código)

No se ha creado todavía el proyecto real de Apps Script vinculado al
spreadsheet, ni se han cargado los correos de los dueños en Propiedades
del Script. Esto **requiere pasos manuales en la interfaz de Google que
dev-oasis no puede ejecutar** sin las credenciales interactivas del PO
(iniciar sesión en el navegador con la cuenta del negocio) — no se
simula ni se da por hecho. Instrucciones exactas para el PO:

1. **Crear el vínculo container-bound** (una sola vez):
   - Iniciar sesión en el navegador con la cuenta Google del negocio
     (la misma que usó `scripts/authorize.py`, dueña real del
     spreadsheet).
   - Abrir el spreadsheet `BD - Arriendo de Piezas` en Google Sheets.
   - Menú **Extensiones → Apps Script**. Esto crea automáticamente un
     proyecto de Apps Script *container-bound* a ese spreadsheet (Google
     no permite "convertir" un proyecto standalone existente a
     container-bound después, ni al revés — por eso el vínculo se crea
     así, desde cero, en el spreadsheet real).
   - En el editor que se abre, anotar el **ID del proyecto de script**
     (⚙️ Configuración del proyecto → "ID del script"). Se necesita para
     el paso 2.
2. **Subir el código de esta carpeta al proyecto recién creado** (con
   `clasp`, ya disponible en el repo — ver `scripts/README.md` para el
   patrón de credenciales OAuth de la cuenta del negocio, aunque `clasp`
   usa su propio login independiente):

   ```bash
   npm install -g @google/clasp   # si no está instalado
   clasp login                    # inicia sesión con la cuenta del NEGOCIO
                                   # (no una cuenta personal de quien despliega el código)
   cd webapp
   echo '{"scriptId":"<ID_DEL_SCRIPT_DEL_PASO_1>","rootDir":"."}' > .clasp.json
   clasp push                     # sube appsscript.json, Codigo.gs, Estilos.html, GuiaDeEstilo.html
   ```

   `.clasp.json` no se commitea (contiene el `scriptId` real) — agregar
   `webapp/.clasp.json` a `.gitignore` si no está ya cubierto.
   Alternativa sin `clasp`: pegar el contenido de cada archivo
   directamente en el editor de script.google.com (más lento, mismo
   resultado).
3. **Antes de desplegar como Web App, completar la lista blanca real**
   (Opción A ya está implementada en el código — `appsscript.json` en
   `"access": "ANYONE"` y `verificarAcceso_()` activa en `doGet` — la
   lista ya trae el correo del PO como primera entrada, falta el resto):
   - Abrir `Codigo.gs` en el editor de Apps Script.
   - Editar la constante `CORREOS_AUTORIZADOS` (al inicio del archivo) y
     agregar los correos Gmail personales reales del resto de los
     dueños, ej.
     `var CORREOS_AUTORIZADOS = ['gerson.cordero.x@gmail.com', 'duena1@gmail.com', 'dueno2@gmail.com'];`.
   - Guardar.
4. **Desplegar como Web App** (Implementar → Nueva implementación → tipo
   "Aplicación web"): tipo de ejecución "Yo" (`USER_DEPLOYING`) y acceso
   "Cualquier usuario" (`ANYONE`), ambos ya fijados en `appsscript.json`.
5. **Validar en vivo**: cada dueño abre la URL con su propia cuenta y
   confirma que ve la Guía de Estilo; una cuenta Google fuera de la
   lista debe ver la página de "Acceso no autorizado".

Estos pasos quedan pendientes del PO — no se pueden dar por hecho ni
simular desde este entorno de desarrollo, que no tiene sesión de
navegador interactiva sobre la cuenta Google del negocio (el flujo
OAuth de `scripts/oauth_negocio.py` está limitado a los scopes de
Sheets/Drive/Calendar, no incluye el scope de la Apps Script API que
usaría `clasp`/`projects.create` para crear el vínculo
programáticamente sin pasar por el navegador).

### Validación realizada en esta tarjeta

No aplica la Definición de Hecho de infraestructura del tablero (no se
tocó Sheets/Calendar/Cloud Run/webhook: F5.1 es exclusivamente frontend
estático). Como validación equivalente para lógica visual:

- `Estilos.html` + `GuiaDeEstilo.html` combinados y verificados con
  `html.parser` de Python: **0 etiquetas HTML sin cerrar, 0 errores de
  balance**.
- Render real headless con Microsoft Edge (`msedge --headless=new
  --screenshot`) de la página combinada: en su momento, la paleta,
  tipografía, botones, badges de estado, formulario, tabla y alertas se
  veían como se diseñaron (fondo crema, acento terracota, buen
  contraste, badges con los 10 estados reales del modelo de datos).
  Captura de referencia generada en el directorio temporal de la sesión
  de desarrollo (no se commitea al repo). **Desactualizado** tras la
  corrección de paleta — ver nota en la validación de F5.3-F5.7 más
  abajo.
- Control de acceso (`verificarAcceso_()` + `CORREOS_AUTORIZADOS`):
  revisado manualmente por lectura de código — lógica fail-closed
  confirmada (correo ausente, lista vacía o correo fuera de la lista
  devuelven `null` y `doGet` sirve la página de "Acceso no autorizado"
  en vez de la Guía de Estilo). **No se validó en vivo dentro de Apps
  Script** porque, como se documenta más abajo, el proyecto container-
  bound real todavía no existe (paso manual del PO pendiente) — no hay
  runtime de Apps Script disponible en este entorno de desarrollo para
  ejecutar `Session.getActiveUser()` contra una sesión real.

## Historia F5.8 — Backend real Piezas/Políticas/FAQ + log de auditoría

Ref.: técnico §6.7 (nota de implementación F5.8). Reemplaza los
arreglos `*_EJEMPLO` de `Piezas.html` (F5.3) por funciones de servidor
reales sobre `SpreadsheetApp.getActiveSpreadsheet()`.

| Archivo | Qué hace |
| --- | --- |
| `Auditoria.gs` | Log de auditoría base ("quién, qué, cuándo", técnico §6.7 "Acceso y permisos"): `registrarAuditoria_(accion, detalle)` escribe en la hoja `Auditoria` (creada de forma perezosa si no existe todavía). También define `requerirAcceso_()`, la guardia de acceso que debe invocar **toda** función expuesta a `google.script.run` (ver "Hallazgo de seguridad" abajo). Reutilizable por F5.9-F5.12. |
| `PiezasServidor.gs` | `obtenerPiezas`, `guardarPieza`, `crearPieza`, `marcarPiezaInactiva`, `obtenerPoliticas`, `guardarPoliticas`, `obtenerFAQ`, `agregarPreguntaFAQ` — invocables desde `Piezas.html` vía `google.script.run.withSuccessHandler(...).<funcion>(...)`. |

**Reglas de integridad aplicadas en el servidor** (no solo en el
cliente, más fácil de saltarse): `id_calendario` nunca se acepta como
campo editable aunque el cliente lo envíe; `marcarPiezaInactiva`
recalcula `reservasVigentes` contra la hoja `Reservas` en el propio
servidor antes de escribir (lee solo `id_pieza`/`estado`/`fecha_fin`,
no expone `Reservas` completa — eso es F5.9) y bloquea si hay una
`prereserva`/`confirmada` vigente; `crearPieza` rechaza un `id_pieza`
duplicado; `guardarPieza`/`guardarPoliticas` preservan cualquier
columna/campo que esta pantalla no edita (nunca sobrescriben con
vacío).

**Hallazgo de seguridad de esta tarjeta**: `verificarAcceso_()` (F5.1)
solo protegía `doGet` — pero `google.script.run` expone funciones
globales del proyecto directamente al cliente, sin volver a pasar por
`doGet`. Cada función de servidor de `PiezasServidor.gs` invoca
`requerirAcceso_()` (fail-closed, mismo criterio de F5.1) como primera
línea.

**Caso borde descubierto al implementar `marcarPiezaInactiva`**: el
esquema original de `Piezas.estado` (`scripts/esquema_sheets.py`, F1.1)
solo declaraba `activa`/`mantencion`, pero la regla "Marcar inactiva en
vez de borrar" (técnico §6.7) exige un tercer estado. Se corrigió
`scripts/esquema_sheets.py` para incluir `inactiva` (con pruebas
actualizadas). **Acción pendiente del PO**: si el spreadsheet real ya
fue provisionado antes de esta tarjeta, volver a ejecutar
`python scripts/setup_sheets.py` (idempotente, no borra datos) para que
el desplegable de `estado` en la hoja `Piezas` acepte `inactiva`
también al editar directamente en Sheets — mientras tanto, la Web App
puede escribir `inactiva` igual (Apps Script no rechaza un `setValue()`
fuera del desplegable), solo el desplegable visual quedaría
desactualizado.

**Qué falta explícitamente en esta tarjeta** (documentado también en
`Piezas.html`): la ficha de Políticas solo edita 4 de los 12 campos
reales (`check_in`, `check_out`, `mascotas`, `direccion_exacta`) porque
son los que ya exponía el formulario de F5.3; los 8 restantes
(`formas_pago`, `requisitos_diario`, `requisitos_mensual`, `visitas`,
`ruido`, `fumar`, `ubicacion_referencial`, `como_reservar`) quedan para
una iteración de UI posterior. La FAQ solo permite agregar preguntas,
no editar/borrar las existentes.

### Validación realizada en esta tarjeta (F5.8)

- Balance de etiquetas HTML de `Piezas.html` (`html.parser`): 0
  errores.
- `node --check` sobre `Auditoria.gs`, `PiezasServidor.gs` y el
  `<script>` cliente de `Piezas.html`: los tres son sintácticamente JS
  válido. **Limitación explícita**: no existe un test runner de Apps
  Script disponible en este entorno — `node --check` no valida las
  APIs específicas de Apps Script (`SpreadsheetApp`, `Session`,
  `HtmlService`), que no tienen intérprete fuera del runtime real de
  Google.
- 168/168 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando, incluidas 2 actualizadas por el cambio de esquema
  (`tests/test_esquema_sheets.py`, `tests/test_setup_sheets.py`).
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.1-F5.7): estos 2 archivos `.gs` nuevos y los cambios de
  `Piezas.html` todavía no se subieron con `clasp push` al proyecto
  real. **Pendiente exclusivo del PO** antes de dar F5.8 por
  completamente validada:
  1. `clasp push` (o pegar el contenido de `Auditoria.gs`,
     `PiezasServidor.gs` y el `Piezas.html` actualizado directamente en
     el editor de `script.google.com`).
  2. Abrir la pantalla "Piezas" desplegada y confirmar que carga las
     piezas reales (no datos de ejemplo), que "Guardar cambios"
     persiste en la hoja `Piezas`, que "Marcar inactiva" se bloquea
     correctamente si la pieza tiene una reserva vigente, que
     "Guardar políticas" persiste en `Politicas` y que "+ Agregar
     pregunta" agrega una fila real en `FAQ`.
  3. Confirmar que cada acción anterior deja una fila nueva en la hoja
     `Auditoria` (creada automáticamente en el primer uso si
     `setup_sheets.py` no se volvió a ejecutar) con el correo real del
     dueño, la acción y el detalle.
  4. Opcional pero recomendado: volver a ejecutar
     `python scripts/setup_sheets.py` para que el desplegable de
     `Piezas.estado` en la hoja acepte `inactiva` de forma nativa (ver
     "Caso borde" arriba).

## Historia F5.9 — Backend real Reservas + Calendar

Ref.: técnico §6.1 (`confirmar_prereserva`) y §6.7 (nota de
implementación F5.9). Reemplaza los arreglos `*_EJEMPLO` de
`Reservas.html` (F5.4) por funciones de servidor reales que además
escriben en Google Calendar.

| Archivo | Qué hace |
| --- | --- |
| `ReservasServidor.gs` | `obtenerReservas`, `confirmarReserva`, `rechazarReserva` — invocables desde `Reservas.html` vía `google.script.run`. Reutiliza de `PiezasServidor.gs` (mismo proyecto Apps Script, mismo scope global): `NOMBRE_HOJA_PIEZAS_`, `NOMBRE_HOJA_RESERVAS_`, `obtenerHoja_`, `leerHojaComoObjetos_`. |

**Qué hace cada función:**

- `obtenerReservas()` — todas las filas de `Reservas` (sin filtrar por
  estado); el cliente filtra `estado === 'prereserva'` para la bandeja
  "Por confirmar" y usa `prereserva`/`confirmada` para pintar los días
  ocupados del calendario visual (mismo criterio que
  `calcularReservasVigentesPorPieza_` de F5.8).
- `confirmarReserva(idReserva)` — equivalente humano de la tool
  `confirmar_prereserva` (técnico §6.1): valida que el estado actual sea
  `prereserva`, cambia `estado = confirmada` en `Reservas` y renombra el
  evento de Calendar a `RESERVA - {nombre} - {canal}` (convención de
  técnico §3.3, punto 3).
- `rechazarReserva(idReserva, motivo)` — cambia `estado = cancelada`
  (nunca borra la fila, regla "cancelar, no borrar" de técnico §6.7) y
  **elimina** el evento `PRERESERVA - {nombre}` correspondiente en
  Calendar, liberando esas fechas — a diferencia de la fila de Sheets, el
  evento de Calendar sí se borra porque una prereserva rechazada nunca
  llegó a ser una ocupación real.

**Caso borde descubierto en esta tarjeta (documentado también en
técnico §6.7)**: la hoja `Reservas` no tiene una columna que enlace cada
fila con el ID de su evento de Calendar (`crear_prereserva`, F2.4, solo
devuelve ese ID en memoria, nunca lo persiste). `ReservasServidor.gs`
ubica el evento por *coincidencia de mejor esfuerzo*
(`buscarEventoPrereserva_`): calendario de la pieza + título con prefijo
`PRERESERVA - ` + fechas de inicio/fin exactamente iguales a las de la
fila. Si no encuentra coincidencia (p. ej. el evento se editó/borró a
mano en Calendar), la escritura en Sheets igual se completa y la Web App
muestra un aviso de advertencia pidiendo revisión manual — no bloquea la
decisión humana de negocio. Recomendación dejada para una tarjeta futura
(fuera de alcance de F5.9 porque tocaría `app/google_service.py`):
agregar una columna `id_evento_calendar` real a `Reservas`.

**Explícitamente fuera de alcance de esta tarjeta**, con
`TODO(F2.1/F2.2)` en el propio `ReservasServidor.gs` (mismo patrón
`notificar_callback` usado en F2.4/F2.5/F2.7): el envío por WhatsApp al
huésped de la confirmación **con la dirección exacta** (técnico §6.1,
punto 2 de `confirmar_prereserva`) — depende del webhook/envío de
mensajes (F2.2), bloqueado a su vez por la cuenta Meta for Developers
(F2.1), ambas responsabilidad del PO.

### Validación realizada en esta tarjeta (F5.9)

- Balance de etiquetas HTML de `Reservas.html` (`html.parser`): 0
  errores.
- `node --check` sobre `ReservasServidor.gs` (copiado a `.js` temporal)
  y sobre el `<script>` cliente de `Reservas.html` (extraído a un `.js`
  temporal): ambos sintácticamente JS válido. Misma limitación explícita
  que F5.8: no valida las APIs específicas de Apps Script
  (`SpreadsheetApp`, `CalendarApp`, `Session`), que no tienen intérprete
  fuera del runtime real de Google.
- 170/170 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando; esta tarjeta no tocó ningún módulo Python ni el esquema de
  Sheets.
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.8): `ReservasServidor.gs` y el `Reservas.html` actualizado todavía
  no se subieron con `clasp push` al proyecto real. **Pendiente
  exclusivo del PO** antes de dar F5.9 por completamente validada:
  1. `clasp push` (o pegar el contenido de `ReservasServidor.gs` y el
     `Reservas.html` actualizado directamente en el editor de
     `script.google.com`).
  2. Abrir la pantalla "Reservas" desplegada y confirmar que carga las
     reservas reales (no datos de ejemplo) filtradas por pieza, y que el
     calendario visual marca los días realmente ocupados.
  3. Crear una prereserva real de prueba (vía `app/google_service.py` o
     a mano en Sheets + Calendar con el mismo formato de título) y
     confirmar que "Confirmar" cambia `estado` a `confirmada` y renombra
     el evento en Calendar a `RESERVA - {nombre} - {canal}`.
  4. Confirmar que "Rechazar" cambia `estado` a `cancelada` (la fila
     sigue existiendo, nunca se borra) y que el evento correspondiente
     desaparece de Calendar.
  5. Confirmar que ambas acciones dejan una fila nueva en la hoja
     `Auditoria` con el correo real del dueño, la acción y el detalle.
  6. Revisar la frecuencia del aviso de "no se encontró el evento" (caso
     borde de coincidencia por fechas/título): si aparece con más
     frecuencia de la esperada, es señal de priorizar la recomendación
     de agregar `id_evento_calendar` a `Reservas`.

## Historia F5.15/F5.16.a — Menú expandible "Configuraciones"/"Alojamientos" en el sidebar (corregido 11-Jul-2026)

Ref.: técnico §6.7. Feedback de UI/UX del PO (11-Jul-2026, ver
`Docs/TABLERO.md`): agrupar como desplegables dos pares de secciones que
vivían sueltas — "Políticas y FAQ"/"Piezas" bajo "Configuraciones" y
"Reservas por día"/"Alojamientos Mensuales" bajo "Alojamientos".

**Corrección de diseño (misma sesión, 11-Jul-2026):** la primera
implementación de F5.15/F5.16.a interpretó mal ese feedback: convirtió
"Configuraciones" y "Alojamientos" en pantallas ÚNICAS con dos acordeones
de **contenido** (`<details>/<summary>` dentro de la misma página HTML,
mezclando el markup de ambas secciones). El PO aclaró que el desplegable
debía vivir en el **sidebar de navegación**, no en el contenido: cada
sección debía seguir siendo una página real y distinta, y lo que se
expande/colapsa es el ítem de menú en `Navegacion.html`, mostrando sus
2 sub-ítems (links a páginas reales). Esta sección documenta la
arquitectura **corregida y vigente**; la versión de acordeones de
contenido quedó descartada en la misma sesión que se implementó (no
llegó a ser la versión final entregada).

Es un refactor de **navegación/UI**, no de backend: reutiliza tal cual
las funciones de servidor de `PiezasServidor.gs` (F5.8) y
`ReservasServidor.gs` (F5.9) vía `google.script.run` — mismo contrato,
mismas reglas de integridad.

| Archivo | Qué hace |
| --- | --- |
| `Piezas.html` | Página real, restaurada (`?pagina=piezas`). Lista+ficha de piezas, backend real de F5.8 sin cambios. |
| `PoliticasFaq.html` | Página real **nueva** (`?pagina=politicas-faq`). Formularios de Políticas y tabla de FAQ, separados de `Piezas.html`; mismo backend real de `PiezasServidor.gs` (`obtenerPoliticas`/`guardarPoliticas`/`obtenerFAQ`/`agregarPreguntaFAQ`), sin duplicar servidor. |
| `Reservas.html` | Página real, restaurada (`?pagina=reservas`). Bandeja "Por confirmar" + calendario visual, backend real de F5.9 sin cambios. |
| `AlojamientosMensuales.html` | Página real **nueva** (`?pagina=alojamientos-mensuales`). Maqueta `CONTRATOS_EJEMPLO` de F5.5, backend real sigue pendiente (F5.16.b/F5.10, sin tocar en esta corrección). |
| `Configuraciones.html` / `Alojamientos.html` | Las pantallas combinadas (acordeones de contenido) quedaron retiradas en esta corrección y se **eliminaron definitivamente en F5.18** (ver sección al final de este documento) — ya no existen en el repo. |
| `Codigo.gs` | `PAGINAS_` rediseñado: `piezas`→`Piezas.html`, `politicas-faq`→`PoliticasFaq.html`, `reservas`→`Reservas.html`, `alojamientos-mensuales`→`AlojamientosMensuales.html`. Ya no existen las claves `configuraciones` ni `alojamientos` como páginas — esos nombres ahora son solo etiquetas de grupo en el sidebar. |
| `Navegacion.html` | "Configuraciones" y "Alojamientos" pasan a ser ítems `<details>/<summary>` (`.oasis-nav__grupo`) que expanden 2 sub-ítems (`.oasis-nav__subitem`) cada uno, en vez de links directos. El grupo se abre automáticamente (`open`) cuando `paginaActiva` es uno de sus hijos. En el tab-bar de móvil, dado el espacio reducido, cada grupo es un `<button>` que abre un menú flotante (`.oasis-tabbar__menu`) anclado sobre la barra fija (mecanismo distinto al de escritorio, JS mínimo `alternarMenuTab_`, sin dependencias nuevas) — ver el comentario de cabecera del archivo para el detalle de la decisión. El contador "3" se mantiene en la cabecera del grupo "Alojamientos" (mismo lugar que antes de F5.16.a). |
| `Estilos.html` | Clases nuevas `.oasis-nav__grupo`, `.oasis-nav__grupo-cabecera`, `.oasis-nav__grupo-icono`, `.oasis-nav__sublista`, `.oasis-nav__subitem`(`--activo`) para el sidebar; `.oasis-tabbar__grupo`, `.oasis-tabbar__menu`(`--abierto`), `.oasis-tabbar__menu-item`(`--activo`) para el tab-bar móvil. El componente `.oasis-acordeon` (creado para los acordeones de contenido descartados) se conserva sin uso actual, por si otra parte del sistema de diseño lo reutiliza. |

### Decisión sobre `Piezas.html`/`Reservas.html` (los archivos)

Quedan **restaurados como páginas activas** (ya no retirados): el
comentario "RETIRADO por F5.15"/"RETIRADO por F5.16.a" de su cabecera se
reemplazó por una nota de esta corrección explicando el ciclo completo
(activo F5.3/F5.4/F5.8/F5.9 → retirado por malentendido de F5.15/F5.16.a
→ restaurado en esta misma sesión).

### Validación realizada en esta corrección

- Balance de etiquetas HTML (`html.parser` de Python) sobre los 7
  archivos HTML tocados/creados (`Piezas.html`, `PoliticasFaq.html`,
  `Reservas.html`, `AlojamientosMensuales.html`, `Configuraciones.html`,
  `Alojamientos.html`, `Navegacion.html`): **0 errores** en los 7.
- `node --check` sobre `Codigo.gs` (copiado a `.js` temporal) y sobre
  cada `<script>` cliente de los 5 archivos con JS (`Navegacion.html`,
  `Piezas.html`, `PoliticasFaq.html`, `Reservas.html`,
  `AlojamientosMensuales.html`, extraídos a `.js` temporales): todos
  sintácticamente válidos. Misma limitación ya documentada desde F5.8:
  no hay runtime real de Apps Script en este entorno para validar
  `SpreadsheetApp`/`HtmlService`/`google.script.run` en vivo.
- 170/170 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando, sin regresión (esta corrección no toca `app/` ni `scripts/`).
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.1-F5.16.a): estos archivos todavía no se subieron con `clasp push`
  al proyecto real. **Pendiente exclusivo del PO** antes de dar esta
  corrección por completamente validada:
  1. `clasp push` (o pegar el contenido actualizado de `Estilos.html`,
     `Codigo.gs`, `Navegacion.html`, `Piezas.html`, `PoliticasFaq.html`,
     `Reservas.html` y `AlojamientosMensuales.html` directamente en el
     editor de `script.google.com`).
  2. Confirmar que "Configuraciones" y "Alojamientos" en el sidebar se
     expanden/colapsan al hacer click y muestran sus 2 sub-ítems, que el
     grupo correcto aparece expandido automáticamente según la página
     activa, y que cada sub-ítem navega a la página real esperada
     (`?pagina=piezas`, `?pagina=politicas-faq`, `?pagina=reservas`,
     `?pagina=alojamientos-mensuales`).
  3. Confirmar en móvil que los botones "Config."/"Alojam." del tab-bar
     abren el menú flotante con los 2 sub-ítems y que estos navegan
     correctamente.
  4. Confirmar que `Piezas.html`/`PoliticasFaq.html`/`Reservas.html`
     conservan toda la funcionalidad real de F5.8/F5.9 (guardar pieza,
     marcar inactiva, guardar políticas, agregar pregunta FAQ, bandeja
     "Por confirmar", calendario visual, Confirmar/Rechazar), con su
     fila correspondiente en `Auditoria`.

## Historia F5.16.b — Backend real Alojamientos Mensuales

Ref.: técnico §6.7 (módulo 3) y §3.2 (modelo de datos). Equivalente a
F5.10 del backlog original. Reemplaza `CONTRATOS_EJEMPLO` de
`AlojamientosMensuales.html` (F5.5/F5.16.a) por funciones de servidor
reales, siguiendo el mismo patrón que `PiezasServidor.gs` (F5.8) y
`ReservasServidor.gs` (F5.9): guardia `requerirAcceso_()` + log de
auditoría en cada escritura.

| Archivo | Qué hace |
| --- | --- |
| `AlojamientosMensualesServidor.gs` | `obtenerContratosMensuales`, `crearContratoMensual`, `editarContrato`, `registrarPago`, `generarRecibo`, `enviarReciboCorreo`, `marcarReciboConfirmado`, `obtenerRecibosDeContrato` — invocables desde `AlojamientosMensuales.html` vía `google.script.run`. Reutiliza de `PiezasServidor.gs`/`ReservasServidor.gs` (mismo proyecto Apps Script, mismo scope global): `NOMBRE_HOJA_PIEZAS_`, `NOMBRE_HOJA_RESERVAS_`, `obtenerHoja_`, `leerHojaComoObjetos_`, `aFecha_`, `formatearFechaISO_`, `ubicarFilaReserva_`, `guardarFilaReserva_`, `calcularCalendarioPorPieza_`. |

**Decisión de diseño no cubierta por el diseño original (anotada también
en técnico §6.7 y en `scripts/esquema_sheets.py`)**: el modelo de datos
de técnico §3.2 **no tiene una hoja "Alojamientos" separada** — un
contrato mensual es una fila de `Reservas` de larga duración,
`estado = confirmada`. Tampoco existía una forma confiable de distinguir
"diario" de "mensual" al leer la hoja: el parámetro `modalidad` de
`crear_prereserva` (técnico §4.3) solo se usaba en memoria en
`app/google_service.py` (F2.4) para elegir la tarifa, nunca se
persistía en la fila. Se resolvió en dos partes:

1. Se agregó la columna `modalidad` (`diario`/`mensual`) a `Reservas`
   en `scripts/esquema_sheets.py` — aditiva y retrocompatible, mismo
   criterio que F5.8 agregó el estado `inactiva` a `Piezas`. Las filas
   que ya crea el agente de WhatsApp (F2.4, ya Hecho) **siguen sin
   escribirla** porque modificar `app/google_service.py` está fuera de
   alcance de esta tarjeta de Fase 5 — queda como recomendación
   explícita para una futura tarjeta técnica de Fase 2.
2. `esContratoMensual_()` en `AlojamientosMensualesServidor.gs` prioriza
   la columna `modalidad` si viene informada, y si no, aplica un
   heurístico de respaldo (duración del rango `fecha_inicio`/`fecha_fin`
   &gt;= 25 días) para las filas antiguas o creadas por el agente que
   todavía no la traen. Se documenta como **caso borde conocido**: un
   contrato mensual muy corto (recién iniciado, con `fecha_fin` a menos
   de 25 días) creado por el agente de WhatsApp antes de que exista una
   tarjeta que persista `modalidad` ahí, no aparecería en esta pantalla
   hasta que se reconcilie a mano.

**Un "contrato" = la fila de `Reservas` con `estado = confirmada` +
`esContratoMensual_` verdadera + `fecha_fin` no vencida** (si hay más de
una para la misma pieza, se usa la de `fecha_inicio` más reciente —
`crearContratoMensual` bloquea crear un segundo contrato activo, así que
no debería darse en operación normal).

**Qué hace cada función:**

- `obtenerContratosMensuales()` — una tarjeta por pieza (mismo formato
  visual que `CONTRATOS_EJEMPLO`): `activo: false` ("Disponible") o los
  datos reales del contrato, incluido `vencePronto` (`pagado_hasta`
  vencido o a `<= 7` días, umbral de esta tarjeta, ajustable a futuro —
  no hay un valor explícito en el documento técnico para la UI).
- `crearContratoMensual(datos)` — alta de un contrato para una pieza sin
  contrato activo. A diferencia de `crear_prereserva` (usada por el
  agente de WhatsApp), la ejecuta un humano que ya acordó el contrato
  fuera del flujo de aprobación de prereservas: escribe la fila
  directamente en `estado = confirmada` y **bloquea las fechas en el
  calendario de la pieza** (evento `RESERVA - {inquilino} - {canal}`,
  misma convención de técnico §3.3) para que `consultar_disponibilidad`
  no vuelva a ofrecerla al agente. Anti-huérfanos/anti-duplicados:
  rechaza un segundo contrato activo para la misma pieza.
- `editarContrato(datos)` — edita inquilino/teléfono/tarifa mensual y/o
  extiende `fecha_fin` de un contrato ya confirmado; si `fecha_fin`
  cambia, intenta también extender el evento de Calendar (mejor
  esfuerzo — mismo caso borde de F5.9: `Reservas` no tiene una columna
  `id_evento_calendario`, la búsqueda del evento es heurística por
  título + fecha de inicio exacta).
- `registrarPago(datos)` — valida en el servidor (nunca solo en el
  cliente) la regla "un pago solo puede avanzar `pagado_hasta`, nunca
  retrocederlo" (técnico §6.7) antes de escribir.
- `generarRecibo(datos)` — folio correlativo **persistido en la hoja
  nueva `Recibos`** (no en memoria del cliente, requisito explícito de
  la historia), calculado como el máximo folio ya existente + 1. Queda
  en estado `generado`.
- `enviarReciboCorreo(datos)` — envío real por `GmailApp` a un correo
  que ingresa el dueño (`Reservas` no tiene columna de correo del
  arrendatario, solo `telefono`); avanza el recibo de `generado` a
  `enviado`.
- `marcarReciboConfirmado(datos)` — cierra la trazabilidad
  `enviado -> confirmado` (técnico §6.7) como acción **manual** del
  dueño, mientras no exista el link único / respuesta automática por
  WhatsApp (depende de F2.1/F2.2).

**Explícitamente fuera de alcance de esta tarjeta:**

- Envío del recibo por WhatsApp — depende de F2.1/F2.2 (PO). No se
  declaró ninguna función de servidor para ese canal (mismo criterio
  que `ReservasServidor.gs`); el cliente solo muestra un aviso
  informativo sin llamar a `google.script.run`.
- Un PDF real del comprobante (adjunto en Drive/Gmail): el "recibo" es
  el registro persistido en `Recibos` + el cuerpo del correo enviado,
  no un archivo PDF adjunto — no había una plantilla visual definida
  para eso; queda como posible mejora futura si el PO la pide
  explícitamente.
- Multas separadas de recibos e histórico combinado de
  recibos/pagos/multas — es F5.16.c, no se implementa aquí.

### Validación realizada en esta tarjeta (F5.16.b)

- Balance de etiquetas HTML de `AlojamientosMensuales.html`
  (`html.parser`): 0 errores.
- `node --check` sobre `AlojamientosMensualesServidor.gs` (copiado a
  `.js` temporal) y sobre el `<script>` cliente de
  `AlojamientosMensuales.html` (extraído a un `.js` temporal): ambos
  sintácticamente JS válido. Misma limitación explícita que
  F5.8/F5.9: no valida las APIs específicas de Apps Script
  (`SpreadsheetApp`, `CalendarApp`, `GmailApp`, `Session`), que no
  tienen intérprete fuera del runtime real de Google.
- 170/170 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando; el cambio de esquema (columna `modalidad` en `Reservas`,
  hoja `Recibos` nueva) es puramente aditivo — no hizo falta modificar
  ninguna prueba existente.
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.8/F5.9): `AlojamientosMensualesServidor.gs` y el
  `AlojamientosMensuales.html` actualizado todavía no se subieron con
  `clasp push` al proyecto real. **Pendiente exclusivo del PO** antes
  de dar F5.16.b por completamente validada:
  1. `clasp push` (o pegar el contenido directamente en el editor de
     `script.google.com`).
  2. Opcional pero recomendado: volver a ejecutar
     `python scripts/setup_sheets.py` (idempotente) para que la
     columna `modalidad` y el desplegable `estado` de `Recibos` queden
     provisionados de forma nativa — mientras tanto, la Web App crea
     la hoja `Recibos` de forma perezosa (lazy) en su primer uso, igual
     que `Auditoria` en F5.8.
  3. Abrir la pantalla "Alojamientos Mensuales" desplegada y confirmar
     que carga los contratos reales (no datos de ejemplo) por pieza.
  4. Crear un contrato de prueba para una pieza "Disponible" y
     confirmar que aparece bloqueada en el calendario de Google
     Calendar de esa pieza.
  5. Registrar un pago de prueba y confirmar que `pagado_hasta` avanza
     en `Reservas` y que intentar retroceder la fecha falla con el
     mensaje esperado.
  6. Generar un recibo y confirmar que aparece una fila nueva en
     `Recibos` con folio correlativo (no reiniciado en 0001 si ya
     había recibos previos), y que "Enviar por correo" realmente llega
     a la bandeja de entrada indicada.
  7. Confirmar que cada acción anterior deja una fila nueva en
     `Auditoria` con el correo real del dueño, la acción y el detalle.

### Corrección de diseño sobre F5.16.b (pedida por el PO tras probar en vivo)

El PO probó en vivo: registró un pago, lo vio reflejado correctamente en
`Reservas.pagado_hasta`, pero **no aparecía en ninguna parte de la Web
App** — no existía ningún registro individual y listable de cada pago,
solo el acumulado `pagado_hasta` y una nota de texto libre en `notas`
(campo sin estructura). Además, "Generar recibo" era un formulario libre
(monto/fecha/periodo escritos a mano) desconectado de un pago real.

**Qué cambió:**

1. **Hoja nueva `Pagos`** (`scripts/esquema_sheets.py`), mismo patrón que
   `Recibos` (F5.16.b): un registro por pago, no un acumulado. Columnas:
   `id_pago` (uuid), `id_reserva`, `id_pieza`, `fecha_registro` (cuándo
   se registró en el sistema), `fecha_pago` (fecha real del pago),
   `monto`, `cubre_desde`/`cubre_hasta` (periodo que ese pago cubrió —
   `cubre_desde` es el mismo dato que antes se calculaba en memoria como
   `periodoDesdeSugerido`, ahora persistido), `registrado_por` (correo
   del dueño, vía `requerirAcceso_()` que ya devolvía el correo),
   `id_recibo_generado` (folio del recibo generado a partir de ESE pago,
   vacío si aún no se generó ninguno — enlaza pago ↔ recibo).
   **Aprovisionada en el spreadsheet real** ejecutando
   `python scripts/setup_sheets.py` en esta misma sesión (idempotente):
   salida real `Hoja creada: Pagos` — confirmado creada con encabezados.
2. **`registrarPago(datos)`** (`AlojamientosMensualesServidor.gs`):
   sigue actualizando `pagado_hasta` de `Reservas` (regla "solo puede
   avanzar" intacta), pero ahora TAMBIÉN agrega una fila real a `Pagos`
   (helper nuevo `hojaPagos_`/`ubicarFilaPago_`/`guardarFilaPago_`, mismo
   patrón que `Recibos`). Gana `LockService.getScriptLock()` (mismo
   criterio que `crearContratoMensual`): es una secuencia
   verificar-y-escribir sobre datos reales.
3. **`obtenerPagosDeContrato(idReserva)`** (función nueva) — histórico de
   pagos de un contrato, más reciente primero, mismo patrón que
   `obtenerRecibosDeContrato`.
4. **`generarRecibo(datos)`** cambia de contrato: ya NO recibe
   `{idReserva, monto, fechaPago, periodoDesde, periodoHasta}` como
   campos libres — recibe `{idReserva, idPago}`, busca el pago real por
   `idPago` en `Pagos` y usa SUS datos (`monto`, `fecha_pago`,
   `cubre_desde` → periodo_desde, `cubre_hasta` → periodo_hasta).
   Rechaza generar un recibo para un pago que ya tenga
   `id_recibo_generado` (regla de integridad análoga a "un pago solo
   puede avanzar"). Al generar, actualiza la fila de `Pagos` con el
   folio generado. También gana `LockService.getScriptLock()`.
5. **`AlojamientosMensuales.html`**: sección nueva "Histórico de pagos"
   en la tarjeta del contrato (`pintarHistoricoPagos(idReserva)`, mismo
   estilo que "Recibos de este contrato"), mostrando fecha, monto,
   `cubre_hasta` y si ya generó recibo o no. El panel "Generar recibo"
   pierde los campos libres `recibo-monto`/`recibo-fecha`/
   `recibo-periodo-desde`/`recibo-periodo-hasta`: en su lugar, un
   `<select id="recibo-pago">` poblado solo con los pagos del contrato
   que todavía NO generaron recibo; al confirmar llama a
   `generarRecibo({idReserva, idPago})`. `recibo-correo` se mantiene
   (sigue siendo necesario para `enviarReciboCorreo`). `registrarPago()`
   (cliente) repinta también el histórico de pagos tras registrar uno
   nuevo. Guard de doble-submit (deshabilitar botón durante la petición,
   mismo patrón que "Crear contrato") aplicado tanto en "Confirmar pago"
   como en "Generar recibo".

**Decisión de esquema tomada por dev-oasis** (no cubierta explícitamente
por el diseño original): `cubre_desde`/`cubre_hasta` en vez de nombres
tipo `periodo_desde`/`periodo_hasta` (que sí usa `Recibos`), para dejar
explícito en el propio nombre de columna que describen el efecto de ESE
pago sobre `pagado_hasta` (mismo verbo que la columna que actualizan),
distinguiéndolos de los `periodo_desde`/`periodo_hasta` de `Recibos`
(que describen el periodo que el recibo, no el pago, documenta) — son
conceptualmente el mismo rango pero completar el propósito de tener dos
hojas separadas (pago vs. recibo del pago) parecía más claro con nombres
distintos que reforzaran esa distinción.

### Validación realizada en esta corrección

- Balance de etiquetas HTML de `AlojamientosMensuales.html`
  (`html.parser`): 0 errores.
- `node --check` sobre `AlojamientosMensualesServidor.gs` (copiado a
  `.js` temporal) y sobre el `<script>` cliente de
  `AlojamientosMensuales.html` (extraído a un `.js` temporal): ambos
  sintácticamente JS válido. Misma limitación de siempre: no valida
  `SpreadsheetApp`/`LockService`/`Session`, sin intérprete fuera del
  runtime real de Apps Script.
- 171/171 pruebas automatizadas de Python (`pytest tests/ -q`) pasan,
  incluida la prueba nueva `test_pagos_tiene_columnas_del_modelo_de_datos`
  en `tests/test_esquema_sheets.py`.
- **`python scripts/setup_sheets.py` se ejecutó contra el spreadsheet
  real en esta misma sesión** (mismo spreadsheet
  `1T7foaZvlxaBweZI1TCzrDSWJmqkw_RGhQYNxLZTL-QA`, idempotente): salida
  real confirma `Hoja creada: Pagos` — la hoja quedó creada con sus
  encabezados en el spreadsheet real antes de dar esta corrección por
  completada.
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.16.b): estos cambios todavía no se subieron con `clasp push` al
  proyecto real. **Pendiente exclusivo del PO**:
  1. `clasp push` (o pegar el contenido actualizado de
     `AlojamientosMensualesServidor.gs` y `AlojamientosMensuales.html`
     directamente en el editor de `script.google.com`).
  2. Registrar un pago de prueba y confirmar que aparece de inmediato en
     "Histórico de pagos" de la Web App (no solo en `Reservas.pagado_hasta`),
     y que una fila nueva aparece en la hoja `Pagos` con `registrado_por`
     el correo real del dueño.
  3. Confirmar que el `<select>` "Pago a usar para el recibo" solo
     ofrece pagos sin recibo generado, que generar el recibo lo quita de
     esa lista (y lo marca "recibo folio ####" en el histórico de
     pagos), y que intentar generar un segundo recibo para el mismo pago
     falla con el mensaje de error esperado.
  4. Confirmar que el recibo generado trae exactamente el monto/fecha de
     pago/periodo del pago elegido, no valores escritos a mano.
  5. Confirmar doble-click en "Confirmar pago" y en "Generar recibo" no
     produce registros/recibos duplicados.

## Historia F5.16.c — Multas separadas de recibos + histórico combinado

Ref.: técnico §6.7, módulo 3 (subtarea 3/3 de F5.16, depende de F5.16.b
✅ Hecho). Antes de esta tarjeta no existía ningún concepto de "multa" en
el modelo de datos: solo `Recibos` (contraparte de un pago real) y `Pagos`
(F5.16.b, corrección de diseño). Una multa es un cargo que el dueño aplica
a un contrato mensual (incumplimiento de política, daño, atraso),
independiente de si el arrendatario ya la pagó — por eso se modela como
una hoja propia y no como una fila más de `Recibos`/`Pagos`.

**Qué se agregó:**

1. **Hoja nueva `Multas`** (`scripts/esquema_sheets.py`), mismo patrón que
   `Recibos`/`Pagos`: `id_multa` (uuid), `id_reserva`, `id_pieza`,
   `fecha_registro` (marca de tiempo de alta en el sistema), `fecha_multa`
   (fecha del hecho que la origina), `monto`, `motivo`, `estado`
   (`pendiente`/`pagada`/`anulada` — regla transversal "cancelar, no
   borrar" de técnico §6.7: una multa mal registrada se anula, nunca se
   borra la fila), `registrado_por` (correo del dueño), `fecha_pago`
   (vacía hasta que pasa a `pagada`). Se crea de forma perezosa (lazy) en
   su primer uso, igual que `Recibos`/`Pagos`/`Auditoria`.
2. **`AlojamientosMensualesServidor.gs`**: `registrarMulta(datos)` (alta,
   nace en `pendiente`, **no toca `pagado_hasta`** ni genera un folio de
   `Recibos` — es un cargo aparte del arriendo), `obtenerMultasDeContrato
   (idReserva)` (histórico, más reciente primero, mismo patrón que
   `obtenerPagosDeContrato`), `marcarMultaPagada(datos)` (solo desde
   `pendiente`) y `anularMulta(datos)` (desde cualquier estado salvo
   `anulada`, regla "cancelar, no borrar"). Todas con
   `requerirAcceso_()`/`registrarAuditoria_()`, mismo patrón que el resto
   del archivo.
3. **`obtenerHistoricoDeContrato(idReserva)`** (nueva): combina `Pagos`,
   `Recibos` y `Multas` de un contrato en una sola línea de tiempo,
   ordenada de más reciente a más antiguo. Cada elemento se normaliza a
   `{tipo, fecha, monto, estado, detalle}` para que el cliente pinte una
   lista única sin conocer los tres modelos de datos distintos — la fecha
   de orden es la más significativa de cada tipo (`fecha_pago` en pagos,
   `fecha_generacion` en recibos, `fecha_multa` en multas).
4. **`AlojamientosMensuales.html`**: dos tarjetas nuevas bajo el detalle
   de contrato existente — "Multas" (formulario colapsable "Registrar
   multa" + histórico con acciones "Marcar pagada"/"Anular", mismo estilo
   que "Histórico de pagos") e "Histórico combinado" (línea de tiempo de
   solo lectura, un badge de color por tipo de movimiento). Ambas se
   repintan junto con el resto del detalle al abrir un contrato
   (`abrirDetalle`) y tras cada acción sobre una multa.

**Decisión de diseño no cubierta por el diseño original** (registrada
también en técnico §6.7 y en el encabezado de
`scripts/esquema_sheets.py`, hoja `Multas`): se descartó modelar la multa
como una fila más de `Recibos` con un campo `tipo` porque un recibo
siempre representa dinero ya recibido y una multa nace como un cargo
pendiente — mezclarlas habría forzado a `Recibos` a aceptar estados que no
le corresponden (p. ej. "pendiente de pago" no es un estado válido de un
recibo, que solo existe una vez que hubo un pago real detrás). El
histórico combinado resuelve la necesidad de negocio de "verlas juntas"
sin pagar el costo de mezclar los modelos de datos.

### Validación realizada en esta tarjeta (F5.16.c)

- Balance de etiquetas HTML de `AlojamientosMensuales.html`
  (`html.parser`): 0 errores.
- `node --check` sobre `AlojamientosMensualesServidor.gs` (copiado a
  `.js` temporal) y sobre el `<script>` cliente de
  `AlojamientosMensuales.html` (extraído a un `.js` temporal): ambos
  sintácticamente JS válido. Misma limitación de siempre: no valida
  `SpreadsheetApp`/`LockService`/`Session`, sin intérprete fuera del
  runtime real de Apps Script.
- 173/173 pruebas automatizadas de Python (`pytest tests/ -q`) pasan,
  incluidas las dos pruebas nuevas
  (`test_multas_tiene_columnas_del_modelo_de_datos`,
  `test_multas_estado_tiene_valores_del_documento_tecnico`) en
  `tests/test_esquema_sheets.py`. El cambio de esquema (hoja `Multas`
  nueva) es puramente aditivo — no hizo falta modificar ninguna prueba
  existente.
- **No se ejecutó `python scripts/setup_sheets.py` contra el spreadsheet
  real en esta sesión** (a diferencia de la corrección de F5.16.b, donde
  sí se hizo): esta sesión no tuvo acceso a las credenciales/sesión real
  del PO. La hoja `Multas` de todos modos queda disponible de inmediato
  por creación perezosa (lazy) en su primer uso desde la Web App, mismo
  criterio que `Recibos`/`Pagos`/`Auditoria` — no bloquea el uso, solo
  deja el desplegable nativo de Sheets para `Multas.estado` sin
  aprovisionar hasta que el PO vuelva a ejecutar el script (idempotente).
- **No se validó en vivo dentro de Apps Script**: `AlojamientosMensualesServidor.gs`
  y `AlojamientosMensuales.html` actualizados todavía no se subieron con
  `clasp push` al proyecto real. **Pendiente exclusivo del PO** antes de
  dar F5.16.c por completamente validada:
  1. `clasp push` (o pegar el contenido actualizado directamente en el
     editor de `script.google.com`).
  2. Opcional pero recomendado: volver a ejecutar
     `python scripts/setup_sheets.py` (idempotente) para que el
     desplegable `estado` de `Multas` quede provisionado de forma nativa.
  3. Registrar una multa de prueba sobre un contrato con pago
     ya registrado y confirmar que: (a) `Reservas.pagado_hasta` NO cambia,
     (b) aparece en "Multas" del detalle del contrato en estado
     "pendiente", (c) aparece también en "Histórico combinado" junto con
     el pago y el recibo ya generados, ordenada por fecha.
  4. Marcar esa multa como pagada y confirmar que el badge cambia y que
     "Histórico combinado" refleja el nuevo estado.
  5. Registrar una segunda multa y anularla; confirmar que la fila NO
     desaparece de `Multas` (queda en estado "anulada", regla "cancelar,
     no borrar") y que ya no ofrece las acciones "Marcar pagada"/"Anular".
  6. Confirmar que cada acción (registrar/marcar pagada/anular) deja una
     fila nueva en `Auditoria` con el correo real del dueño.

## Historia F5.13 — Fix grillas responsive Dashboard

Ref.: técnico §6.7. Feedback de UI/UX del PO (ver `Docs/TABLERO.md`) sobre
`Dashboard.html` (F5.7), tres problemas puntuales confirmados leyendo el
código y validados con un render headless local antes y después del fix
(Microsoft Edge `--headless=new --screenshot`, mismo método que F5.1/
F5.3-F5.7):

1. **KPI "Ocupación" desalineada de tamaño respecto a las demás de su
   fila**: las 4 tarjetas KPI ganan la clase nueva `.oasis-card--kpi`
   (`Estilos.html`) — `display: flex; flex-direction: column;
   justify-content: center; min-height: 88px;` — para fijar
   explícitamente un tamaño/padding/tipografía uniforme independiente de
   cuánto texto tenga cada valor (`78%` vs `$1.240.000`), en vez de
   depender implícitamente del stretch por defecto de CSS Grid.
2. **KPI "Neto" sin contraste con el fondo**: la combinación anterior
   (etiqueta en `--color-acento` sobre `--color-fondo-secundario`, fondo
   propio de `.oasis-card--acento`) medía **3.54:1** de contraste
   (verificado con la fórmula de luminancia relativa de WCAG 2.x),
   debajo del mínimo AA de 4.5:1 para texto normal. Se corrigió
   reutilizando dos tokens semánticos ya existentes en `Estilos.html`
   (sin inventar un color nuevo fuera de la paleta): etiqueta →
   `--color-exito` (5.96:1, mismo tono usado en los badges de estado
   `confirmada`/`activa`/`pagado`) y valor → `--color-texto-principal`
   (11.74:1).
3. **Fila "Ingresos netos por pieza/canal" / "Próximos vencimientos" sin
   breakpoint mobile**: vivía como `style="grid-template-columns: 1.5fr
   1fr;"` inline en `Dashboard.html`, fuera de las clases `.oasis-grid--*`
   que sí tenían el breakpoint de 900px — nunca se apilaba en pantallas
   angostas. Se reemplazó por la clase nueva
   `.oasis-grid--ingresos-vencimientos` (misma proporción 1.5fr/1fr en
   escritorio), que sí colapsa a `1fr` bajo 900px. "Ingresos netos por
   pieza/canal" queda primero al apilarse porque ya es el primer `<div>`
   en el HTML — no hizo falta reordenar markup.

| Archivo | Qué cambia |
| --- | --- |
| `Estilos.html` | Clase nueva `.oasis-card--kpi`; se corrige el color de `.oasis-card--acento .oasis-kpi__etiqueta`/`.oasis-kpi__valor`; clase nueva `.oasis-grid--ingresos-vencimientos` (con su entrada en el `@media (max-width: 900px)` ya existente). |
| `Dashboard.html` | Las 4 tarjetas KPI ganan `.oasis-card--kpi`; la fila de "Ingresos netos"/"Próximos vencimientos" reemplaza el `style` inline por `.oasis-grid--ingresos-vencimientos`; comentario de cabecera actualizado con el resumen del fix. |

### Validación realizada en esta tarjeta (F5.13)

- Balance de etiquetas HTML (`html.parser` de Python) sobre
  `Dashboard.html` y `Estilos.html`: **0 errores** en ambos.
- 170/170 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando, sin regresión (esta tarjeta es puramente CSS/HTML, no toca
  `app/` ni `scripts/`).
- Contraste de color verificado numéricamente (fórmula de luminancia
  relativa WCAG 2.x) antes/después del fix, ver detalle en el punto 2
  arriba.
- Render headless real con Microsoft Edge (`msedge --headless=new
  --screenshot`) de `Dashboard.html` combinado con `Estilos.html` y
  `Navegacion.html` (reconstruido sustituyendo los scriptlets de Apps
  Script con un script auxiliar, mismo método que F5.1/F5.3-F5.7, sin
  proyecto real desplegado todavía): confirmado en desktop (1400px) que
  las 4 tarjetas KPI miden el mismo ancho/alto y que "Neto" ahora se lee
  con buen contraste; confirmado en mobile (390px) que la fila
  "Ingresos netos"/"Próximos vencimientos" se apila verticalmente con
  "Ingresos netos por pieza/canal" primero. Capturas generadas en el
  directorio temporal de la sesión de desarrollo (no se commitean al
  repo).
- **Hallazgo fuera de alcance, no corregido en esta tarjeta**: en el
  render mobile (390px) se observa un desborde horizontal leve en la
  tarjeta destacada "3 reservas por confirmar" (el botón "Ir a bandeja"
  no envuelve) y en el panel "Gasto LLM por modelo" (tabla con columnas
  anchas) — preexistente, no introducido por este fix, y no está entre
  los 3 problemas puntuales descritos en la tarjeta F5.13 del tablero.
  Queda como candidato a una futura tarjeta de responsive si el PO lo
  confirma como problema real.
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.1/F5.8/F5.9/F5.15/F5.16.a): `Estilos.html` y `Dashboard.html`
  actualizados todavía no se subieron con `clasp push` al proyecto real.
  **Pendiente exclusivo del PO**: `clasp push` (o pegar el contenido
  actualizado en el editor de `script.google.com`) y confirmar
  visualmente en la Web App real que las 4 tarjetas KPI del Dashboard
  tienen el mismo tamaño, que "Neto" se lee con buen contraste, y que al
  angostar la ventana (o en un teléfono) la fila de gráficos se apila
  con "Ingresos netos" primero.

### Corrección posterior (validación en vivo del PO, misma sesión)

El render headless local no detectó las causas raíz reales de los
puntos 1 y 2 (solo validó visualmente, sin medir la causa exacta). El PO
probó en vivo tras el `clasp push` y confirmó que **ninguno de los dos
quedó arreglado**:

1. **"Ocupación" seguía viéndose más grande que las demás KPI.** Causa
   raíz real: `.oasis-card + .oasis-card { margin-top: var(--espacio-4); }`
   (pensada para tarjetas apiladas en columna, fuera de un grid) se
   seguía aplicando dentro de `.oasis-grid--4` — como es un selector de
   hermano adyacente, agrega margen-top a las tarjetas 2ª/3ª/4ª de la
   fila pero NO a la 1ª ("Ocupación"). Con `align-items: stretch` (valor
   por defecto de CSS Grid), la tarjeta sin margen se estira más alto
   para llenar la misma fila que las demás. La clase `.oasis-card--kpi`
   del fix anterior no alcanzaba a compensar esto. Corregido con
   `.oasis-grid > .oasis-card + .oasis-card { margin-top: 0; }`: el
   espaciado entre tarjetas de un grid ya lo da `gap` en `.oasis-grid`,
   así que el margen adicional era además redundante.
2. **"Neto" seguía viéndose "transparente".** El fix anterior solo
   corrigió el contraste del *texto*; el problema real era el *fondo*:
   `--color-fondo-secundario` (`#ECE9E2`) mide apenas **1.2:1** de
   diferencia contra el blanco de una tarjeta normal (`--color-superficie`,
   `#FFFFFF`) — prácticamente imperceptible, por eso la tarjeta "acento"
   no se distinguía de una tarjeta común. Corregido reemplazando el
   fondo por `--color-acento-suave` (mismo tono verde suave ya usado
   para resaltados/etiquetas de éxito) y agregando un borde izquierdo de
   4px en `--color-acento`, mismo patrón visual ya usado en
   `.oasis-card--destacada` ("3 reservas por confirmar"). Contraste de
   texto verificado de nuevo sobre el fondo nuevo: etiqueta
   (`--color-exito`) 5.69:1, valor (`--color-texto-principal`) 11.21:1 —
   ambos siguen sobre el mínimo AA.

Verificado: balance de etiquetas HTML sin errores, 170/170 pruebas
Python sin regresión. **Pendiente de nuevo el mismo paso exclusivo del
PO**: `clasp push` + confirmación visual en la Web App real.

## Historias F5.3-F5.7 — Pantallas de negocio

Implementadas a partir de dos insumos: el mockup de baja fidelidad
(`Docs/mockups_f5_palitos.md`, F5.2) y el mockup visual del proyecto
Claude Design ("El Oasis - Vistas.dc.html"), usado como referencia tanto
de **layout** (estructura de grillas, jerarquía de tarjetas, columnas de
tabla) como de **paleta y tipografía** (verde `#2E8B45`, café `#6B4230`,
dorado `#C99A46`, Outfit + JetBrains Mono, logo hoja) — ver "Decisiones
de diseño" de F5.1 más arriba para el detalle de la corrección de
paleta. Ref.: técnico §6.7.

| Archivo | Historia | Qué hace |
| --- | --- | --- |
| `Navegacion.html` | (compartido) | Parcial de la barra lateral (`oasis-nav`), reutilizado por las 5 pantallas de negocio y por `GuiaDeEstilo.html`. Resalta el item activo, arma los enlaces reales de navegación y muestra la cuenta autenticada (`Session.getActiveUser()`, dato real, no de ejemplo) en el pie. |
| `Piezas.html` | F5.3 | Ficha/alta de piezas (lista seleccionable, campos reales técnico §3.2, `id_calendario` readonly, "Marcar inactiva" bloqueado con reservas vigentes). Originalmente fusionada con Políticas/FAQ; separadas de nuevo tras la corrección de diseño de F5.15/F5.16.a (ver esa sección más arriba) — hoy "Políticas y FAQ" vive en `PoliticasFaq.html`. |
| `Reservas.html` | F5.4 | Bandeja "Por confirmar" filtrable por pieza + calendario mensual de solo lectura (espejo de Calendar/iCal). Confirmar/Rechazar solo simulan el cambio de `estado` (ver "Qué falta" abajo) — nunca borran una fila. |
| `AlojamientosMensuales.html` | F5.5 | Lista de contratos por pieza/arrendatario → detalle con `pagado_hasta`, "Registrar pago" (el campo "cubre hasta" valida en el cliente que no retroceda `pagado_hasta`, con `min` del `<input type="date">`) y "Generar recibo" con folio correlativo y dos estados (enviado → confirmado), más el aviso fijo de que no es documento tributario. Archivo original `Alojamientos.html`, renombrado/separado en la corrección de diseño de F5.15/F5.16.a (ver esa sección más arriba). |
| `Clientes.html` | F5.6 | Base de clientes con etiquetas reales (`frecuente`/`vip`/`moroso`/`no_arrendar`), ficha con historial de estadías, y panel de "Candidatos a reactivación" que excluye explícitamente `moroso`/`no_arrendar` aunque cumplan el filtro de inactividad 3-6 meses. |
| `Dashboard.html` | F5.7 | KPIs (ocupación, ingresos netos, gastos, neto), gráfico de ingresos por pieza/canal, próximos vencimientos, y el panel **"Gasto LLM por modelo"** — presente en el mockup de palitos pero ausente del mockup visual importado; se agregó explícitamente porque alimenta la decisión de F2.8 (Modo Copiloto A/B). |

### Decisiones de diseño (F5.3-F5.7)

- **Templating**: se optó por **scriptlets nativos de Apps Script**
  (`<?= ... ?>` / `<?!= ... ?>` sobre `HtmlService.createTemplateFromFile`)
  para lo que el servidor conoce en el momento de servir la página
  (qué item de navegación está activo, la URL base para armar enlaces,
  el correo autenticado) — es el patrón oficial de Apps Script y no
  añade dependencias. El *contenido* de cada pantalla (listas de
  piezas, filas de reservas, fichas de cliente) se pinta con
  **JavaScript del lado del cliente puro** sobre arreglos de datos de
  ejemplo embebidos en cada archivo — no se usó `google.script.run`
  todavía porque no hay funciones de servidor reales que leer/escribir
  Sheets desde estas pantallas (ver "Qué falta" abajo); cuando existan,
  la sustitución es directa (reemplazar el array `*_EJEMPLO` por una
  llamada `google.script.run.withSuccessHandler(...).obtenerXxx()`)
  sin tocar el HTML/CSS. Los pseudo-atributos `<sc-for>`/`<sc-if>`/
  `{{ variable }}` del mockup visual importado (editor "Claude Design")
  **no son sintaxis real** — se tradujeron a bucles/condicionales de JS
  vanilla sobre los arreglos de ejemplo.
- **`incluir()` extendido de forma aditiva**: gana un segundo parámetro
  opcional `datos` — si viene, evalúa el parcial como plantilla propia
  (`createTemplateFromFile(...).evaluate()`) en vez de insertarlo como
  HTML estático. Se usa exclusivamente para `Navegacion.html`, que
  necesita saber qué página está activa y la URL base. La forma
  original `incluir('Estilos')` (F5.1) sigue funcionando sin cambios.
- **Fusión Piezas + Políticas + FAQ**: F5.3 construye una sola pantalla
  (`Piezas.html`) para las tres hojas, tal como lo definen ambos
  mockups (palitos 01 y el visual importado) — son datos que el dueño
  edita juntos al dar de alta o mantener una pieza. Los campos de
  `Politicas`/`Piezas` mostrados usan los **nombres de columna reales**
  de técnico §3.2 (`check_in`, `tarifa_noche`, `tarifa_finde`, etc.);
  el mockup de palitos usaba nombres ilustrativos
  (`tarifa_diaria`/`reglas_convivencia`) que no existen como columna —
  se corrigieron al construir la pantalla.
- **Pantalla "00 — Acceso e inicio" del mockup**: no se construyó como
  página aparte. El botón "Ingresar con Google" no aplica porque Apps
  Script ya resuelve el acceso automáticamente vía
  `Session.getActiveUser()` + `CORREOS_AUTORIZADOS` (F5.1); el "Menú
  principal" de accesos directos de esa pantalla es, en la práctica,
  la barra `Navegacion.html` que comparten las 5 pantallas y la Guía
  de estilo.
- **Enrutamiento**: `doGet(peticion)` en `Codigo.gs` lee
  `peticion.parameter.pagina` contra un mapa `PAGINAS_` (`dashboard` |
  `piezas` | `reservas` | `alojamientos` | `clientes` | `guia`),
  sirve `dashboard` si el parámetro falta o no es válido, y sigue
  ejecutando `verificarAcceso_()` (fail-closed) en **cada** navegación,
  no solo en la primera carga — no hay forma de saltarse el guardia
  cambiando el query param. La "navegación" entre pantallas son
  enlaces reales `<a href="urlBase?pagina=x" target="_top">`, no
  fragmentos (`href="#"`) — evita a propósito el Bug 1 documentado en
  la validación de F5.1 (navegación bloqueada por el sandbox de HTML
  Service).
- **Componentes nuevos en `Estilos.html`** (aditivos, no se reescribió
  ningún token/clase existente): `.oasis-nav__contador` (badge de
  pendientes en la nav), `.oasis-nav__pie`/`.oasis-nav__avatar`/
  `.oasis-nav__usuario-*` (pie de la barra lateral con la cuenta
  autenticada), `.oasis-grid`/`--2`/`--3`/`--4`/`--lista-ficha`
  (grillas de layout), `.oasis-lista-seleccion*` (lista + ficha de
  detalle, reusada en Piezas y Alojamientos), `.oasis-card--destacada`
  y `.oasis-card--acento` (tarjetas con acento), `.oasis-kpi__etiqueta`/
  `.oasis-kpi__valor` (indicadores del Dashboard), `.oasis-boton--icono`
  (botones de acción compactos en tablas), `.oasis-barras*` (mini
  gráfico de barras) y `.oasis-calendario-mini*` (calendario de solo
  lectura).

### Qué falta para pasar de "mockup con datos de ejemplo" a pantallas conectadas

Esta tarjeta (F5.3-F5.7) entrega el frontend completo (HTML/CSS/JS
cliente) validado visualmente contra la Guía de Estilo, con datos de
ejemplo estáticos embebidos en cada archivo (mismos valores de los
mockups: P1/P2/P3, M. Rojas, J. Peña, Booking #4471, etc.). **No** hay
integración real con Sheets/Calendar/Gmail/WhatsApp todavía — queda
para tarjetas posteriores:

1. ~~Funciones de servidor en `Codigo.gs` (o un `.gs` nuevo por módulo)
   que lean/escriban `SpreadsheetApp.getActiveSpreadsheet()` (proyecto
   ya container-bound desde F5.1) y se invoquen desde el cliente con
   `google.script.run` — reemplazando los arreglos `*_EJEMPLO`.~~
   **Hecho para Piezas/Políticas/FAQ en F5.8** (`Auditoria.gs`,
   `PiezasServidor.gs` — ver sección arriba), **para Reservas en F5.9**
   (`ReservasServidor.gs`), **para Alojamientos Mensuales en F5.16.b**
   (`AlojamientosMensualesServidor.gs`), **para Clientes/CRM en F5.11**
   (`ClientesServidor.gs` — ver nota de implementación en técnico §6.7)
   y **para Dashboard en F5.12** (`DashboardServidor.gs`). No queda
   ninguna pantalla de F5.3-F5.7 pendiente de este punto.
2. `app/google_service.py` (backend Python del bot de WhatsApp, Fase 2)
   **no es reusable directamente** desde Apps Script/JS — son runtimes
   distintos; la lógica de disponibilidad/prereserva tendría que
   reimplementarse en Apps Script o exponerse vía un endpoint que este
   proyecto consuma (decisión de arquitectura pendiente, fuera de
   alcance de esta tarjeta).
3. El botón "Confirmar reserva" de `Reservas.html` es el equivalente
   humano de la tool `confirmar_prereserva` (técnico §6.1) — falta
   conectarlo a Calendar (renombrar evento) y al envío real de WhatsApp
   con la dirección exacta.
4. `Alojamientos.html`: generación real del PDF de recibo (folio
   correlativo persistido, no solo incrementado en memoria del
   cliente) y envío por `GmailApp`/WhatsApp Cloud API.
5. `Dashboard.html`: el panel "Gasto LLM por modelo" usa datos de
   ejemplo porque `GoogleService` todavía no tiene el método para
   escribir/leer `Metricas_Modelos` (pendiente señalado en el tablero,
   posterior a F2.8/F2.9); el resto de KPIs financieros reutilizaría
   los mismos cálculos del reporte de §6.2 en vez de una fuente nueva.
6. ~~Log de auditoría ("quién, qué, cuándo" — mencionado en técnico
   §6.7, "Acceso y permisos") — todavía no implementado; cuando exista
   la escritura real a Sheets, cada acción debería registrarse ahí.~~
   **Hecho en F5.8** (`Auditoria.gs`, hoja `Auditoria`, reutilizable por
   F5.9-F5.12 — ver sección arriba).

### Validación realizada en esta tarjeta (F5.3-F5.7)

- Balance de etiquetas HTML verificado programáticamente
  (`html.parser` de Python) sobre las 6 pantallas + `Navegacion.html` +
  `Estilos.html`: **0 errores**.
- Render headless real con Microsoft Edge (`msedge --headless=new
  --screenshot`) de cada pantalla combinada con `Estilos.html` y
  `Navegacion.html` (reconstruidos con un script auxiliar que simula la
  evaluación de scriptlets de Apps Script, ya que no hay proyecto real
  desplegado con estas páginas todavía): las 5 pantallas de negocio y
  la Guía de estilo (re-verificada tras el refactor de navegación
  compartida) se veían coherentes con la paleta terracota/Inter de ese
  momento. **Nota posterior**: tras la corrección de paleta descrita en
  "Decisiones de diseño" (F5.1), este render queda desactualizado en
  cuanto a color/tipografía — la validación visual de la paleta
  verde/café/dorado + Outfit/JetBrains Mono se hizo con una vista previa
  estática (Dashboard + Navegación combinados, sustituyendo a mano los
  scriptlets de Apps Script) publicada como Artifact, no con una nueva
  captura headless; sigue pendiente repetir el render headless de las 6
  pantallas si se quiere el mismo nivel de evidencia que en F5.1
  original. Confirmado visualmente en la vista previa: sidebar con
  logo/iconos, KPIs, tarjeta destacada dorada, tab-bar inferior al
  angostar la ventana.
- **No se validó en vivo dentro de Apps Script** (mismo motivo que
  F5.1/F5.2 cuando corresponde): estas 5 páginas nuevas y `Navegacion.html`
  todavía no se subieron con `clasp push` al proyecto real — hacerlo
  queda a criterio del PO en una sesión posterior (no se pidió
  explícitamente en esta tarjeta y el enunciado excluye `clasp push`
  de esta tarjeta).

## Corrección puntual — Spinner de carga (11-Jul-2026, sin tarjeta numerada)

Pedida directamente por el PO: las pantallas con backend real vía
`google.script.run` tardan un par de segundos en responder (incluso con
las hojas de Sheets casi vacías) y hasta ahora no había ningún indicador
de carga — la pantalla se veía en blanco hasta que llegaba la respuesta.

**Componente nuevo en `Estilos.html`**: `.oasis-spinner-contenedor`
(wrapper `position: relative`) + `.oasis-spinner-overlay` (capa
semitransparente sobre el color de fondo, oculta con
`.oasis-spinner-overlay--oculto`) + `.oasis-spinner` (anillo animado con
`@keyframes oasis-girar`, CSS puro, sin librerías — mismo criterio de
costo $0 del proyecto).

**Pantallas con spinner agregado** (envuelven el bloque que pinta datos
reales en `.oasis-spinner-contenedor` y ocultan el overlay en los
`withSuccessHandler`/`withFailureHandler` de cada `google.script.run`):

| Pantalla | Llamada(s) cubierta(s) | Cómo espera a que todas resuelvan |
| --- | --- | --- |
| `Piezas.html` | `obtenerPiezas` | Una sola llamada; se oculta en su propio éxito/error. |
| `PoliticasFaq.html` | `obtenerPoliticas` + `obtenerFAQ` (en paralelo) | Contador `cargasPendientesPF_` (arranca en 2), `completarCargaPF_()` lo decrementa en cada éxito/error y oculta el overlay al llegar a 0. |
| `Reservas.html` | `obtenerPiezas` + `obtenerReservas` (en paralelo) | Mismo patrón: contador `cargasPendientesReservas_`, `completarCargaReservas_()`. |
| `AlojamientosMensuales.html` (F5.16.b) | `obtenerContratosMensuales` | Una sola llamada; contador `cargasPendientesAlojamientos_` (arranca en 1), se oculta en su propio éxito/error, mismo patrón que `Piezas.html`. |
| `Clientes.html` (F5.11) | `obtenerClientes` | Una sola llamada; se oculta en su propio éxito/error, mismo patrón que `Piezas.html`/`AlojamientosMensuales.html`. |

**Pantallas SIN spinner (decisión explícita, no es un olvido)**:

- `Dashboard.html` — no tiene ninguna llamada `google.script.run`; todos
  sus datos (KPIs, gráfico, gasto LLM) son de ejemplo (backend real es
  F5.12, en Backlog).
- `Alojamientos.html` / `Configuraciones.html` — en el momento de esta
  corrección eran archivos históricos retirados; se eliminaron
  definitivamente en F5.18 (ver sección al final de este documento).

El mensaje de error existente (`mostrarError`/`avisar`) no cambió: sigue
escribiéndose en su `<div id="alerta-...">` de siempre; el spinner solo
se oculta al resolver la llamada, no pisa ni reemplaza el aviso de error.

### Validación realizada en esta corrección (spinner de carga)

- Balance de etiquetas HTML (`html.parser` de Python) sobre `Estilos.html`,
  `Piezas.html`, `PoliticasFaq.html`, `Reservas.html`: **0 errores** en
  los 4.
- `node --check` sobre el `<script>` cliente de los 4 archivos
  (extraídos a `.js` temporales): los 4 sintácticamente válidos.
- 170/170 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando, sin regresión (esta corrección es puramente CSS/HTML/JS de
  cliente, no toca `app/` ni `scripts/`).
- **No se validó en vivo dentro de Apps Script**: estos 4 archivos
  actualizados todavía no se subieron con `clasp push` al proyecto real.
  **Pendiente exclusivo del PO**: `clasp push` (o pegar el contenido
  actualizado en el editor de `script.google.com`) y confirmar
  visualmente que el spinner aparece al entrar a "Piezas", "Políticas y
  FAQ" y "Reservas por día" y desaparece al terminar de cargar (con y sin
  desconexión de red para probar el caso de error), sin pisar los avisos
  de error existentes.

## Historia F5.18 — Eliminar archivos muertos (Guía de estilo + corrección de navegación)

Ref.: técnico §6.7. Alcance original de la tarjeta: `webapp/GuiaDeEstilo.html`
(la página de validación visual del sistema de diseño, F5.1) ya cumplió su
función y no forma parte del flujo real de negocio — se elimina, junto con
su entrada en `Codigo.gs` (`PAGINAS_.guia`) y su link en el sidebar de
escritorio de `Navegacion.html` (el tab-bar móvil ya no lo tenía).

Alcance ampliado en la misma sesión (mismo espíritu de "limpiar código
muerto de la navegación"): la corrección de arquitectura de F5.15/F5.16.a
había dejado `webapp/Configuraciones.html` y `webapp/Alojamientos.html`
marcados "RETIRADO" (sin ruta en `Codigo.gs`, sin link en `Navegacion.html`,
conservados solo como referencia histórica). El PO confirmó explícitamente
que se eliminaran los 3 archivos de una vez.

**Archivos eliminados:**

- `webapp/GuiaDeEstilo.html`
- `webapp/Configuraciones.html`
- `webapp/Alojamientos.html`

**Archivos modificados:**

- `webapp/Codigo.gs` — se retira la clave `guia` de `PAGINAS_`.
- `webapp/Navegacion.html` — se retira el link "Guía de estilo" del
  sidebar de escritorio (`.oasis-nav__lista`).

Las menciones a estos 3 archivos que quedan en comentarios de código y en
otras secciones de este README (p. ej. la narración de la corrección de
F5.15/F5.16.a) son intencionalmente históricas — documentan una decisión
de diseño ya tomada, no rutas ni archivos vivos.

### Validación realizada (F5.18)

- Confirmado que `Codigo.gs`/`PAGINAS_` y `Navegacion.html` no conservan
  ninguna ruta ni link activo hacia los 3 archivos eliminados.
- `pytest tests/ -q`: 170/170 pasan, sin regresión (no toca `app/` ni
  `scripts/`).
- **No se validó en vivo dentro de Apps Script.** **Pendiente exclusivo
  del PO**: `clasp push` y confirmar que la Web App real no rompe al no
  encontrar estas rutas (no debería, ya no hay ningún link que apunte a
  ellas) y que el sidebar ya no muestra "Guía de estilo".

## Historia F5.14 — Fix grilla Reservas + modal de detalle de reserva

Ref.: técnico §6.7. Dos correcciones independientes sobre `Reservas.html`
(F5.4/F5.9):

1. **Desalineación "Por confirmar" vs "Calendario"**: mismo problema que
   F5.13 detectó en el Dashboard — la fila vivía como
   `style="grid-template-columns: 1.6fr 1fr;"` inline en `Reservas.html`,
   fuera de las clases `.oasis-grid--*` con breakpoint de 900px, así que
   nunca se apilaba en mobile (la tabla quedaba angosta con scroll
   horizontal junto al calendario). Se reemplazó por la clase nueva
   `.oasis-grid--reservas-calendario` (misma proporción 1.6fr/1fr en
   escritorio, agregada al `@media (max-width: 900px)` ya existente);
   "Por confirmar" queda primero al apilarse por ser el primer `<div>` en
   el HTML.
2. **Modal de detalle de reserva al hacer click en un día del
   calendario**: el calendario visual seguía siendo de "solo lectura" en
   el sentido de que no exponía el detalle de la(s) reserva(s) detrás de
   un día ocupado. No existía ningún patrón de modal reusable en el
   sistema de estilo (revisado `Estilos.html`, `Piezas.html`,
   `Clientes.html`) — se creó el primero:
   `.oasis-modal-overlay`/`.oasis-modal` en `Estilos.html` (overlay fijo
   y tarjeta centrada, mismo lenguaje visual que `.oasis-card`), pensado
   para reusarse en futuras pantallas. Los días ocupados del calendario
   (`.oasis-calendario-mini__dia--ocupado`) ganan `cursor: pointer` y un
   `onclick` que abre el modal con los datos de esa fecha, ya presentes
   client-side en el arreglo `reservas` (no requiere backend nuevo:
   `nombre_huesped`, `telefono`, `id_pieza`, `fecha_inicio`/`fecha_fin`,
   `estado` — técnico §3.2). Si el día tiene más de una reserva (varias
   piezas/canales solapados), se listan todas dentro del mismo modal,
   separadas por un divisor. El contenido se construye con
   `document.createElement`/`textContent` (no `innerHTML` con datos de
   usuario sin escapar), ya que `nombre_huesped`/`telefono`/`notas`
   vienen de Sheets y podrían contener caracteres especiales. El modal es
   puramente informativo — no permite confirmar/rechazar desde ahí (esa
   acción sigue siendo exclusiva de la tabla "Por confirmar", regla de
   oro técnico §4.3/§6.7).

| Archivo | Qué cambia |
| --- | --- |
| `Estilos.html` | Clase nueva `.oasis-grid--reservas-calendario` (con entrada en el `@media (max-width: 900px)` ya existente); `cursor: pointer` + `:hover` en `.oasis-calendario-mini__dia--ocupado`; patrón nuevo `.oasis-modal-overlay`/`.oasis-modal` (primer uso en el sistema). |
| `Reservas.html` | La fila "Por confirmar"/"Calendario" reemplaza el `style` inline por `.oasis-grid--reservas-calendario`; markup del modal (`#modal-detalle-dia`); `pintarCalendario()` ahora guarda `reservasPorDia` y agrega `onclick` a cada celda ocupada; funciones nuevas `abrirModalDetalleDia`/`cerrarModalDetalleDia`/`crearFilaModal_`. |

### Validación realizada (F5.14)

- Balance de etiquetas HTML (script Node con conteo de apertura/cierre) y
  sintaxis del CSS (balance de llaves) sobre `Reservas.html`/`Estilos.html`:
  sin errores.
- `node --check` sobre el JS extraído de `Reservas.html`: sin errores de
  sintaxis.
- Render headless real con Microsoft Edge (`msedge --headless=new
  --screenshot`), reconstruyendo `Reservas.html` + `Estilos.html` con un
  shim de `google.script.run` que sirve dos reservas de ejemplo (mismo
  método que F5.13/F5.1/F5.3-F5.7, sin proyecto real desplegado
  todavía):
  - Desktop (1400px): confirmado que "Por confirmar" y "Calendario"
    quedan del mismo alto/alineación en la fila.
  - Mobile (390px): confirmado que la fila se apila verticalmente, "Por
    confirmar" primero.
  - Click simulado sobre un día ocupado del calendario: confirmado que
    abre el modal con cliente ("Juana Pérez"), badge de estado
    ("prereserva"), teléfono, pieza, fechas y canal, coincidiendo con los
    datos de ejemplo inyectados. Capturas generadas en el directorio
    temporal de la sesión de desarrollo (no se commitean al repo).
- 176/176 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando, sin regresión (esta tarjeta es puramente CSS/HTML/JS de
  cliente, no toca `app/` ni `scripts/`).
- **No se validó en vivo dentro de Apps Script.** **Pendiente exclusivo
  del PO**: `clasp push` y confirmar en la Web App real que la fila
  "Por confirmar"/"Calendario" se ve alineada y se apila en mobile, y que
  al hacer click en un día ocupado del calendario se abre el modal con
  los datos reales de la(s) reserva(s) de esa fecha.

## Historia F5.11 — Backend real Clientes/CRM

Ref.: técnico §6.7 (módulo 4) y §6.3. Reemplaza el último arreglo
`*_EJEMPLO` que quedaba en las 5 pantallas de negocio de F5.3-F5.7:
`CLIENTES_EJEMPLO` de `Clientes.html`. F5.17 (sesión anterior) ya había
creado `webapp/ClientesServidor.gs` con `obtenerNotasCliente`/
`agregarNotaCliente` (única escritura real de la pantalla hasta ese
momento) y agregado la hoja `Clientes` a `scripts/esquema_sheets.py`;
esta tarjeta extiende ese mismo archivo con la lectura real que faltaba:
tabla de clientes, ficha de detalle con historial de estadías y panel de
reactivación.

**Qué se conectó y cómo:**

- **Lista/tabla de clientes**: `obtenerClientes()` (nueva función de
  servidor, `requerirAcceso_()` como guardia, sin escrituras) devuelve en
  un solo viaje todo lo que necesita la pantalla — mismo criterio que
  `obtenerReservas()`/`obtenerPiezas()` (F5.8/F5.9). El cliente ordena
  por `num_estadias` descendente como orden por defecto (el técnico §6.7
  pide una vista "ordenable"; agregar controles de columna ordenable
  completos queda fuera del alcance puntual de esta tarjeta).
- **Ficha con historial de estadías**: `calcularHistorialEstadiasPorTelefono_()`
  cruza `Clientes` con `Reservas` por `telefono`, considerando "estadía
  real" solo las filas con `estado` `confirmada`/`finalizada` (una
  `prereserva` todavía puede caerse, una `cancelada` nunca ocurrió).
  Calcula `num_estadias`, `total_gastado`, `fecha_ultima_estadia`,
  `pieza_preferida` (la más repetida) y la lista de estadías (fechas,
  pieza, monto, canal), ordenada más reciente primero.
- **Panel de reactivación**: reutiliza el filtro que ya existía en
  `Clientes.html` desde F5.6 (`inactivaMeses` entre 3 y 6, `consentimiento_
  marketing` verdadero, `etiqueta` no en `[moroso, no_arrendar]`), ahora
  sobre datos reales en vez de `CLIENTES_EJEMPLO`. La app solo prepara la
  lista — el botón "Enviar lista a aprobación de los dueños" sigue
  mostrando un aviso informativo, sin disparar ningún envío (eso es
  F4.6, Fase 4, fuera de alcance).

**Decisión técnica no cubierta por el diseño original** (documentada con
más detalle en técnico §6.7): F4.2, que definiría cómo se mantienen al
día `num_estadias`/`total_gastado`/`fecha_ultima_estadia`/
`pieza_preferida` de `Clientes` (p. ej. vía la tool `ficha_cliente` del
agente), sigue en Backlog. En vez de leer esas columnas directo de la
hoja (hoy sin ningún proceso que las mantenga, salvo edición manual), se
calculan en el servidor a partir de `Reservas`. `etiqueta`,
`consentimiento_marketing` y `notas` sí se leen directo de `Clientes`
(decisión humana, no derivable). La lista final es la unión de teléfonos
con fila en `Clientes` y teléfonos vistos en `Reservas`.

**Spinner de carga**: se agregó siguiendo el mismo patrón que
`Piezas.html`/`AlojamientosMensuales.html` (una sola llamada,
`obtenerClientes`, oculta el overlay en su propio éxito/error) — ver
tabla actualizada en la sección "Corrección puntual — Spinner de carga"
arriba.

### Validación realizada (F5.11)

- Balance de etiquetas HTML (`html.parser` de Python) sobre
  `Clientes.html`: **0 errores**.
- `node --check` sobre `ClientesServidor.gs` y el `<script>` cliente de
  `Clientes.html` (extraído a un `.js` temporal): ambos sintácticamente
  JS válido.
- 176/176 pruebas automatizadas de Python (`pytest tests/ -q`) siguen
  pasando, sin regresión — no se tocó `scripts/esquema_sheets.py` en
  esta tarjeta (`Clientes` ya estaba desde F5.17).
- **No se validó en vivo dentro de Apps Script** (no hay `clasp push` ni
  sesión de navegador interactiva disponible en este entorno, ni datos
  reales todavía en `Reservas`/`Clientes` del spreadsheet de producción).
  **Pendiente exclusivo del PO**: `clasp push` y confirmar en la Web App
  real que la tabla de clientes, la ficha de detalle (historial de
  estadías) y el panel de reactivación muestran datos reales, y que un
  cliente con `etiqueta = moroso` o `no_arrendar` nunca aparece en la
  lista de reactivación aunque su última estadía caiga en el rango de
  3-6 meses.
