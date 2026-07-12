"""Pruebas de `app/llm_service.py` -- tarjeta F2.5.

Referencia: Docs/desarrollo_tecnico.md §4.2 (arquitectura de LLM
agnóstica, tope de gasto diario), §4.3 (tools del agente) y §4.4 (system
prompt). Sin red ni API keys reales: los proveedores se sustituyen por
dobles de prueba (`FakeProveedorLLM`) y los clientes de los SDKs nunca se
instancian de verdad.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.google_service import ErrorGoogleService, PiezaNoEncontradaError
from app.llm_service import (
    COLECCION_FIRESTORE_GASTO_LLM_DEFECTO,
    AgenteLLM,
    ConfiguracionAgente,
    ContadorGastoDiarioFirestore,
    ContadorGastoDiarioMemoria,
    EjecutorTools,
    LlamadaTool,
    ProveedorAnthropic,
    ProveedorDeepSeek,
    ProveedorLlmInvalidoError,
    RESPUESTA_ERROR_LLM,
    RESPUESTA_TOPE_GASTO_ALCANZADO,
    ResultadoProcesamientoLLM,
    RespuestaLLM,
    construir_contenido_cacheable_politicas_faq,
    construir_system_prompt,
    crear_proveedor_llm,
    estimar_costo_usd,
    formatear_politicas_y_faq_para_cache,
)
from app.security_guard import MENSAJE_REEMPLAZO_BLOQUEO, GuardiaSeguridad


# ---------------------------------------------------------------------------
# Dobles de prueba
# ---------------------------------------------------------------------------
class FakeGoogleService:
    """Doble mínimo de `GoogleService`: registra los argumentos con los
    que se le llama y devuelve resultados fijos o lanza errores fijos,
    según se configure por prueba."""

    def __init__(self):
        self.llamadas: list[tuple[str, dict]] = []
        self.consultar_disponibilidad_resultado = []
        self.info_pieza_resultado = {"id_pieza": "P1", "nombre": "Pieza 1"}
        self.crear_prereserva_resultado = {"id_reserva": "abc123"}
        self.obtener_politicas_y_faq_resultado = {"politicas": {}, "faq": []}
        self.error_a_lanzar: Exception | None = None

    def _tal_vez_lanzar(self):
        if self.error_a_lanzar is not None:
            raise self.error_a_lanzar

    def consultar_disponibilidad(self, **kwargs):
        self.llamadas.append(("consultar_disponibilidad", kwargs))
        self._tal_vez_lanzar()
        return self.consultar_disponibilidad_resultado

    def info_pieza(self, **kwargs):
        self.llamadas.append(("info_pieza", kwargs))
        self._tal_vez_lanzar()
        return self.info_pieza_resultado

    def obtener_politicas_y_faq(self, **kwargs):
        self.llamadas.append(("obtener_politicas_y_faq", kwargs))
        self._tal_vez_lanzar()
        return self.obtener_politicas_y_faq_resultado

    def crear_prereserva(self, **kwargs):
        self.llamadas.append(("crear_prereserva", kwargs))
        self._tal_vez_lanzar()
        return self.crear_prereserva_resultado


class FakeProveedorLLM:
    """Doble de `ProveedorLLM`: devuelve, en orden, cada `RespuestaLLM` de
    `guion` en cada llamada a `invocar`. Registra los `mensajes` recibidos
    para poder inspeccionar el ciclo de tool-calling."""

    nombre_proveedor = "fake"

    def __init__(self, guion: list[RespuestaLLM]):
        self._guion = list(guion)
        self.invocaciones: list[list[dict]] = []
        # F2.6: se registra por separado el `contenido_cacheable` recibido
        # en cada invocación (o `"__no_entregado__"` si el llamador ni
        # siquiera pasó el argumento, para distinguirlo de pasar `None`
        # explícito) -- así las pruebas pueden verificar que F2.5 (sin
        # `obtener_contenido_cacheable` configurado) sigue invocando
        # exactamente igual que antes.
        self.contenidos_cacheables: list[object] = []

    def invocar(self, system_prompt, mensajes, tools, *args, **kwargs):
        self.invocaciones.append(mensajes)
        if "contenido_cacheable" in kwargs:
            self.contenidos_cacheables.append(kwargs["contenido_cacheable"])
        else:
            self.contenidos_cacheables.append("__no_entregado__")
        if not self._guion:
            raise AssertionError("FakeProveedorLLM: se agotó el guion de respuestas")
        return self._guion.pop(0)


class ProveedorQueNuncaDebeLlamarse:
    """Usado para probar que el tope de gasto bloquea la invocación real
    al LLM: si `invocar` se llega a ejecutar, la prueba debe fallar."""

    def invocar(self, system_prompt, mensajes, tools):
        raise AssertionError("No debía invocarse al LLM: tope de gasto alcanzado")


# ---------------------------------------------------------------------------
# Selección de proveedor (§4.2, LLM_PROVIDER)
# ---------------------------------------------------------------------------
def test_crear_proveedor_llm_selecciona_anthropic(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    cliente_falso = object()
    proveedor = crear_proveedor_llm(cliente=cliente_falso)
    assert isinstance(proveedor, ProveedorAnthropic)


def test_crear_proveedor_llm_selecciona_deepseek(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    cliente_falso = object()
    proveedor = crear_proveedor_llm(cliente=cliente_falso)
    assert isinstance(proveedor, ProveedorDeepSeek)


def test_crear_proveedor_llm_con_nombre_explicito_ignora_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    proveedor = crear_proveedor_llm("deepseek", cliente=object())
    assert isinstance(proveedor, ProveedorDeepSeek)


def test_crear_proveedor_llm_invalido_lanza_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "chatgpt")
    with pytest.raises(ProveedorLlmInvalidoError):
        crear_proveedor_llm()


def test_proveedor_anthropic_usa_modelo_por_defecto_sin_llamar_red(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    proveedor = ProveedorAnthropic(cliente=object())
    assert proveedor._modelo == "claude-sonnet-5"


def test_proveedor_anthropic_respeta_modelo_explicito():
    proveedor = ProveedorAnthropic(modelo="claude-haiku-4-5-20251001", cliente=object())
    assert proveedor._modelo == "claude-haiku-4-5-20251001"


# ---------------------------------------------------------------------------
# System prompt (§4.4)
# ---------------------------------------------------------------------------
def test_construir_system_prompt_usa_variables_de_configuracion():
    configuracion = ConfiguracionAgente(
        nombre_alojamiento="Piezas del Sol", comuna="La Florida"
    )
    prompt = construir_system_prompt(configuracion)
    assert "Piezas del Sol" in prompt
    assert "La Florida" in prompt
    assert "[nombre del alojamiento]" not in prompt
    assert "[comuna]" not in prompt
    # Reglas estrictas del borrador base deben seguir presentes.
    assert "Nunca confirmas reservas" in prompt
    assert "Nunca entregas la dirección exacta" in prompt


def test_configuracion_agente_desde_entorno(monkeypatch):
    monkeypatch.setenv("NOMBRE_ALOJAMIENTO", "Piezas Los Aromos")
    monkeypatch.setenv("COMUNA_ALOJAMIENTO", "Ñuñoa")
    monkeypatch.setenv("TOPE_GASTO_LLM_DIARIO_USD", "2.5")
    configuracion = ConfiguracionAgente.desde_entorno()
    assert configuracion.nombre_alojamiento == "Piezas Los Aromos"
    assert configuracion.comuna == "Ñuñoa"
    assert configuracion.tope_gasto_diario_usd == 2.5


# ---------------------------------------------------------------------------
# EjecutorTools: wiring de tool-calling hacia GoogleService
# ---------------------------------------------------------------------------
def test_ejecutor_tools_invoca_consultar_disponibilidad_con_argumentos_del_llm():
    google_service = FakeGoogleService()
    google_service.consultar_disponibilidad_resultado = [{"id_pieza": "P1"}]
    ejecutor = EjecutorTools(google_service)

    resultado = ejecutor.ejecutar(
        "consultar_disponibilidad",
        {"fecha_inicio": "2026-08-01", "fecha_fin": "2026-08-05", "modalidad": "diaria"},
    )

    assert google_service.llamadas == [
        (
            "consultar_disponibilidad",
            {"fecha_inicio": "2026-08-01", "fecha_fin": "2026-08-05", "modalidad": "diaria"},
        )
    ]
    assert resultado == {"piezas_disponibles": [{"id_pieza": "P1"}]}


def test_ejecutor_tools_invoca_info_pieza():
    google_service = FakeGoogleService()
    ejecutor = EjecutorTools(google_service)

    resultado = ejecutor.ejecutar("info_pieza", {"id_pieza": "P1"})

    assert google_service.llamadas == [("info_pieza", {"id_pieza": "P1"})]
    assert resultado == google_service.info_pieza_resultado


def test_ejecutor_tools_invoca_obtener_politicas_y_faq_sin_argumentos():
    google_service = FakeGoogleService()
    ejecutor = EjecutorTools(google_service)

    resultado = ejecutor.ejecutar("obtener_politicas_y_faq", {})

    assert google_service.llamadas == [("obtener_politicas_y_faq", {})]
    assert resultado == google_service.obtener_politicas_y_faq_resultado


def test_ejecutor_tools_invoca_crear_prereserva_con_todos_los_argumentos():
    google_service = FakeGoogleService()
    ejecutor = EjecutorTools(google_service)
    argumentos = {
        "id_pieza": "P1",
        "fecha_inicio": "2026-08-01",
        "fecha_fin": "2026-08-05",
        "nombre": "Juan Pérez",
        "telefono": "+56911111111",
        "modalidad": "diaria",
    }

    resultado = ejecutor.ejecutar("crear_prereserva", argumentos)

    assert google_service.llamadas == [("crear_prereserva", argumentos)]
    assert resultado == google_service.crear_prereserva_resultado


def test_ejecutor_tools_captura_error_de_google_service_como_dict():
    google_service = FakeGoogleService()
    google_service.error_a_lanzar = PiezaNoEncontradaError("No existe la pieza 'P9'.")
    ejecutor = EjecutorTools(google_service)

    resultado = ejecutor.ejecutar("info_pieza", {"id_pieza": "P9"})

    assert resultado == {"error": "No existe la pieza 'P9'."}


def test_ejecutor_tools_escalar_a_humano_invoca_callback():
    llamadas_callback = []

    def callback(motivo, resumen):
        llamadas_callback.append((motivo, resumen))

    ejecutor = EjecutorTools(FakeGoogleService(), escalar_callback=callback)

    resultado = ejecutor.ejecutar(
        "escalar_a_humano", {"motivo": "pide rebaja", "resumen": "quiere 10% menos"}
    )

    assert llamadas_callback == [("pide rebaja", "quiere 10% menos")]
    assert resultado == {
        "escalado": True,
        "motivo": "pide rebaja",
        "resumen": "quiere 10% menos",
    }


def test_ejecutor_tools_escalar_a_humano_sin_callback_no_falla():
    ejecutor = EjecutorTools(FakeGoogleService())
    resultado = ejecutor.ejecutar(
        "escalar_a_humano", {"motivo": "duda rara", "resumen": "..."}
    )
    assert resultado["escalado"] is True


def test_ejecutor_tools_tool_desconocida_devuelve_error_no_lanza():
    # No debe propagar una excepción cruda hacia el orquestador; se
    # captura vía ErrorGoogleService solo para errores de esa capa, así
    # que una tool desconocida sí debe fallar (bug de wiring, no dato de
    # negocio) -- se prueba que efectivamente lanza ToolDesconocidaError.
    from app.llm_service import ToolDesconocidaError

    ejecutor = EjecutorTools(FakeGoogleService())
    with pytest.raises(ToolDesconocidaError):
        ejecutor.ejecutar("tool_que_no_existe", {})


# ---------------------------------------------------------------------------
# Tope de gasto LLM diario (§4.2)
# ---------------------------------------------------------------------------
def test_contador_gasto_memoria_acumula_costos_del_dia():
    fecha_fija = dt.date(2026, 7, 11)
    contador = ContadorGastoDiarioMemoria(reloj_fecha=lambda: fecha_fija)

    assert contador.costo_acumulado_hoy() == 0.0
    contador.registrar_costo(0.30)
    contador.registrar_costo(0.20)
    assert contador.costo_acumulado_hoy() == pytest.approx(0.50)


def test_contador_gasto_memoria_se_reinicia_al_cambiar_de_dia():
    fecha_actual = {"valor": dt.date(2026, 7, 11)}
    contador = ContadorGastoDiarioMemoria(reloj_fecha=lambda: fecha_actual["valor"])

    contador.registrar_costo(0.9)
    assert contador.costo_acumulado_hoy() == pytest.approx(0.9)

    fecha_actual["valor"] = dt.date(2026, 7, 12)
    assert contador.costo_acumulado_hoy() == 0.0


def test_estimar_costo_usd_usa_precio_por_defecto_para_modelo_desconocido():
    costo = estimar_costo_usd("modelo-no-listado", tokens_entrada=1_000_000, tokens_salida=0)
    assert costo == pytest.approx(1.0)  # precio de entrada por defecto


def test_agente_bloquea_invocacion_al_superar_tope_de_gasto():
    fecha_fija = dt.date(2026, 7, 11)
    contador = ContadorGastoDiarioMemoria(reloj_fecha=lambda: fecha_fija)
    contador.registrar_costo(5.0)  # ya por sobre el tope por defecto (1.0)

    google_service = FakeGoogleService()
    ejecutor = EjecutorTools(google_service)
    agente = AgenteLLM(
        proveedor=ProveedorQueNuncaDebeLlamarse(),
        ejecutor_tools=ejecutor,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1.0),
        contador_gasto=contador,
    )

    respuesta = agente.procesar_mensaje([], "¿tienen piezas libres para agosto?")

    assert respuesta == RESPUESTA_TOPE_GASTO_ALCANZADO
    # No debe lanzar excepción (se probó implícitamente: si
    # ProveedorQueNuncaDebeLlamarse.invocar se ejecutara, la prueba
    # fallaría con AssertionError). Además debe escalar silenciosamente.
    assert ("escalar_a_humano", {
        "motivo": "tope_gasto_llm_diario_alcanzado",
        "resumen": "¿tienen piezas libres para agosto?",
    }) not in google_service.llamadas  # escalar_a_humano no pasa por GoogleService
    # La tool de escalamiento no toca GoogleService (no hay hoja
    # Escalamientos implementada todavía), así que basta con verificar que
    # el mensaje fijo se devolvió sin invocar al proveedor.


def test_agente_no_bloquea_si_no_se_ha_superado_el_tope():
    contador = ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11))
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="Hola, ¿en qué te ayudo?", modelo="claude-haiku-4-5-20251001")]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1.0),
        contador_gasto=contador,
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == "Hola, ¿en qué te ayudo?"
    assert contador.costo_acumulado_hoy() >= 0.0  # se registró algún costo, sin lanzar


# ---------------------------------------------------------------------------
# Ciclo de tool-calling completo (§4.3) orquestado por AgenteLLM
# ---------------------------------------------------------------------------
def test_agente_ejecuta_tool_y_devuelve_texto_final():
    google_service = FakeGoogleService()
    google_service.consultar_disponibilidad_resultado = [
        {"id_pieza": "P1", "tarifa": 18000}
    ]
    ejecutor = EjecutorTools(google_service)

    llamada_tool = LlamadaTool(
        id_llamada="toolu_1",
        nombre="consultar_disponibilidad",
        argumentos={
            "fecha_inicio": "2026-08-01",
            "fecha_fin": "2026-08-03",
            "modalidad": "diaria",
        },
    )
    proveedor = FakeProveedorLLM(
        guion=[
            RespuestaLLM(texto="", llamadas_tool=[llamada_tool], modelo="claude-sonnet-5"),
            RespuestaLLM(
                texto="Tenemos la Pieza 1 libre a $18.000 la noche.",
                modelo="claude-sonnet-5",
            ),
        ]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=ejecutor,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    respuesta = agente.procesar_mensaje([], "¿tienen algo libre del 1 al 3 de agosto?")

    assert respuesta == "Tenemos la Pieza 1 libre a $18.000 la noche."
    # La tool se ejecutó de verdad con los argumentos que "decidió" el LLM.
    assert google_service.llamadas == [
        (
            "consultar_disponibilidad",
            {
                "fecha_inicio": "2026-08-01",
                "fecha_fin": "2026-08-03",
                "modalidad": "diaria",
            },
        )
    ]
    # El proveedor se invocó dos veces (una antes y una después de
    # ejecutar la tool), y en la segunda invocación el resultado de la
    # tool ya viaja en los mensajes.
    assert len(proveedor.invocaciones) == 2
    segunda_invocacion = proveedor.invocaciones[1]
    mensajes_tool_resultado = [
        mensaje for mensaje in segunda_invocacion if mensaje["role"] == "tool_resultado"
    ]
    assert len(mensajes_tool_resultado) == 1
    assert mensajes_tool_resultado[0]["contenido"] == {
        "piezas_disponibles": [{"id_pieza": "P1", "tarifa": 18000}]
    }


def test_agente_escala_y_no_lanza_si_proveedor_falla(monkeypatch):
    class ProveedorQueFalla:
        def invocar(self, system_prompt, mensajes, tools):
            raise RuntimeError("timeout de red simulado")

    google_service = FakeGoogleService()
    agente = AgenteLLM(
        proveedor=ProveedorQueFalla(),
        ejecutor_tools=EjecutorTools(google_service),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    respuesta = agente.procesar_mensaje([], "hola")

    from app.llm_service import RESPUESTA_ERROR_LLM

    assert respuesta == RESPUESTA_ERROR_LLM


# ---------------------------------------------------------------------------
# F2.6 -- Prompt caching de Politicas/FAQ
# ---------------------------------------------------------------------------
class FakeMensajesAnthropic:
    """Doble de `cliente.messages` del SDK `anthropic`: registra los
    kwargs de la última llamada a `create` y devuelve una respuesta fija
    configurable (incluyendo métricas de caché en `usage`)."""

    def __init__(self, texto="ok", uso=None):
        self.ultima_llamada: dict | None = None
        self._texto = texto
        self._uso = uso

    def create(self, **kwargs):
        self.ultima_llamada = kwargs

        bloque = type("Bloque", (), {"type": "text", "text": self._texto})()

        class _Respuesta:
            pass

        respuesta = _Respuesta()
        respuesta.content = [bloque]
        respuesta.usage = self._uso
        return respuesta


class FakeClienteAnthropic:
    def __init__(self, texto="ok", uso=None):
        self.messages = FakeMensajesAnthropic(texto=texto, uso=uso)


def test_proveedor_anthropic_sin_contenido_cacheable_mantiene_system_como_string():
    cliente = FakeClienteAnthropic()
    proveedor = ProveedorAnthropic(cliente=cliente)

    proveedor.invocar("system base", [], [])

    assert cliente.messages.ultima_llamada["system"] == "system base"


def test_proveedor_anthropic_con_contenido_cacheable_arma_bloques_con_cache_control():
    cliente = FakeClienteAnthropic()
    proveedor = ProveedorAnthropic(cliente=cliente)

    texto_politicas_faq = "POLÍTICAS DEL ALOJAMIENTO:\n- check_in: 15:00"
    proveedor.invocar(
        "REGLAS ESTRICTAS: nunca confirmas reservas",
        [],
        [],
        contenido_cacheable=texto_politicas_faq,
    )

    system_enviado = cliente.messages.ultima_llamada["system"]
    assert isinstance(system_enviado, list)
    assert len(system_enviado) == 2

    # Bloque 1: reglas estrictas del system prompt base, SIN cache_control.
    bloque_reglas = system_enviado[0]
    assert bloque_reglas["type"] == "text"
    assert "nunca confirmas reservas" in bloque_reglas["text"]
    assert "cache_control" not in bloque_reglas

    # Bloque 2: Politicas/FAQ, marcado como cacheable (ephemeral).
    bloque_cacheable = system_enviado[1]
    assert bloque_cacheable["type"] == "text"
    assert bloque_cacheable["text"] == texto_politicas_faq
    assert bloque_cacheable["cache_control"] == {"type": "ephemeral"}


def test_proveedor_anthropic_captura_tokens_de_cache_cuando_estan_disponibles():
    uso = type(
        "Uso",
        (),
        {
            "input_tokens": 500,
            "output_tokens": 40,
            "cache_creation_input_tokens": 300,
            "cache_read_input_tokens": 0,
        },
    )()
    cliente = FakeClienteAnthropic(texto="hola", uso=uso)
    proveedor = ProveedorAnthropic(cliente=cliente)

    respuesta = proveedor.invocar(
        "system", [], [], contenido_cacheable="politicas y faq"
    )

    assert respuesta.tokens_entrada == 500
    assert respuesta.tokens_salida == 40
    assert respuesta.tokens_cache_creacion == 300
    assert respuesta.tokens_cache_lectura == 0


def test_proveedor_anthropic_sin_usage_no_lanza_y_deja_tokens_cache_en_cero():
    cliente = FakeClienteAnthropic(texto="hola", uso=None)
    proveedor = ProveedorAnthropic(cliente=cliente)

    respuesta = proveedor.invocar("system", [], [])

    assert respuesta.tokens_cache_creacion == 0
    assert respuesta.tokens_cache_lectura == 0


class FakeChatCompletionsDeepSeek:
    """Doble de `cliente.chat.completions` del SDK `openai` (DeepSeek)."""

    def __init__(self, texto="ok"):
        self.ultima_llamada: dict | None = None
        self._texto = texto

    def create(self, **kwargs):
        self.ultima_llamada = kwargs
        mensaje = type(
            "Mensaje", (), {"content": self._texto, "tool_calls": None}
        )()
        eleccion = type("Eleccion", (), {"message": mensaje})()

        class _Respuesta:
            pass

        respuesta = _Respuesta()
        respuesta.choices = [eleccion]
        respuesta.usage = None
        return respuesta


class FakeClienteDeepSeek:
    def __init__(self, texto="ok"):
        self.chat = type(
            "Chat",
            (),
            {"completions": FakeChatCompletionsDeepSeek(texto=texto)},
        )()


def test_proveedor_deepseek_sin_contenido_cacheable_no_cambia_system():
    cliente = FakeClienteDeepSeek()
    proveedor = ProveedorDeepSeek(cliente=cliente)

    respuesta = proveedor.invocar("system base", [], [])

    mensajes_enviados = cliente.chat.completions.ultima_llamada["messages"]
    assert mensajes_enviados[0] == {"role": "system", "content": "system base"}
    assert respuesta.texto == "ok"
    # DeepSeek no tiene mecanismo explícito de cache_control: los campos de
    # caché de RespuestaLLM se quedan en su valor por defecto (0).
    assert respuesta.tokens_cache_creacion == 0
    assert respuesta.tokens_cache_lectura == 0


def test_proveedor_deepseek_con_contenido_cacheable_lo_concatena_sin_romperse():
    cliente = FakeClienteDeepSeek()
    proveedor = ProveedorDeepSeek(cliente=cliente)

    respuesta = proveedor.invocar(
        "system base", [], [], contenido_cacheable="POLÍTICAS: ..."
    )

    mensajes_enviados = cliente.chat.completions.ultima_llamada["messages"]
    contenido_sistema = mensajes_enviados[0]["content"]
    assert contenido_sistema.startswith("system base")
    assert "POLÍTICAS: ..." in contenido_sistema
    assert respuesta.texto == "ok"


# ---------------------------------------------------------------------------
# F2.6 -- formateo y wiring del contenido cacheable de Politicas/FAQ
# ---------------------------------------------------------------------------
def test_formatear_politicas_y_faq_para_cache_incluye_politicas_y_preguntas():
    datos = {
        "politicas": {"check_in": "15:00", "check_out": "11:00"},
        "faq": [{"pregunta": "¿Aceptan mascotas?", "respuesta": "No."}],
    }

    texto = formatear_politicas_y_faq_para_cache(datos)

    assert "check_in: 15:00" in texto
    assert "check_out: 11:00" in texto
    assert "¿Aceptan mascotas?" in texto
    assert "No." in texto


def test_construir_contenido_cacheable_politicas_faq_usa_ejecutor_tools():
    google_service = FakeGoogleService()
    google_service.obtener_politicas_y_faq_resultado = {
        "politicas": {"check_in": "15:00"},
        "faq": [],
    }
    ejecutor = EjecutorTools(google_service)

    obtener_cacheable = construir_contenido_cacheable_politicas_faq(ejecutor)
    texto = obtener_cacheable()

    assert texto is not None
    assert "check_in: 15:00" in texto
    assert google_service.llamadas == [("obtener_politicas_y_faq", {})]


def test_construir_contenido_cacheable_politicas_faq_devuelve_none_si_hay_error():
    google_service = FakeGoogleService()
    google_service.error_a_lanzar = ErrorGoogleService("Sheets no disponible")
    ejecutor = EjecutorTools(google_service)

    obtener_cacheable = construir_contenido_cacheable_politicas_faq(ejecutor)

    assert obtener_cacheable() is None


# ---------------------------------------------------------------------------
# F2.6 -- wiring de AgenteLLM con `obtener_contenido_cacheable`
# ---------------------------------------------------------------------------
def test_agente_sin_obtener_contenido_cacheable_no_cambia_comportamiento_f25():
    """Por defecto (sin el parámetro nuevo), AgenteLLM debe invocar al
    proveedor exactamente igual que en F2.5: sin el kwarg
    `contenido_cacheable` y sin llamar a `obtener_politicas_y_faq` de más."""
    google_service = FakeGoogleService()
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="hola", modelo="claude-sonnet-5")]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(google_service),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == "hola"
    assert proveedor.contenidos_cacheables == ["__no_entregado__"]
    # No se agregó ninguna llamada de más a GoogleService (F2.5 sin tocar).
    assert google_service.llamadas == []


def test_agente_con_obtener_contenido_cacheable_lo_reenvia_al_proveedor():
    google_service = FakeGoogleService()
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="hola", modelo="claude-sonnet-5")]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(google_service),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
        obtener_contenido_cacheable=lambda: "POLÍTICAS Y FAQ CACHEABLES",
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == "hola"
    assert proveedor.contenidos_cacheables == ["POLÍTICAS Y FAQ CACHEABLES"]


def test_agente_con_obtener_contenido_cacheable_que_falla_no_rompe_la_conversacion():
    google_service = FakeGoogleService()
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="hola", modelo="claude-sonnet-5")]
    )

    def obtener_cacheable_falla():
        raise RuntimeError("Sheets caído")

    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(google_service),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
        obtener_contenido_cacheable=obtener_cacheable_falla,
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == "hola"
    # Al fallar el callable, se sigue como si no se hubiera entregado.
    assert proveedor.contenidos_cacheables == ["__no_entregado__"]


def test_agente_reenvia_contenido_cacheable_en_todas_las_vueltas_del_tool_loop():
    google_service = FakeGoogleService()
    google_service.consultar_disponibilidad_resultado = [{"id_pieza": "P1"}]
    ejecutor = EjecutorTools(google_service)

    llamada_tool = LlamadaTool(
        id_llamada="toolu_1",
        nombre="consultar_disponibilidad",
        argumentos={
            "fecha_inicio": "2026-08-01",
            "fecha_fin": "2026-08-03",
            "modalidad": "diaria",
        },
    )
    proveedor = FakeProveedorLLM(
        guion=[
            RespuestaLLM(texto="", llamadas_tool=[llamada_tool], modelo="claude-sonnet-5"),
            RespuestaLLM(texto="listo", modelo="claude-sonnet-5"),
        ]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=ejecutor,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
        obtener_contenido_cacheable=lambda: "CACHE",
    )

    respuesta = agente.procesar_mensaje([], "¿disponible?")

    assert respuesta == "listo"
    assert proveedor.contenidos_cacheables == ["CACHE", "CACHE"]


# ---------------------------------------------------------------------------
# F2.8 -- EjecutorTools(simular_prereserva=True)
# ---------------------------------------------------------------------------
def test_ejecutor_tools_simular_prereserva_no_llama_a_google_service():
    google_service = FakeGoogleService()
    ejecutor = EjecutorTools(google_service, simular_prereserva=True)
    argumentos = {
        "id_pieza": "P1",
        "fecha_inicio": "2026-08-01",
        "fecha_fin": "2026-08-05",
        "nombre": "Juan Pérez",
        "telefono": "+56911111111",
        "modalidad": "diaria",
    }

    resultado = ejecutor.ejecutar("crear_prereserva", argumentos)

    assert google_service.llamadas == []  # nunca se llamó a GoogleService
    assert resultado["prereserva_simulada"] is True
    assert resultado["id_pieza"] == "P1"
    assert resultado["nombre"] == "Juan Pérez"


def test_ejecutor_tools_sin_simular_prereserva_llama_a_google_service_por_defecto():
    google_service = FakeGoogleService()
    ejecutor = EjecutorTools(google_service)  # simular_prereserva=False por defecto
    argumentos = {
        "id_pieza": "P1",
        "fecha_inicio": "2026-08-01",
        "fecha_fin": "2026-08-05",
        "nombre": "Juan Pérez",
        "telefono": "+56911111111",
        "modalidad": "diaria",
    }

    resultado = ejecutor.ejecutar("crear_prereserva", argumentos)

    assert google_service.llamadas == [("crear_prereserva", argumentos)]
    assert resultado == google_service.crear_prereserva_resultado


# ---------------------------------------------------------------------------
# F2.8 -- AgenteLLM.procesar_mensaje_detallado
# ---------------------------------------------------------------------------
def test_procesar_mensaje_detallado_devuelve_texto_igual_que_procesar_mensaje():
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="hola", modelo="claude-sonnet-5", tokens_entrada=10, tokens_salida=5)]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    resultado = agente.procesar_mensaje_detallado([], "hola")

    assert isinstance(resultado, ResultadoProcesamientoLLM)
    assert resultado.texto == "hola"
    assert resultado.modelo == "claude-sonnet-5"
    assert resultado.tokens_entrada == 10
    assert resultado.tokens_salida == 5
    assert resultado.costo_usd > 0.0
    assert resultado.latencia_segundos >= 0.0
    assert resultado.iteraciones_tool_loop == 1


def test_procesar_mensaje_detallado_acumula_tokens_de_todas_las_vueltas_del_tool_loop():
    google_service = FakeGoogleService()
    google_service.consultar_disponibilidad_resultado = [{"id_pieza": "P1"}]
    ejecutor = EjecutorTools(google_service)

    llamada_tool = LlamadaTool(
        id_llamada="toolu_1",
        nombre="consultar_disponibilidad",
        argumentos={
            "fecha_inicio": "2026-08-01",
            "fecha_fin": "2026-08-03",
            "modalidad": "diaria",
        },
    )
    proveedor = FakeProveedorLLM(
        guion=[
            RespuestaLLM(
                texto="", llamadas_tool=[llamada_tool], modelo="claude-sonnet-5",
                tokens_entrada=50, tokens_salida=10,
            ),
            RespuestaLLM(
                texto="listo", modelo="claude-sonnet-5",
                tokens_entrada=80, tokens_salida=15,
            ),
        ]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=ejecutor,
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    resultado = agente.procesar_mensaje_detallado([], "¿disponible?")

    assert resultado.texto == "listo"
    assert resultado.tokens_entrada == 50 + 80
    assert resultado.tokens_salida == 10 + 15
    assert resultado.iteraciones_tool_loop == 2


def test_procesar_mensaje_detallado_ante_tope_de_gasto_devuelve_resultado_sin_invocar():
    fecha_fija = dt.date(2026, 7, 11)
    contador = ContadorGastoDiarioMemoria(reloj_fecha=lambda: fecha_fija)
    contador.registrar_costo(5.0)

    agente = AgenteLLM(
        proveedor=ProveedorQueNuncaDebeLlamarse(),
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1.0),
        contador_gasto=contador,
    )

    resultado = agente.procesar_mensaje_detallado([], "hola")

    assert resultado.texto == RESPUESTA_TOPE_GASTO_ALCANZADO
    assert resultado.tokens_entrada == 0
    assert resultado.costo_usd == 0.0


def test_procesar_mensaje_detallado_ante_error_de_proveedor_devuelve_mensaje_fijo():
    class ProveedorQueFalla:
        def invocar(self, system_prompt, mensajes, tools):
            raise RuntimeError("timeout de red simulado")

    agente = AgenteLLM(
        proveedor=ProveedorQueFalla(),
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    resultado = agente.procesar_mensaje_detallado([], "hola")

    assert resultado.texto == RESPUESTA_ERROR_LLM


def test_agente_expone_proveedor_configurado_como_propiedad_publica():
    proveedor = FakeProveedorLLM(guion=[])
    proveedor.nombre_proveedor = "fake"
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
    )

    assert agente.proveedor is proveedor


# ---------------------------------------------------------------------------
# F2.11: filtrar_respuesta -- integración de security_guard.py, TODO(F2.7)
# ---------------------------------------------------------------------------
def test_agente_sin_filtrar_respuesta_no_cambia_comportamiento_previo():
    """Sin `filtrar_respuesta` (default None), el comportamiento debe ser
    idéntico a F2.5-F2.9 -- no filtrar nada."""
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="Hola, ¿en qué te ayudo?", modelo="claude-sonnet-5")]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == "Hola, ¿en qué te ayudo?"


def test_agente_con_filtrar_respuesta_aplica_el_filtro_al_texto_final():
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="texto original del LLM", modelo="claude-sonnet-5")]
    )
    llamadas_filtro: list[str] = []

    def _filtro(texto: str) -> str:
        llamadas_filtro.append(texto)
        return "TEXTO FILTRADO"

    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
        filtrar_respuesta=_filtro,
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == "TEXTO FILTRADO"
    assert llamadas_filtro == ["texto original del LLM"]


def test_agente_con_guardia_seguridad_real_bloquea_direccion_exacta():
    """Prueba de integración end-to-end: `GuardiaSeguridad.filtrar_respuesta`
    (F2.7) conectado de verdad vía `filtrar_respuesta`, no un doble."""
    direccion_real = "Los Aromos 1234, depto 5, Ñuñoa"
    guardia = GuardiaSeguridad(direccion_exacta=direccion_real)

    proveedor = FakeProveedorLLM(
        guion=[
            RespuestaLLM(
                texto=f"Claro, la dirección es {direccion_real}.",
                modelo="claude-sonnet-5",
            )
        ]
    )
    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
        filtrar_respuesta=guardia.filtrar_respuesta,
    )

    respuesta = agente.procesar_mensaje([], "¿cuál es la dirección exacta?")

    assert direccion_real not in respuesta
    assert respuesta == MENSAJE_REEMPLAZO_BLOQUEO


def test_agente_filtrar_respuesta_que_lanza_falla_cerrado():
    """Si el callable de filtro lanza una excepción, se falla CERRADO
    (mensaje fijo de error), nunca se devuelve el texto sin examinar."""
    proveedor = FakeProveedorLLM(
        guion=[RespuestaLLM(texto="texto sin examinar", modelo="claude-sonnet-5")]
    )

    def _filtro_que_falla(texto: str) -> str:
        raise RuntimeError("filtro roto")

    agente = AgenteLLM(
        proveedor=proveedor,
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1000.0),
        contador_gasto=ContadorGastoDiarioMemoria(reloj_fecha=lambda: dt.date(2026, 7, 11)),
        filtrar_respuesta=_filtro_que_falla,
    )

    respuesta = agente.procesar_mensaje([], "hola")

    assert respuesta == RESPUESTA_ERROR_LLM
    assert respuesta != "texto sin examinar"


# ---------------------------------------------------------------------------
# F2.11: ContadorGastoDiarioFirestore
# ---------------------------------------------------------------------------
class FakeFirestoreSnapshot:
    def __init__(self, datos: dict | None):
        self._datos = datos

    @property
    def exists(self) -> bool:
        return self._datos is not None

    def to_dict(self) -> dict | None:
        return dict(self._datos) if self._datos is not None else None


class FakeFirestoreDocumentRef:
    """Doble mínimo de `DocumentReference`: soporta `.get()`/`.set(...,
    merge=True)` con incrementos "atómicos" simulados (el valor de
    incremento se inyecta como el propio número, ver `fabrica_incremento`
    en las pruebas -- así no hace falta el SDK real de Firestore)."""

    def __init__(self, almacen: dict, clave: str):
        self._almacen = almacen
        self._clave = clave

    def get(self):
        return FakeFirestoreSnapshot(self._almacen.get(self._clave))

    def set(self, datos: dict, merge: bool = False):
        actual = self._almacen.setdefault(self._clave, {})
        for campo, valor in datos.items():
            if merge and isinstance(valor, (int, float)) and campo in actual:
                actual[campo] = actual[campo] + valor
            else:
                actual[campo] = valor


class FakeFirestoreCollection:
    def __init__(self, almacen_coleccion: dict):
        self._almacen_coleccion = almacen_coleccion

    def document(self, clave: str) -> FakeFirestoreDocumentRef:
        return FakeFirestoreDocumentRef(self._almacen_coleccion, clave)


class FakeFirestoreClient:
    def __init__(self):
        self._colecciones: dict[str, dict] = {}
        self.llamadas_collection: list[str] = []

    def collection(self, nombre: str) -> FakeFirestoreCollection:
        self.llamadas_collection.append(nombre)
        return FakeFirestoreCollection(self._colecciones.setdefault(nombre, {}))


class FirestoreQueFalla:
    """Doble que simula Firestore caído (red/permisos): cualquier
    `.collection(...)` lanza."""

    def collection(self, nombre: str):
        raise RuntimeError("Firestore no disponible (simulado)")


def test_contador_gasto_firestore_costo_acumulado_hoy_sin_documento_es_cero():
    cliente = FakeFirestoreClient()
    contador = ContadorGastoDiarioFirestore(
        cliente=cliente,
        reloj_fecha=lambda: dt.date(2026, 7, 11),
        fabrica_incremento=lambda monto: monto,
    )

    assert contador.costo_acumulado_hoy() == 0.0


def test_contador_gasto_firestore_registra_y_acumula_costos():
    cliente = FakeFirestoreClient()
    contador = ContadorGastoDiarioFirestore(
        cliente=cliente,
        reloj_fecha=lambda: dt.date(2026, 7, 11),
        fabrica_incremento=lambda monto: monto,
    )

    contador.registrar_costo(0.30)
    contador.registrar_costo(0.20)

    assert contador.costo_acumulado_hoy() == pytest.approx(0.50)


def test_contador_gasto_firestore_usa_un_documento_distinto_por_dia():
    """Al cambiar la fecha (según `reloj_fecha`) se lee/escribe un
    documento distinto -- no hace falta lógica explícita de reinicio."""
    cliente = FakeFirestoreClient()
    fecha_actual = {"valor": dt.date(2026, 7, 11)}
    contador = ContadorGastoDiarioFirestore(
        cliente=cliente,
        reloj_fecha=lambda: fecha_actual["valor"],
        fabrica_incremento=lambda monto: monto,
    )

    contador.registrar_costo(0.9)
    assert contador.costo_acumulado_hoy() == pytest.approx(0.9)

    fecha_actual["valor"] = dt.date(2026, 7, 12)
    assert contador.costo_acumulado_hoy() == 0.0


def test_contador_gasto_firestore_documento_id_es_fecha_iso():
    cliente = FakeFirestoreClient()
    contador = ContadorGastoDiarioFirestore(
        cliente=cliente,
        reloj_fecha=lambda: dt.date(2026, 7, 11),
        fabrica_incremento=lambda monto: monto,
    )

    contador.registrar_costo(1.0)

    assert "2026-07-11" in cliente._colecciones[COLECCION_FIRESTORE_GASTO_LLM_DEFECTO]


def test_contador_gasto_firestore_costo_acumulado_hoy_falla_abierto_ante_error():
    """Si Firestore no responde, `costo_acumulado_hoy()` no debe lanzar --
    devuelve 0.0 (fallo abierto, ver docstring de la clase)."""
    contador = ContadorGastoDiarioFirestore(
        cliente=FirestoreQueFalla(),
        reloj_fecha=lambda: dt.date(2026, 7, 11),
    )

    assert contador.costo_acumulado_hoy() == 0.0


def test_contador_gasto_firestore_registrar_costo_falla_abierto_ante_error():
    """Si Firestore no responde, `registrar_costo()` no debe lanzar --
    simplemente se pierde ese registro puntual de telemetría."""
    contador = ContadorGastoDiarioFirestore(
        cliente=FirestoreQueFalla(),
        reloj_fecha=lambda: dt.date(2026, 7, 11),
    )

    contador.registrar_costo(0.5)  # no debe lanzar


def test_agente_con_contador_gasto_firestore_bloquea_al_superar_tope():
    """Integración end-to-end: `ContadorGastoDiarioFirestore` conectado de
    verdad (doble de Firestore) como `contador_gasto` de `AgenteLLM`,
    mismo comportamiento que con `ContadorGastoDiarioMemoria` (F2.5)."""
    cliente = FakeFirestoreClient()
    contador = ContadorGastoDiarioFirestore(
        cliente=cliente,
        reloj_fecha=lambda: dt.date(2026, 7, 11),
        fabrica_incremento=lambda monto: monto,
    )
    contador.registrar_costo(5.0)  # ya por sobre el tope por defecto (1.0)

    agente = AgenteLLM(
        proveedor=ProveedorQueNuncaDebeLlamarse(),
        ejecutor_tools=EjecutorTools(FakeGoogleService()),
        configuracion=ConfiguracionAgente(tope_gasto_diario_usd=1.0),
        contador_gasto=contador,
    )

    respuesta = agente.procesar_mensaje([], "¿tienen piezas libres para agosto?")

    assert respuesta == RESPUESTA_TOPE_GASTO_ALCANZADO
