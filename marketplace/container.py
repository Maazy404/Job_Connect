from functools import lru_cache

from .db import database
from .repositories import Repository
from .services import ServiceContainer


@lru_cache(maxsize=1)
def container():
    db = database()
    indexes = {
        "users": [("email", {"unique": True})],
        "profiles": [("userId", {"unique": True})],
        "skills": [("nameNormalized", {"unique": True, "sparse": True})],
        "sessions": [("tokenHash", {"unique": True})],
    }
    for collection, definitions in indexes.items():
        for key, options in definitions:
            db[collection].create_index(key, **options)
    db["proposals"].create_index([("jobId", 1), ("freelancerId", 1)], unique=True)
    db["offers"].create_index(
        "jobId", unique=True, partialFilterExpression={"status": "PENDING"}
    )
    db["contracts"].create_index("jobId", unique=True)
    db["payments"].create_index("contractId", unique=True)
    db["reviews"].create_index([("contractId", 1), ("reviewerId", 1)], unique=True)
    return ServiceContainer(db)
