"""Bounded, source-aware historical atlas ingestion and PyQt6 workspace.

The atlas deliberately uses provider adapters instead of a hard-coded history
spreadsheet.  Each adapter returns a normalized core record plus ``extra`` and
``raw`` payloads so new providers can add fields without a schema migration.
SQLite stores the normalized fields, compressed raw payload, provenance, and
import-job state locally.  The storage budget is per atlas collection and is
enforced before each record is committed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any, Iterable, Iterator
from urllib.parse import urlencode
import uuid

import requests
from PyQt6.QtCore import QSignalBlocker, QObject, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from AIHMapps.shared.app_paths import user_data_dir


GIB = 1024**3
DEFAULT_BUDGET_GIB = 3
MAX_BUDGET_GIB = 5
USER_AGENT = "AIHM-Historical-Atlas/0.1 (source-aware research client)"


# The writing document calls for a small curated seed so the first experience
# is useful before a user runs a network import. These are clearly marked as
# preview records and are never treated as a complete historical corpus.
US_PREVIEW_RECORDS: tuple[dict[str, Any], ...] = (
    {
        "id": "indigenous-history",
        "title": "Indigenous nations and societies",
        "record_type": "long-duration context",
        "category": "Indigenous history",
        "start": -10000,
        "end": 1607,
        "description": "Preview context for the many Indigenous nations and societies whose histories precede European colonization and continue into the present.",
        "lat": 39.8,
        "lon": -98.6,
        "url": "https://www.loc.gov/collections/",
    },
    {
        "id": "jamestown",
        "title": "Jamestown settlement",
        "record_type": "settlement",
        "category": "Colonial America",
        "start": 1607,
        "end": 1699,
        "description": "The English settlement at Jamestown was established in 1607 in the Virginia Colony.",
        "lat": 37.21,
        "lon": -76.78,
        "url": "https://www.nps.gov/jame/index.htm",
    },
    {
        "id": "independence",
        "title": "Declaration of Independence",
        "record_type": "founding document",
        "category": "Founding era",
        "start": 1776,
        "end": 1776,
        "description": "The Continental Congress adopted the Declaration of Independence on July 4, 1776.",
        "lat": 39.9489,
        "lon": -75.1500,
        "url": "https://www.archives.gov/founding-docs/declaration",
    },
    {
        "id": "revolution",
        "title": "American Revolutionary War",
        "record_type": "conflict",
        "category": "Revolutionary period",
        "start": 1775,
        "end": 1783,
        "description": "The Revolutionary War led to independence from Great Britain and the formation of the United States.",
        "lat": 42.36,
        "lon": -71.06,
        "url": "https://www.loc.gov/collections/",
    },
    {
        "id": "articles",
        "title": "Articles of Confederation",
        "record_type": "founding document",
        "category": "Founding era",
        "start": 1781,
        "end": 1789,
        "description": "The Articles of Confederation provided the first governing framework for the United States.",
        "lat": 39.9489,
        "lon": -75.1500,
        "url": "https://www.archives.gov/milestone-documents/articles-of-confederation",
    },
    {
        "id": "constitution",
        "title": "U.S. Constitution",
        "record_type": "founding document",
        "category": "Founding era",
        "start": 1787,
        "end": 1789,
        "description": "The Constitutional Convention drafted the Constitution in 1787; it took effect in 1789.",
        "lat": 39.9489,
        "lon": -75.1500,
        "url": "https://www.archives.gov/founding-docs/constitution",
    },
    {
        "id": "louisiana-purchase",
        "title": "Louisiana Purchase",
        "record_type": "territorial change",
        "category": "Territorial expansion",
        "start": 1803,
        "end": 1803,
        "description": "The United States acquired a large territory from France in 1803, expanding west of the Mississippi River.",
        "lat": 38.0,
        "lon": -92.0,
        "url": "https://www.loc.gov/collections/",
    },
    {
        "id": "civil-war",
        "title": "Civil War and Reconstruction",
        "record_type": "conflict and transition",
        "category": "Civil War and Reconstruction",
        "start": 1861,
        "end": 1877,
        "description": "The Civil War and Reconstruction reshaped the Union, emancipation, citizenship, and federal authority.",
        "lat": 38.9,
        "lon": -77.0,
        "url": "https://www.archives.gov/research/military/civil-war",
    },
    {
        "id": "industrialization",
        "title": "Industrialization and urban growth",
        "record_type": "economic transition",
        "category": "Industry and society",
        "start": 1870,
        "end": 1929,
        "description": "Industrial growth, railroads, immigration, and urbanization transformed the U.S. economy and society.",
        "lat": 40.71,
        "lon": -74.01,
        "url": "https://www.loc.gov/collections/",
    },
    {
        "id": "nineteenth-amendment",
        "title": "Nineteenth Amendment",
        "record_type": "constitutional change",
        "category": "Rights and citizenship",
        "start": 1920,
        "end": 1920,
        "description": "The Nineteenth Amendment prohibited denying the right to vote on the basis of sex.",
        "lat": 38.9,
        "lon": -77.0,
        "url": "https://www.archives.gov/milestone-documents/19th-amendment",
    },
    {
        "id": "civil-rights-act",
        "title": "Civil Rights Act of 1964",
        "record_type": "federal legislation",
        "category": "Rights and citizenship",
        "start": 1964,
        "end": 1964,
        "description": "The Civil Rights Act of 1964 prohibited discrimination in major areas of public life.",
        "lat": 38.9,
        "lon": -77.0,
        "url": "https://www.archives.gov/milestone-documents/civil-rights-act",
    },
    {
        "id": "moon-landing",
        "title": "Apollo 11 Moon landing",
        "record_type": "science and technology",
        "category": "Science and technology",
        "start": 1969,
        "end": 1969,
        "description": "Apollo 11 completed the first crewed landing on the Moon in July 1969.",
        "lat": 28.5721,
        "lon": -80.6480,
        "url": "https://www.nasa.gov/mission/apollo-11/",
    },
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_year(value: Any) -> int | None:
    """Extract an astronomical year from common API date formats."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = re.search(r"(?<!\d)(-?\d{1,6})(?:[-/T]|$)", text)
    return int(match.group(1)) if match else None


def parse_point(value: Any) -> tuple[float | None, float | None]:
    """Parse common WKT or coordinate-array values into latitude/longitude."""
    if value is None:
        return None, None
    if isinstance(value, dict):
        return value.get("lat"), value.get("lon") or value.get("lng")
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return float(value[1]), float(value[0])
    match = re.search(r"-?\d+(?:\.\d+)?\s+(-?\d+(?:\.\d+)?)", str(value))
    if not match:
        return None, None
    numbers = re.findall(r"-?\d+(?:\.\d+)?", str(value))
    return (float(numbers[1]), float(numbers[0])) if len(numbers) >= 2 else (None, None)


def safe_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def record_key(source_id: str, source_record_id: str, title: str) -> str:
    value = "|".join((source_id, source_record_id or title, title))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SourceDefinition:
    id: str
    name: str
    kind: str
    url: str
    license: str
    description: str
    requires_key: bool = False


@dataclass(frozen=True)
class ImportReport:
    job_id: str
    source_id: str
    imported: int
    skipped: int
    error: str = ""


DEFAULT_SOURCES: tuple[SourceDefinition, ...] = (
    SourceDefinition(
        "wikidata",
        "Wikidata · U.S. historical entities",
        "wikidata",
        "https://query.wikidata.org/sparql",
        "CC0 for structured data",
        "Primary U.S. history source: structured entities, dates, relationships, coordinates, offices, places, and events. Use a narrow query or a dump for very large harvests.",
    ),
    SourceDefinition(
        "loc",
        "Library of Congress · U.S. historical collections",
        "loc",
        "https://www.loc.gov/search/",
        "Per-record terms; preserve item attribution",
        "Machine-readable JSON metadata for U.S. books, maps, manuscripts, photos, newspapers, and digitized collections.",
    ),
)


class HistoricalSQLiteStore:
    """SQLite catalog with compressed raw payloads and a hard collection budget."""

    def __init__(self, root: Path | None = None, budget_gib: int = DEFAULT_BUDGET_GIB):
        self.root = (root or (user_data_dir() / "historical_atlas")).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "historical_atlas.sqlite3"
        with self.connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS collection_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    url TEXT NOT NULL,
                    license TEXT NOT NULL,
                    description TEXT NOT NULL,
                    retrieved_at TEXT NOT NULL,
                    config_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS records (
                    record_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    record_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    entity TEXT NOT NULL,
                    region TEXT NOT NULL,
                    category TEXT NOT NULL,
                    start_year INTEGER,
                    end_year INTEGER,
                    date_precision TEXT NOT NULL,
                    description TEXT NOT NULL,
                    latitude REAL,
                    longitude REAL,
                    geometry_json TEXT NOT NULL,
                    source_record_id TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    license TEXT NOT NULL,
                    confidence TEXT NOT NULL,
                    status TEXT NOT NULL,
                    extra_json TEXT NOT NULL,
                    raw_blob BLOB NOT NULL,
                    storage_bytes INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(source_id) REFERENCES sources(source_id)
                );
                CREATE INDEX IF NOT EXISTS idx_records_dates ON records(start_year, end_year);
                CREATE INDEX IF NOT EXISTS idx_records_entity ON records(entity);
                CREATE INDEX IF NOT EXISTS idx_records_region ON records(region);
                CREATE INDEX IF NOT EXISTS idx_records_source ON records(source_id);
                CREATE TABLE IF NOT EXISTS import_jobs (
                    job_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    query_text TEXT NOT NULL,
                    page_limit INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    imported INTEGER NOT NULL DEFAULT 0,
                    skipped INTEGER NOT NULL DEFAULT 0,
                    error TEXT NOT NULL DEFAULT '',
                    started_at TEXT NOT NULL,
                    finished_at TEXT
                );
                """
            )
            self._set_meta_locked(connection, "budget_bytes", str(budget_gib * GIB))
            self._set_meta_locked(connection, "schema_version", "1")

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _set_meta_locked(connection: sqlite3.Connection, key: str, value: str) -> None:
        connection.execute(
            "INSERT INTO collection_meta(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def _meta(self, key: str, default: str = "") -> str:
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM collection_meta WHERE key=?", (key,)).fetchone()
        return str(row[0]) if row else default

    @property
    def budget_bytes(self) -> int:
        return int(self._meta("budget_bytes", str(DEFAULT_BUDGET_GIB * GIB)))

    @property
    def budget_gib(self) -> int:
        return round(self.budget_bytes / GIB)

    @property
    def usage_bytes(self) -> int:
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM collection_meta WHERE key='usage_bytes'").fetchone()
        return int(row[0]) if row else 0

    def set_budget_gib(self, value: int) -> None:
        if not DEFAULT_BUDGET_GIB <= int(value) <= MAX_BUDGET_GIB:
            raise ValueError(f"Collection budget must be {DEFAULT_BUDGET_GIB}–{MAX_BUDGET_GIB} GiB.")
        with self.connect() as connection:
            self._set_meta_locked(connection, "budget_bytes", str(int(value) * GIB))

    def register_source(self, source: SourceDefinition) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO sources(source_id,name,kind,url,license,description,retrieved_at,config_json)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET name=excluded.name, kind=excluded.kind,
                url=excluded.url, license=excluded.license, description=excluded.description,
                retrieved_at=excluded.retrieved_at""",
                (source.id, source.name, source.kind, source.url, source.license, source.description, now_iso(), "{}"),
            )

    def begin_job(self, source_id: str, query: str, page_limit: int) -> str:
        job_id = uuid.uuid4().hex
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO import_jobs(job_id,source_id,query_text,page_limit,status,started_at) VALUES(?,?,?,?,?,?)",
                (job_id, source_id, query, page_limit, "running", now_iso()),
            )
        return job_id

    def finish_job(self, job_id: str, status: str, imported: int, skipped: int, error: str = "") -> None:
        with self.connect() as connection:
            connection.execute(
                "UPDATE import_jobs SET status=?, imported=?, skipped=?, error=?, finished_at=? WHERE job_id=?",
                (status, imported, skipped, error, now_iso(), job_id),
            )

    def upsert_record(self, record: dict[str, Any]) -> bool:
        """Insert a record or update it without exceeding the configured budget."""
        raw_blob = gzip.compress(json.dumps(record.get("raw", record), ensure_ascii=False).encode("utf-8"), compresslevel=6)
        extra_json = json.dumps(record.get("extra", {}), ensure_ascii=False, sort_keys=True)
        geometry_json = json.dumps(record.get("geometry", {}), ensure_ascii=False, sort_keys=True)
        storage_bytes = len(raw_blob) + len(extra_json.encode("utf-8")) + len(geometry_json.encode("utf-8")) + len(safe_text(record.get("description")).encode("utf-8"))
        record_id = record["record_id"]
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            old = connection.execute("SELECT storage_bytes FROM records WHERE record_id=?", (record_id,)).fetchone()
            usage_row = connection.execute("SELECT value FROM collection_meta WHERE key='usage_bytes'").fetchone()
            budget_row = connection.execute("SELECT value FROM collection_meta WHERE key='budget_bytes'").fetchone()
            current_usage = int(usage_row[0]) if usage_row else 0
            budget_bytes = int(budget_row[0]) if budget_row else DEFAULT_BUDGET_GIB * GIB
            projected = current_usage - (int(old[0]) if old else 0) + storage_bytes
            if projected > budget_bytes:
                connection.rollback()
                raise StorageBudgetExceeded(
                    f"The import would exceed the {round(budget_bytes / GIB)} GiB collection budget."
                )
            connection.execute(
                """INSERT INTO records(
                    record_id,source_id,record_type,title,entity,region,category,start_year,end_year,
                    date_precision,description,latitude,longitude,geometry_json,source_record_id,
                    source_url,license,confidence,status,extra_json,raw_blob,storage_bytes,fingerprint,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(record_id) DO UPDATE SET
                    source_id=excluded.source_id, record_type=excluded.record_type, title=excluded.title,
                    entity=excluded.entity, region=excluded.region, category=excluded.category,
                    start_year=excluded.start_year, end_year=excluded.end_year,
                    date_precision=excluded.date_precision, description=excluded.description,
                    latitude=excluded.latitude, longitude=excluded.longitude, geometry_json=excluded.geometry_json,
                    source_record_id=excluded.source_record_id, source_url=excluded.source_url,
                    license=excluded.license, confidence=excluded.confidence, status=excluded.status,
                    extra_json=excluded.extra_json, raw_blob=excluded.raw_blob, storage_bytes=excluded.storage_bytes,
                    fingerprint=excluded.fingerprint, updated_at=excluded.updated_at""",
                (
                    record_id, record["source_id"], record.get("record_type", "event"), record.get("title", ""),
                    record.get("entity", ""), record.get("region", ""), record.get("category", ""),
                    record.get("start_year"), record.get("end_year"), record.get("date_precision", "unknown"),
                    record.get("description", ""), record.get("latitude"), record.get("longitude"), geometry_json,
                    record.get("source_record_id", ""), record.get("source_url", ""), record.get("license", ""),
                    record.get("confidence", "unreviewed"), record.get("status", "imported"), extra_json,
                    raw_blob, storage_bytes, record.get("fingerprint", record_id), now_iso(), now_iso(),
                ),
            )
            page_size = int(connection.execute("PRAGMA page_size").fetchone()[0])
            page_count = int(connection.execute("PRAGMA page_count").fetchone()[0])
            wal_path = Path(str(self.db_path) + "-wal")
            physical_size = page_size * page_count + (wal_path.stat().st_size if wal_path.exists() else 0)
            if physical_size > budget_bytes:
                connection.rollback()
                raise StorageBudgetExceeded(
                    f"The SQLite collection would exceed the {round(budget_bytes / GIB)} GiB physical storage budget."
                )
            self._set_meta_locked(connection, "usage_bytes", str(projected))
        return old is None

    def records(self, limit: int = 500) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM records ORDER BY COALESCE(start_year, 999999), title LIMIT ?", (int(limit),)
            ).fetchall()

    def export_csv(self, path: Path) -> int:
        rows = self.records(limit=10_000_000)
        columns = (
            "record_id", "source_id", "record_type", "title", "entity", "region", "category",
            "start_year", "end_year", "date_precision", "description", "latitude", "longitude",
            "geometry_json", "source_record_id", "source_url", "license", "confidence", "status",
            "extra_json", "fingerprint", "created_at", "updated_at",
        )
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            for row in rows:
                writer.writerow([row[column] for column in columns])
        return len(rows)


class StorageBudgetExceeded(RuntimeError):
    pass


class HistoricalConnector:
    def __init__(self, source: SourceDefinition):
        self.source = source

    def fetch(self, query: str, page_limit: int) -> Iterator[dict[str, Any]]:
        raise NotImplementedError

    def normalize(self, values: dict[str, Any], *, source_record_id: str, title: str, description: str = "", **kwargs: Any) -> dict[str, Any]:
        extra = dict(values)
        source_record_id = safe_text(source_record_id)
        title = safe_text(title) or source_record_id
        geometry = kwargs.get("geometry") or {}
        latitude = kwargs.get("latitude")
        longitude = kwargs.get("longitude")
        return {
            "record_id": record_key(self.source.id, source_record_id, title),
            "source_id": self.source.id,
            "record_type": kwargs.get("record_type", "historical_record"),
            "title": title,
            "entity": safe_text(kwargs.get("entity", "")),
            "region": safe_text(kwargs.get("region", "")),
            "category": safe_text(kwargs.get("category", "history")),
            "start_year": parse_year(kwargs.get("start_year")),
            "end_year": parse_year(kwargs.get("end_year")),
            "date_precision": safe_text(kwargs.get("date_precision", "unknown")),
            "description": safe_text(description),
            "latitude": float(latitude) if latitude not in (None, "") else None,
            "longitude": float(longitude) if longitude not in (None, "") else None,
            "geometry": geometry,
            "source_record_id": source_record_id,
            "source_url": safe_text(kwargs.get("source_url", self.source.url)),
            "license": self.source.license,
            "confidence": safe_text(kwargs.get("confidence", "unreviewed")),
            "status": "imported",
            "extra": extra,
            "raw": kwargs.get("raw", values),
            "fingerprint": hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode("utf-8")).hexdigest(),
        }


class WikidataConnector(HistoricalConnector):
    DEFAULT_QUERY = """
SELECT DISTINCT ?item ?itemLabel ?itemDescription ?type ?typeLabel ?start ?end ?inception ?dissolution ?point ?location ?locationLabel ?partof ?partofLabel ?image WHERE {
  VALUES ?anchor { wd:Q30 }
  ?item (wdt:P17|wdt:P276|wdt:P361|wdt:P710|wdt:P1344) ?anchor .
  OPTIONAL { ?item wdt:P31 ?type . }
  OPTIONAL { ?item wdt:P580 ?start . }
  OPTIONAL { ?item wdt:P582 ?end . }
  OPTIONAL { ?item wdt:P571 ?inception . }
  OPTIONAL { ?item wdt:P576 ?dissolution . }
  OPTIONAL { ?item wdt:P625 ?point . }
  OPTIONAL { ?item wdt:P276 ?location . }
  OPTIONAL { ?item wdt:P361 ?partof . }
  OPTIONAL { ?item wdt:P18 ?image . }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
LIMIT {limit}
"""

    def fetch(self, query: str, page_limit: int) -> Iterator[dict[str, Any]]:
        sparql = (query.strip() or self.DEFAULT_QUERY).replace("{limit}", str(max(1, min(page_limit, 5000))))
        response = requests.get(
            self.source.url,
            params={"query": sparql, "format": "json"},
            headers={"Accept": "application/sparql-results+json", "User-Agent": USER_AGENT},
            timeout=(15, 90),
        )
        response.raise_for_status()
        for binding in response.json().get("results", {}).get("bindings", []):
            values = {key: value.get("value", "") for key, value in binding.items()}
            item_url = values.get("item", "")
            latitude, longitude = parse_point(values.get("point"))
            start_value = values.get("start") or values.get("inception")
            end_value = values.get("end") or values.get("dissolution")
            yield self.normalize(
                values,
                source_record_id=item_url.rsplit("/", 1)[-1],
                title=values.get("itemLabel", ""),
                description=values.get("itemDescription", ""),
                entity="United States",
                region="United States",
                category=values.get("typeLabel", "U.S. historical record"),
                start_year=start_value,
                end_year=end_value,
                date_precision="year" if start_value or end_value else "unknown",
                latitude=latitude,
                longitude=longitude,
                source_url=item_url or self.source.url,
                raw=binding,
            )


class LibraryOfCongressConnector(HistoricalConnector):
    def fetch(self, query: str, page_limit: int) -> Iterator[dict[str, Any]]:
        params = {"q": query or "United States history", "fo": "json", "c": min(max(page_limit, 1), 100)}
        response = requests.get(self.source.url, params=params, headers={"User-Agent": USER_AGENT}, timeout=(15, 60))
        response.raise_for_status()
        payload = response.json()
        for index, item in enumerate(payload.get("results", [])):
            resource = item.get("resources") or []
            date_value = item.get("date") or item.get("created_published") or item.get("dates")
            item_url = item.get("id") or item.get("url") or ""
            values = dict(item)
            yield self.normalize(
                values,
                source_record_id=item_url or str(index),
                title=item.get("title") or item.get("item_title") or "Library of Congress item",
                description=item.get("description") or item.get("notes") or "",
                entity="United States",
                region=safe_text(item.get("location") or item.get("subject")),
                category="primary-source catalog record",
                start_year=date_value,
                date_precision="year" if parse_year(date_value) is not None else "unknown",
                source_url=item_url or self.source.url,
                raw={"item": item, "resources": resource},
            )


class MacrostratConnector(HistoricalConnector):
    def fetch(self, query: str, page_limit: int) -> Iterator[dict[str, Any]]:
        endpoint = self.source.url.rstrip("/") + "/v2/defs/intervals"
        response = requests.get(endpoint, params={"all": "true"}, headers={"User-Agent": USER_AGENT}, timeout=(15, 90))
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data") if isinstance(payload, dict) else payload
        for row in (rows or [])[: max(1, min(page_limit, 100_000))]:
            values = dict(row) if isinstance(row, dict) else {"value": row}
            title = values.get("name") or values.get("interval_name") or values.get("strat_name") or "Geologic interval"
            yield self.normalize(
                values,
                source_record_id=safe_text(values.get("id") or values.get("interval_id") or title),
                title=title,
                description=safe_text(values.get("description") or values.get("ref")),
                entity="Earth geology",
                region=safe_text(values.get("region") or values.get("continent")),
                category="geological interval",
                start_year=values.get("b_age") or values.get("older_age"),
                end_year=values.get("t_age") or values.get("younger_age"),
                date_precision="geologic age",
                source_url=endpoint,
                raw=row,
            )


class WorldHistoricalGazetteerConnector(HistoricalConnector):
    def fetch(self, query: str, page_limit: int) -> Iterator[dict[str, Any]]:
        token = query.strip()
        if not token:
            raise ValueError("Enter a WHG token followed by a place query, separated by a semicolon.")
        api_token, _, place_query = token.partition(";")
        if not place_query:
            raise ValueError("WHG input format: TOKEN; place query")
        endpoint = self.source.url.rstrip("/") + "/reconcile"
        response = requests.get(
            endpoint,
            params={"query": place_query.strip(), "token": api_token.strip(), "limit": min(max(page_limit, 1), 1000)},
            headers={"User-Agent": USER_AGENT},
            timeout=(15, 60),
        )
        response.raise_for_status()
        payload = response.json()
        for row in payload.get("result", []):
            values = dict(row)
            yield self.normalize(
                values,
                source_record_id=safe_text(row.get("id")),
                title=row.get("name", "Historical place"),
                description="WHG reconciliation candidate; retrieve the full entity before treating it as an approved place.",
                entity="Historical place",
                region=", ".join(row.get("ccodes", []) or []),
                category="historical place",
                latitude=row.get("repr_point", {}).get("lat") if isinstance(row.get("repr_point"), dict) else None,
                longitude=row.get("repr_point", {}).get("lon") if isinstance(row.get("repr_point"), dict) else None,
                source_url=self.source.url,
                raw=row,
            )


CONNECTOR_TYPES = {
    "wikidata": WikidataConnector,
    "loc": LibraryOfCongressConnector,
    "macrostrat": MacrostratConnector,
    "whg": WorldHistoricalGazetteerConnector,
}


class HistoricalImportEngine:
    def __init__(self, store: HistoricalSQLiteStore, sources: Iterable[SourceDefinition] = DEFAULT_SOURCES):
        self.store = store
        self.sources = {source.id: source for source in sources}
        self.connectors = {}
        for source in self.sources.values():
            self.store.register_source(source)
            connector_type = CONNECTOR_TYPES.get(source.kind)
            if connector_type:
                self.connectors[source.id] = connector_type(source)

    def run(self, source_id: str, query: str, page_limit: int = 100) -> ImportReport:
        if source_id not in self.connectors:
            raise KeyError(f"Unknown historical source: {source_id}")
        job_id = self.store.begin_job(source_id, query, page_limit)
        imported = 0
        skipped = 0
        try:
            for record in self.connectors[source_id].fetch(query, page_limit):
                if self.store.upsert_record(record):
                    imported += 1
                else:
                    skipped += 1
            self.store.finish_job(job_id, "complete", imported, skipped)
            return ImportReport(job_id, source_id, imported, skipped)
        except Exception as exc:
            self.store.finish_job(job_id, "failed", imported, skipped, f"{type(exc).__name__}: {exc}")
            return ImportReport(job_id, source_id, imported, skipped, f"{type(exc).__name__}: {exc}")


def seed_us_preview_records(store: HistoricalSQLiteStore, engine: HistoricalImportEngine) -> int:
    """Add source-linked U.S. preview records only when a collection is empty."""
    if store.records(limit=1):
        return 0
    connector = engine.connectors.get("loc")
    if connector is None:
        return 0
    added = 0
    for item in US_PREVIEW_RECORDS:
        values = {
            "preview": True,
            "provider": "curated bootstrap record",
            "source_note": "Illustrative first-run record; replace or enrich through live imports.",
        }
        record = connector.normalize(
            values,
            source_record_id=f"preview:{item['id']}",
            title=item["title"],
            description=item["description"],
            entity="United States",
            region="United States",
            category=item["category"],
            record_type=item["record_type"],
            start_year=item["start"],
            end_year=item["end"],
            date_precision="year",
            latitude=item["lat"],
            longitude=item["lon"],
            source_url=item["url"],
            confidence="curated-preview",
            raw={**values, **item},
        )
        record["status"] = "seed-preview"
        if store.upsert_record(record):
            added += 1
    return added


class HistoricalImportWorker(QObject):
    """Run a provider import away from the GUI thread."""

    finished = pyqtSignal(object)

    def __init__(self, engine: HistoricalImportEngine, source_id: str, query: str, page_limit: int):
        super().__init__()
        self.engine = engine
        self.source_id = source_id
        self.query = query
        self.page_limit = page_limit

    def run(self) -> None:
        self.finished.emit(self.engine.run(self.source_id, self.query, self.page_limit))


def display_year(value: Any) -> str:
    if value is None:
        return "?"
    year = int(value)
    return f"{abs(year)} BCE" if year < 0 else str(year)


class HistoryTimelineCanvas(QWidget):
    """Small native timeline renderer driven entirely by normalized records."""

    recordSelected = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[sqlite3.Row] = []
        self._view_bounds: tuple[int, int] | None = None
        self._pan_last_position: tuple[float, float] | None = None
        self.setMinimumHeight(290)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setToolTip("Select a timeline bar to inspect its source and provider fields.")

    def set_rows(self, rows: list[sqlite3.Row]) -> None:
        self.rows = list(rows)
        self._view_bounds = None
        # Keep every lane reachable. The viewer is embedded in a splitter, so
        # a growing canvas must be allowed to scroll instead of clipping rows.
        self.setMinimumHeight(max(290, 86 + len(self.rows) * 31))
        self.update()

    def _year_bounds(self) -> tuple[int, int]:
        years = [int(row["start_year"]) for row in self.rows if row["start_year"] is not None]
        years += [int(row["end_year"]) for row in self.rows if row["end_year"] is not None]
        if not years:
            return 1600, 2026
        low, high = min(years), max(years)
        if low == high:
            low -= 1
            high += 1
        padding = max(1, int((high - low) * 0.04))
        return low - padding, high + padding

    def _active_bounds(self) -> tuple[int, int]:
        return self._view_bounds or self._year_bounds()

    def zoom_in(self) -> None:
        low, high = self._active_bounds()
        center = (low + high) / 2
        span = max(2, int((high - low) * 0.65))
        self._view_bounds = (int(center - span / 2), int(center + span / 2))
        self.update()

    def zoom_out(self) -> None:
        data_low, data_high = self._year_bounds()
        low, high = self._active_bounds()
        center = (low + high) / 2
        span = min(data_high - data_low, max(2, int((high - low) * 1.55)))
        self._view_bounds = (max(data_low, int(center - span / 2)), min(data_high, int(center + span / 2)))
        if self._view_bounds == (data_low, data_high):
            self._view_bounds = None
        self.update()

    def reset_zoom(self) -> None:
        self._view_bounds = None
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        left, right, top = 190, max(205, self.width() - 20), 42
        low, high = self._active_bounds()
        span = max(1, high - low)
        painter.setPen(QPen(QColor("#9aaac2"), 1))
        painter.drawText(18, 24, "U.S. history · normalized source records")
        painter.drawLine(left, top - 10, right, top - 10)
        tick_count = 6
        for index in range(tick_count + 1):
            fraction = index / tick_count
            x = int(left + fraction * (right - left))
            year = round(low + fraction * span)
            painter.setPen(QPen(QColor("#c7d2e3"), 1))
            painter.drawLine(x, top - 10, x, self.height() - 20)
            painter.setPen(QColor("#63708a"))
            painter.drawText(x - 28, top - 16, 60, 18, Qt.AlignmentFlag.AlignCenter, display_year(year))
        if not self.rows:
            painter.setPen(QColor("#63708a"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Import U.S. records to populate the timeline.")
            return
        lane_height = max(22, min(42, (self.height() - top - 28) // max(1, len(self.rows))))
        for index, row in enumerate(self.rows):
            y = top + index * lane_height
            start = row["start_year"] if row["start_year"] is not None else row["end_year"]
            end = row["end_year"] if row["end_year"] is not None else start
            start = low if start is None else int(start)
            end = start if end is None else int(end)
            if end < start:
                start, end = end, start
            x1 = int(left + (start - low) / span * (right - left))
            x2 = int(left + (end - low) / span * (right - left))
            x2 = max(x1 + 7, x2)
            color = QColor.fromHsv((index * 47) % 360, 125, 215)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(x1, y + 5, max(7, x2 - x1), lane_height - 10, 6, 6)
            painter.setPen(QColor("#263653"))
            label = painter.fontMetrics().elidedText(str(row["title"]), Qt.TextElideMode.ElideRight, max(40, left - 28))
            painter.drawText(16, y + lane_height // 2 + 5, label)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            position = event.position()
            self._pan_last_position = (position.x(), position.y())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if not self.rows:
            return
        top, bottom = 42, self.height() - 20
        lane_height = max(26, min(42, (bottom - top) // max(1, len(self.rows))))
        index = int((event.position().y() - top) // lane_height)
        if 0 <= index < len(self.rows):
            self.recordSelected.emit(index)

    def mouseMoveEvent(self, event) -> None:
        if self._pan_last_position is None:
            super().mouseMoveEvent(event)
            return
        current = event.position()
        last_x, last_y = self._pan_last_position
        delta_x = current.x() - last_x
        delta_y = current.y() - last_y
        scroll_area = self._scroll_area()
        if scroll_area is not None:
            scroll_area.verticalScrollBar().setValue(scroll_area.verticalScrollBar().value() - int(delta_y))
            scroll_area.horizontalScrollBar().setValue(scroll_area.horizontalScrollBar().value() - int(delta_x))
        self._pan_last_position = (current.x(), current.y())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton and self._pan_last_position is not None:
            self._pan_last_position = None
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        """Forward wheel and precision-trackpad movement to the containing scroll area."""
        scroll_area = self._scroll_area()
        if scroll_area is None:
            super().wheelEvent(event)
            return
        pixel_delta = event.pixelDelta()
        angle_delta = event.angleDelta()
        delta_y = pixel_delta.y() or angle_delta.y()
        delta_x = pixel_delta.x() or angle_delta.x()
        if delta_y:
            bar = scroll_area.verticalScrollBar()
            bar.setValue(bar.value() - int(delta_y))
        if delta_x:
            bar = scroll_area.horizontalScrollBar()
            bar.setValue(bar.value() - int(delta_x))
        if delta_y or delta_x:
            event.accept()
        else:
            event.ignore()

    def _scroll_area(self) -> QScrollArea | None:
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                return parent
            parent = parent.parentWidget()
        return None


class USHistoryMapCanvas(QWidget):
    """Coordinate view for U.S. records with available locations."""

    recordSelected = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[sqlite3.Row] = []
        self._zoom = 1.0
        self.setMinimumSize(360, 290)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setToolTip("Points come from provider coordinates; records without coordinates remain in the table.")

    def set_rows(self, rows: list[sqlite3.Row]) -> None:
        self.rows = list(rows)
        self.update()

    def zoom_in(self) -> None:
        self._zoom = min(8.0, self._zoom * 1.45)
        self.update()

    def zoom_out(self) -> None:
        self._zoom = max(1.0, self._zoom / 1.45)
        self.update()

    def reset_zoom(self) -> None:
        self._zoom = 1.0
        self.update()

    def _point(self, row: sqlite3.Row) -> tuple[float, float] | None:
        lat, lon = row["latitude"], row["longitude"]
        if lat is None or lon is None:
            return None
        return float(lat), float(lon)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#eef4fb"))
        margin = 32
        map_rect = self.rect().adjusted(margin, margin, -margin, -margin)
        base_lon_center, base_lat_center = -95.0, 37.5
        lon_half_span = 35.0 / self._zoom
        lat_half_span = 17.5 / self._zoom
        lon_min, lon_max = base_lon_center - lon_half_span, base_lon_center + lon_half_span
        lat_min, lat_max = base_lat_center - lat_half_span, base_lat_center + lat_half_span
        painter.setPen(QPen(QColor("#b6c7dc"), 1))
        for lon in (-125, -110, -95, -80, -65):
            x = map_rect.left() + (lon - lon_min) / max(1e-6, lon_max - lon_min) * map_rect.width()
            painter.drawLine(int(x), map_rect.top(), int(x), map_rect.bottom())
            painter.drawText(int(x) - 22, map_rect.bottom() + 18, f"{abs(lon)}W")
        for lat in (25, 35, 45, 50):
            y = map_rect.bottom() - (lat - lat_min) / max(1e-6, lat_max - lat_min) * map_rect.height()
            painter.drawLine(map_rect.left(), int(y), map_rect.right(), int(y))
            painter.drawText(2, int(y) + 5, f"{lat}N")
        painter.setPen(QColor("#263653"))
        painter.drawText(margin, 20, "U.S. geographic context")
        points = [(index, self._point(row)) for index, row in enumerate(self.rows)]
        points = [(index, point) for index, point in points if point is not None]
        if not points:
            painter.setPen(QColor("#63708a"))
            painter.drawText(map_rect, Qt.AlignmentFlag.AlignCenter, "No imported records include coordinates yet.")
            return
        for index, (lat, lon) in points:
            x = map_rect.left() + max(0.0, min(1.0, (lon - lon_min) / max(1e-6, lon_max - lon_min))) * map_rect.width()
            y = map_rect.bottom() - max(0.0, min(1.0, (lat - lat_min) / max(1e-6, lat_max - lat_min))) * map_rect.height()
            painter.setPen(QPen(QColor("#ffffff"), 1))
            painter.setBrush(QColor("#7563e7"))
            painter.drawEllipse(int(x) - 5, int(y) - 5, 10, 10)

    def mousePressEvent(self, event) -> None:
        if not self.rows:
            return
        candidates = []
        map_rect = self.rect().adjusted(32, 32, -32, -32)
        lon_min, lon_max = -95.0 - 35.0 / self._zoom, -95.0 + 35.0 / self._zoom
        lat_min, lat_max = 37.5 - 17.5 / self._zoom, 37.5 + 17.5 / self._zoom
        for index, row in enumerate(self.rows):
            point = self._point(row)
            if point is None:
                continue
            lat, lon = point
            x = map_rect.left() + max(0.0, min(1.0, (lon - lon_min) / max(1e-6, lon_max - lon_min))) * map_rect.width()
            y = map_rect.bottom() - max(0.0, min(1.0, (lat - lat_min) / max(1e-6, lat_max - lat_min))) * map_rect.height()
            candidates.append((abs(event.position().x() - x) ** 2 + abs(event.position().y() - y) ** 2, index))
        if candidates:
            self.recordSelected.emit(min(candidates)[1])


class HistoricalAtlasDialog(QDialog):
    """PyQt6 control surface for the dynamic historical/geology importer."""

    def __init__(self, parent=None, *, root: Path | None = None, store: HistoricalSQLiteStore | None = None):
        super().__init__(parent)
        self.setWindowTitle("United States Historical Atlas")
        self.resize(1380, 880)
        self.setMinimumSize(1040, 700)
        self.store = store or HistoricalSQLiteStore(root)
        self.engine = HistoricalImportEngine(self.store)
        self.seeded_preview_records = seed_us_preview_records(self.store, self.engine)
        self._import_thread: QThread | None = None
        self._import_worker: HistoricalImportWorker | None = None
        self._visible_rows: list[sqlite3.Row] = []

        outer = QVBoxLayout(self)
        header = QHBoxLayout()
        back = QPushButton("← Back to AIHM Workspace")
        back.clicked.connect(self.reject)
        header.addWidget(back)
        header.addWidget(QLabel("United States Historical Atlas", objectName="subAppTitle"))
        header.addStretch(1)
        export = QPushButton("Export CSV")
        export.clicked.connect(self.export_csv)
        header.addWidget(export)
        outer.addLayout(header)

        intro = QLabel(
            "Explore U.S. history from dynamically imported source records. The atlas normalizes dates, entities, "
            "categories, descriptions, coordinates, and every provider-specific field into SQLite while preserving provenance. "
            "A small source-linked preview appears on first launch so the graph and map are immediately usable; live imports can replace or enrich it.",
            objectName="subAppDescription",
        )
        intro.setWordWrap(True)
        outer.addWidget(intro)

        controls = QGroupBox("Dynamic source importer")
        form = QFormLayout(controls)
        self.source_combo = QComboBox()
        for source in self.engine.sources.values():
            self.source_combo.addItem(source.name, source.id)
        self.source_combo.currentIndexChanged.connect(self._source_changed)
        form.addRow("Provider", self.source_combo)
        self.query_edit = QPlainTextEdit()
        self.query_edit.setFixedHeight(90)
        self.query_edit.setToolTip("For Wikidata, edit the SPARQL query. {limit} is replaced with the records-per-request value.")
        form.addRow("Query / SPARQL", self.query_edit)
        row = QHBoxLayout()
        self.page_limit = QSpinBox()
        self.page_limit.setRange(1, 5000)
        self.page_limit.setValue(100)
        row.addWidget(QLabel("Records per request"))
        row.addWidget(self.page_limit)
        row.addWidget(QLabel("Collection budget (GiB)"))
        self.budget = QSpinBox()
        self.budget.setRange(DEFAULT_BUDGET_GIB, MAX_BUDGET_GIB)
        self.budget.setValue(self.store.budget_gib)
        self.budget.valueChanged.connect(self._budget_changed)
        row.addWidget(self.budget)
        row.addStretch(1)
        self.import_button = QPushButton("Import selected source")
        self.import_button.setObjectName("primary")
        self.import_button.clicked.connect(self.import_source)
        row.addWidget(self.import_button)
        form.addRow(row)
        self.source_help = QLabel()
        self.source_help.setWordWrap(True)
        form.addRow("Source notes", self.source_help)
        filter_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search imported titles, entities, categories, and provider fields…")
        self.search_edit.textChanged.connect(self.refresh_records)
        filter_row.addWidget(self.search_edit, 1)
        self.category_combo = QComboBox()
        self.category_combo.addItem("All categories", "")
        self.category_combo.currentIndexChanged.connect(self.refresh_records)
        filter_row.addWidget(self.category_combo)
        form.addRow("View filters", filter_row)
        outer.addWidget(controls)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setFormat("SQLite storage: %v")
        outer.addWidget(self.progress)
        self.status = QLabel()
        self.status.setWordWrap(True)
        outer.addWidget(self.status)

        self.views = QTabWidget()
        explorer_tab = QWidget()
        explorer_layout = QVBoxLayout(explorer_tab)
        toolbar_widget = QWidget()
        view_toolbar = QHBoxLayout(toolbar_widget)
        view_toolbar.setContentsMargins(4, 2, 4, 2)
        view_toolbar.setSpacing(5)
        view_toolbar.addWidget(QLabel("Layout"))
        self.view_mode_group = QButtonGroup(self)
        self.view_mode_group.setExclusive(True)
        for label, mode in (("Gantt only", "timeline"), ("2D plot only", "map"), ("Dual view", "dual")):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setProperty("view_mode", mode)
            button.clicked.connect(lambda checked=False, selected_mode=mode: self._set_view_mode(selected_mode))
            self.view_mode_group.addButton(button)
            view_toolbar.addWidget(button)
            if mode == "dual":
                self.dual_view_button = button
        view_toolbar.addStretch(1)
        view_toolbar.addWidget(QLabel("Gantt zoom"))
        gantt_out = QPushButton("−")
        gantt_out.setToolTip("Zoom out on the Gantt timeline")
        gantt_out.clicked.connect(self.timeline_zoom_out)
        view_toolbar.addWidget(gantt_out)
        gantt_reset = QPushButton("Reset")
        gantt_reset.clicked.connect(self.timeline_reset_zoom)
        view_toolbar.addWidget(gantt_reset)
        gantt_in = QPushButton("+")
        gantt_in.setToolTip("Zoom in on the Gantt timeline")
        gantt_in.clicked.connect(self.timeline_zoom_in)
        view_toolbar.addWidget(gantt_in)
        view_toolbar.addWidget(QLabel("2D plot zoom"))
        map_out = QPushButton("−")
        map_out.setToolTip("Zoom out on the 2D map plot")
        map_out.clicked.connect(self.map_zoom_out)
        view_toolbar.addWidget(map_out)
        map_reset = QPushButton("Reset")
        map_reset.clicked.connect(self.map_reset_zoom)
        view_toolbar.addWidget(map_reset)
        map_in = QPushButton("+")
        map_in.setToolTip("Zoom in on the 2D map plot")
        map_in.clicked.connect(self.map_zoom_in)
        view_toolbar.addWidget(map_in)
        view_toolbar.addStretch(1)
        toolbar_widget.adjustSize()
        toolbar_scroll = QScrollArea()
        toolbar_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        toolbar_scroll.setWidgetResizable(False)
        toolbar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        toolbar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        toolbar_scroll.setWidget(toolbar_widget)
        toolbar_scroll.setFixedHeight(max(44, toolbar_widget.sizeHint().height() + 2))
        explorer_layout.addWidget(toolbar_scroll)

        self.visual_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.timeline_box = QGroupBox("Gantt timeline")
        timeline_layout = QVBoxLayout(self.timeline_box)
        self.timeline = HistoryTimelineCanvas()
        self.timeline.recordSelected.connect(self._select_visual_record)
        timeline_scroll = QScrollArea()
        timeline_scroll.setWidgetResizable(True)
        timeline_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        timeline_scroll.setWidget(self.timeline)
        timeline_layout.addWidget(timeline_scroll)
        self.visual_splitter.addWidget(self.timeline_box)
        self.map_box = QGroupBox("2D plot · U.S. map context")
        map_layout = QVBoxLayout(self.map_box)
        self.map_canvas = USHistoryMapCanvas()
        self.map_canvas.recordSelected.connect(self._select_visual_record)
        map_layout.addWidget(self.map_canvas)
        self.visual_splitter.addWidget(self.map_box)
        self.visual_splitter.setChildrenCollapsible(False)
        self.visual_splitter.setStretchFactor(0, 3)
        self.visual_splitter.setStretchFactor(1, 2)
        explorer_layout.addWidget(self.visual_splitter, 1)
        self.views.addTab(explorer_tab, "Timeline + Map")

        records_tab = QWidget()
        records_layout = QVBoxLayout(records_tab)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 14)
        self.table.setHorizontalHeaderLabels(("Title", "Type", "Entity", "Region", "Category", "Start", "End", "Precision", "Latitude", "Longitude", "Source", "Provider ID", "Status", "Description"))
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._show_selected)
        splitter.addWidget(self.table)
        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(True)
        splitter.addWidget(self.details)
        records_layout.addWidget(splitter)
        self.views.addTab(records_tab, "Dynamic records")
        outer.addWidget(self.views, 1)
        self._source_changed()
        self.refresh_records()
        self.setStyleSheet(self._stylesheet())
        self.dual_view_button.setChecked(True)
        self._set_view_mode("dual")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not getattr(self, "_maximized_once", False):
            self._maximized_once = True
            # Fit to the actual work area rather than restoring a geometry that
            # can extend below or beyond the monitor when Windows DPI scaling
            # or a side dock is present.
            def fit_to_work_area() -> None:
                screen = self.screen()
                if screen is None:
                    return
                available = screen.availableGeometry().adjusted(4, 4, -4, -4)
                self.setMinimumSize(min(1040, available.width()), min(700, available.height()))
                self.setMaximumSize(available.size())
                self.setGeometry(available)

            QTimer.singleShot(0, fit_to_work_area)

    def _set_view_mode(self, mode: str) -> None:
        timeline_visible = mode in ("timeline", "dual")
        map_visible = mode in ("map", "dual")
        self.timeline_box.setVisible(timeline_visible)
        self.map_box.setVisible(map_visible)
        if mode == "timeline":
            self.visual_splitter.setSizes([max(1, self.visual_splitter.width()), 0])
        elif mode == "map":
            self.visual_splitter.setSizes([0, max(1, self.visual_splitter.width())])
        else:
            width = max(2, self.visual_splitter.width())
            self.visual_splitter.setSizes([int(width * 0.62), int(width * 0.38)])

    def timeline_zoom_in(self) -> None:
        self.timeline.zoom_in()

    def timeline_zoom_out(self) -> None:
        self.timeline.zoom_out()

    def timeline_reset_zoom(self) -> None:
        self.timeline.reset_zoom()

    def map_zoom_in(self) -> None:
        self.map_canvas.zoom_in()

    def map_zoom_out(self) -> None:
        self.map_canvas.zoom_out()

    def map_reset_zoom(self) -> None:
        self.map_canvas.reset_zoom()

    def _source_changed(self) -> None:
        source = self.engine.sources[self.source_combo.currentData()]
        self.source_help.setText(f"{source.description} License: {source.license} · {source.url}")
        self.query_edit.setPlaceholderText("SPARQL query" if source.kind == "wikidata" else "Provider query")
        if source.kind == "wikidata":
            self.query_edit.setPlainText(WikidataConnector.DEFAULT_QUERY.strip())
        elif source.kind == "loc":
            self.query_edit.setPlainText("United States history")

    def _budget_changed(self, value: int) -> None:
        try:
            self.store.set_budget_gib(value)
        except ValueError as exc:
            self.status.setText(str(exc))
        self.refresh_records()

    def import_source(self) -> None:
        if self._import_thread is not None and self._import_thread.isRunning():
            return
        source_id = self.source_combo.currentData()
        self.import_button.setEnabled(False)
        self.status.setText("Contacting provider and writing normalized records to SQLite…")
        self._import_thread = QThread(self)
        self._import_worker = HistoricalImportWorker(
            self.engine, source_id, self.query_edit.toPlainText(), self.page_limit.value()
        )
        self._import_worker.moveToThread(self._import_thread)
        self._import_thread.started.connect(self._import_worker.run)
        self._import_worker.finished.connect(self._import_finished)
        self._import_worker.finished.connect(self._import_thread.quit)
        self._import_worker.finished.connect(self._import_worker.deleteLater)
        self._import_thread.finished.connect(self._import_thread.deleteLater)
        self._import_thread.finished.connect(self._import_finished_cleanup)
        self._import_thread.start()

    def _import_finished(self, report: ImportReport) -> None:
        if report.error:
            self.status.setText(f"Import stopped after {report.imported} new records: {report.error}")
        else:
            self.status.setText(f"Imported {report.imported} new records; refreshed {report.skipped} existing records.")
        self.refresh_records()

    def _import_finished_cleanup(self) -> None:
        self._import_worker = None
        self._import_thread = None
        self.import_button.setEnabled(True)

    def refresh_records(self) -> None:
        rows = self.store.records()
        query = self.search_edit.text().strip().casefold()
        category = self.category_combo.currentData() or ""
        if query:
            rows = [
                row for row in rows
                if query in " ".join(
                    safe_text(row[column]) for column in ("title", "record_type", "entity", "region", "category", "description", "extra_json")
                ).casefold()
            ]
        if category:
            rows = [row for row in rows if row["category"] == category]
        self._visible_rows = list(rows)
        categories = sorted({safe_text(row["category"]) for row in self.store.records() if row["category"]})
        current_category = self.category_combo.currentData() or ""
        with QSignalBlocker(self.category_combo):
            self.category_combo.clear()
            self.category_combo.addItem("All categories", "")
            for item in categories:
                self.category_combo.addItem(item, item)
            index = self.category_combo.findData(current_category)
            self.category_combo.setCurrentIndex(index if index >= 0 else 0)
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = (
                row["title"], row["record_type"], row["entity"], row["region"], row["category"],
                row["start_year"] if row["start_year"] is not None else "—",
                row["end_year"] if row["end_year"] is not None else "—", row["date_precision"],
                row["latitude"] if row["latitude"] is not None else "—",
                row["longitude"] if row["longitude"] is not None else "—",
                row["source_id"], row["source_record_id"], row["status"], row["description"],
            )
            for column, value in enumerate(values):
                self.table.setItem(row_index, column, QTableWidgetItem(safe_text(value)))
        self.timeline.set_rows(rows)
        self.map_canvas.set_rows(rows)
        usage = self.store.usage_bytes / GIB
        budget = self.store.budget_bytes / GIB
        self.progress.setRange(0, 100)
        self.progress.setValue(min(100, int((self.store.usage_bytes / max(1, self.store.budget_bytes)) * 100)))
        self.progress.setFormat(f"SQLite storage: {usage:.3f} / {budget:.0f} GiB")
        self.status.setText(f"Showing {len(rows)} records · {len(categories)} discovered categories · U.S.-only scope")

    def _select_visual_record(self, index: int) -> None:
        if 0 <= index < self.table.rowCount():
            self.table.selectRow(index)
            self.views.setCurrentIndex(1)

    def _show_selected(self) -> None:
        selected = self.table.selectedItems()
        if not selected:
            self.details.clear()
            return
        row = self._visible_rows[selected[0].row()]
        extra = json.loads(row["extra_json"] or "{}")
        self.details.setHtml(
            f"<h3>{row['title']}</h3>"
            f"<p><b>Entity:</b> {row['entity']} &nbsp; <b>Region:</b> {row['region']}<br>"
            f"<b>Date:</b> {row['start_year'] or 'unknown'} – {row['end_year'] or 'present'} ({row['date_precision']})<br>"
            f"<b>Source:</b> <a href='{row['source_url']}'>{row['source_id']}</a><br>"
            f"<b>License:</b> {row['license']} &nbsp; <b>Status:</b> {row['status']}</p>"
            f"<p>{row['description']}</p><h4>Provider fields</h4><pre>{json.dumps(extra, indent=2, ensure_ascii=False)}</pre>"
        )

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export historical records", "historical_atlas.csv", "CSV files (*.csv)")
        if not path:
            return
        count = self.store.export_csv(Path(path))
        self.status.setText(f"Exported {count} records to {path}")

    @staticmethod
    def _stylesheet() -> str:
        return """
            QDialog, QWidget { background: #f5f7fb; color: #15213d; font-family: "Segoe UI"; }
            QGroupBox { background: #ffffff; border: 1px solid #d4ddea; border-radius: 12px; margin-top: 12px; padding: 12px 8px 8px; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #22aabd; }
            QPushButton { color: #15213d; background: #ffffff; border: 1px solid #d4ddea; border-radius: 10px; padding: 8px 12px; font-weight: 650; }
            QPushButton#primary { color: white; background: #7563e7; border: none; }
            QLineEdit, QComboBox, QSpinBox { color: #15213d; background: #eef2f7; border: 1px solid #d4ddea; border-radius: 9px; padding: 7px 9px; }
            QTableWidget { color: #15213d; background: #ffffff; alternate-background-color: #f1f5fa; border: 1px solid #d4ddea; gridline-color: #d4ddea; }
            QHeaderView::section { color: #15213d; background: #eef2f7; border: none; padding: 7px 9px; font-weight: 700; }
            QTextBrowser { color: #15213d; background: #ffffff; border: 1px solid #d4ddea; border-radius: 11px; padding: 10px; }
            QLabel#subAppTitle { font-size: 23px; font-weight: 800; }
            QLabel#subAppDescription { color: #63708a; font-size: 14px; }
        """


def main() -> int:
    """Launch the atlas by itself, without opening the full Data Studio hub."""
    from PyQt6.QtWidgets import QApplication

    application = QApplication(sys.argv)
    dialog = HistoricalAtlasDialog(root=user_data_dir() / "historical_atlas")
    dialog.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())

