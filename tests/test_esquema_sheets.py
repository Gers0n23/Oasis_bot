"""Pruebas de consistencia del esquema de hojas (scripts/esquema_sheets.py).

No requieren red ni credenciales: validan que la estructura declarativa
sea internamente consistente antes de que `setup_sheets.py` la use contra
la API real de Google Sheets (esa validación en vivo queda pendiente de
F1.0, ver Docs/TABLERO.md).
"""

from esquema_sheets import ESQUEMA_HOJAS, NOMBRE_SPREADSHEET

HOJAS_ESPERADAS_FASE_1 = {
    "Piezas",
    "Politicas",
    "FAQ",
    "Reservas",
    "Escalamientos",
    "Metricas_Modelos",
}


def test_nombre_spreadsheet_no_vacio():
    assert NOMBRE_SPREADSHEET == "BD - Arriendo de Piezas"


def test_esquema_incluye_todas_las_hojas_de_fase_1():
    assert HOJAS_ESPERADAS_FASE_1.issubset(ESQUEMA_HOJAS.keys())


def test_cada_hoja_tiene_columnas_no_vacias_y_sin_duplicados():
    for nombre, definicion in ESQUEMA_HOJAS.items():
        assert definicion.columnas, f"{nombre} no tiene columnas definidas"
        assert len(definicion.columnas) == len(set(definicion.columnas)), (
            f"{nombre} tiene columnas duplicadas: {definicion.columnas}"
        )


def test_columnas_con_validacion_existen_en_la_hoja():
    for nombre, definicion in ESQUEMA_HOJAS.items():
        for columna in definicion.validaciones:
            assert columna in definicion.columnas, (
                f"{nombre}: la columna '{columna}' tiene una validación "
                "pero no aparece en 'columnas'"
            )


def test_validaciones_no_tienen_valores_vacios_ni_duplicados():
    for nombre, definicion in ESQUEMA_HOJAS.items():
        for columna, valores in definicion.validaciones.items():
            assert valores, f"{nombre}.{columna}: lista de validación vacía"
            assert len(valores) == len(set(valores)), (
                f"{nombre}.{columna}: valores de validación duplicados"
            )


def test_filas_semilla_calzan_con_cantidad_de_columnas():
    for nombre, definicion in ESQUEMA_HOJAS.items():
        for fila in definicion.filas_semilla:
            assert len(fila) == len(definicion.columnas), (
                f"{nombre}: una fila semilla tiene {len(fila)} valores, "
                f"pero la hoja tiene {len(definicion.columnas)} columnas"
            )


def test_piezas_estado_tiene_valores_del_documento_tecnico():
    # Docs/desarrollo_tecnico.md §3.2 y §6.7: estado = activa / mantención
    # / inactiva. "inactiva" se agregó en F5.8 (Web App, regla de
    # integridad "Marcar inactiva en vez de borrar", técnico §6.7).
    assert set(ESQUEMA_HOJAS["Piezas"].validaciones["estado"]) == {
        "activa",
        "mantencion",
        "inactiva",
    }


def test_reservas_estado_tiene_valores_del_documento_tecnico():
    assert set(ESQUEMA_HOJAS["Reservas"].validaciones["estado"]) == {
        "prereserva",
        "confirmada",
        "finalizada",
        "cancelada",
    }


def test_politicas_y_faq_tienen_filas_semilla():
    assert ESQUEMA_HOJAS["Politicas"].filas_semilla, "Politicas debería sembrarse"
    assert ESQUEMA_HOJAS["FAQ"].filas_semilla, "FAQ debería sembrarse (aunque sea placeholder)"


def test_politicas_no_expone_direccion_exacta_real():
    # Regla de oro (§4.3): la dirección exacta nunca se entrega sin
    # confirmación humana. El valor sembrado por defecto debe ser un
    # recordatorio, no una dirección real.
    valores = dict(ESQUEMA_HOJAS["Politicas"].filas_semilla)
    assert "solo se entrega" in valores["direccion_exacta"].lower()


def test_multas_tiene_columnas_del_modelo_de_datos():
    # F5.16.c (técnico §6.7): las multas son una entidad separada de los
    # recibos/pagos, con su propia hoja y estados propios.
    assert ESQUEMA_HOJAS["Multas"].columnas == [
        "id_multa",
        "id_reserva",
        "id_pieza",
        "fecha_registro",
        "fecha_multa",
        "monto",
        "motivo",
        "estado",
        "registrado_por",
        "fecha_pago",
    ]


def test_multas_estado_tiene_valores_del_documento_tecnico():
    # Regla transversal "cancelar, no borrar" (técnico §6.7): una multa mal
    # registrada se anula, nunca se elimina la fila.
    assert set(ESQUEMA_HOJAS["Multas"].validaciones["estado"]) == {
        "pendiente",
        "pagada",
        "anulada",
    }


def test_clientes_tiene_columnas_del_documento_tecnico():
    # F5.17 (Web App, técnico §6.7): hoja adelantada de F4.2 solo para dar
    # soporte real a "alta de notas de cliente" — columnas EXACTAS de
    # técnico §3.2.
    assert ESQUEMA_HOJAS["Clientes"].columnas == [
        "telefono",
        "nombre",
        "canal_origen",
        "fecha_primer_contacto",
        "fecha_ultima_estadia",
        "num_estadias",
        "total_gastado",
        "modalidad_preferida",
        "pieza_preferida",
        "notas",
        "etiqueta",
        "consentimiento_marketing",
        "fecha_consentimiento",
    ]


def test_clientes_etiqueta_tiene_valores_del_documento_tecnico():
    assert set(ESQUEMA_HOJAS["Clientes"].validaciones["etiqueta"]) == {
        "frecuente",
        "vip",
        "moroso",
        "no_arrendar",
    }


def test_clientes_consentimiento_marketing_es_si_no():
    assert set(ESQUEMA_HOJAS["Clientes"].validaciones["consentimiento_marketing"]) == {
        "si",
        "no",
    }


def test_pagos_tiene_columnas_del_modelo_de_datos():
    # Corrección de diseño sobre F5.16.b (probado en vivo por el PO):
    # cada pago debe ser un registro individual y listable, no solo un
    # acumulado en Reservas.pagado_hasta ni una nota de texto libre.
    assert ESQUEMA_HOJAS["Pagos"].columnas == [
        "id_pago",
        "id_reserva",
        "id_pieza",
        "fecha_registro",
        "fecha_pago",
        "monto",
        "cubre_desde",
        "cubre_hasta",
        "registrado_por",
        "id_recibo_generado",
    ]
