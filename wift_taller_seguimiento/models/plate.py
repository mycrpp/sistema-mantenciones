import re

_PLATE_RE = re.compile(r"^([A-Z]+)(\d+)$")


def normalize_plate(plate):
    """Patente sin espacios ni guiones, en mayúsculas: 'hjwr-12' -> 'HJWR12'."""
    return re.sub(r"[\s\-·.]+", "", plate or "").upper()


def format_plate(plate):
    """Patente para mostrar, con guion antes de los números: 'HJWR12' -> 'HJWR-12'.
    Si no calza con letras + números, se devuelve tal cual (en mayúsculas)."""
    if not plate:
        return plate
    clean = normalize_plate(plate)
    match = _PLATE_RE.match(clean)
    return "%s-%s" % match.groups() if match else plate.strip().upper()
