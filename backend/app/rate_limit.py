"""Limite de tentativas em memória.

Vale por processo. Com mais de uma réplica, use também a regra equivalente no proxy.
"""
import time
from ipaddress import ip_address
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import get_settings

MAX_TRACKED_KEYS = 10_000


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window_seconds:
            hits.popleft()
        return hits

    def acquire(self, key: str) -> None:
        """Conta a tentativa antes de processá-la, para que rajadas paralelas não passem do limite."""
        now = time.monotonic()
        if len(self._hits) >= MAX_TRACKED_KEYS:
            for stale in list(self._hits):
                if not self._prune(stale, now):
                    del self._hits[stale]
        hits = self._prune(key, now)
        if len(hits) >= self.limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="muitas tentativas; aguarde alguns minutos e tente novamente",
                headers={"Retry-After": str(self.window_seconds)},
            )
        hits.append(now)

    def refund(self, key: str) -> None:
        """Devolve uma tentativa bem-sucedida: só as falhas devem consumir o limite."""
        if self._hits.get(key):
            self._hits[key].pop()

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)

    def clear(self) -> None:
        self._hits.clear()


def client_ip(request: Request) -> str:
    """Endereço de quem acessa. O cabeçalho só vale com PROXY_SECRET, exigido em `main.py`: sem ele, seria forjável."""
    if get_settings().proxy_secret:
        try:
            return str(ip_address(request.headers.get("X-Client-IP", "").strip()))
        except ValueError:
            return "unknown"
    return request.client.host if request.client else "unknown"


login_by_account = RateLimiter(limit=5, window_seconds=15 * 60)
login_by_ip = RateLimiter(limit=30, window_seconds=15 * 60)
register_by_ip = RateLimiter(limit=20, window_seconds=60 * 60)
password_reset_by_ip = RateLimiter(limit=10, window_seconds=15 * 60)
password_reset_by_account = RateLimiter(limit=3, window_seconds=15 * 60)
# Folgado: a agenda aberta se atualiza sozinha e várias pessoas podem dividir o mesmo IP.
public_schedule_by_ip = RateLimiter(limit=240, window_seconds=60)
ALL_LIMITERS = (
    login_by_account,
    login_by_ip,
    register_by_ip,
    password_reset_by_ip,
    password_reset_by_account,
    public_schedule_by_ip,
)
