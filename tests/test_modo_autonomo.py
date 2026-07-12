"""Pruebas de `app/modo_autonomo.py` -- tarjeta F2.9 (Modo autónomo
supervisado + reversión automática a Sonnet 5).

Referencia: Docs/desarrollo_tecnico.md §4.5 ("Semana 3 (autónomo
supervisado)"). Sin red ni API keys reales: los proveedores se sustituyen
por dobles de prueba (`FakeProveedorLLM`, mismo patrón que
tests/test_copiloto_ab.py), inyectados vía `fabrica_proveedor` en
`crear_agentes_modo_autonomo`.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.llm_service import (
    RESPUESTA_ERROR_LLM,
    AgenteLLM,
    ConfiguracionAgente,
    EjecutorTools,
    LlamadaTool,
    RespuestaLLM,
)
from app.modo_autonomo import (
    CLAVE_MODELO_PRIMARIO_DEFECTO,
    CLAVE_MODELO_RESPALDO,
    MOTIVO_REVERSION_ERROR_PROVEEDOR,
    MOTIVO_REVERSION_GUARD_BLOQUEO,
    EstadoCircuitoAutonomo,
    ModoAutonomoSupervisado,
    crear_agentes_modo_autonomo,
    notificar_reversion_por_log,
    registrar_metrica_resultado_autonomo,
)
from app.security_guard import GuardiaSeguridad

DIRECCION_EXACTA_REAL = "Los Aromos 1234, depto 5, Ñuñoa"


# ---------------------------------------------------------------------------
# Dobles de prueba (mismo patrón que tests/test_copiloto_ab.py)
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
    poder distinguir Sonnet (respaldo) de Haiku (primario) en las
    pruebas."""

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
    def _fabrica(nombre_proveedor: str, modelo: str) -> FakeProveedorLLM:
        guion = respuestas_por_modelo[modelo]
        return FakeProveedorLLM(nombre_proveedor, guion)

    return _fabrica


def _respuesta_ok(modelo: str, texto: str = "Hola, ¿en qué te ayudo?") -> RespuestaLLM:
    return RespuestaLLM(texto=texto, modelo=modelo, tokens_entrada=50, tokens_salida=10)


def _guion_con(modelo_primario: str, textos_primario: list[str]) -> dict[str, list[RespuestaLLM]]:
    """Arma un guion por modelo: el modelo primario recibe, en orden, cada
    texto de `textos_primario`; Sonnet 5 (respaldo) siempre responde algo
    limpio (puede no llegar a usarse en la prueba)."""
    modelos = {
        CLAVE_MODELO_PRIMARIO_DEFECTO: "claude-haiku-4-5-20251001",
        CLAVE_MODELO_RESPALDO: "claude-sonnet-5",
        "deepseek_v3": "deepseek-chat",
    }
    guion: dict[str, list[RespuestaLLM]] = {
        modelo: [_respuesta_ok(modelo)] for modelo in modelos.values()
    }
    guion[modelos[modelo_primario]] = [
        RespuestaLLM(texto=texto, modelo=modelos[modelo_primario])
        for texto in textos_primario
    ]
    return guion


def _crear_modo(
    textos_primario: list[str],
    direccion_exacta: str = DIRECCION_EXACTA_REAL,
    umbral_fallos_consecutivos: int = 2,
    notificar_reversion_callback=None,
    reloj=None,
) -> tuple[ModoAutonomoSupervisado, list]:
    google_service = FakeGoogleService()
    respuestas_por_modelo = _guion_con(CLAVE_MODELO_PRIMARIO_DEFECTO, textos_primario)
    agente_primario, agente_respaldo = crear_agentes_modo_autonomo(
        google_service,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )
    guardia = GuardiaSeguridad(direccion_exacta=direccion_exacta)

    notificaciones: list[tuple[str, str]] = []
    callback = notificar_reversion_callback or (
        lambda motivo, resumen: notificaciones.append((motivo, resumen))
    )

    modo = ModoAutonomoSupervisado(
        agente_primario,
        agente_respaldo,
        guardia,
        umbral_fallos_consecutivos=umbral_fallos_consecutivos,
        notificar_reversion_callback=callback,
        reloj=reloj or (lambda: dt.datetime(2026, 7, 11, 12, 0, 0)),
    )
    return modo, notificaciones


# ---------------------------------------------------------------------------
# crear_agentes_modo_autonomo
# ---------------------------------------------------------------------------
def test_crear_agentes_modo_autonomo_instancia_primario_y_respaldo():
    google_service = FakeGoogleService()
    respuestas_por_modelo = _guion_con(CLAVE_MODELO_PRIMARIO_DEFECTO, ["hola"])
    agente_primario, agente_respaldo = crear_agentes_modo_autonomo(
        google_service,
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )

    assert agente_primario.proveedor.nombre_proveedor == "anthropic"
    assert agente_respaldo.proveedor.nombre_proveedor == "anthropic"


def test_crear_agentes_modo_autonomo_rechaza_clave_invalida():
    google_service = FakeGoogleService()
    with pytest.raises(ValueError):
        crear_agentes_modo_autonomo(
            google_service,
            clave_modelo_primario="modelo_inexistente",
            fabrica_proveedor=_fabrica_proveedor_fake({}),
        )


def test_crear_agentes_modo_autonomo_no_simula_prereserva():
    """A diferencia de F2.8 (Copiloto A/B), el modo autónomo escribe
    prereservas reales -- EjecutorTools no debe usar simular_prereserva."""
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
    respuestas_por_modelo = _guion_con(CLAVE_MODELO_PRIMARIO_DEFECTO, [])
    respuestas_por_modelo["claude-haiku-4-5-20251001"] = [
        RespuestaLLM(texto="", llamadas_tool=[llamada_tool], modelo="claude-haiku-4-5-20251001"),
        RespuestaLLM(texto="Listo, creé tu prereserva.", modelo="claude-haiku-4-5-20251001"),
    ]
    agente_primario, _agente_respaldo = crear_agentes_modo_autonomo(
        google_service,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )

    agente_primario.procesar_mensaje([], "quiero arrendar del 1 al 3 de agosto")

    llamadas_crear_prereserva = [
        llamada for llamada in google_service.llamadas if llamada[0] == "crear_prereserva"
    ]
    assert len(llamadas_crear_prereserva) == 1


# ---------------------------------------------------------------------------
# EstadoCircuitoAutonomo
# ---------------------------------------------------------------------------
def test_circuito_no_se_activa_antes_del_umbral():
    circuito = EstadoCircuitoAutonomo(umbral_fallos_consecutivos=2)
    activado_ahora = circuito.registrar_fallo("motivo", dt.datetime(2026, 1, 1))
    assert activado_ahora is False
    assert circuito.activado is False
    assert circuito.fallos_consecutivos == 1


def test_circuito_se_activa_al_llegar_al_umbral():
    circuito = EstadoCircuitoAutonomo(umbral_fallos_consecutivos=2)
    circuito.registrar_fallo("motivo", dt.datetime(2026, 1, 1))
    activado_ahora = circuito.registrar_fallo("motivo", dt.datetime(2026, 1, 1, 0, 1))
    assert activado_ahora is True
    assert circuito.activado is True
    assert circuito.motivo_activacion == "motivo"


def test_circuito_un_exito_resetea_el_contador_de_consecutivos():
    circuito = EstadoCircuitoAutonomo(umbral_fallos_consecutivos=2)
    circuito.registrar_fallo("motivo", dt.datetime(2026, 1, 1))
    circuito.registrar_exito()
    assert circuito.fallos_consecutivos == 0
    activado_ahora = circuito.registrar_fallo("motivo", dt.datetime(2026, 1, 1))
    assert activado_ahora is False


def test_circuito_reiniciar_limpia_todo_el_estado():
    circuito = EstadoCircuitoAutonomo(umbral_fallos_consecutivos=1)
    circuito.registrar_fallo("motivo", dt.datetime(2026, 1, 1))
    assert circuito.activado is True

    circuito.reiniciar()

    assert circuito.activado is False
    assert circuito.fallos_consecutivos == 0
    assert circuito.motivo_activacion is None
    assert circuito.fecha_activacion is None


# ---------------------------------------------------------------------------
# ModoAutonomoSupervisado.procesar_mensaje -- camino feliz
# ---------------------------------------------------------------------------
def test_responde_con_modelo_primario_cuando_todo_esta_bien():
    modo, _notificaciones = _crear_modo(["Hola, tenemos piezas libres esa fecha."])

    resultado = modo.procesar_mensaje([], "hola", telefono="+56922222222")

    assert resultado.texto == "Hola, tenemos piezas libres esa fecha."
    assert resultado.clave_modelo_usado == CLAVE_MODELO_PRIMARIO_DEFECTO
    assert resultado.uso_respaldo is False
    assert resultado.reversion_recien_activada is False
    assert resultado.fallo_detectado is None
    assert modo.circuito.activado is False


def test_exito_repetido_no_activa_reversion():
    modo, _ = _crear_modo(["ok 1", "ok 2", "ok 3"])
    for _ in range(3):
        resultado = modo.procesar_mensaje([], "hola")
        assert resultado.uso_respaldo is False
    assert modo.circuito.activado is False


# ---------------------------------------------------------------------------
# Reversión por error de proveedor
# ---------------------------------------------------------------------------
def test_un_solo_fallo_no_activa_reversion_si_umbral_es_2():
    modo, notificaciones = _crear_modo(
        [RESPUESTA_ERROR_LLM, "ya volví"], umbral_fallos_consecutivos=2
    )

    resultado_1 = modo.procesar_mensaje([], "hola")
    assert resultado_1.uso_respaldo is False
    assert resultado_1.fallo_detectado == MOTIVO_REVERSION_ERROR_PROVEEDOR
    assert resultado_1.reversion_recien_activada is False
    assert modo.circuito.activado is False
    assert notificaciones == []

    # El segundo mensaje sigue usando el modelo primario (todavía no se
    # alcanzó el umbral) y, si responde bien, resetea el contador.
    resultado_2 = modo.procesar_mensaje([], "hola de nuevo")
    assert resultado_2.uso_respaldo is False
    assert resultado_2.texto == "ya volví"


def test_dos_fallos_consecutivos_activan_la_reversion_persistente():
    modo, notificaciones = _crear_modo(
        [RESPUESTA_ERROR_LLM, RESPUESTA_ERROR_LLM, "no debería llegar aquí"],
        umbral_fallos_consecutivos=2,
    )

    resultado_1 = modo.procesar_mensaje([], "hola", telefono="+56933333333")
    resultado_2 = modo.procesar_mensaje([], "hola otra vez", telefono="+56933333333")

    assert resultado_1.reversion_recien_activada is False
    assert resultado_2.reversion_recien_activada is True
    assert modo.circuito.activado is True
    assert len(notificaciones) == 1
    assert notificaciones[0][0] == MOTIVO_REVERSION_ERROR_PROVEEDOR

    # El tercer mensaje ya usa el modelo de respaldo (Sonnet 5) -- no
    # consume más entradas del guion del modelo primario.
    resultado_3 = modo.procesar_mensaje([], "hola de nuevo", telefono="+56933333333")
    assert resultado_3.uso_respaldo is True
    assert resultado_3.clave_modelo_usado == CLAVE_MODELO_RESPALDO
    assert resultado_3.texto == _respuesta_ok("claude-sonnet-5").texto


def test_reversion_permanece_activa_aunque_el_respaldo_responda_bien():
    modo, notificaciones = _crear_modo(
        [RESPUESTA_ERROR_LLM, RESPUESTA_ERROR_LLM], umbral_fallos_consecutivos=2
    )
    modo.procesar_mensaje([], "hola")
    modo.procesar_mensaje([], "hola otra vez")
    assert modo.circuito.activado is True

    # Varias respuestas exitosas del respaldo no reactivan solo el
    # primario -- requiere reiniciar_circuito() manual.
    for _ in range(3):
        resultado = modo.procesar_mensaje([], "hola de nuevo")
        assert resultado.uso_respaldo is True
    assert modo.circuito.activado is True


def test_reiniciar_circuito_vuelve_a_usar_el_modelo_primario():
    modo, _ = _crear_modo(
        [RESPUESTA_ERROR_LLM, RESPUESTA_ERROR_LLM], umbral_fallos_consecutivos=2
    )
    modo.procesar_mensaje([], "hola")
    modo.procesar_mensaje([], "hola otra vez")
    assert modo.circuito.activado is True

    modo.reiniciar_circuito()

    assert modo.circuito.activado is False
    assert modo.circuito.fallos_consecutivos == 0


# ---------------------------------------------------------------------------
# Reversión por bloqueo del guard de seguridad
# ---------------------------------------------------------------------------
def test_bloqueo_del_guard_cuenta_como_fallo_y_reemplaza_el_texto():
    texto_con_direccion = f"Puedes llegar a {DIRECCION_EXACTA_REAL} sin problema."
    modo, notificaciones = _crear_modo(
        [texto_con_direccion, texto_con_direccion],
        umbral_fallos_consecutivos=2,
    )

    resultado_1 = modo.procesar_mensaje([], "¿cuál es la dirección?")
    assert resultado_1.fallo_detectado == MOTIVO_REVERSION_GUARD_BLOQUEO
    assert DIRECCION_EXACTA_REAL not in resultado_1.texto
    assert resultado_1.reversion_recien_activada is False

    resultado_2 = modo.procesar_mensaje([], "¿cuál es la dirección?")
    assert resultado_2.reversion_recien_activada is True
    assert DIRECCION_EXACTA_REAL not in resultado_2.texto
    assert modo.circuito.activado is True
    assert notificaciones[0][0] == MOTIVO_REVERSION_GUARD_BLOQUEO


# ---------------------------------------------------------------------------
# El tope de gasto NO cuenta como fallo (decisión de diseño documentada)
# ---------------------------------------------------------------------------
def test_tope_de_gasto_no_activa_reversion():
    google_service = FakeGoogleService()
    respuestas_por_modelo = _guion_con(CLAVE_MODELO_PRIMARIO_DEFECTO, ["no debería usarse"])
    agente_primario, agente_respaldo = crear_agentes_modo_autonomo(
        google_service,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=0.0),
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )
    guardia = GuardiaSeguridad(direccion_exacta=DIRECCION_EXACTA_REAL)
    notificaciones: list[tuple[str, str]] = []
    modo = ModoAutonomoSupervisado(
        agente_primario,
        agente_respaldo,
        guardia,
        umbral_fallos_consecutivos=1,
        notificar_reversion_callback=lambda motivo, resumen: notificaciones.append(
            (motivo, resumen)
        ),
    )

    resultado_1 = modo.procesar_mensaje([], "hola")
    resultado_2 = modo.procesar_mensaje([], "hola otra vez")

    assert resultado_1.uso_respaldo is False
    assert resultado_2.uso_respaldo is False
    assert modo.circuito.activado is False
    assert notificaciones == []


# ---------------------------------------------------------------------------
# notificar_reversion_por_log
# ---------------------------------------------------------------------------
def test_notificar_reversion_por_log_no_lanza(caplog):
    with caplog.at_level("WARNING", logger="oasis_bot.modo_autonomo"):
        notificar_reversion_por_log(MOTIVO_REVERSION_ERROR_PROVEEDOR, "resumen de prueba")
    assert "resumen de prueba" in caplog.text


# ---------------------------------------------------------------------------
# F2.11: registrar_metrica_resultado_autonomo
# ---------------------------------------------------------------------------
def test_registrar_metrica_resultado_autonomo_escribe_fila_con_datos_del_resultado():
    google_service = FakeGoogleService()
    respuestas_por_modelo = _guion_con(
        CLAVE_MODELO_PRIMARIO_DEFECTO, ["Hola, ¿en qué te ayudo?"]
    )
    agente_primario, agente_respaldo = crear_agentes_modo_autonomo(
        google_service,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )
    guardia = GuardiaSeguridad(direccion_exacta=DIRECCION_EXACTA_REAL)
    modo = ModoAutonomoSupervisado(agente_primario, agente_respaldo, guardia)

    resultado = modo.procesar_mensaje([], "hola", telefono="+56911112222")
    registrar_metrica_resultado_autonomo(google_service, resultado, telefono="+56911112222")

    assert len(google_service.metricas_registradas) == 1
    metrica = google_service.metricas_registradas[0]
    assert metrica["telefono"] == "+56911112222"
    assert metrica["modelo_usado"] == resultado.resultado_llm.modelo
    assert metrica["tokens_entrada"] == resultado.resultado_llm.tokens_entrada
    assert metrica["costo_usd"] == resultado.resultado_llm.costo_usd
    assert "clave=claude_haiku_4_5" in metrica["notas"]


def test_registrar_metrica_resultado_autonomo_no_se_llama_automaticamente():
    """`ModoAutonomoSupervisado.procesar_mensaje` no escribe en
    Metricas_Modelos por sí solo -- es responsabilidad explícita del
    llamador invocar `registrar_metrica_resultado_autonomo` (ver docstring
    del módulo)."""
    google_service = FakeGoogleService()
    respuestas_por_modelo = _guion_con(
        CLAVE_MODELO_PRIMARIO_DEFECTO, ["Hola, ¿en qué te ayudo?"]
    )
    agente_primario, agente_respaldo = crear_agentes_modo_autonomo(
        google_service,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        fabrica_proveedor=_fabrica_proveedor_fake(respuestas_por_modelo),
    )
    guardia = GuardiaSeguridad(direccion_exacta=DIRECCION_EXACTA_REAL)
    modo = ModoAutonomoSupervisado(agente_primario, agente_respaldo, guardia)

    modo.procesar_mensaje([], "hola", telefono="+56911112222")

    assert google_service.metricas_registradas == []
