"""Pruebas de la lógica de aprovisionamiento en scripts/setup_calendars.py.

Se mockean los servicios de la API de Google (Sheets/Calendar) para poder
ejercitar la lógica de idempotencia y construcción de requests SIN red ni
credenciales reales. La validación end-to-end contra una cuenta Google
real y piezas cargadas queda pendiente del PO (ver Docs/TABLERO.md, F1.2).
"""

from unittest.mock import MagicMock

from setup_calendars import (
    buscar_calendario_existente_por_nombre,
    columna_a_letra,
    compartir_calendario_con_service_account,
    crear_calendario,
    escribir_id_calendario,
    leer_piezas,
)

SPREADSHEET_ID = "id-de-prueba-123"


# ---------------------------------------------------------------------------
# leer_piezas
# ---------------------------------------------------------------------------
def _mock_sheets_values_piezas(filas):
    sheets_service = MagicMock()
    sheets_service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
        "values": filas
    }
    return sheets_service


def test_leer_piezas_devuelve_vacio_si_no_hay_filas():
    sheets_service = _mock_sheets_values_piezas([])
    assert leer_piezas(sheets_service, SPREADSHEET_ID) == []


def test_leer_piezas_omite_filas_sin_id_pieza():
    # Fila 2 (índice 0) sin id_pieza -> se omite; fila 3 sí tiene.
    fila_pieza = [""] * 17
    fila_pieza[0] = "P1"  # id_pieza
    fila_pieza[13] = "cal-id-1"  # id_calendario
    filas = [
        [""] * 17,
        fila_pieza,
    ]
    resultado = leer_piezas(sheets_service=_mock_sheets_values_piezas(filas), spreadsheet_id=SPREADSHEET_ID)
    assert len(resultado) == 1
    assert resultado[0]["fila"] == 3
    assert resultado[0]["id_pieza"] == "P1"
    assert resultado[0]["id_calendario"] == "cal-id-1"


def test_leer_piezas_id_calendario_vacio_si_fila_corta():
    # Fila con menos columnas de las que tiene el esquema (aún sin
    # id_calendario asignado) -- no debe lanzar excepción de índice.
    filas = [["P2", "Pieza 2"]]
    resultado = leer_piezas(_mock_sheets_values_piezas(filas), SPREADSHEET_ID)
    assert resultado == [{"fila": 2, "id_pieza": "P2", "id_calendario": ""}]


# ---------------------------------------------------------------------------
# escribir_id_calendario
# ---------------------------------------------------------------------------
def test_columna_a_letra():
    assert columna_a_letra(0) == "A"
    assert columna_a_letra(13) == "N"  # posición de id_calendario en el esquema


def test_escribir_id_calendario_usa_la_columna_correcta():
    sheets_service = MagicMock()
    escribir_id_calendario(sheets_service, SPREADSHEET_ID, fila=5, calendar_id="cal-xyz")

    _, kwargs = sheets_service.spreadsheets.return_value.values.return_value.update.call_args
    assert kwargs["range"] == "'Piezas'!N5"
    assert kwargs["body"]["values"] == [["cal-xyz"]]


# ---------------------------------------------------------------------------
# buscar_calendario_existente_por_nombre / crear_calendario
# ---------------------------------------------------------------------------
def test_buscar_calendario_existente_encuentra_por_nombre():
    calendar_service = MagicMock()
    calendar_service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": [{"id": "cal-1", "summary": "Pieza P1"}],
    }
    resultado = buscar_calendario_existente_por_nombre(calendar_service, "Pieza P1")
    assert resultado == "cal-1"


def test_buscar_calendario_existente_devuelve_none_si_no_hay():
    calendar_service = MagicMock()
    calendar_service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": [],
    }
    assert buscar_calendario_existente_por_nombre(calendar_service, "Pieza P1") is None


def test_buscar_calendario_existente_recorre_paginas():
    calendar_service = MagicMock()
    calendar_service.calendarList.return_value.list.return_value.execute.side_effect = [
        {"items": [{"id": "cal-otro", "summary": "Otro calendario"}], "nextPageToken": "pagina-2"},
        {"items": [{"id": "cal-2", "summary": "Pieza P2"}]},
    ]
    resultado = buscar_calendario_existente_por_nombre(calendar_service, "Pieza P2")
    assert resultado == "cal-2"


def test_crear_calendario_devuelve_el_id_creado():
    calendar_service = MagicMock()
    calendar_service.calendars.return_value.insert.return_value.execute.return_value = {
        "id": "cal-nuevo"
    }
    resultado = crear_calendario(calendar_service, "Pieza P3")
    assert resultado == "cal-nuevo"
    _, kwargs = calendar_service.calendars.return_value.insert.call_args
    assert kwargs["body"] == {"summary": "Pieza P3"}


# ---------------------------------------------------------------------------
# compartir_calendario_con_service_account
# ---------------------------------------------------------------------------
def test_compartir_calendario_omite_si_no_hay_correo():
    calendar_service = MagicMock()
    compartir_calendario_con_service_account(calendar_service, "cal-1", None)
    calendar_service.acl.return_value.insert.assert_not_called()


def test_compartir_calendario_no_duplica_si_ya_tiene_acl():
    calendar_service = MagicMock()
    correo = "agente-piezas@proyecto.iam.gserviceaccount.com"
    calendar_service.acl.return_value.list.return_value.execute.return_value = {
        "items": [{"scope": {"type": "user", "value": correo}, "role": "writer"}]
    }
    compartir_calendario_con_service_account(calendar_service, "cal-1", correo)
    calendar_service.acl.return_value.insert.assert_not_called()


def test_compartir_calendario_crea_acl_writer_si_no_existe():
    calendar_service = MagicMock()
    correo = "agente-piezas@proyecto.iam.gserviceaccount.com"
    calendar_service.acl.return_value.list.return_value.execute.return_value = {"items": []}

    compartir_calendario_con_service_account(calendar_service, "cal-1", correo)

    _, kwargs = calendar_service.acl.return_value.insert.call_args
    assert kwargs["calendarId"] == "cal-1"
    assert kwargs["body"]["role"] == "writer"
    assert kwargs["body"]["scope"] == {"type": "user", "value": correo}
