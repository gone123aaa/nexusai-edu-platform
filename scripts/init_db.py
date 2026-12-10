"""Initialize local SQLite tables or print DDL statements.

Usage:
    .venv\\Scripts\\python.exe scripts/init_db.py
    .venv\\Scripts\\python.exe scripts/init_db.py --print-ddl
    .venv\\Scripts\\python.exe scripts/init_db.py --print-ddl --dialect mysql
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import shared.infrastructure.db.models  # noqa: E402, F401
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.db.base import Base  # noqa: E402
from shared.infrastructure.db.session import init_db  # noqa: E402


def render_ddl(dialect_name: str = "sqlite") -> str:
    dialect = mysql.dialect() if dialect_name == "mysql" else sqlite.dialect()
    statements: list[str] = []
    for table in Base.metadata.sorted_tables:
        statements.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        for index in table.indexes:
            statements.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
    return "\n\n".join(statements)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create database tables or print DDL.")
    parser.add_argument(
        "--print-ddl",
        action="store_true",
        help="Print CREATE TABLE / CREATE INDEX SQL instead of modifying the database.",
    )
    parser.add_argument(
        "--dialect",
        choices=["sqlite", "mysql"],
        default="sqlite",
        help="SQL dialect for --print-ddl (default: sqlite).",
    )
    args = parser.parse_args()

    if args.print_ddl:
        print(render_ddl(args.dialect))
        return

    settings = get_settings()
    init_db()
    tables = [t.name for t in Base.metadata.sorted_tables]
    print(f"Initialized {len(tables)} tables on {settings.database_url}: {', '.join(tables)}")


if __name__ == "__main__":
    main()
