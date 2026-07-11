#!/usr/bin/env python3
"""Aprovisiona un calendario de Google Calendar por cada pieza registrada.

Referencia: Docs/desarrollo_tecnico.md §3.3 (disponibilidad / calendarios) y
§3.5 (aprovisionamiento automatizado). Tarjeta F1.2 de Docs/TABLERO.md.

Qué hace (idempotente: se puede volver a ejecutar sin romper nada):
    1. Ubica el spreadsheet "BD - Arriendo de Piezas" (creado por
       `setup_sheets.py`, F1.1) usando el OAuth de la cuenta del negocio.
    2. Lee la hoja `Piezas` y, por cada fila con `id_pieza` no vacío que
       todavía NO tenga `id_calendario`, crea un calendario nuevo
       ("Pieza {id_pieza}", ver §3.3 punto 1) -- a nombre de la cuenta del
       negocio, no de la service account, porque la dirección secreta
       iCal solo es visible en la UI del dueño real (§3.5).
    3. Comparte cada calendario con la service account del backend
       (permiso "Realizar cambios en eventos" = rol `writer` en la ACL de
       Calendar), si su correo está disponible.
    4. Escribe el `id_calendario` resultante de vuelta en la columna
       correspondiente de la hoja `Piezas` (elimina el copy-paste manual
       propenso a error, según §3.5).

Fuera de alcance (decisión de diseño, no automatizar -- ver §3.5): conectar
el iCal de cada calendario con Airbnb/Booking y copiar la dirección
secreta. Eso ocurre en las UIs de esas plataformas y sigue siendo un paso
manual del PO (tarjetas F1.4/F1.5).

Requisitos previos:
    - `python scripts/authorize.py` ya ejecutado (token de la cuenta del
      negocio con scope `calendar` -- ver `oauth_negocio.py`). Es la
      tarjeta F1.0, responsabilidad del PO.
    - `python scripts/setup_sheets.py` ya ejecutado (F1.1): debe existir
      el spreadsheet "BD - Arriendo de Piezas" con la hoja `Piezas`.

Ejecución:
    python scripts/setup_calendars.py
    python scripts/setup_calendars.py --service-account agente-piezas@proyecto.iam.gserviceaccount.com

    El correo de la service account también se puede fijar con la
    variable de entorno GOOGLE_SERVICE_ACCOUNT_EMAIL (la crea F1.3,
    `setup_gcp.sh`). Si no se entrega ninguna de las dos formas, el
    script igual crea los calendarios y escribe `id_calendario`, y solo
    omite el paso de compartir, avisándolo por consola (se puede volver
    a correr después para completar el compartido).

Caso borde esperado en esta etapa del proyecto: la hoja `Piezas` puede
estar vacía todavía (el PO no ha cargado piezas reales -- pendiente
manual de F1.1). El script detecta este caso, avisa por consola y
termina sin error (no falla ni exige piezas cargadas para poder
ejecutarse de prueba).

Nota de alcance (F1.2): este script NO se ha ejecutado contra una cuenta
Google real -- no hay credenciales del negocio ni piezas cargadas
disponibles en este entorno. El código quedó listo para que el PO lo
valide en vivo (ver scripts/README.md).
"""

from __future__ import annotations

import argparse
import os
import sys

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from esquema_sheets import ESQUEMA_HOJAS
from oauth_negocio import CredencialesNoDisponiblesError, obtener_credenciales
from setup_sheets import buscar_spreadsheet_existente

NOMBRE_HOJA_PIEZAS = "Piezas"


def parsear_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Crea un calendario de Google Calendar por pieza registrada en "
            "'Piezas' y escribe id_calendario de vuelta en la hoja "
            "(idempotente)."
        )
    )
    parser.add_argument(
        "--service-account",
        dest="service_account",
        default=os.environ.get("GOOGLE_SERVICE_ACCOUNT_EMAIL"),
        help=(
            "Correo de la service account con la que se comparte cada "
            "calendario (permiso 'Realizar cambios en eventos'). También "
            "se puede definir con la variable de entorno "
            "GOOGLE_SERVICE_ACCOUNT_EMAIL."
        ),
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Lectura de la hoja Piezas
# ---------------------------------------------------------------------------
def columna_a_letra(indice_columna: int) -> str:
    """Convierte un índice de columna 0-based a su letra en Sheets.

    Soporta hasta 26 columnas (A-Z), suficiente para el esquema actual de
    'Piezas' (17 columnas, ver esquema_sheets.py).
    """
    return chr(ord("A") + indice_columna)


def leer_piezas(sheets_service, spreadsheet_id: str) -> list[dict[str, str | int]]:
    """Lee las filas de datos de 'Piezas' y devuelve solo las que tienen
    `id_pieza` no vacío, con su número de fila real (1-indexado) y su
    `id_calendario` actual (vacío si aún no tiene).

    Filas vacías (ej. huecos dejados por el dueño al editar) se omiten.
    """
    columnas = ESQUEMA_HOJAS[NOMBRE_HOJA_PIEZAS].columnas
    indice_id_pieza = columnas.index("id_pieza")
    indice_id_calendario = columnas.index("id_calendario")

    respuesta = (
        sheets_service.spreadsheets()
        .values()
        .get(spreadsheetId=spreadsheet_id, range=f"'{NOMBRE_HOJA_PIEZAS}'!A2:Z")
        .execute()
    )
    filas = respuesta.get("values", [])

    piezas = []
    for indice, fila in enumerate(filas):
        numero_fila = indice + 2  # la fila 1 es el encabezado
        id_pieza = fila[indice_id_pieza].strip() if indice_id_pieza < len(fila) else ""
        if not id_pieza:
            continue
        id_calendario = (
            fila[indice_id_calendario].strip()
            if indice_id_calendario < len(fila)
            else ""
        )
        piezas.append(
            {"fila": numero_fila, "id_pieza": id_pieza, "id_calendario": id_calendario}
        )
    return piezas


def escribir_id_calendario(
    sheets_service, spreadsheet_id: str, fila: int, calendar_id: str
) -> None:
    columnas = ESQUEMA_HOJAS[NOMBRE_HOJA_PIEZAS].columnas
    indice_id_calendario = columnas.index("id_calendario")
    rango = f"'{NOMBRE_HOJA_PIEZAS}'!{columna_a_letra(indice_id_calendario)}{fila}"
    sheets_service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=rango,
        valueInputOption="RAW",
        body={"values": [[calendar_id]]},
    ).execute()
    print(f"id_calendario escrito en 'Piezas' fila {fila}: {calendar_id}")


# ---------------------------------------------------------------------------
# Creación/búsqueda de calendarios (idempotencia)
# ---------------------------------------------------------------------------
def buscar_calendario_existente_por_nombre(calendar_service, nombre: str) -> str | None:
    """Busca en el Calendar de la cuenta del negocio un calendario cuyo
    título (summary) coincida exactamente con `nombre`.

    Evita duplicar un calendario si una corrida anterior lo creó pero no
    alcanzó a escribir el id de vuelta en Sheets (ej. el script se
    interrumpió entre medio).
    """
    page_token = None
    while True:
        respuesta = (
            calendar_service.calendarList()
            .list(pageToken=page_token, fields="items(id,summary),nextPageToken")
            .execute()
        )
        for item in respuesta.get("items", []):
            if item.get("summary") == nombre:
                return item["id"]
        page_token = respuesta.get("nextPageToken")
        if not page_token:
            return None


def crear_calendario(calendar_service, nombre: str) -> str:
    """Crea el calendario a nombre de la cuenta del negocio que ejecuta
    este script vía OAuth (§3.3/§3.5: NUNCA a nombre de la service
    account, porque la dirección secreta iCal solo es visible en la UI
    del dueño real)."""
    respuesta = calendar_service.calendars().insert(body={"summary": nombre}).execute()
    calendar_id = respuesta["id"]
    print(f"Calendario creado: {nombre} (id={calendar_id})")
    return calendar_id


def compartir_calendario_con_service_account(
    calendar_service, calendar_id: str, correo_service_account: str | None
) -> None:
    """Comparte el calendario con la service account con permiso
    'Realizar cambios en eventos' (rol `writer` de la ACL de Calendar,
    ver §3.3 punto 6 y §3.4)."""
    if not correo_service_account:
        print(
            "AVISO: no se entregó el correo de la service account "
            "(--service-account o GOOGLE_SERVICE_ACCOUNT_EMAIL). Se omite "
            "el paso de compartir este calendario -- vuelve a ejecutar "
            "este script cuando tengas ese correo (ver F1.3, "
            "setup_gcp.sh)."
        )
        return

    reglas_actuales = (
        calendar_service.acl().list(calendarId=calendar_id).execute().get("items", [])
    )
    ya_compartido = any(
        regla.get("scope", {}).get("value", "").lower()
        == correo_service_account.lower()
        for regla in reglas_actuales
    )
    if ya_compartido:
        print(
            f"El calendario {calendar_id} ya estaba compartido con "
            f"{correo_service_account}."
        )
        return

    calendar_service.acl().insert(
        calendarId=calendar_id,
        body={"role": "writer", "scope": {"type": "user", "value": correo_service_account}},
    ).execute()
    print(
        f"Calendario {calendar_id} compartido con la service account: "
        f"{correo_service_account} (Realizar cambios en eventos)."
    )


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
    calendar_service = build("calendar", "v3", credentials=credenciales)

    try:
        spreadsheet_id = buscar_spreadsheet_existente(drive_service)
        if not spreadsheet_id:
            print(
                "ERROR: no se encontró el spreadsheet 'BD - Arriendo de "
                "Piezas'. Ejecuta primero: python scripts/setup_sheets.py "
                "(tarjeta F1.1).",
                file=sys.stderr,
            )
            return 1

        piezas = leer_piezas(sheets_service, spreadsheet_id)
        if not piezas:
            print(
                "AVISO: la hoja 'Piezas' no tiene filas cargadas todavía "
                "(pendiente manual del PO, ver F1.1). No hay calendarios "
                "que crear en esta corrida; vuelve a ejecutar este script "
                "una vez que las piezas reales estén cargadas."
            )
            return 0

        creados = 0
        ya_tenian = 0
        for pieza in piezas:
            if pieza["id_calendario"]:
                print(
                    f"Pieza {pieza['id_pieza']} ya tiene id_calendario "
                    f"({pieza['id_calendario']}); se omite."
                )
                ya_tenian += 1
                continue

            nombre_calendario = f"Pieza {pieza['id_pieza']}"
            calendar_id = buscar_calendario_existente_por_nombre(
                calendar_service, nombre_calendario
            )
            if calendar_id:
                print(
                    f"Calendario '{nombre_calendario}' ya existía "
                    f"(id={calendar_id}); se reutiliza."
                )
            else:
                calendar_id = crear_calendario(calendar_service, nombre_calendario)

            compartir_calendario_con_service_account(
                calendar_service, calendar_id, argumentos.service_account
            )
            escribir_id_calendario(
                sheets_service, spreadsheet_id, pieza["fila"], calendar_id
            )
            creados += 1
    except HttpError as error:
        print(f"ERROR de la API de Google: {error}", file=sys.stderr)
        return 1

    print(
        f"\nListo. {creados} calendario(s) aprovisionado(s), "
        f"{ya_tenian} pieza(s) ya tenían id_calendario."
    )
    print(
        "Pendiente manual (fuera de alcance, decisión de diseño §3.5): "
        "conectar el iCal de cada calendario con Airbnb/Booking desde su "
        "UI y copiar la dirección secreta -- eso ocurre en las tarjetas "
        "F1.4/F1.5."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
