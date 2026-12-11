"""Initialize local SQLite tables, seed initial admin accounts, or print DDL statements.

Usage:
    .venv\\Scripts\\python.exe scripts/init_db.py
    .venv\\Scripts\\python.exe scripts/init_db.py --no-seed
    .venv\\Scripts\\python.exe scripts/init_db.py --print-ddl
    .venv\\Scripts\\python.exe scripts/init_db.py --print-ddl --dialect mysql
"""

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateIndex, CreateTable

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import shared.infrastructure.db.models  # noqa: E402, F401
from shared.infrastructure.config import get_settings  # noqa: E402
from shared.infrastructure.db.base import Base  # noqa: E402
from shared.infrastructure.db.models.admin import AdminUser  # noqa: E402
from shared.infrastructure.db.session import get_session_factory, init_db  # noqa: E402

DEFAULT_ADMIN_SEED_PATH = REPO_ROOT / "data" / "seed" / "admin_users.json"


def render_ddl(dialect_name: str = "sqlite") -> str:
    dialect = mysql.dialect() if dialect_name == "mysql" else sqlite.dialect()
    statements: list[str] = []
    for table in Base.metadata.sorted_tables:
        statements.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        for index in table.indexes:
            statements.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
    return "\n\n".join(statements)


def seed_admin_users(
    session_factory: sessionmaker[Session],
    seed_path: Path = DEFAULT_ADMIN_SEED_PATH,
) -> tuple[int, int]:
    """Idempotently seed initial admin accounts from JSON; returns (inserted, skipped)."""
    payload = json.loads(seed_path.read_text(encoding="utf-8"))
    users = payload.get("users", [])
    inserted = 0
    skipped = 0

    with session_factory() as session:
        for item in users:
            existing = session.scalar(
                select(AdminUser).where(
                    or_(
                        AdminUser.user_id == item["user_id"],
                        AdminUser.username == item["username"],
                    )
                )
            )
            if existing is not None:
                skipped += 1
                continue

            session.add(
                AdminUser(
                    user_id=item["user_id"],
                    username=item["username"],
                    password_hash=item["password_hash"],
                    role=item["role"],
                )
            )
            inserted += 1
        session.commit()

    return inserted, skipped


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
    parser.add_argument(
        "--no-seed",
        action="store_true",
        help="Skip seeding initial admin accounts from data/seed/admin_users.json.",
    )
    args = parser.parse_args()

    if args.print_ddl:
        print(render_ddl(args.dialect))
        return

    settings = get_settings()
    init_db()
    tables = [t.name for t in Base.metadata.sorted_tables]
    print(f"Initialized {len(tables)} tables on {settings.database_url}: {', '.join(tables)}")

    if not args.no_seed and DEFAULT_ADMIN_SEED_PATH.exists():
        inserted, skipped = seed_admin_users(get_session_factory(settings))
        print(
            f"Seeded admin_user from {DEFAULT_ADMIN_SEED_PATH.name}: "
            f"+{inserted} inserted, {skipped} skipped"
        )


if __name__ == "__main__":
    main()
