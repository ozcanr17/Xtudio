import re

SECRET_WORDS = re.compile(r"secret|password|passwd|passcode|(?:^|[_.-])(?:pwd|pin|otp|cvv|cvc)(?:$|[_.-])|token|credential|api[_-]?key|parola|[sş]ifre", re.I)
HIDDEN = "***"


def secret_name(name):
    return bool(SECRET_WORDS.search(str(name).replace(" ", "_")))


def secret_header(name):
    return secret_name(name) or str(name).strip().lower() in {"authorization", "proxy-authorization", "cookie"}


def secret_object(definition):
    if not isinstance(definition, dict):
        return False
    metadata = definition.get("metadata") or {}
    return bool(metadata.get("sensitive")) or any(secret_name(name or "") for name in (definition.get("key"), definition.get("name"), metadata.get("name")))


def string_values(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (tuple, list)):
        for child in value:
            yield from string_values(child)
    elif isinstance(value, dict):
        for child in value.values():
            yield from string_values(child)
