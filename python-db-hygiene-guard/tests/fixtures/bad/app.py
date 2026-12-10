"""Bad fixture: one violation of each DB001-DB003."""

from sqlalchemy.orm import aliased


@app.get("/api/v1/items")
async def list_items():
    return repo.items()


def load_rows(session):
    parent = aliased(Item)
    return session.scalars(select(parent))


def serialize(pair):
    return ItemOut.model_validate({**_fields(pair).model_dump(), "extra": 1})
