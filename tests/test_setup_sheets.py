"""Pruebas de la lógica de aprovisionamiento en scripts/setup_sheets.py.

Se mockean los servicios de la API de Google (Sheets/Drive) para poder
ejercitar la lógica de idempotencia y construcción de requests SIN red ni
credenciales reales. La validación end-to-end contra una cuenta Google
real queda pendiente de F1.0 (ver Docs/TABLERO.md, F1.1 subtarea h).
"""

from unittest.mock import MagicMock

from esquema_sheets import ESQUEMA_HOJAS
from setup_sheets import (
    aplicar_validaciones,
    buscar_spreadsheet_existente,
    compartir_con_service_account,
    proteger_encabezados,
    sembrar_valores_por_defecto,
)

SPREADSHEET_ID = "id-de-prueba-123"


def _mock_drive_files_list(archivos):
    drive_service = MagicMock()
    drive_service.files.return_value.list.return_value.execute.return_value = {
        "files": archivos
    }
    return drive_service


def test_buscar_spreadsheet_existente_encuentra_por_nombre():
    drive_service = _mock_drive_files_list(
        [{"id": SPREADSHEET_ID, "name": "BD - Arriendo de Piezas"}]
    )
    resultado = buscar_spreadsheet_existente(drive_service)
    assert resultado == SPREADSHEET_ID


def test_buscar_spreadsheet_existente_devuelve_none_si_no_hay():
    drive_service = _mock_drive_files_list([])
    assert buscar_spreadsheet_existente(drive_service) is None


def test_sembrar_omite_hojas_que_ya_tienen_datos():
    sheets_service = MagicMock()
    # Simula que 'Politicas' ya tiene filas cargadas (no debe reescribir).
    sheets_service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
        "values": [["check_in", "15:00 a 21:00"]]
    }

    sembrar_valores_por_defecto(sheets_service, SPREADSHEET_ID)

    sheets_service.spreadsheets.return_value.values.return_value.update.assert_not_called()


def test_sembrar_escribe_cuando_la_hoja_esta_vacia():
    sheets_service = MagicMock()
    sheets_service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {}

    sembrar_valores_por_defecto(sheets_service, SPREADSHEET_ID)

    # Debe intentar escribir tanto en Politicas como en FAQ (ambas con
    # filas_semilla definidas en el esquema).
    llamadas = sheets_service.spreadsheets.return_value.values.return_value.update.call_args_list
    rangos_escritos = {llamada.kwargs["range"] for llamada in llamadas}
    assert "'Politicas'!A2" in rangos_escritos
    assert "'FAQ'!A2" in rangos_escritos


def test_proteger_encabezados_no_duplica_proteccion_existente():
    sheets_service = MagicMock()
    hojas_actuales = {nombre: indice for indice, nombre in enumerate(ESQUEMA_HOJAS)}

    # Todas las hojas ya reportan una protección en la fila de encabezado.
    sheets_service.spreadsheets.return_value.get.return_value.execute.return_value = {
        "sheets": [
            {
                "properties": {"sheetId": sheet_id},
                "protectedRanges": [
                    {"range": {"startRowIndex": 0, "endRowIndex": 1}}
                ],
            }
            for sheet_id in hojas_actuales.values()
        ]
    }

    proteger_encabezados(sheets_service, SPREADSHEET_ID, hojas_actuales)

    sheets_service.spreadsheets.return_value.batchUpdate.assert_not_called()


def test_proteger_encabezados_protege_hojas_sin_proteccion():
    sheets_service = MagicMock()
    hojas_actuales = {nombre: indice for indice, nombre in enumerate(ESQUEMA_HOJAS)}

    sheets_service.spreadsheets.return_value.get.return_value.execute.return_value = {
        "sheets": [
            {"properties": {"sheetId": sheet_id}, "protectedRanges": []}
            for sheet_id in hojas_actuales.values()
        ]
    }

    proteger_encabezados(sheets_service, SPREADSHEET_ID, hojas_actuales)

    _, kwargs = sheets_service.spreadsheets.return_value.batchUpdate.call_args
    requests = kwargs["body"]["requests"]
    assert len(requests) == len(hojas_actuales)
    for request in requests:
        assert request["addProtectedRange"]["protectedRange"]["range"] == {
            "sheetId": request["addProtectedRange"]["protectedRange"]["range"]["sheetId"],
            "startRowIndex": 0,
            "endRowIndex": 1,
        }


def test_aplicar_validaciones_genera_una_request_por_columna_validada():
    sheets_service = MagicMock()
    hojas_actuales = {nombre: indice for indice, nombre in enumerate(ESQUEMA_HOJAS)}

    aplicar_validaciones(sheets_service, SPREADSHEET_ID, hojas_actuales)

    _, kwargs = sheets_service.spreadsheets.return_value.batchUpdate.call_args
    requests = kwargs["body"]["requests"]
    total_columnas_con_validacion = sum(
        len(definicion.validaciones) for definicion in ESQUEMA_HOJAS.values()
    )
    assert len(requests) == total_columnas_con_validacion

    # La validación de Piezas.estado debe restringirse a
    # activa/mantencion/inactiva (F5.8 agregó "inactiva").
    valores_estado_pieza = next(
        r["setDataValidation"]["rule"]["condition"]["values"]
        for r in requests
        if r["setDataValidation"]["range"]["sheetId"] == hojas_actuales["Piezas"]
    )
    assert {v["userEnteredValue"] for v in valores_estado_pieza} == {
        "activa",
        "mantencion",
        "inactiva",
    }


def test_compartir_omite_si_no_hay_correo():
    drive_service = MagicMock()
    compartir_con_service_account(drive_service, SPREADSHEET_ID, None)
    drive_service.permissions.return_value.create.assert_not_called()


def test_compartir_no_duplica_si_ya_esta_compartido():
    drive_service = MagicMock()
    correo = "agente-piezas@proyecto.iam.gserviceaccount.com"
    drive_service.permissions.return_value.list.return_value.execute.return_value = {
        "permissions": [{"id": "1", "emailAddress": correo, "role": "writer"}]
    }

    compartir_con_service_account(drive_service, SPREADSHEET_ID, correo)

    drive_service.permissions.return_value.create.assert_not_called()


def test_compartir_crea_permiso_editor_si_no_existe():
    drive_service = MagicMock()
    correo = "agente-piezas@proyecto.iam.gserviceaccount.com"
    drive_service.permissions.return_value.list.return_value.execute.return_value = {
        "permissions": []
    }

    compartir_con_service_account(drive_service, SPREADSHEET_ID, correo)

    _, kwargs = drive_service.permissions.return_value.create.call_args
    assert kwargs["body"]["role"] == "writer"
    assert kwargs["body"]["emailAddress"] == correo
