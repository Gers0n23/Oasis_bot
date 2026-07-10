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
| `setup_calendars.py` *(pendiente)* | Crea un calendario por pieza y escribe `id_calendario` en la hoja `Piezas`. | F1.2 |
| `setup_gcp.sh` *(pendiente)* | Habilita APIs, crea la service account y sube secretos. | F1.3 |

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

## Ejecutar las pruebas

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```
