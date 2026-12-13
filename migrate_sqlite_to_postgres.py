"""Copy this project's SQLite data into an empty PostgreSQL database."""

import os
from pathlib import Path

from sqlalchemy import URL, create_engine, func, select, text

os.environ["AUTO_INIT_DB"] = "false"

from app import app, db  # noqa: E402


TABLES = ("movie", "screening", "booking", "booking_seat")
SQLITE_FILE = Path(__file__).resolve().parent / "instance" / "cinema.db"


def main():
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("Set DATABASE_URL to the hosted PostgreSQL connection string first.")
    if not SQLITE_FILE.exists():
        raise SystemExit(f"SQLite database not found: {SQLITE_FILE}")

    source = create_engine(URL.create("sqlite", database=str(SQLITE_FILE)))
    with app.app_context():
        target = db.engine
        if target.dialect.name != "postgresql":
            raise SystemExit("DATABASE_URL must point to PostgreSQL for this migration.")

        db.metadata.create_all(target)
        tables = [db.metadata.tables[name] for name in TABLES]

        with target.connect() as connection:
            existing = {
                table.name: connection.scalar(select(func.count()).select_from(table))
                for table in tables
            }
        if any(existing.values()):
            raise SystemExit(
                "The target database already contains data. Use an empty database to avoid duplicates."
            )

        total = 0
        with source.connect() as source_connection, target.begin() as target_connection:
            for table in tables:
                rows = source_connection.execute(select(table)).mappings().all()
                if rows:
                    target_connection.execute(table.insert(), [dict(row) for row in rows])
                    total += len(rows)

            for table in tables:
                if "id" not in table.c:
                    continue
                max_id = target_connection.scalar(select(func.max(table.c.id)))
                if max_id is not None:
                    target_connection.execute(
                        text(
                            "SELECT setval(pg_get_serial_sequence(:table_name, 'id')::regclass, "
                            ":max_id, true)"
                        ),
                        {"table_name": table.name, "max_id": max_id},
                    )

    print(f"Copied {total} rows into PostgreSQL.")


if __name__ == "__main__":
    main()
