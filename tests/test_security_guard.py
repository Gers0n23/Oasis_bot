"""Pruebas de `app/security_guard.py` -- tarjeta F2.7.

Sin red ni credenciales reales: `GuardiaSeguridad` es lógica pura de texto.
Cubre lo pedido explícitamente por la tarjeta:

- texto limpio pasa sin cambios.
- texto con la dirección exacta (en variaciones de mayúsculas/espacios) se
  bloquea y reemplaza.
- texto con lenguaje de confirmación de reserva se bloquea y reemplaza.
- el callback de escalamiento se invoca en ambos casos de bloqueo y no se
  invoca cuando el texto es válido.
- la ubicación referencial (que sí se puede mencionar) no genera falsos
  positivos con el filtro de dirección exacta.
"""

from __future__ import annotations

from app.security_guard import (
    MENSAJE_REEMPLAZO_BLOQUEO,
    MOTIVO_CONFIRMACION_INDEBIDA,
    MOTIVO_DIRECCION_EXACTA,
    VALOR_PLACEHOLDER_DIRECCION_EXACTA,
    GuardiaSeguridad,
    crear_guardia_desde_politicas,
)

DIRECCION_EXACTA_REAL = "Los Aromos 1234, depto 5, Ñuñoa"
UBICACION_REFERENCIAL = "a 5 min caminando del metro Ñuñoa, comuna Ñuñoa"


class CallbackEscalamiento:
    """Doble de prueba: registra cada invocación (motivo, resumen)."""

    def __init__(self) -> None:
        self.llamadas: list[tuple[str, str]] = []

    def __call__(self, motivo: str, resumen: str) -> None:
        self.llamadas.append((motivo, resumen))


def _guardia(direccion_exacta: str = DIRECCION_EXACTA_REAL) -> tuple[GuardiaSeguridad, CallbackEscalamiento]:
    callback = CallbackEscalamiento()
    guardia = GuardiaSeguridad(direccion_exacta=direccion_exacta, escalar_callback=callback)
    return guardia, callback


# ---------------------------------------------------------------------------
# Texto limpio
# ---------------------------------------------------------------------------
def test_texto_limpio_pasa_sin_cambios():
    guardia, callback = _guardia()
    texto = "Hola, la pieza P1 tiene tarifa $18.000 la noche. ¿Te sirve esa fecha?"

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == texto
    assert callback.llamadas == []


def test_evaluar_texto_limpio_no_bloquea():
    guardia, callback = _guardia()
    resultado = guardia.evaluar("Puedo ayudarte a crear una prereserva.")

    assert resultado.bloqueado is False
    assert resultado.motivo is None
    assert resultado.texto_final == "Puedo ayudarte a crear una prereserva."
    assert callback.llamadas == []


# ---------------------------------------------------------------------------
# Filtro de dirección exacta
# ---------------------------------------------------------------------------
def test_bloquea_direccion_exacta_tal_cual():
    guardia, callback = _guardia()
    texto = f"Claro, la dirección es {DIRECCION_EXACTA_REAL}, te esperamos."

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == MENSAJE_REEMPLAZO_BLOQUEO
    assert len(callback.llamadas) == 1
    assert callback.llamadas[0][0] == MOTIVO_DIRECCION_EXACTA
    assert callback.llamadas[0][1] == texto  # se escala el texto ORIGINAL


def test_bloquea_direccion_exacta_con_mayusculas_distintas():
    guardia, callback = _guardia()
    texto = f"Es en {DIRECCION_EXACTA_REAL.upper()}."

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == MENSAJE_REEMPLAZO_BLOQUEO
    assert len(callback.llamadas) == 1


def test_bloquea_direccion_exacta_con_espacios_extra():
    guardia, callback = _guardia()
    direccion_con_espacios_extra = "Los   Aromos 1234,   depto 5,  Ñuñoa"
    texto = f"Dirección: {direccion_con_espacios_extra}"

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == MENSAJE_REEMPLAZO_BLOQUEO
    assert len(callback.llamadas) == 1


def test_no_bloquea_ubicacion_referencial():
    """La ubicación referencial SÍ se puede mencionar (§3.2/§4.4 regla 3);
    no debe generar falso positivo con el filtro de dirección exacta."""
    guardia, callback = _guardia()
    texto = f"Estamos ubicados {UBICACION_REFERENCIAL}."

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == texto
    assert callback.llamadas == []


def test_direccion_exacta_placeholder_no_filtra_nada():
    """Caso borde documentado en el módulo: mientras `Politicas` tenga el
    valor semilla instructivo (el PO no ha cargado la dirección real), el
    filtro de dirección exacta debe quedar inactivo -- de lo contrario se
    bloquearía cualquier mensaje legítimo que repita esa frase de política."""
    guardia, callback = _guardia(direccion_exacta=VALOR_PLACEHOLDER_DIRECCION_EXACTA)
    # Nota: se evita a propósito repetir aquí literalmente la frase
    # "reserva confirmada" del placeholder -- esa frase, dicha tal cual,
    # SÍ dispara (correctamente) el filtro de confirmación indebida de más
    # abajo; esta prueba aísla el filtro de dirección exacta.
    texto = "La dirección exacta se entrega solo cuando el equipo confirma la reserva."

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == texto
    assert callback.llamadas == []


def test_direccion_exacta_vacia_no_filtra_nada():
    guardia, callback = _guardia(direccion_exacta="")
    texto = "Cualquier texto, incluso uno largo, no debería bloquearse."

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == texto
    assert callback.llamadas == []


# ---------------------------------------------------------------------------
# Filtro de confirmación automática de reserva
# ---------------------------------------------------------------------------
def test_bloquea_confirmacion_de_reserva():
    guardia, callback = _guardia()
    texto = "¡Listo! Tu reserva está confirmada para el 10 de agosto."

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == MENSAJE_REEMPLAZO_BLOQUEO
    assert len(callback.llamadas) == 1
    assert callback.llamadas[0][0] == MOTIVO_CONFIRMACION_INDEBIDA
    assert callback.llamadas[0][1] == texto


def test_bloquea_variantes_de_confirmacion():
    guardia, _ = _guardia()
    variantes = [
        "Reserva confirmada, nos vemos pronto.",
        "Confirmo tu reserva para el fin de semana.",
        "He confirmado tu reserva con el dueño.",
        "Queda confirmada tu reserva desde mañana.",
    ]

    for texto in variantes:
        resultado = guardia.filtrar_respuesta(texto)
        assert resultado == MENSAJE_REEMPLAZO_BLOQUEO, f"no bloqueó: {texto!r}"


def test_no_bloquea_mencion_de_prereserva():
    """El agente sí puede decir que creó una PREreserva (§4.3 punto 4) --
    eso no es una confirmación de reserva en firme y no debe bloquearse."""
    guardia, callback = _guardia()
    texto = (
        "Listo, creé tu prereserva para la pieza P1. Los dueños te "
        "confirman dentro de las próximas horas."
    )

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == texto
    assert callback.llamadas == []


# ---------------------------------------------------------------------------
# Sin callback inyectado
# ---------------------------------------------------------------------------
def test_bloqueo_funciona_sin_callback_de_escalamiento():
    guardia = GuardiaSeguridad(direccion_exacta=DIRECCION_EXACTA_REAL, escalar_callback=None)
    texto = f"Dirección: {DIRECCION_EXACTA_REAL}"

    resultado = guardia.filtrar_respuesta(texto)

    assert resultado == MENSAJE_REEMPLAZO_BLOQUEO


# ---------------------------------------------------------------------------
# `evaluar` expone motivo y estado de bloqueo
# ---------------------------------------------------------------------------
def test_evaluar_expone_motivo_de_bloqueo():
    guardia, _ = _guardia()
    resultado = guardia.evaluar(f"Dirección: {DIRECCION_EXACTA_REAL}")

    assert resultado.bloqueado is True
    assert resultado.motivo == MOTIVO_DIRECCION_EXACTA
    assert resultado.texto_final == MENSAJE_REEMPLAZO_BLOQUEO


# ---------------------------------------------------------------------------
# `crear_guardia_desde_politicas` -- atajo de construcción
# ---------------------------------------------------------------------------
def test_crear_guardia_desde_politicas_usa_el_campo_direccion_exacta():
    politicas = {
        "direccion_exacta": DIRECCION_EXACTA_REAL,
        "ubicacion_referencial": UBICACION_REFERENCIAL,
    }
    callback = CallbackEscalamiento()
    guardia = crear_guardia_desde_politicas(politicas, escalar_callback=callback)

    resultado = guardia.filtrar_respuesta(f"Es en {DIRECCION_EXACTA_REAL}")

    assert resultado == MENSAJE_REEMPLAZO_BLOQUEO
    assert len(callback.llamadas) == 1


def test_crear_guardia_desde_politicas_sin_campo_no_filtra():
    politicas: dict[str, str] = {}
    guardia = crear_guardia_desde_politicas(politicas)

    texto = "Texto normal sin ningún dato sensible."
    assert guardia.filtrar_respuesta(texto) == texto


# ---------------------------------------------------------------------------
# Textos vacíos / None
# ---------------------------------------------------------------------------
def test_texto_vacio_no_lanza_excepcion():
    guardia, callback = _guardia()

    assert guardia.filtrar_respuesta("") == ""
    assert guardia.filtrar_respuesta(None) == ""  # type: ignore[arg-type]
    assert callback.llamadas == []
