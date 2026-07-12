"""Pruebas de `app/copiloto_ab.py` -- tarjeta F2.8 (Modo Copiloto A/B).

Referencia: Docs/desarrollo_tecnico.md §4.5. Sin red ni API keys reales:
los 3 proveedores se sustituyen por dobles de prueba (`FakeProveedorLLM`),
inyectados vía `fabrica_proveedor` en `crear_agentes_comparativa_ab`. El
canal real de WhatsApp (F2.2) no existe todavía -- se prueba el punto de
extensión `notificar_callback` (patrón ya usado en F2.4/F2.5/F2.7), no un
envío real.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.copiloto_ab import (
    MODELOS_COMPARATIVA_AB,
    ComparacionCopilotoAB,
    ModoCopilotoAB,
    RespuestaComparativa,
    crear_agentes_comparativa_ab,
    notificar_con_metricas,
    notificar_por_log,
    registrar_metricas_en_sheets,
)
from app.llm_service import (
    ConfiguracionAgente,
    LlamadaTool,
    RespuestaLLM,
)


# ---------------------------------------------------------------------------
# Dobles de prueba (mismo patrón que tests/test_llm_service.py)
# ---------------------------------------------------------------------------
class FakeGoogleService:
    def __init__(self):
        self.llamadas: list[tuple[str, dict]] = []
        self.consultar_disponibilidad_resultado = []
        self.info_pieza_resultado = {"id_pieza": "P1", "nombre": "Pieza 1"}
        self.crear_prereserva_resultado = {"id_reserva": "abc123"}
        self.obtener_politicas_y_faq_resultado = {"politicas": {}, "faq": []}
        self.metricas_registradas: list[dict] = []

    def consultar_disponibilidad(self, **kwargs):
        self.llamadas.append(("consultar_disponibilidad", kwargs))
        return self.consultar_disponibilidad_resultado

    def info_pieza(self, **kwargs):
        self.llamadas.append(("info_pieza", kwargs))
        return self.info_pieza_resultado

    def obtener_politicas_y_faq(self, **kwargs):
        self.llamadas.append(("obtener_politicas_y_faq", kwargs))
        return self.obtener_politicas_y_faq_resultado

    def crear_prereserva(self, **kwargs):
        self.llamadas.append(("crear_prereserva", kwargs))
        return self.crear_prereserva_resultado

    def registrar_metrica_modelo(self, **kwargs):
        self.llamadas.append(("registrar_metrica_modelo", kwargs))
        self.metricas_registradas.append(kwargs)


class FakeProveedorLLM:
    """Doble de `ProveedorLLM` con `nombre_proveedor` configurable, para
    poder distinguir Sonnet/Haiku/DeepSeek en la comparación."""

    def __init__(self, nombre_proveedor: str, guion: list[RespuestaLLM]):
        self.nombre_proveedor = nombre_proveedor
        self._guion = list(guion)
        self.invocaciones = 0

    def invocar(self, system_prompt, mensajes, tools, *args, **kwargs):
        self.invocaciones += 1
        if not self._guion:
            raise AssertionError("FakeProveedorLLM: se agotó el guion de respuestas")
        return self._guion.pop(0)


def _fabrica_proveedor_fake(respuestas_por_modelo: dict[str, list[RespuestaLLM]]):
    """Arma una `fabrica_proveedor` compatible con la firma de
    `crear_proveedor_llm(nombre_proveedor, modelo=...)`, devolviendo un
    `FakeProveedorLLM` distinto por cada modelo de `MODELOS_COMPARATIVA_AB`."""

    def _fabrica(nombre_proveedor: str, modelo: str) -> FakeProveedorLLM:
        guion = respuestas_por_modelo[modelo]
        return FakeProveedorLLM(nombre_proveedor, guion)

    return _fabrica


def _respuestas_simples_por_modelo() -> dict[str, list[RespuestaLLM]]:
    return {
        modelo: [
            RespuestaLLM(
                texto=f"Respuesta de {clave_modelo}",
                modelo=modelo,
                tokens_entrada=100,
                tokens_salida=20,
            )
        ]
        for clave_modelo, _proveedor, modelo in MODELOS_COMPARATIVA_AB
    }


# ---------------------------------------------------------------------------
# crear_agentes_comparativa_ab
# ---------------------------------------------------------------------------
def test_crear_agentes_comparativa_ab_instancia_los_3_modelos():
    google_service = FakeGoogleService()
    agentes = crear_agentes_comparativa_ab(
        google_service,
        fabrica_proveedor=_fabrica_proveedor_fake(_respuestas_simples_por_modelo()),
    )

    assert set(agentes.keys()) == {clave for clave, _, _ in MODELOS_COMPARATIVA_AB}
    for clave_modelo, nombre_proveedor, _modelo in MODELOS_COMPARATIVA_AB:
        assert agentes[clave_modelo].proveedor.nombre_proveedor == nombre_proveedor


def test_crear_agentes_comparativa_ab_usa_ejecutor_tools_en_modo_simulado():
    """Caso central de la tarjeta: si el LLM decide crear una prereserva,
    NO debe escribirse de verdad en GoogleService (evita 3 escrituras
    duplicadas por una sola consulta del cliente, ver docstring del
    módulo)."""
    google_service = FakeGoogleService()
    llamada_tool = LlamadaTool(
        id_llamada="toolu_1",
        nombre="crear_prereserva",
        argumentos={
            "id_pieza": "P1",
            "fecha_inicio": "2026-08-01",
            "fecha_fin": "2026-08-03",
            "nombre": "Juan Pérez",
            "telefono": "+56911111111",
            "modalidad": "diaria",
        },
    )
    respuestas_por_modelo = {
        modelo: [
            RespuestaLLM(
                texto="", llamadas_tool=[llamada_tool], modelo=modelo
            ),
            RespuestaLLM(texto="Listo, creé tu prereserva.", modelo=modelo),
        ]
        for _clave, _proveedor, modelo in MODELOS_COMPARATIVA_AB
    }
    agentes = crear_agentes_comparativa_ab(
        google_service,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )

    for agente in agentes.values():
        agente.procesar_mensaje([], "quiero arrendar del 1 al 3 de agosto")

    # crear_prereserva se llamó 0 veces en GoogleService real -- las 3
    # ejecuciones quedaron simuladas (simular_prereserva=True).
    llamadas_crear_prereserva = [
        llamada for llamada in google_service.llamadas if llamada[0] == "crear_prereserva"
    ]
    assert llamadas_crear_prereserva == []


# ---------------------------------------------------------------------------
# ModoCopilotoAB.procesar
# ---------------------------------------------------------------------------
def test_modo_copiloto_ab_procesa_mismo_historial_en_los_3_agentes():
    google_service = FakeGoogleService()
    agentes = crear_agentes_comparativa_ab(
        google_service,
        fabrica_proveedor=_fabrica_proveedor_fake(_respuestas_simples_por_modelo()),
    )
    comparaciones_notificadas: list[ComparacionCopilotoAB] = []
    modo = ModoCopilotoAB(
        agentes,
        notificar_callback=comparaciones_notificadas.append,
        reloj=lambda: dt.datetime(2026, 7, 11, 12, 0, 0),
    )

    historial = [{"role": "user", "content": "hola"}]
    comparacion = modo.procesar(historial, "¿tienen piezas libres?", telefono="+56922222222")

    assert comparacion.telefono == "+56922222222"
    assert comparacion.mensaje_usuario == "¿tienen piezas libres?"
    assert comparacion.fecha == dt.datetime(2026, 7, 11, 12, 0, 0)
    assert len(comparacion.respuestas) == 3
    claves_modelo = {respuesta.clave_modelo for respuesta in comparacion.respuestas}
    assert claves_modelo == {clave for clave, _, _ in MODELOS_COMPARATIVA_AB}
    for respuesta in comparacion.respuestas:
        assert respuesta.texto == f"Respuesta de {respuesta.clave_modelo}"
        assert respuesta.tokens_entrada == 100
        assert respuesta.tokens_salida == 20
        assert respuesta.costo_usd >= 0.0
        assert respuesta.latencia_segundos >= 0.0
        assert respuesta.error is None

    # El callback de notificación se invocó exactamente una vez, con la
    # comparación completa (patrón notificar_callback, F2.4/F2.5/F2.7).
    assert comparaciones_notificadas == [comparacion]


def test_modo_copiloto_ab_requiere_al_menos_un_agente():
    with pytest.raises(ValueError):
        ModoCopilotoAB({})


def test_modo_copiloto_ab_una_falla_de_un_modelo_no_tumba_la_comparacion():
    """Si un modelo específico lanza una excepción inesperada (no
    capturada por AgenteLLM), la comparación sigue con los otros 2 y
    registra el error en su propia RespuestaComparativa."""
    google_service = FakeGoogleService()
    respuestas_por_modelo = _respuestas_simples_por_modelo()
    agentes = crear_agentes_comparativa_ab(
        google_service,
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )

    clave_que_falla = MODELOS_COMPARATIVA_AB[1][0]

    def _procesar_detallado_que_falla(*args, **kwargs):
        raise RuntimeError("fallo simulado de orquestación")

    agentes[clave_que_falla].procesar_mensaje_detallado = _procesar_detallado_que_falla

    modo = ModoCopilotoAB(agentes, notificar_callback=lambda comparacion: None)
    comparacion = modo.procesar([], "hola", telefono="+56933333333")

    assert len(comparacion.respuestas) == 3
    respuesta_fallida = next(
        r for r in comparacion.respuestas if r.clave_modelo == clave_que_falla
    )
    assert respuesta_fallida.error == "fallo simulado de orquestación"
    otras_respuestas = [
        r for r in comparacion.respuestas if r.clave_modelo != clave_que_falla
    ]
    assert all(r.error is None for r in otras_respuestas)


def test_resumen_texto_incluye_las_3_respuestas():
    comparacion = ComparacionCopilotoAB(
        telefono="+56944444444",
        mensaje_usuario="¿precio de la pieza P1?",
        fecha=dt.datetime(2026, 7, 11, 10, 0, 0),
        respuestas=[
            RespuestaComparativa(
                clave_modelo="claude_sonnet_5",
                proveedor="anthropic",
                modelo="claude-sonnet-5",
                texto="Respuesta A",
                latencia_segundos=1.23,
                tokens_entrada=100,
                tokens_salida=20,
                tokens_cache_creacion=0,
                tokens_cache_lectura=0,
                costo_usd=0.001,
            ),
            RespuestaComparativa(
                clave_modelo="deepseek_v3",
                proveedor="deepseek",
                modelo="deepseek-chat",
                texto="Respuesta B",
                latencia_segundos=0.5,
                tokens_entrada=90,
                tokens_salida=15,
                tokens_cache_creacion=0,
                tokens_cache_lectura=0,
                costo_usd=0.0001,
                error="timeout",
            ),
        ],
    )

    texto = comparacion.resumen_texto()

    assert "+56944444444" in texto
    assert "Respuesta A" in texto
    assert "Respuesta B" in texto
    assert "claude_sonnet_5" in texto
    assert "deepseek_v3" in texto
    assert "error=timeout" in texto


# ---------------------------------------------------------------------------
# F2.11: registrar_metricas_en_sheets / notificar_con_metricas
# ---------------------------------------------------------------------------
def test_registrar_metricas_en_sheets_escribe_una_fila_por_respuesta():
    google_service = FakeGoogleService()
    comparacion = ComparacionCopilotoAB(
        telefono="+56944444444",
        mensaje_usuario="¿precio de la pieza P1?",
        fecha=dt.datetime(2026, 7, 11, 10, 0, 0),
        respuestas=[
            RespuestaComparativa(
                clave_modelo="claude_sonnet_5",
                proveedor="anthropic",
                modelo="claude-sonnet-5",
                texto="Respuesta A",
                latencia_segundos=1.23,
                tokens_entrada=100,
                tokens_salida=20,
                tokens_cache_creacion=0,
                tokens_cache_lectura=0,
                costo_usd=0.001,
            ),
            RespuestaComparativa(
                clave_modelo="deepseek_v3",
                proveedor="deepseek",
                modelo="",
                texto="",
                latencia_segundos=0.0,
                tokens_entrada=0,
                tokens_salida=0,
                tokens_cache_creacion=0,
                tokens_cache_lectura=0,
                costo_usd=0.0,
                error="timeout",
            ),
        ],
    )

    registrar_metricas_en_sheets(google_service, comparacion)

    assert len(google_service.metricas_registradas) == 2
    primera = google_service.metricas_registradas[0]
    assert primera["telefono"] == "+56944444444"
    assert primera["modelo_usado"] == "claude-sonnet-5"
    assert primera["costo_usd"] == 0.001
    assert "clave=claude_sonnet_5" in primera["notas"]

    segunda = google_service.metricas_registradas[1]
    assert segunda["modelo_usado"] == ""
    assert "error=timeout" in segunda["notas"]


def test_notificar_con_metricas_registra_y_luego_notifica():
    google_service = FakeGoogleService()
    comparacion = ComparacionCopilotoAB(
        telefono="+56955555555",
        mensaje_usuario="hola",
        fecha=dt.datetime(2026, 7, 11, 9, 0, 0),
        respuestas=[
            RespuestaComparativa(
                clave_modelo="claude_sonnet_5",
                proveedor="anthropic",
                modelo="claude-sonnet-5",
                texto="hola, ¿en qué te ayudo?",
                latencia_segundos=0.8,
                tokens_entrada=50,
                tokens_salida=10,
                tokens_cache_creacion=0,
                tokens_cache_lectura=0,
                costo_usd=0.0005,
            )
        ],
    )
    orden_de_llamadas: list[str] = []
    google_service_registra_orden = google_service.registrar_metrica_modelo

    def _registrar_con_orden(**kwargs):
        orden_de_llamadas.append("registrar")
        return google_service_registra_orden(**kwargs)

    google_service.registrar_metrica_modelo = _registrar_con_orden

    def _notificar_callback(comp):
        orden_de_llamadas.append("notificar")

    callback = notificar_con_metricas(google_service, notificar_callback=_notificar_callback)
    callback(comparacion)

    assert len(google_service.metricas_registradas) == 1
    assert orden_de_llamadas == ["registrar", "notificar"]


def test_notificar_con_metricas_no_se_activa_por_defecto_en_modo_copiloto_ab():
    """ModoCopilotoAB sigue usando notificar_por_log por defecto (F2.8) --
    conectar Metricas_Modelos es un wiring explícito (F2.11), no automático."""
    google_service = FakeGoogleService()
    agentes = crear_agentes_comparativa_ab(
        google_service,
        fabrica_proveedor=_fabrica_proveedor_fake(_respuestas_simples_por_modelo()),
    )
    modo = ModoCopilotoAB(agentes)

    modo.procesar([], "hola", telefono="+56966666666")

    assert google_service.metricas_registradas == []


def test_notificar_por_log_no_lanza(caplog):
    comparacion = ComparacionCopilotoAB(
        telefono="+56955555555",
        mensaje_usuario="hola",
        fecha=dt.datetime(2026, 7, 11, 9, 0, 0),
        respuestas=[
            RespuestaComparativa(
                clave_modelo="claude_sonnet_5",
                proveedor="anthropic",
                modelo="claude-sonnet-5",
                texto="hola, ¿en qué te ayudo?",
                latencia_segundos=0.8,
                tokens_entrada=50,
                tokens_salida=10,
                tokens_cache_creacion=0,
                tokens_cache_lectura=0,
                costo_usd=0.0005,
            )
        ],
    )

    with caplog.at_level("INFO", logger="oasis_bot.copiloto_ab"):
        notificar_por_log(comparacion)

    assert "+56955555555" in caplog.text
