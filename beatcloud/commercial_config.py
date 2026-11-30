"""Explicit commercial configuration. No payment operations."""
import re

from django.core.exceptions import ImproperlyConfigured


def load_penalty_policy(environ):
    prefix = "SUBSCRIPTION_PENALTY_POLICY_"

    flag = environ.get(
        prefix + "ENABLED", "false"
    ).strip().lower()

    if flag not in ("true", "false"):
        raise ImproperlyConfigured(
            "Invalid commercial policy activation flag."
        )

    if flag == "false":
        return None

    version = environ.get(prefix + "VERSION", "")
    text = environ.get(prefix + "TEXT", "").strip()
    amount = environ.get(prefix + "FINE_CLP", "")

    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", version):
        raise ImproperlyConfigured(
            "Invalid commercial policy version."
        )

    if not 20 <= len(text) <= 10000 or chr(0) in text:
        raise ImproperlyConfigured(
            "Invalid commercial policy terms."
        )

    try:
        text.encode("utf-8")
    except UnicodeError:
        raise ImproperlyConfigured(
            "Invalid commercial policy encoding."
        ) from None

    if not re.fullmatch(r"[1-9][0-9]{0,7}", amount):
        raise ImproperlyConfigured(
            "Invalid commercial penalty amount."
        )

    return {
        "version": version,
        "text": text,
        "fine_amount_clp": int(amount),
    }


def load_commercial_flag(environ, name):
    value = environ.get(name, "false").strip().lower()
    if value not in ("true", "false"):
        raise ImproperlyConfigured("Invalid commercial flag: " + name)
    return value == "true"
