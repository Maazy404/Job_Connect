from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

from .errors import BusinessRuleError, DataAccessError


def mongo_safe(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {key: mongo_safe(item) for key, item in value.items() if key != "_id"}
    if isinstance(value, list):
        return [mongo_safe(item) for item in value]
    return value


class Repository:
    """Collection adapter injected into domain services."""

    def __init__(self, collection):
        self.collection = collection

    @staticmethod
    def _run(operation):
        try:
            return operation()
        except DuplicateKeyError as exc:
            raise BusinessRuleError("This record already exists.") from exc
        except PyMongoError as exc:
            raise DataAccessError("The database is temporarily unavailable.") from exc

    def find(self, query=None, sort=None, limit=0, session=None):
        def execute():
            cursor = self.collection.find(query or {}, session=session)
            if sort:
                cursor = cursor.sort(sort)
            if limit:
                cursor = cursor.limit(limit)
            return [mongo_safe(item) for item in cursor]
        return self._run(execute)

    def get(self, identity, session=None):
        return self._run(lambda: mongo_safe(
            self.collection.find_one({"id": identity}, session=session)
        ))

    def first(self, query, session=None):
        return self._run(lambda: mongo_safe(self.collection.find_one(query, session=session)))

    def insert(self, document, session=None):
        value = dict(document)
        value.setdefault("id", str(ObjectId()))
        self._run(lambda: self.collection.insert_one(value, session=session))
        return mongo_safe(value)

    def update(self, query, changes, session=None):
        self._run(lambda: self.collection.update_one(query, {"$set": changes}, session=session))
        return self.first(query, session=session)

    def atomic_update(self, query, changes, session=None):
        result = self._run(lambda: self.collection.find_one_and_update(
            query, {"$set": changes}, return_document=ReturnDocument.AFTER, session=session
        ))
        return mongo_safe(result)

    def delete(self, query, session=None):
        return self._run(lambda: self.collection.delete_one(query, session=session).deleted_count > 0)

    def count(self, query=None, session=None):
        return self._run(lambda: self.collection.count_documents(query or {}, session=session))
