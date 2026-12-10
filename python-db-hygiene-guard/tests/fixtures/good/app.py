"""Good fixture: offloaded read, module-level aliased, single validation.

No DB001-DB003 violation.
"""

from functools import cache

from sqlalchemy.orm import aliased

_PARENT = aliased(Item, name="parent")


@app.get("/api/v1/items")
async def list_items():
    def _read(repo):
        return repo.items()

    return await run_in_threadpool(_read)


@cache
def build_expression():
    parent = aliased(Item)
    return parent.id


def serialize(pair):
    return ItemOut.model_validate({**_fields(pair), "extra": 1})
