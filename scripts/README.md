# Scripts de aprovisionamiento — Proyecto Oasis Bot

Automatizan la construcción de la infraestructura de Google Workspace del
negocio (§3.5 de [`Docs/desarrollo_tecnico.md`](../Docs/desarrollo_tecnico.md)).
Son idempotentes: se pueden volver a ejecutar sin duplicar datos ni romper
lo que ya existe.

## Archivos de esta carpeta

| Archivo | Qué hace | Historia |
| --- | --- | --- |
| `esquema_sheets.py` | Declara el modelo de datos de la BD en Sheets (hojas, columnas, validaciones, siembra por defecto). No llama a ninguna API. | F1.1 |
| `authorize.py` | Flujo OAuth de aplicación instalada: autoriza la cuenta Google del negocio y guarda el token de refresco localmente. | F1.1 |
| `oauth_negocio.py` | Carga/refresca el token generado por `authorize.py`. Lo reutilizan `setup_sheets.py` y (más adelante) `setup_calendars.py`. | F1.1 |
| `setup_sheets.py` | Crea/actualiza el spreadsheet `BD - Arriendo de Piezas` completo a partir de `esquema_sheets.py` y lo comparte con la service account. | F1.1 |
| `setup_calendars.py` | Crea un calendario por pieza, lo comparte con la service account (ACL) y escribe `id_calendario` en la hoja `Piezas`. | F1.2 |
| `setup_gcp.sh` | Habilita APIs (Sheets, Drive, Calendar, Firestore, Secret Manager), crea la service account del backend y sube su clave JSON a Secret Manager. | F1.3 |

## Requisitos previos (responsabilidad del PO — tarjeta F1.0)

1. Cuenta Google exclusiva del negocio (ver §3.1).
2. Proyecto en Google Cloud Console con las APIs de **Google Sheets** y
   **Google Drive** habilitadas (Calendar se necesitará para F1.2).
3. Una credencial OAuth de tipo **Aplicación de escritorio** (Google Cloud
   Console → APIs y servicios → Credenciales → Crear credenciales → ID de
   cliente de OAuth → Aplicación de escritorio), descargada como:
   ```
   scripts/.credenciales/client_secret.json
   ```
   Esa carpeta está en `.gitignore`: nunca se sube al repositorio.

## Instalación de dependencias

```bash
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Windows (Git Bash):   source .venv/Scripts/activate
pip install -r requirements-dev.txt
```

## Ejecución (una vez existan las credenciales del negocio — F1.0)

```bash
# 1) Autorizar la cuenta del negocio (una sola vez; se puede repetir si
#    hace falta ampliar los permisos en el futuro).
python scripts/authorize.py

# 2) Crear/actualizar la BD operativa en Sheets.
python scripts/setup_sheets.py

# Opcional: compartir de inmediato con la service account del backend
# (si F1.3 ya la creó). Si se omite, se puede volver a correr el script
# más tarde para compartirlo.
python scripts/setup_sheets.py --service-account agente-piezas@PROYECTO.iam.gserviceaccount.com
```

Al terminar, el script imprime la URL del spreadsheet y recuerda los
pendientes manuales (cargar `Piezas`, revisar `Politicas`/`FAQ`).

```bash
# 3) Una vez que la hoja 'Piezas' tenga filas reales cargadas: crear un
#    calendario por pieza y escribir su id_calendario de vuelta en Sheets.
python scripts/setup_calendars.py --service-account agente-piezas@PROYECTO.iam.gserviceaccount.com
```

Es seguro ejecutar `setup_calendars.py` aunque `Piezas` esté vacía todavía
(caso esperado en esta etapa del proyecto): el script lo detecta, avisa
por consola y termina sin error ni crear calendarios de más. Vuelve a
correrlo cuando el PO cargue piezas reales; es idempotente fila por fila
(una pieza que ya tiene `id_calendario` se omite, no se duplica su
calendario).

## `setup_gcp.sh` (F1.3) — infraestructura base de GCP

Requiere `gcloud auth login` ya ejecutado (tarjeta F1.0) y permisos de
Editor (o superior) sobre el proyecto. Es un script de shell (no Python)
porque orquesta comandos de `gcloud`; no requiere el entorno virtual.

```bash
# Usa el proyecto activo de gcloud, o indícalo explícitamente:
./scripts/setup_gcp.sh --proyecto oasis-bot-arriendo

# Para rotar la clave de la service account ya subida a Secret Manager
# (sube una versión nueva del secreto sin borrar el historial):
./scripts/setup_gcp.sh --proyecto oasis-bot-arriendo --forzar-rotacion-clave
```

Qué hace (idempotente — ver el docstring del script para el detalle
completo):

1. Habilita `sheets.googleapis.com`, `drive.googleapis.com`,
   `calendar-json.googleapis.com`, `firestore.googleapis.com` y
   `secretmanager.googleapis.com` (omite las que ya estén habilitadas;
   Sheets y Drive ya se habilitaron a mano para F1.1, así que en este
   proyecto real se espera que el script las reporte como "ya
   habilitada" y solo habilite Calendar/Firestore/Secret Manager).
2. Crea la service account `agente-piezas@<proyecto>.iam.gserviceaccount.com`
   si no existe.
3. Genera una clave JSON de esa service account y la sube a Secret
   Manager como el secreto `GOOGLE_SERVICE_ACCOUNT_KEY` (nunca queda una
   copia en disco ni en el repo). Si el secreto ya existe, no genera una
   clave nueva salvo `--forzar-rotacion-clave`.
4. Informa el estado de los secretos que montará Cloud Run según §4.2
   (`ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `META_WA_TOKEN`,
   `VERIFY_TOKEN`, `LLM_PROVIDER`) **sin crearlos** — su valor depende de
   credenciales externas a GCP (F1.0/F2.1) que este script no produce.
   Para cada uno que falte, imprime el comando exacto a correr cuando el
   valor esté disponible, por ejemplo:

   ```bash
   printf '%s' "<VALOR>" | gcloud secrets create ANTHROPIC_API_KEY \
     --project oasis-bot-arriendo --replication-policy automatic --data-file -
   ```

   Para actualizar un secreto ya creado (rotar un token), usa
   `gcloud secrets versions add NOMBRE --data-file -` en vez de `create`.

Al terminar, imprime el correo de la service account para usarlo en:

```bash
python scripts/setup_sheets.py --service-account agente-piezas@oasis-bot-arriendo.iam.gserviceaccount.com
```

**Resultado esperado en la validación en vivo (pendiente, PO):**

- Ejecutar `./scripts/setup_gcp.sh --proyecto oasis-bot-arriendo` contra el
  proyecto real y confirmar: `gcloud services list --enabled` muestra las
  5 APIs, `gcloud iam service-accounts list` muestra
  `agente-piezas@...`, y `gcloud secrets versions list
  GOOGLE_SERVICE_ACCOUNT_KEY` muestra al menos 1 versión.
- Re-ejecutar el mismo comando y confirmar que todo se reporta como "ya
  existe / se omite" (idempotencia), sin crear una service account
  duplicada ni una clave nueva.

## Estado de validación (F1.1)

El código de esta carpeta **no se ha ejecutado todavía contra una cuenta
Google real**: no hay credenciales del negocio disponibles (bloqueado por
F1.0, responsabilidad del PO). Lo que sí está validado:

- Pruebas automatizadas en `tests/test_esquema_sheets.py` y
  `tests/test_setup_sheets.py` (con mocks de la API de Google, sin red):
  consistencia del esquema y lógica de idempotencia de
  `setup_sheets.py` (búsqueda de spreadsheet existente, siembra sin
  duplicar, protección de encabezados sin duplicar, construcción de
  validaciones, compartir sin duplicar permisos).
- Compilación (`python -m py_compile`) de los cuatro módulos.

Pendiente (subtarea h de F1.1, no ejecutable en esta sesión): correr
`authorize.py` + `setup_sheets.py` contra la cuenta Google real del
negocio y confirmar en la UI de Sheets que las hojas, validaciones,
protecciones, siembra y el permiso de la service account quedaron como
se espera.

## Estado de validación (F1.3)

`setup_gcp.sh` **no se ha ejecutado todavía contra el proyecto GCP real**
(`oasis-bot-arriendo`) — no hay `gcloud` disponible en el entorno donde se
implementó. Lo que sí está validado:

- `bash -n scripts/setup_gcp.sh` (sintaxis correcta).
- 10/10 pruebas automatizadas en `tests/test_setup_gcp.py`: instalan un
  `gcloud` de prueba (stub) en el PATH que registra cada invocación y
  responde según variables `FAKE_*`, sin red ni credenciales reales.
  Cubren: habilitar solo las APIs que faltan, no repetir habilitación si
  ya están todas, no recrear la service account si ya existe, crearla si
  no existe, no generar una clave nueva si el secreto ya existe, generar
  clave + secreto si no existe, rotar la clave solo con
  `--forzar-rotacion-clave`, informar (sin crear) los secretos externos
  pendientes, y fallar con mensaje claro si falta `gcloud` o no hay
  proyecto determinable.

Pendiente (validación en vivo, responsabilidad del PO): ejecutar
`./scripts/setup_gcp.sh --proyecto oasis-bot-arriendo` contra el proyecto
real (que ya tiene Sheets y Drive habilitados manualmente) y confirmar
los resultados esperados descritos arriba. Después, correr
`python scripts/setup_sheets.py --service-account <email impreso>` para
completar el compartido del Sheets (pendiente dejado por F1.1).

## Estado de validación (F1.2)

`setup_calendars.py` **no se ha ejecutado todavía contra una cuenta Google
real**: no hay credenciales del negocio ni piezas cargadas disponibles en
este entorno (bloqueado por F1.0/F1.1 en cuanto a datos, no en cuanto a
código -- F1.1 ya está ✅ Hecho). Lo que sí está validado:

- Pruebas automatizadas en `tests/test_setup_calendars.py` (con mocks de
  la API de Google, sin red): lectura de `Piezas` (omite filas sin
  `id_pieza`, tolera filas más cortas que el esquema), no duplica un
  calendario si ya existe uno con el mismo nombre (paginación de
  `calendarList.list` incluida), no duplica la regla de la ACL si el
  calendario ya está compartido con la service account, y escribe
  `id_calendario` en la columna/fila correctas de `Piezas`.
- Compilación (`python -m py_compile scripts/setup_calendars.py`).
- 42/42 pruebas de todo `tests/` pasan (`pytest tests/ -q`), sin
  regresión sobre F1.1/F1.3.

**Resultado esperado en la validación en vivo (pendiente, PO):**

1. Cargar al menos 1-2 filas reales en la hoja `Piezas` (columna
   `id_pieza`, ej. `P1`), dejando `id_calendario` vacío.
2. Ejecutar:

   ```bash
   python scripts/setup_calendars.py --service-account agente-piezas@oasis-bot-arriendo.iam.gserviceaccount.com
   ```

3. Confirmar en Google Calendar (cuenta del negocio) que aparece un
   calendario nuevo por cada pieza cargada, llamado `Pieza P1`, `Pieza
   P2`, etc.
4. Confirmar en la configuración de cada calendario ("Compartir con
   determinadas personas") que `agente-piezas@...iam.gserviceaccount.com`
   aparece con el permiso "Realizar cambios en eventos".
5. Confirmar en la hoja `Piezas` que la columna `id_calendario` se llenó
   con el ID real de cada calendario (termina en
   `@group.calendar.google.com`).
6. Re-ejecutar el mismo comando y confirmar idempotencia total: ninguna
   fila se vuelve a tocar (el script reporta "ya tiene id_calendario; se
   omite" para cada una) y no se crean calendarios ni reglas ACL
   duplicadas.
7. Ejecutar el script una vez más contra la hoja `Piezas` vacía (o antes
   de cargar piezas) para confirmar el aviso "no tiene filas cargadas
   todavía" sin error.

Pendiente manual y fuera de alcance de este script (decisión de diseño
§3.5, tarjetas F1.4/F1.5): conectar el iCal de cada calendario con
Airbnb/Booking desde su UI y copiar la dirección secreta.

## Ejecutar las pruebas

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```
