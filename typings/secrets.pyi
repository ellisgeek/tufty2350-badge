"""`import secrets` on the badge loads the firmware's frozen secrets module: it
copies everything from /secrets.py (or /system/secrets.py) and adds require().
These are the keys the stock apps use; add yours here if ty should know them."""

from typing import Any, NoReturn

WIFI_SSID: str
WIFI_PASSWORD: str
REGION: str
"""us, cuba, eu, moldova, lebanon, egypt, chile, australia or nz (for DST rules)."""
TIMEZONE: int
"""Offset from GMT in hours."""

def require(*keys: str) -> None | NoReturn:
    """Show an error and reset unless every key is set to something non-empty."""

def __getattr__(name: str) -> Any: ...
