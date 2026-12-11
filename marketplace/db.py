from functools import lru_cache

from django.conf import settings
from pymongo import MongoClient


@lru_cache(maxsize=1)
def mongo_client():
    return MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=2500)


def database():
    return mongo_client()[settings.MONGO_DATABASE]
