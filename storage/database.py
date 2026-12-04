"""Conexao e inicializacao da base SQLite.

A escolha do arquivo segue esta ordem de precedencia:

    1. o destino passado no argumento (usado pelo importador e pelos testes)
    2. a variavel de ambiente DATABASE_URL -- caminho ou URL sqlite
    3. a variavel de ambiente VAGAS_DB      -- caminho de arquivo SQLite
    4. o padrao: data/vagas.db
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit, urlunsplit

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "vagas.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
_DROP_TABLES_SQL = (
    "DROP TABLE IF EXISTS vaga_tecnologia;"
    "DROP TABLE IF EXISTS coleta_execucoes;"
    "DROP TABLE IF EXISTS vagas;"
    "DROP TABLE IF EXISTS tecnologias;"
)


def _como_url(destino: str | Path) -> str:
    """Aceita tanto uma URL sqlite quanto um caminho de arquivo SQLite."""
    texto = str(destino)
    if "://" in texto:
        return texto
    return f"sqlite:///{Path(texto).as_posix()}"


def database_url(destino: str | Path | None = None) -> str:
    if destino is not None:
        return _como_url(destino)
    from scraper.config import _load_dotenv

    _load_dotenv()
    for variavel in ("DATABASE_URL", "VAGAS_DB"):
        valor = os.getenv(variavel)
        if valor:
            return _como_url(valor)
    return _como_url(DEFAULT_DB_PATH)


def url_sem_senha(url: str) -> str:
    """URL segura para log: esconde a senha, se houver alguma na URL."""
    try:
        parts = urlsplit(url)
        if parts.password is None:
            return url
        host = parts.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        auth = f"{parts.username}:***" if parts.username else "***"
        port = f":{parts.port}" if parts.port is not None else ""
        return urlunsplit((parts.scheme, f"{auth}@{host}{port}", parts.path, parts.query, parts.fragment))
    except Exception:  # pragma: no cover - URL malformada nao deve derrubar log
        return url


def resolve_sqlite_path(db_path: str | Path | None = None) -> Path | str:
    """Resolve o caminho SQLite a partir de caminho ou URL sqlite."""
    url = database_url(db_path)
    if "://" not in url:
        return Path(url).resolve()
    scheme, _, rest = url.partition("://")
    backend = scheme.split("+", 1)[0].lower()
    if backend != "sqlite":
        raise ValueError("Este comando requer um banco SQLite.")
    if "?" in rest:
        raise ValueError("Use uma URL SQLite sem parametros ou um caminho de arquivo.")
    if rest in ("", "/", "/:memory:", ":memory:"):
        return ":memory:"
    if not rest.startswith("/"):
        raise ValueError("URL SQLite invalida.")
    raw_path = rest[1:]
    if raw_path in ("", ":memory:"):
        return ":memory:"
    return Path(raw_path).resolve()


def connect_sqlite(
    db_path: str | Path | None = None,
    *,
    read_only: bool = False,
    create: bool = False,
) -> sqlite3.Connection:
    """Abre uma conexao SQLite com chaves estrangeiras ativas.

    Por padrao (`create=False`), exige base existente para que comandos de
    leitura e manutencao nunca criem bancos vazios por acidente.
    """
    if read_only and create:
        raise ValueError("Nao e possivel combinar read_only=True com create=True.")
    path = resolve_sqlite_path(db_path)
    if path == ":memory:":
        if read_only:
            raise ValueError("Uma base em memoria nao pode ser aberta para leitura existente.")
        conn = sqlite3.connect(":memory:")
    else:
        if create:
            path.parent.mkdir(parents=True, exist_ok=True)
            mode = "rwc"
        else:
            mode = "ro" if read_only else "rw"
        conn = sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def read_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Conexao somente leitura com row_factory dict-like e fechamento garantido."""
    conn = connect_sqlite(db_path, read_only=True)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None, *, recreate: bool = False) -> Path | str:
    """Cria o banco SQLite (se ausente) aplicando `storage/schema.sql`."""
    from storage.migrations import SCHEMA_VERSION

    path = resolve_sqlite_path(db_path)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with closing(connect_sqlite(db_path, create=True)) as conn:
        if recreate:
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.executescript(_DROP_TABLES_SQL)
            conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(schema_sql)
        current_version = conn.execute("PRAGMA user_version").fetchone()[0]
        if current_version == 0:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    return path
