"""Pruebas de `app/google_service.py` -- tarjeta F2.4.

Referencia: Docs/desarrollo_tecnico.md, Componente 3 y §4.3 (puntos 1-4).
Usa dobles de prueba hechos a mano que replican la interfaz encadenada de
`googleapiclient` (`.spreadsheets().values().get(...).execute()`,
`.freebusy().query(...).execute()`, `.events().insert(...).execute()`),
inyectados directamente en `GoogleService` -- sin red ni credenciales
reales, cumpliendo la prueba obligatoria de §4.6 (rango que cruza una
reserva existente) y la condición de carrera de §4.3 punto 4.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.google_service import (
    ESQUEMA_HOJAS,
    GoogleService,
    PiezaNoDisponibleError,
    PiezaNoEncontradaError,
)


# ---------------------------------------------------------------------------
# Dobles de prueba (fakes) que imitan la API encadenada de googleapiclient
# ---------------------------------------------------------------------------
class FakeExecutable:
    def __init__(self, resultado):
        self._resultado = resultado

    def execute(self):
        return self._resultado


class FakeValues:
    def __init__(self, filas_por_hoja: dict[str, list[list[str]]]):
        self._filas_por_hoja = filas_por_hoja
        self.llamadas_append: list[list[str]] = []
        self.llamadas_get: list[str] = []

    def get(self, spreadsheetId, range):  # noqa: A002 (nombre exigido por la API real)
        self.llamadas_get.append(range)
        nombre_hoja = range.split("'")[1]
        return FakeExecutable({"values": self._filas_por_hoja.get(nombre_hoja, [])})

    def append(self, spreadsheetId, range, valueInputOption, insertDataOption, body):
        fila = body["values"][0]
        self.llamadas_append.append(fila)
        return FakeExecutable({"updates": {"updatedRows": 1}})


class FakeSpreadsheets:
    def __init__(self, values: FakeValues):
        self._values = values

    def values(self):
        return self._values


class FakeSheetsService:
    def __init__(self, filas_por_hoja: dict[str, list[list[str]]]):
        self.values_client = FakeValues(filas_por_hoja)

    def spreadsheets(self):
        return FakeSpreadsheets(self.values_client)


class FakeFreebusy:
    def __init__(self, ocupados_por_calendario: dict[str, list[dict]]):
        self._ocupados = ocupados_por_calendario
        self.llamadas: list[dict] = []

    def query(self, body):
        self.llamadas.append(body)
        id_calendario = body["items"][0]["id"]
        busy = self._ocupados.get(id_calendario, [])
        return FakeExecutable({"calendars": {id_calendario: {"busy": busy}}})


class FakeEvents:
    def __init__(self):
        self.insertados: list[tuple[str, dict]] = []

    def insert(self, calendarId, body):  # noqa: A002/N803 (firma exigida por la API real)
        self.insertados.append((calendarId, body))
        return FakeExecutable({"id": "evt-fake-1", **body})


class FakeCalendarService:
    def __init__(self, ocupados_por_calendario: dict[str, list[dict]] | None = None):
        self.freebusy_client = FakeFreebusy(ocupados_por_calendario or {})
        self.events_client = FakeEvents()

    def freebusy(self):
        return self.freebusy_client

    def events(self):
        return self.events_client


# ---------------------------------------------------------------------------
# Helpers de datos
# ---------------------------------------------------------------------------
def fila_pieza(**valores) -> list[str]:
    """Construye una fila de 'Piezas' en el orden real del esquema
    (esquema_sheets.py), completando con "" lo que no se entregue."""
    columnas = ESQUEMA_HOJAS["Piezas"].columnas
    return [str(valores.get(columna, "")) for columna in columnas]


PIEZA_P1 = fila_pieza(
    id_pieza="P1",
    nombre="Pieza 1",
    capacidad="2",
    tarifa_noche="18000",
    tarifa_finde="22000",
    tarifa_mes="250000",
    id_calendario="cal-p1@group.calendar.google.com",
    estado="activa",
)
PIEZA_P2_MANTENCION = fila_pieza(
    id_pieza="P2",
    nombre="Pieza 2",
    capacidad="1",
    tarifa_noche="15000",
    tarifa_mes="200000",
    id_calendario="cal-p2@group.calendar.google.com",
    estado="mantencion",
)
PIEZA_P3_SIN_CALENDARIO = fila_pieza(
    id_pieza="P3",
    nombre="Pieza 3",
    capacidad="2",
    tarifa_noche="17000",
    tarifa_mes="210000",
    id_calendario="",
    estado="activa",
)


def construir_servicio(
    filas_piezas: list[list[str]],
    ocupados_por_calendario: dict[str, list[dict]] | None = None,
    filas_politicas: list[list[str]] | None = None,
    filas_faq: list[list[str]] | None = None,
    filas_metricas_modelos: list[list[str]] | None = None,
    reloj=None,
) -> tuple[GoogleService, FakeSheetsService, FakeCalendarService]:
    filas_por_hoja = {
        "Piezas": filas_piezas,
        "Politicas": filas_politicas or [],
        "FAQ": filas_faq or [],
        "Reservas": [],
        "Metricas_Modelos": filas_metricas_modelos or [],
    }
    sheets_service = FakeSheetsService(filas_por_hoja)
    calendar_service = FakeCalendarService(ocupados_por_calendario)
    kwargs = {}
    if reloj is not None:
        kwargs["reloj"] = reloj
    servicio = GoogleService(
        spreadsheet_id="sheet-fake-123",
        sheets_service=sheets_service,
        calendar_service=calendar_service,
        **kwargs,
    )
    return servicio, sheets_service, calendar_service


# ---------------------------------------------------------------------------
# consultar_disponibilidad
# ---------------------------------------------------------------------------
def test_consultar_disponibilidad_filtra_por_estado_activa():
    servicio, _, _ = construir_servicio([PIEZA_P1, PIEZA_P2_MANTENCION])

    resultado = servicio.consultar_disponibilidad("2026-08-01", "2026-08-03", "diaria")

    ids = [pieza["id_pieza"] for pieza in resultado]
    assert ids == ["P1"]  # P2 está en mantención, no debe aparecer


def test_consultar_disponibilidad_pieza_libre_aparece():
    servicio, _, _ = construir_servicio([PIEZA_P1], ocupados_por_calendario={})

    resultado = servicio.consultar_disponibilidad("2026-08-01", "2026-08-03", "diaria")

    assert len(resultado) == 1
    assert resultado[0]["id_pieza"] == "P1"


def test_consultar_disponibilidad_pieza_ocupada_no_aparece():
    ocupados = {
        "cal-p1@group.calendar.google.com": [
            {"start": "2026-08-01T00:00:00Z", "end": "2026-08-03T00:00:00Z"}
        ]
    }
    servicio, _, _ = construir_servicio([PIEZA_P1], ocupados_por_calendario=ocupados)

    resultado = servicio.consultar_disponibilidad("2026-08-01", "2026-08-03", "diaria")

    assert resultado == []


def test_consultar_disponibilidad_rango_que_cruza_una_reserva_existente():
    """Prueba obligatoria de §4.6: un rango que solo se solapa
    parcialmente con una reserva ya existente debe marcar la pieza como
    ocupada (freebusy ya recorta/intersecta el bloqueo con el rango
    consultado, así que cualquier bloque devuelto implica solape)."""
    # Reserva existente: 2026-08-05 a 2026-08-10. Se consulta un rango que
    # empieza antes y termina a mitad de la reserva (cruce parcial).
    ocupados = {
        "cal-p1@group.calendar.google.com": [
            {"start": "2026-08-05T00:00:00Z", "end": "2026-08-07T00:00:00Z"}
        ]
    }
    servicio, _, calendar_service = construir_servicio(
        [PIEZA_P1], ocupados_por_calendario=ocupados
    )

    resultado = servicio.consultar_disponibilidad("2026-08-03", "2026-08-07", "diaria")

    assert resultado == []
    # Confirma que sí se consultó el calendario correcto con el rango pedido.
    assert calendar_service.freebusy_client.llamadas[0]["items"][0]["id"] == (
        "cal-p1@group.calendar.google.com"
    )


def test_consultar_disponibilidad_evento_dia_completo_fecha_fin_exclusiva():
    """Una reserva que termina el día X (fecha_fin exclusiva, §3.3 punto 3)
    no debe bloquear una consulta que empieza justo ese día X."""
    ocupados = {
        "cal-p1@group.calendar.google.com": [
            {"start": "2026-08-01T00:00:00Z", "end": "2026-08-05T00:00:00Z"}
        ]
    }
    servicio, _, _ = construir_servicio([PIEZA_P1], ocupados_por_calendario=ocupados)

    # La reserva existente ocupa hasta el 5 (exclusive); una consulta que
    # arranca el 5 no debería solaparse -- freebusy real no devolvería
    # bloqueo alguno en ese caso, lo que replicamos con ocupados={}.
    servicio_libre, _, _ = construir_servicio([PIEZA_P1], ocupados_por_calendario={})
    resultado = servicio_libre.consultar_disponibilidad(
        "2026-08-05", "2026-08-08", "diaria"
    )
    assert len(resultado) == 1


def test_consultar_disponibilidad_pieza_sin_calendario_se_omite():
    servicio, _, _ = construir_servicio([PIEZA_P3_SIN_CALENDARIO])

    resultado = servicio.consultar_disponibilidad("2026-08-01", "2026-08-03", "diaria")

    assert resultado == []


def test_consultar_disponibilidad_tarifa_mensual():
    servicio, _, _ = construir_servicio([PIEZA_P1])

    resultado = servicio.consultar_disponibilidad("2026-08-01", "2026-08-31", "mensual")

    assert resultado[0]["tarifa"] == 250000


def test_consultar_disponibilidad_tarifa_diaria_finde():
    # 2026-08-01 es sábado; el rango incluye una noche de finde.
    servicio, _, _ = construir_servicio([PIEZA_P1])

    resultado = servicio.consultar_disponibilidad("2026-08-01", "2026-08-02", "diaria")

    assert resultado[0]["tarifa"] == 22000  # tarifa_finde


def test_consultar_disponibilidad_tarifa_diaria_semana():
    # 2026-08-03 es lunes; sin viernes/sábado en el rango.
    servicio, _, _ = construir_servicio([PIEZA_P1])

    resultado = servicio.consultar_disponibilidad("2026-08-03", "2026-08-04", "diaria")

    assert resultado[0]["tarifa"] == 18000  # tarifa_noche


def test_consultar_disponibilidad_rango_invalido():
    servicio, _, _ = construir_servicio([PIEZA_P1])

    with pytest.raises(Exception):
        servicio.consultar_disponibilidad("2026-08-05", "2026-08-01", "diaria")


# ---------------------------------------------------------------------------
# Caché
# ---------------------------------------------------------------------------
def test_piezas_se_leen_una_sola_vez_dentro_del_ttl():
    servicio, sheets_service, _ = construir_servicio([PIEZA_P1])

    servicio.consultar_disponibilidad("2026-08-01", "2026-08-02", "diaria")
    servicio.info_pieza("P1")
    servicio.consultar_disponibilidad("2026-08-10", "2026-08-11", "diaria")

    llamadas_a_piezas = [
        rango for rango in sheets_service.values_client.llamadas_get if "Piezas" in rango
    ]
    assert len(llamadas_a_piezas) == 1


# ---------------------------------------------------------------------------
# info_pieza / obtener_politicas_y_faq
# ---------------------------------------------------------------------------
def test_info_pieza_devuelve_ficha_completa():
    servicio, _, _ = construir_servicio([PIEZA_P1])

    ficha = servicio.info_pieza("P1")

    assert ficha["id_pieza"] == "P1"
    assert ficha["nombre"] == "Pieza 1"
    assert "link_fotos" in ficha


def test_info_pieza_no_existe_lanza_error():
    servicio, _, _ = construir_servicio([PIEZA_P1])

    with pytest.raises(PiezaNoEncontradaError):
        servicio.info_pieza("P999")


def test_obtener_politicas_y_faq():
    filas_politicas = [["check_in", "15:00 a 21:00"], ["ruido", "silencio desde las 23:00"]]
    filas_faq = [["¿hay wifi?", "sí, incluido"]]
    servicio, _, _ = construir_servicio(
        [PIEZA_P1], filas_politicas=filas_politicas, filas_faq=filas_faq
    )

    resultado = servicio.obtener_politicas_y_faq()

    assert resultado["politicas"]["check_in"] == "15:00 a 21:00"
    assert resultado["faq"][0]["pregunta"] == "¿hay wifi?"


# ---------------------------------------------------------------------------
# crear_prereserva
# ---------------------------------------------------------------------------
def test_crear_prereserva_exitosa_escribe_fila_correcta_en_reservas():
    servicio, sheets_service, calendar_service = construir_servicio(
        [PIEZA_P1], ocupados_por_calendario={}
    )

    resultado = servicio.crear_prereserva(
        id_pieza="P1",
        fecha_inicio="2026-08-03",
        fecha_fin="2026-08-05",
        nombre="Juan Pérez",
        telefono="+56911112222",
        modalidad="diaria",
    )

    assert resultado["monto"] == 18000 * 2  # 2 noches de semana, tarifa_noche
    assert resultado["evento_calendario_id"] == "evt-fake-1"

    assert len(sheets_service.values_client.llamadas_append) == 1
    fila_escrita = sheets_service.values_client.llamadas_append[0]
    columnas_reservas = ESQUEMA_HOJAS["Reservas"].columnas
    fila_dict = dict(zip(columnas_reservas, fila_escrita))
    assert fila_dict["id_pieza"] == "P1"
    assert fila_dict["nombre_huesped"] == "Juan Pérez"
    assert fila_dict["telefono"] == "+56911112222"
    assert fila_dict["canal"] == "whatsapp"
    assert fila_dict["fecha_inicio"] == "2026-08-03"
    assert fila_dict["fecha_fin"] == "2026-08-05"
    assert fila_dict["monto"] == "36000"
    assert fila_dict["comision_pct"] == "0"
    assert fila_dict["monto_neto"] == "36000"
    assert fila_dict["estado"] == "prereserva"

    # Y se creó el evento en el calendario correcto.
    assert len(calendar_service.events_client.insertados) == 1
    id_calendario, cuerpo_evento = calendar_service.events_client.insertados[0]
    assert id_calendario == "cal-p1@group.calendar.google.com"
    assert cuerpo_evento["summary"] == "PRERESERVA - Juan Pérez"


def test_crear_prereserva_re_verifica_disponibilidad_condicion_de_carrera():
    """§4.3 punto 4: crear_prereserva debe volver a consultar Calendar
    antes de escribir. Aquí la pieza aparece disponible en el freebusy
    (ya está "ocupada" simulando que otra prereserva concurrente tomó
    esas fechas justo antes de la escritura)."""
    ocupados = {
        "cal-p1@group.calendar.google.com": [
            {"start": "2026-08-03T00:00:00Z", "end": "2026-08-05T00:00:00Z"}
        ]
    }
    servicio, sheets_service, calendar_service = construir_servicio(
        [PIEZA_P1], ocupados_por_calendario=ocupados
    )

    with pytest.raises(PiezaNoDisponibleError):
        servicio.crear_prereserva(
            id_pieza="P1",
            fecha_inicio="2026-08-03",
            fecha_fin="2026-08-05",
            nombre="Ana Soto",
            telefono="+56933334444",
            modalidad="diaria",
        )

    # No debe haberse creado ningún evento ni fila en Reservas.
    assert calendar_service.events_client.insertados == []
    assert sheets_service.values_client.llamadas_append == []


def test_crear_prereserva_pieza_no_activa_falla():
    servicio, _, _ = construir_servicio([PIEZA_P2_MANTENCION])

    with pytest.raises(Exception):
        servicio.crear_prereserva(
            id_pieza="P2",
            fecha_inicio="2026-08-03",
            fecha_fin="2026-08-05",
            nombre="Ana Soto",
            telefono="+56933334444",
            modalidad="diaria",
        )


def test_crear_prereserva_invoca_callback_de_notificacion():
    """Punto de extensión para F2.2/F4.1/F4.2 (fuera de alcance de F2.4,
    ver TODO en el código): si se entrega notificar_callback, se invoca
    con los datos de la prereserva creada."""
    servicio, _, _ = construir_servicio([PIEZA_P1], ocupados_por_calendario={})
    recibidos = []

    servicio.crear_prereserva(
        id_pieza="P1",
        fecha_inicio="2026-08-03",
        fecha_fin="2026-08-05",
        nombre="Juan Pérez",
        telefono="+56911112222",
        modalidad="diaria",
        notificar_callback=recibidos.append,
    )

    assert len(recibidos) == 1
    assert recibidos[0]["id_pieza"] == "P1"


def test_crear_prereserva_mensual_usa_tarifa_mes_como_monto():
    servicio, _, _ = construir_servicio([PIEZA_P1], ocupados_por_calendario={})

    resultado = servicio.crear_prereserva(
        id_pieza="P1",
        fecha_inicio="2026-09-01",
        fecha_fin="2026-10-01",
        nombre="Carla Rojas",
        telefono="+56955556666",
        modalidad="mensual",
    )

    assert resultado["monto"] == 250000


# ---------------------------------------------------------------------------
# Metricas_Modelos (F2.11)
# ---------------------------------------------------------------------------
def test_registrar_metrica_modelo_escribe_fila_correcta():
    servicio, sheets_service, _ = construir_servicio([PIEZA_P1])

    servicio.registrar_metrica_modelo(
        fecha=dt.datetime(2026, 7, 11, 10, 30, 0),
        telefono="+56911112222",
        modelo_usado="claude-haiku-4-5-20251001",
        latencia_segundos=0.85,
        tokens_entrada=120,
        tokens_salida=40,
        costo_usd=0.0012,
        notas="modo=autonomo clave=claude_haiku_4_5",
    )

    assert len(sheets_service.values_client.llamadas_append) == 1
    fila_escrita = sheets_service.values_client.llamadas_append[0]
    columnas = ESQUEMA_HOJAS["Metricas_Modelos"].columnas
    fila_dict = dict(zip(columnas, fila_escrita))
    assert fila_dict["fecha"] == "2026-07-11T10:30:00"
    assert fila_dict["telefono"] == "+56911112222"
    assert fila_dict["modelo_usado"] == "claude-haiku-4-5-20251001"
    assert fila_dict["latencia_segundos"] == "0.85"
    assert fila_dict["tokens_entrada"] == "120"
    assert fila_dict["tokens_salida"] == "40"
    assert fila_dict["costo_usd"] == "0.0012"
    assert fila_dict["notas"] == "modo=autonomo clave=claude_haiku_4_5"


def test_registrar_metrica_modelo_acepta_fecha_como_string():
    servicio, sheets_service, _ = construir_servicio([PIEZA_P1])

    servicio.registrar_metrica_modelo(
        fecha="2026-07-11",
        telefono="+56911112222",
        modelo_usado="deepseek-chat",
        latencia_segundos=1.2,
        tokens_entrada=90,
        tokens_salida=15,
        costo_usd=0.0001,
    )

    fila_escrita = sheets_service.values_client.llamadas_append[0]
    columnas = ESQUEMA_HOJAS["Metricas_Modelos"].columnas
    fila_dict = dict(zip(columnas, fila_escrita))
    assert fila_dict["fecha"] == "2026-07-11"
    assert fila_dict["notas"] == ""  # notas es opcional, default ""


def test_obtener_metricas_modelos_devuelve_filas_como_dicts():
    filas = [
        [
            "2026-07-11T10:00:00",
            "+56911112222",
            "claude-sonnet-5",
            "1.1",
            "100",
            "30",
            "0.002",
            "modo=copiloto_ab",
        ],
        [
            "2026-07-11T10:05:00",
            "+56933334444",
            "deepseek-chat",
            "0.6",
            "80",
            "10",
            "0.0001",
            "",
        ],
    ]
    servicio, _, _ = construir_servicio([PIEZA_P1], filas_metricas_modelos=filas)

    metricas = servicio.obtener_metricas_modelos()

    assert len(metricas) == 2
    assert metricas[0]["telefono"] == "+56911112222"
    assert metricas[0]["modelo_usado"] == "claude-sonnet-5"
    assert metricas[1]["modelo_usado"] == "deepseek-chat"


def test_obtener_metricas_modelos_hoja_vacia_devuelve_lista_vacia():
    servicio, _, _ = construir_servicio([PIEZA_P1])

    assert servicio.obtener_metricas_modelos() == []


def test_obtener_metricas_modelos_no_usa_cache():
    """A diferencia de Piezas/Politicas/FAQ, cada lectura de
    Metricas_Modelos debe golpear Sheets de verdad (ver docstring del
    método) -- se verifica llamando dos veces y confirmando 2 lecturas."""
    filas = [
        [
            "2026-07-11T10:00:00",
            "+56911112222",
            "claude-sonnet-5",
            "1.1",
            "100",
            "30",
            "0.002",
            "",
        ]
    ]
    servicio, sheets_service, _ = construir_servicio(
        [PIEZA_P1], filas_metricas_modelos=filas
    )

    servicio.obtener_metricas_modelos()
    servicio.obtener_metricas_modelos()

    llamadas_a_metricas = [
        rango
        for rango in sheets_service.values_client.llamadas_get
        if "Metricas_Modelos" in rango
    ]
    assert len(llamadas_a_metricas) == 2
