from typing import Annotated

from fastapi import Query

SearchQuery = Annotated[
    str | None,
    Query(
        max_length=120,
        pattern=r"^[^\x00-\x1f\x7f-\x9f]*$",
        description="Case-insensitive literal substring. Surrounding whitespace is ignored.",
    ),
]
