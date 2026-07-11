"""Caché en memoria con expiración (TTL) — Docs/desarrollo_tecnico.md §4.2.

El documento técnico pide cachear `Piezas`, `Politicas` y `FAQ` con un TTL
de ~5 minutos para reducir latencia y proteger la cuota de la API de
Sheets (§4.2 "Robustez y control de costos"). Esta clase es genérica a
propósito: la usa `google_service.py` (F2.4) para esas tres hojas, pero
no depende de nada de Sheets/Calendar, así que puede reutilizarse en
historias futuras que necesiten el mismo patrón (ej. telemetría).

Vive como instancia por proceso (memoria de la instancia de Cloud Run), no
compartida entre instancias -- coherente con `min-instances=0` y el
principio de costo ~$0: no se introduce ninguna dependencia externa
(Redis, Memorystore, etc.) solo para cachear datos que cambian pocas
veces al día.
"""

from __future__ import annotations

import time
from typing import Callable, Generic, TypeVar

T = TypeVar("T")


class CacheTTL(Generic[T]):
    """Guarda un único valor con expiración por tiempo.

    `reloj` es inyectable (por defecto `time.monotonic`) para poder
    probar la expiración de forma determinística en pruebas, sin
    `sleep()` real.
    """

    def __init__(
        self,
        ttl_segundos: float = 300,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl_segundos = ttl_segundos
        self._reloj = reloj
        self._valor: T | None = None
        self._vence_en: float | None = None

    def obtener(self) -> T | None:
        """Devuelve el valor cacheado, o `None` si nunca se guardó o si
        ya venció el TTL (en cuyo caso también se limpia el estado
        interno, para no arrastrar un valor vencido)."""
        if self._valor is None or self._vence_en is None:
            return None
        if self._reloj() >= self._vence_en:
            self.invalidar()
            return None
        return self._valor

    def guardar(self, valor: T) -> None:
        """Guarda `valor` y reinicia el TTL desde ahora."""
        self._valor = valor
        self._vence_en = self._reloj() + self._ttl_segundos

    def invalidar(self) -> None:
        """Fuerza que la próxima lectura sea un miss (ej. tras escribir
        un dato que invalida lo cacheado)."""
        self._valor = None
        self._vence_en = None
