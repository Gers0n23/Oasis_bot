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

## Historia F5.1 — Sistema de estilo "Claude Design"

Ref.: técnico §6.7 ("Decisión de diseño"). Es la tarjeta bloqueante:
"ninguna pantalla definitiva se construye antes de que ese sistema esté
listo". F5.2 (mockups de palitos) corre en paralelo sin bloquear ni ser
bloqueada por esta.

| Archivo | Qué hace |
| --- | --- |
| `appsscript.json` | Manifiesto del proyecto Apps Script (runtime V8, zona horaria `America/Santiago`, `webapp.access: ANYONE` + `executeAs: USER_DEPLOYING`). |
| `Estilos.html` | **Única fuente de verdad** de los tokens de diseño (color, tipografía, espaciado, radios, sombras) como variables CSS (`:root`), más las clases de los componentes base (botones, campos de formulario, badges de estado, tarjetas, tablas, alertas, layout de navegación). Se incluye en cada página con `incluir('Estilos')`. |
| `Codigo.gs` | `doGet(peticion)` valida acceso con `verificarAcceso_()` (lista blanca `CORREOS_AUTORIZADOS`) antes de servir la Guía de Estilo; deniega con una página de "Acceso no autorizado" si la cuenta no está en la lista. `incluir(nombreArchivo)` es el helper estándar de Apps Script para componer plantillas HTML desde varios archivos (patrón oficial de Google, reutilizable por F5.3+). |
| `GuiaDeEstilo.html` | Página viva que renderiza todos los tokens y componentes base — es la validación visual del sistema (ver captura verificada más abajo) y sirve de referencia para quien construya F5.3-F5.7. |

### Decisiones de diseño

- **Paleta**: tonos cálidos/neutros (crema/hueso de fondo, texto casi
  negro cálido, acento terracota `#D97757`) inspirados en el lenguaje
  visual de Claude, adaptados — no copiados — al negocio de arriendo de
  piezas. No hay dependencia de una librería de componentes de terceros
  (mantiene el costo operativo ≈ $0 y el control total sobre integridad
  de datos que motivó elegir Apps Script en vez de AppSheet).
- **Tipografía**: pila de fuentes de sistema (`Inter` como mejora
  progresiva si el navegador la resuelve, con fallback a
  `-apple-system`/`Segoe UI`/`Roboto`) — sin `<link>` a Google Fonts
  para no introducir una dependencia de red externa en un HTML que
  Apps Script sirve tal cual.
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
  --screenshot`) de la página combinada: la paleta, tipografía,
  botones, badges de estado, formulario, tabla y alertas se ven como se
  diseñaron (fondo crema, acento terracota, buen contraste, badges con
  los 10 estados reales del modelo de datos). Captura de referencia
  generada en el directorio temporal de la sesión de desarrollo (no se
  commitea al repo).
- Control de acceso (`verificarAcceso_()` + `CORREOS_AUTORIZADOS`):
  revisado manualmente por lectura de código — lógica fail-closed
  confirmada (correo ausente, lista vacía o correo fuera de la lista
  devuelven `null` y `doGet` sirve la página de "Acceso no autorizado"
  en vez de la Guía de Estilo). **No se validó en vivo dentro de Apps
  Script** porque, como se documenta más abajo, el proyecto container-
  bound real todavía no existe (paso manual del PO pendiente) — no hay
  runtime de Apps Script disponible en este entorno de desarrollo para
  ejecutar `Session.getActiveUser()` contra una sesión real.

## Layout previsto (no implementado todavía, F5.3+)

- `Piezas.html` / `Politicas.html` / `Faq.html` + `.gs` de soporte —
  F5.3 (máscara de datos + reglas de integridad de técnico §6.7).
- `Reservas.html` (bandeja de aprobación + calendario visual) — F5.4.
- `Alojamientos.html` (contratos, recibos con folio, envío
  Gmail/WhatsApp) — F5.5.
- `Clientes.html` (CRM) — F5.6.
- `Dashboard.html` (ocupación, financiero, gasto LLM) — F5.7.

Todas deben incluir `incluir('Estilos')` en su `<head>` en vez de
declarar CSS propio, y usar las clases `oasis-*` ya definidas antes de
crear una nueva si el componente que necesitan ya existe.
