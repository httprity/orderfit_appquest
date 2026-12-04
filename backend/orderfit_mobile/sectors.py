import json
from pathlib import Path

SECTORS = json.loads(
    (Path(__file__).parent / "catalog" / "sectors.json").read_text(encoding="utf-8")
)
DEFAULT_SECTOR = next(iter(SECTORS))


def context(sector: str = DEFAULT_SECTOR) -> str:
    config = SECTORS[sector]
    return f"{config['label']}: " + ", ".join(config["costHeads"] + config["planning"])
