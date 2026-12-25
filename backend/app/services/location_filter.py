"""Detect coordinate-like text so it stays out of saved review records."""
import re

REDACTED = "[location removed]"

_LOCATION = re.compile(
    r"-?\b\d{1,3}\.\d{3,}\s*[,;/ ]\s*-?\d{1,3}\.\d{3,}"  # decimal pair
    r"|\d{1,3}\s*\u00b0"  # degree notation
    r"|\b(?:latitude|longitude|gps|coordinates?)\b"
    r"|\b(?:lat|lon|lng)\b\s*[:=]?\s*-?\d"
    r"|\bgeo:-?\d",
    re.IGNORECASE,
)


def has_location(text):
    return bool(text and _LOCATION.search(text))


def redact_location(text):
    return REDACTED if has_location(text) else text
