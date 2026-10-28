"""Document store.

Two backends, one small interface:

- FileRepository (the default) writes JSON files under DATA_DIR. No database
  install is required, which is what makes `uvicorn` work on a laptop.
- MongoRepository is used when MONGO_URL is set. That is the database the
  existing marketing site was built against.

Filters are equality checks on top-level fields. That is the whole query
language on purpose, so both backends stay easy to read. Every product
collection stores outlet_id (users store the owner's outlet_id). Marketing
leads are the exception: they exist before an account does.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path


class Repository:
    async def insert(self, collection: str, doc: dict) -> dict:
        raise NotImplementedError

    async def find_one(self, collection: str, filt: dict) -> dict | None:
        raise NotImplementedError

    async def find_many(
        self,
        collection: str,
        filt: dict,
        limit: int = 100,
        sort_key: str | None = None,
        descending: bool = False,
    ) -> list[dict]:
        raise NotImplementedError

    async def update_one(self, collection: str, filt: dict, patch: dict) -> dict | None:
        raise NotImplementedError

    async def replace_one(self, collection: str, filt: dict, doc: dict, upsert: bool = False) -> dict:
        raise NotImplementedError

    async def delete_many(self, collection: str, filt: dict) -> int:
        raise NotImplementedError


def _matches(doc: dict, filt: dict) -> bool:
    return all(doc.get(key) == value for key, value in filt.items())


class FileRepository(Repository):
    """One JSON file per collection. Writes are atomic renames."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "uploads").mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, collection: str) -> Path:
        safe = collection.replace("/", "")
        return self.root / f"{safe}.json"

    def _read(self, collection: str) -> list[dict]:
        path = self._path(collection)
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, collection: str, docs: list[dict]) -> None:
        path = self._path(collection)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(docs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)

    async def insert(self, collection: str, doc: dict) -> dict:
        stored = dict(doc)
        with self._lock:
            docs = self._read(collection)
            docs.append(stored)
            self._write(collection, docs)
        return stored

    async def find_one(self, collection: str, filt: dict) -> dict | None:
        with self._lock:
            for doc in self._read(collection):
                if _matches(doc, filt):
                    return dict(doc)
        return None

    async def find_many(
        self,
        collection: str,
        filt: dict,
        limit: int = 100,
        sort_key: str | None = None,
        descending: bool = False,
    ) -> list[dict]:
        with self._lock:
            docs = [dict(doc) for doc in self._read(collection) if _matches(doc, filt)]
        if sort_key:
            docs.sort(key=lambda doc: doc.get(sort_key) or "", reverse=descending)
        return docs[:limit]

    async def update_one(self, collection: str, filt: dict, patch: dict) -> dict | None:
        with self._lock:
            docs = self._read(collection)
            for index, doc in enumerate(docs):
                if _matches(doc, filt):
                    updated = dict(doc)
                    updated.update(patch)
                    docs[index] = updated
                    self._write(collection, docs)
                    return dict(updated)
        return None

    async def replace_one(self, collection: str, filt: dict, doc: dict, upsert: bool = False) -> dict:
        stored = dict(doc)
        with self._lock:
            docs = self._read(collection)
            for index, existing in enumerate(docs):
                if _matches(existing, filt):
                    docs[index] = stored
                    self._write(collection, docs)
                    return stored
            if not upsert:
                return stored
            docs.append(stored)
            self._write(collection, docs)
        return stored

    async def delete_many(self, collection: str, filt: dict) -> int:
        with self._lock:
            docs = self._read(collection)
            kept = [doc for doc in docs if not _matches(doc, filt)]
            removed = len(docs) - len(kept)
            if removed:
                self._write(collection, kept)
        return removed


class MongoRepository(Repository):
    """Same methods on Motor. Imported only when MONGO_URL is set."""

    def __init__(self, url: str, db_name: str):
        try:
            from motor.motor_asyncio import AsyncIOMotorClient
        except ImportError as exc:  # pragma: no cover - depends on the install
            raise RuntimeError(
                "MONGO_URL is set but the motor package is not installed. "
                "Install backend/requirements-sprint1.txt or unset MONGO_URL to use JSON files."
            ) from exc
        self._client = AsyncIOMotorClient(url)
        self._db = self._client[db_name]

    def _col(self, name: str):
        return self._db[name]

    async def ensure_indexes(self) -> None:
        await self._col("users").create_index("email", unique=True, sparse=True)
        await self._col("users").create_index("phone", unique=True, sparse=True)
        await self._col("bills").create_index(
            [("outlet_id", 1), ("dedupe_key", 1)], unique=True
        )
        await self._col("outlets").create_index("owner_user_id")

    async def insert(self, collection: str, doc: dict) -> dict:
        # Motor adds _id to the dict it is given. Copy so callers keep a clean document.
        await self._col(collection).insert_one(dict(doc))
        return doc

    async def find_one(self, collection: str, filt: dict) -> dict | None:
        return await self._col(collection).find_one(filt, {"_id": 0})

    async def find_many(
        self,
        collection: str,
        filt: dict,
        limit: int = 100,
        sort_key: str | None = None,
        descending: bool = False,
    ) -> list[dict]:
        cursor = self._col(collection).find(filt, {"_id": 0})
        if sort_key:
            cursor = cursor.sort(sort_key, -1 if descending else 1)
        return await cursor.to_list(length=limit)

    async def update_one(self, collection: str, filt: dict, patch: dict) -> dict | None:
        from pymongo import ReturnDocument

        return await self._col(collection).find_one_and_update(
            filt,
            {"$set": patch},
            projection={"_id": 0},
            return_document=ReturnDocument.AFTER,
        )

    async def replace_one(self, collection: str, filt: dict, doc: dict, upsert: bool = False) -> dict:
        await self._col(collection).replace_one(filt, dict(doc), upsert=upsert)
        return doc

    async def delete_many(self, collection: str, filt: dict) -> int:
        result = await self._col(collection).delete_many(filt)
        return result.deleted_count

    async def close(self) -> None:
        self._client.close()


def build_repo(settings) -> Repository:
    if settings.mongo_url:
        return MongoRepository(settings.mongo_url, settings.db_name)
    return FileRepository(settings.data_dir)


def storage_name(repo: Repository) -> str:
    return "mongo" if isinstance(repo, MongoRepository) else "file"
