#!/usr/bin/env python3
"""Aprovisiona la BD operativa en Google Sheets ("BD - Arriendo de Piezas").

Referencia: Docs/desarrollo_tecnico.md §3.2 (modelo de datos) y §3.5
(aprovisionamiento automatizado). Tarjeta F1.1 de Docs/TABLERO.md.

Qué hace (idempotente: se puede volver a ejecutar sin romper nada):
    1. Busca el spreadsheet "BD - Arriendo de Piezas" en el Drive de la
       cuenta del negocio; si no existe, lo crea (queda a nombre de la
       cuenta del negocio, no de la service account -- ver §3.5).
    2. Crea las hojas que falten según el esquema declarado en
       `esquema_sheets.py` (Piezas, Politicas, FAQ, Reservas,
       Escalamientos, Metricas_Modelos) con sus encabezados.
    3. Aplica validaciones de datos (listas desplegables) en las columnas
       que lo requieren (ej. `estado`, `canal`, `resuelto`).
    4. Protege la fila de encabezados de cada hoja para que no se edite
       por error.
    5. Siembra las filas por defecto en `Politicas` y `FAQ` (solo si la
       hoja está vacía -- no duplica datos en re-ejecuciones).
    6. Comparte el spreadsheet con la service account del backend
       (permiso Editor), si su correo está disponible.

Requisito previo: haber ejecutado `python scripts/authorize.py` (genera
el token de la cuenta del negocio que usa este script -- ver
`oauth_negocio.py`). Es la tarjeta F1.0, responsabilidad del PO.

Ejecución:
    python scripts/setup_sheets.py
    python scripts/setup_sheets.py --service-account agente-piezas@proyecto.iam.gserviceaccount.com

    El correo de la service account también se puede fijar con la
    variable de entorno GOOGLE_SERVICE_ACCOUNT_EMAIL (útil una vez que
    F1.3 -- setup_gcp.sh -- la haya creado). Si no se entrega ninguna de
    las dos formas, el script crea/actualiza el Sheets igual y solo
    omite el paso de compartir, avisándolo por consola.

Nota de alcance (F1.1): este script NO se ha ejecutado contra una cuenta
Google real -- no hay credenciales del negocio disponibles todavía
(bloqueado por F1.0, responsabilidad del PO). El código quedó listo y
debe validarse en vivo apenas exista `client_secret.json` y se corra
`authorize.py` (ver Docs/TABLERO.md, subtarea h de F1.1).
"""

from __future__ import annotations

import argparse
import os
import sys

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from esquema_sheets import ESQUEMA_HOJAS, NOMBRE_SPREADSHEET
from oauth_negocio import CredencialesNoDisponiblesError, obtener_credenciales

# Filas reservadas para validaciones de datos: suficientes para el uso
# esperado de un negocio familiar (decenas de piezas/reservas), sin
# recorrer la hoja completa (más rápido y evita límites de la API).
FILAS_MAX_VALIDACION = 2000


def parsear_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Crea/actualiza la BD operativa en Google Sheets del "
            "Proyecto Oasis Bot (idempotente)."
        )
    )
    parser.add_argument(
        "--service-account",
        dest="service_account",
        default=os.environ.get("GOOGLE_SERVICE_ACCOUNT_EMAIL"),
        help=(
            "Correo de la service account con la que se comparte el "
            "spreadsheet (permiso Editor). También se puede definir con "
            "la variable de entorno GOOGLE_SERVICE_ACCOUNT_EMAIL."
        ),
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Subtarea b: crear el spreadsheet + hojas + encabezados
# ---------------------------------------------------------------------------
def buscar_spreadsheet_existente(drive_service) -> str | None:
    """Busca por nombre un spreadsheet ya creado por este script.

    Usa el scope drive.file (mínimo privilegio): solo ve archivos creados
    o abiertos por esta app, lo que hace la búsqueda segura y acotada.
    """
    consulta = (
        f"name = '{NOMBRE_SPREADSHEET}' "
        "and mimeType = 'application/vnd.google-apps.spreadsheet' "
        "and trashed = false"
    )
    resultado = (
        drive_service.files()
        .list(q=consulta, fields="files(id, name)", pageSize=10)
        .execute()
    )
    archivos = resultado.get("files", [])
    if not archivos:
        return None
    if len(archivos) > 1:
        print(
            f"AVISO: hay {len(archivos)} archivos llamados "
            f"'{NOMBRE_SPREADSHEET}' en Drive; se usará el primero "
            f"(id={archivos[0]['id']}). Revisa manualmente si es un "
            "error.",
            file=sys.stderr,
        )
    return archivos[0]["id"]


def crear_spreadsheet(sheets_service) -> str:
    """Crea el spreadsheet vacío (con una hoja temporal) a nombre de la
    cuenta del negocio que ejecuta este script vía OAuth."""
    cuerpo = {"properties": {"title": NOMBRE_SPREADSHEET}}
    respuesta = sheets_service.spreadsheets().create(body=cuerpo, fields="spreadsheetId").execute()
    spreadsheet_id = respuesta["spreadsheetId"]
    print(f"Spreadsheet creado: {NOMBRE_SPREADSHEET} (id={spreadsheet_id})")
    return spreadsheet_id


def obtener_hojas_actuales(sheets_service, spreadsheet_id: str) -> dict[str, int]:
    """Devuelve {nombre_hoja: sheetId} de las hojas que ya existen."""
    metadata = (
        sheets_service.spreadsheets()
        .get(spreadsheetId=spreadsheet_id, fields="sheets.properties")
        .execute()
    )
    return {
        hoja["properties"]["title"]: hoja["properties"]["sheetId"]
        for hoja in metadata.get("sheets", [])
    }


def crear_hojas_faltantes(
    sheets_service, spreadsheet_id: str, hojas_actuales: dict[str, int]
) -> dict[str, int]:
    """Agrega (batchUpdate) las hojas del esquema que aún no existen.

    Devuelve el mapa {nombre_hoja: sheetId} ya actualizado con las
    hojas nuevas.
    """
    faltantes = [
        nombre for nombre in ESQUEMA_HOJAS if nombre not in hojas_actuales
    ]
    if not faltantes:
        return hojas_actuales

    requests = [
        {"addSheet": {"properties": {"title": nombre}}} for nombre in faltantes
    ]
    respuesta = (
        sheets_service.spreadsheets()
        .batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests})
        .execute()
    )
    for resultado in respuesta.get("replies", []):
        propiedades = resultado.get("addSheet", {}).get("properties", {})
        if propiedades:
            hojas_actuales[propiedades["title"]] = propiedades["sheetId"]
            print(f"Hoja creada: {propiedades['title']}")

    # Si quedó la hoja default de Sheets ("Sheet1"/"Hoja 1") sin uso y ya
    # hay otras hojas del esquema, se elimina para dejar el archivo limpio
    # (un spreadsheet no puede quedar con cero hojas, por eso se borra al
    # final, después de crear las del esquema).
    hojas_default = {"Sheet1", "Hoja 1"}
    for nombre_default in hojas_default & hojas_actuales.keys():
        if nombre_default not in ESQUEMA_HOJAS and len(hojas_actuales) > 1:
            sheet_id_default = hojas_actuales.pop(nombre_default)
            sheets_service.spreadsheets().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={"requests": [{"deleteSheet": {"sheetId": sheet_id_default}}]},
            ).execute()
            print(f"Hoja por defecto '{nombre_default}' eliminada (no forma parte del esquema).")

    return hojas_actuales


def escribir_encabezados(sheets_service, spreadsheet_id: str) -> None:
    """Escribe (o re-escribe) la fila 1 de cada hoja con sus columnas.

    Reescribir encabezados en cada corrida es intencional y seguro: si el
    esquema evoluciona (ej. se agrega una columna), esto lo refleja sin
    intervención manual, sin tocar las filas de datos.
    """
    datos = []
    for nombre, definicion in ESQUEMA_HOJAS.items():
        datos.append(
            {
                "range": f"'{nombre}'!A1",
                "values": [definicion.columnas],
            }
        )
    sheets_service.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"valueInputOption": "RAW", "data": datos},
    ).execute()
    print("Encabezados escritos en todas las hojas del esquema.")


def formatear_encabezados(
    sheets_service, spreadsheet_id: str, hojas_actuales: dict[str, int]
) -> None:
    """Negrita + fila congelada en los encabezados (solo estética/usabilidad,
    no forma parte estricta del esquema de datos)."""
    requests = []
    for nombre in ESQUEMA_HOJAS:
        sheet_id = hojas_actuales[nombre]
        requests.append(
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "backgroundColor": {"red": 0.90, "green": 0.90, "blue": 0.90},
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,backgroundColor)",
                }
            }
        )
        requests.append(
            {
                "updateSheetProperties": {
                    "properties": {
                        "sheetId": sheet_id,
                        "gridProperties": {"frozenRowCount": 1},
                    },
                    "fields": "gridProperties.frozenRowCount",
                }
            }
        )
    sheets_service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id, body={"requests": requests}
    ).execute()


# ---------------------------------------------------------------------------
# Subtarea c: validaciones de datos (listas desplegables)
# ---------------------------------------------------------------------------
def aplicar_validaciones(
    sheets_service, spreadsheet_id: str, hojas_actuales: dict[str, int]
) -> None:
    requests = []
    for nombre, definicion in ESQUEMA_HOJAS.items():
        if not definicion.validaciones:
            continue
        sheet_id = hojas_actuales[nombre]
        for columna, valores_permitidos in definicion.validaciones.items():
            indice_columna = definicion.columnas.index(columna)
            requests.append(
                {
                    "setDataValidation": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": 1,  # fila 2 en adelante (bajo el encabezado)
                            "endRowIndex": FILAS_MAX_VALIDACION,
                            "startColumnIndex": indice_columna,
                            "endColumnIndex": indice_columna + 1,
                        },
                        "rule": {
                            "condition": {
                                "type": "ONE_OF_LIST",
                                "values": [
                                    {"userEnteredValue": valor}
                                    for valor in valores_permitidos
                                ],
                            },
                            "strict": True,
                            "showCustomUi": True,
                        },
                    }
                }
            )
    if not requests:
        return
    sheets_service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id, body={"requests": requests}
    ).execute()
    print("Validaciones de datos (listas desplegables) aplicadas.")


# ---------------------------------------------------------------------------
# Subtarea d: proteger encabezados
# ---------------------------------------------------------------------------
def proteger_encabezados(
    sheets_service, spreadsheet_id: str, hojas_actuales: dict[str, int]
) -> None:
    """Protege la fila 1 (encabezados) de cada hoja del esquema.

    Sin lista explícita de `editors`, la protección por defecto solo
    permite editar esa fila al propietario del archivo (la cuenta del
    negocio que lo creó vía OAuth) -- evita ediciones accidentales de
    encabezados por parte de colaboradores con acceso Editor.
    """
    # Primero se listan las protecciones existentes para no duplicarlas
    # en re-ejecuciones (idempotencia).
    metadata = (
        sheets_service.spreadsheets()
        .get(
            spreadsheetId=spreadsheet_id,
            fields="sheets(properties.sheetId,protectedRanges.range)",
        )
        .execute()
    )
    ya_protegidas: set[int] = set()
    for hoja in metadata.get("sheets", []):
        sheet_id = hoja["properties"]["sheetId"]
        for rango_protegido in hoja.get("protectedRanges", []):
            rango = rango_protegido.get("range", {})
            if rango.get("startRowIndex", -1) == 0 and rango.get("endRowIndex") == 1:
                ya_protegidas.add(sheet_id)

    requests = []
    for nombre in ESQUEMA_HOJAS:
        sheet_id = hojas_actuales[nombre]
        if sheet_id in ya_protegidas:
            continue
        requests.append(
            {
                "addProtectedRange": {
                    "protectedRange": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": 0,
                            "endRowIndex": 1,
                        },
                        "description": "Encabezados protegidos (Oasis Bot) - no editar",
                        "warningOnly": False,
                    }
                }
            }
        )
    if not requests:
        print("Encabezados ya estaban protegidos (sin cambios).")
        return
    sheets_service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id, body={"requests": requests}
    ).execute()
    print("Fila de encabezados protegida en todas las hojas del esquema.")


# ---------------------------------------------------------------------------
# Subtarea e: siembra de valores por defecto (Politicas, FAQ)
# ---------------------------------------------------------------------------
def sembrar_valores_por_defecto(sheets_service, spreadsheet_id: str) -> None:
    for nombre, definicion in ESQUEMA_HOJAS.items():
        if not definicion.filas_semilla:
            continue

        rango_datos = f"'{nombre}'!A2:Z"
        respuesta = (
            sheets_service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=rango_datos)
            .execute()
        )
        if respuesta.get("values"):
            # Ya hay datos (sembrados antes o cargados por los dueños):
            # no sobreescribir para no perder ediciones manuales.
            print(f"Hoja '{nombre}' ya tiene datos; se omite la siembra.")
            continue

        sheets_service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"'{nombre}'!A2",
            valueInputOption="RAW",
            body={"values": definicion.filas_semilla},
        ).execute()
        print(f"Hoja '{nombre}' sembrada con {len(definicion.filas_semilla)} fila(s) por defecto.")


# ---------------------------------------------------------------------------
# Subtarea f: compartir con la service account
# ---------------------------------------------------------------------------
def compartir_con_service_account(
    drive_service, spreadsheet_id: str, correo_service_account: str | None
) -> None:
    if not correo_service_account:
        print(
            "AVISO: no se entregó el correo de la service account "
            "(--service-account o GOOGLE_SERVICE_ACCOUNT_EMAIL). Se omite "
            "el paso de compartir -- ejecuta este script de nuevo cuando "
            "F1.3 (setup_gcp.sh) haya creado la service account."
        )
        return

    permisos_actuales = (
        drive_service.permissions()
        .list(fileId=spreadsheet_id, fields="permissions(id,emailAddress,role)")
        .execute()
        .get("permissions", [])
    )
    ya_compartido = any(
        permiso.get("emailAddress", "").lower() == correo_service_account.lower()
        for permiso in permisos_actuales
    )
    if ya_compartido:
        print(f"El spreadsheet ya estaba compartido con {correo_service_account}.")
        return

    drive_service.permissions().create(
        fileId=spreadsheet_id,
        body={
            "type": "user",
            "role": "writer",  # Editor -- ver Docs/desarrollo_tecnico.md §3.4
            "emailAddress": correo_service_account,
        },
        sendNotificationEmail=False,
        fields="id",
    ).execute()
    print(f"Spreadsheet compartido con la service account: {correo_service_account} (Editor).")


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------
def main() -> int:
    argumentos = parsear_argumentos()

    try:
        credenciales = obtener_credenciales()
    except CredencialesNoDisponiblesError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    sheets_service = build("sheets", "v4", credentials=credenciales)
    drive_service = build("drive", "v3", credentials=credenciales)

    try:
        spreadsheet_id = buscar_spreadsheet_existente(drive_service)
        if spreadsheet_id:
            print(f"Spreadsheet existente encontrado (id={spreadsheet_id}); se reutiliza.")
        else:
            spreadsheet_id = crear_spreadsheet(sheets_service)

        hojas_actuales = obtener_hojas_actuales(sheets_service, spreadsheet_id)
        hojas_actuales = crear_hojas_faltantes(sheets_service, spreadsheet_id, hojas_actuales)
        escribir_encabezados(sheets_service, spreadsheet_id)
        formatear_encabezados(sheets_service, spreadsheet_id, hojas_actuales)
        aplicar_validaciones(sheets_service, spreadsheet_id, hojas_actuales)
        proteger_encabezados(sheets_service, spreadsheet_id, hojas_actuales)
        sembrar_valores_por_defecto(sheets_service, spreadsheet_id)
        compartir_con_service_account(drive_service, spreadsheet_id, argumentos.service_account)
    except HttpError as error:
        print(f"ERROR de la API de Google: {error}", file=sys.stderr)
        return 1

    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
    print("\nListo. BD - Arriendo de Piezas aprovisionada.")
    print(f"URL: {url}")
    print(
        "Pendiente manual: los dueños deben cargar las filas reales en "
        "'Piezas' y revisar/ajustar 'Politicas' y 'FAQ' (ver TODOs "
        "sembrados). La columna id_calendario de 'Piezas' la completa "
        "F1.2 (setup_calendars.py)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
