"""Shared SlowAPI limiter (avoids circular imports with app.main)."""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
