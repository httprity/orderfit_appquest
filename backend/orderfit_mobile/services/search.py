from unicodedata import normalize

PAGE_SIZE = 25


def search_pattern(query: str | None) -> str | None:
    if not query:
        return None
    value = normalize("NFC", query.strip())
    if not value:
        return None
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"
