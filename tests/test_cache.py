"""Pruebas de `app/cache.py` (CacheTTL) -- tarjeta F2.4.

Usa un reloj falso (contador manual) para probar la expiración de forma
determinística, sin `sleep()` real.
"""

from __future__ import annotations

from app.cache import CacheTTL


class RelojFalso:
    """Reloj inyectable: avanza solo cuando el test lo pide."""

    def __init__(self, inicio: float = 0.0) -> None:
        self._ahora = inicio

    def __call__(self) -> float:
        return self._ahora

    def avanzar(self, segundos: float) -> None:
        self._ahora += segundos


def test_valor_no_expira_antes_del_ttl():
    reloj = RelojFalso()
    cache = CacheTTL[str](ttl_segundos=300, reloj=reloj)

    cache.guardar("piezas-cacheadas")
    reloj.avanzar(299)

    assert cache.obtener() == "piezas-cacheadas"


def test_valor_expira_justo_al_cumplirse_el_ttl():
    reloj = RelojFalso()
    cache = CacheTTL[str](ttl_segundos=300, reloj=reloj)

    cache.guardar("piezas-cacheadas")
    reloj.avanzar(300)

    assert cache.obtener() is None


def test_valor_expira_bastante_despues_del_ttl():
    reloj = RelojFalso()
    cache = CacheTTL[str](ttl_segundos=300, reloj=reloj)

    cache.guardar("piezas-cacheadas")
    reloj.avanzar(1000)

    assert cache.obtener() is None


def test_obtener_sin_haber_guardado_devuelve_none():
    reloj = RelojFalso()
    cache = CacheTTL[str](ttl_segundos=300, reloj=reloj)

    assert cache.obtener() is None


def test_guardar_reinicia_el_ttl():
    reloj = RelojFalso()
    cache = CacheTTL[str](ttl_segundos=300, reloj=reloj)

    cache.guardar("v1")
    reloj.avanzar(250)
    cache.guardar("v2")  # reinicia el TTL desde este momento
    reloj.avanzar(250)  # 250 < 300 desde el segundo guardar

    assert cache.obtener() == "v2"


def test_invalidar_fuerza_un_miss():
    reloj = RelojFalso()
    cache = CacheTTL[str](ttl_segundos=300, reloj=reloj)

    cache.guardar("v1")
    cache.invalidar()

    assert cache.obtener() is None
