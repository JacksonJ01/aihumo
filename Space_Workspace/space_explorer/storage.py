"""Local persistent cart, strict quota, safe resumeless atomic product transfers."""
from __future__ import annotations
from pathlib import Path
from urllib.parse import urlparse
import json
import os
import re
import shutil
import sqlite3
import threading
import requests
from .models import Observation, Product
from .mast import MAST_DOWNLOAD

MEGABYTE = 1024 ** 2
DEFAULT_QUOTA = 500 * MEGABYTE
DEFAULT_RESERVE = 2 * 1024 ** 3


def WorkspacePath() -> Path:
    return Path.home() / '.cognitive_hub' / 'space_explorer'


def SafeFilename(name: str) -> str:
    # Never allow an archive filename to escape the workspace.
    base = str(name).replace('\\', '/').split('/')[-1]
    base = re.sub(r'[^A-Za-z0-9._-]', '_', base).strip(' .')[:180]
    return base if base and base not in ('.', '..') else 'unnamed.fits'


def HumanSize(value: int | None) -> str:
    if value is None:
        return 'Unknown'
    size = float(value)
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if size < 1024 or unit == 'TiB':
            return f'{size:,.1f} {unit}'
        size /= 1024
    return '—'


class Workspace:
    def __init__(self, root: Path | None = None):
        self.Root = (root or WorkspacePath()).expanduser().resolve()
        self.Root.mkdir(parents=True, exist_ok=True)
        self.Downloads = self.Root / 'downloads'
        self.Downloads.mkdir(exist_ok=True)
        self.Db = self.Root / 'workspace.sqlite3'
        with self.Connect() as con:
            con.executescript('''
              CREATE TABLE IF NOT EXISTS observations (key TEXT PRIMARY KEY, payload TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS products (key TEXT PRIMARY KEY, payload TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            ''')

    def Connect(self):
        return sqlite3.connect(self.Db, timeout=15)

    def GetQuota(self) -> int:
        with self.Connect() as c:
            row = c.execute("SELECT value FROM prefs WHERE key='quota'").fetchone()
        return int(row[0]) if row else DEFAULT_QUOTA

    def SetQuota(self, mb: int):
        if not 100 <= mb <= 4096:
            raise ValueError('Quota must be 100–4096 MiB')
        with self.Connect() as c:
            c.execute("INSERT OR REPLACE INTO prefs VALUES ('quota', ?)", (str(mb*MEGABYTE),))

    def SaveObservation(self, obs: Observation):
        with self.Connect() as c:
            c.execute('INSERT OR REPLACE INTO observations VALUES (?,?)',
                      (obs.Key, json.dumps(obs.ToDict())))

    def Observations(self) -> list[Observation]:
        with self.Connect() as c:
            rows = c.execute('SELECT payload FROM observations ORDER BY key').fetchall()
        return [Observation.FromDict(json.loads(row[0])) for row in rows]

    def RemoveObservations(self, keys: list[str]):
        with self.Connect() as c:
            c.executemany('DELETE FROM observations WHERE key=?', [(k,) for k in keys])
            # Product list not automatically deleted: files and manifest are retained.

    def SaveProducts(self, products: list[Product]):
        with self.Connect() as c:
            c.executemany('INSERT OR REPLACE INTO products VALUES (?,?)',
                          [(p.Key, json.dumps(p.ToDict())) for p in products])

    def Products(self) -> list[Product]:
        with self.Connect() as c:
            rows = c.execute('SELECT payload FROM products ORDER BY key').fetchall()
        return [Product.FromDict(json.loads(row[0])) for row in rows]

    def Usage(self) -> int:
        return sum(p.stat().st_size for p in self.Downloads.rglob('*') if p.is_file())

    def FreeDisk(self) -> int:
        return shutil.disk_usage(self.Root).free

    def EnsureSpace(self, expected: int | None):
        # Unknown size is allowed, but every chunk is still capped during streaming.
        amount = int(expected or 0)
        if amount < 0:
            raise ValueError('Negative product size')
        if self.Usage() + amount > self.GetQuota():
            raise RuntimeError('Selection exceeds the local download quota. Reduce selection or increase quota.')
        if self.FreeDisk() - amount < DEFAULT_RESERVE:
            raise RuntimeError('Download would leave less than 2 GiB of free disk space.')

    def DeleteDownloadedProduct(self, product: Product):
        if not product.LocalPath:
            return
        path = Path(product.LocalPath).resolve()
        if self.Downloads.resolve() not in path.parents or path.is_symlink():
            raise ValueError('Unsafe local file location')
        path.unlink(missing_ok=True)
        product.LocalPath = ''
        self.SaveProducts([product])


class Cancelled(Exception):
    pass


class MastDownloader:
    def __init__(self, workspace: Workspace):
        self.Workspace = workspace

    def Download(self, product: Product, progress=None, cancel: threading.Event | None = None) -> Path:
        if product.Source != 'MAST' or not product.Downloadable or not product.Url.startswith('mast:'):
            raise ValueError('This product is not an authorized MAST data URI')
        self.Workspace.EnsureSpace(product.Size)
        base_usage = self.Workspace.Usage()
        # URI-based hash prevents collisions between similarly named products.
        import hashlib
        digest = hashlib.sha256(product.Url.encode()).hexdigest()[:12]
        name = f'{digest}_{SafeFilename(product.Filename)}'
        path = self.Workspace.Downloads / name
        if path.exists():
            product.LocalPath = str(path)
            self.Workspace.SaveProducts([product])
            return path
        part = self.Workspace.Downloads / (name + '.part')
        part.unlink(missing_ok=True)
        written = 0
        try:
            with requests.get(MAST_DOWNLOAD, params={'uri': product.Url}, stream=True,
                              timeout=(15, 90), headers={'User-Agent': 'CognitiveHub-SpaceExplorer/0.2'}) as r:
                r.raise_for_status()
                if urlparse(r.url).scheme != 'https':
                    raise RuntimeError('Refusing an insecure download redirect')
                content_type = r.headers.get('content-type', '').lower()
                if 'text/html' in content_type:
                    raise RuntimeError('Archive sent HTML instead of the data file')
                content_length = r.headers.get('content-length')
                if content_length and content_length.isdigit():
                    self.Workspace.EnsureSpace(int(content_length))
                with part.open('xb') as f:
                    for chunk in r.iter_content(chunk_size=256 * 1024):
                        if cancel and cancel.is_set():
                            raise Cancelled('Download cancelled')
                        if not chunk:
                            continue
                        # Buffered file writes might not appear in stat() until flushed.
                        # Track written bytes explicitly to enforce quotas reliably.
                        if base_usage + written + len(chunk) > self.Workspace.GetQuota():
                            raise RuntimeError('Download reached the local storage quota')
                        if self.Workspace.FreeDisk() - len(chunk) < DEFAULT_RESERVE:
                            raise RuntimeError('Download would leave less than 2 GiB free')
                        f.write(chunk)
                        written += len(chunk)
                        if progress:
                            progress(written, product.Size)
            if written < 128:
                raise RuntimeError('Archive returned an unexpectedly short file')
            os.replace(part, path)
            product.LocalPath = str(path)
            self.Workspace.SaveProducts([product])
            return path
        finally:
            part.unlink(missing_ok=True)

