"""Conservative merging and display filtering of printer supply status."""
import re


def supply_identity(key, item):
    if key in ("black", "cyan", "magenta", "yellow", "tricolor"):
        return key
    label = str(item.get("label") or "").lower()
    if re.search(r"tri[ -]?colou?r|multi[ -]?colou?r", label):
        return "tricolor"
    for color in ("black", "cyan", "magenta", "yellow"):
        if re.search(r"\b" + color + r"\b", label):
            return color
    return None


def measured(item):
    value = item.get("level")
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100


def merge_supplies(ipp, snmp):
    """Prefer measured IPP values; fill matching gaps from SNMP when possible."""
    merged = {k: dict(v) for k, v in ipp.items()}
    for key, item in snmp.items():
        identity = supply_identity(key, item)
        match = next((k for k, v in merged.items()
                      if identity and supply_identity(k, v) == identity), None)
        if match is not None:
            if not measured(merged[match]) and measured(item):
                merged[match] = dict(merged[match], **item)
            continue
        if key in merged:
            if not measured(merged[key]) and measured(item):
                merged[key] = dict(item)
            continue
        # An unidentified, unmeasured SNMP entry cannot establish a second supply.
        if identity or measured(item) or not merged:
            merged[key] = dict(item)
    return merged


def informational_description(text):
    """Ignore only the standalone HP genuine-cartridge template."""
    return bool(re.fullmatch(r"\s*genuine(?:\s+hp)?\s+%s\s+cartridge\.?\s*", str(text), re.I))


def redact_report(text):
    """Mask known sensitive fields in diagnostic output before sharing."""
    text = re.sub(r"(?im)^(\s*(?:printer-geo-location|printer-wifi-ssid)\s*\([^\n]*?\)\s*=).*$", r"\1 [REDACTED]", text)
    text = re.sub(r"(?i)(\bSN:)[^;\s]+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(serial=)[^&\s\x27\x22]+", r"\1[REDACTED]", text)
    return text
