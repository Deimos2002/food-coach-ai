"""Point the deployed app at a PostgreSQL database, without showing any secret.

``Get-Content .env | python backend/scripts/set_database.py https://<vault>.vault.azure.net``

Reads the owner's address from stdin (an env file, a copied address or a psql command), gives
``foodcoach_app`` a new password on that server, and writes both addresses to Key Vault. Running
it again replaces the password; restart the app afterwards.
"""

from __future__ import annotations

import re
import secrets
import sys
from pathlib import Path

import httpx
import sqlalchemy as sa
from azure.identity import AzureCliCredential
from psycopg import sql
from sqlalchemy.engine import URL, make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.app_role import APP_ROLE, app_role_statements

PG_MAJOR = 18  # the image's pg_dump: it cannot back up a newer server


def direct_url(text: str) -> URL:
    """The first PostgreSQL address in ``text``, for psycopg and without Neon's pooler."""
    found = re.search(r"postgres(?:ql)?://[^\s'\"]+", text)
    url = make_url(found.group()) if found else None
    if url is None or not (url.username and url.password and url.host and url.database):
        raise SystemExit("No complete PostgreSQL address found: copy it with its password shown.")
    if set(str(url.password)) == {"*"}:
        raise SystemExit("The password is hidden in that address: show it, then copy again.")
    if url.query.get("sslmode", "require") not in ("require", "verify-ca", "verify-full"):
        raise SystemExit("That address does not require encryption.")
    # pg_dump and migrations need a real session, which the pooler does not give.
    host = url.host.replace("-pooler.", ".", 1)
    return url.set(drivername="postgresql+psycopg", host=host).update_query_dict(
        {"sslmode": url.query.get("sslmode", "require")}
    )


def with_login(url: URL, user: str, password: str) -> URL:
    return url.set(username=user, password=password)


def enable_app_login(admin_url: URL, password: str) -> None:
    engine = sa.create_engine(admin_url)
    try:
        with engine.begin() as conn:
            major = conn.dialect.server_version_info[0]
            if major > PG_MAJOR:
                raise SystemExit(
                    f"The server runs PostgreSQL {major}; the backup only handles up to {PG_MAJOR}."
                )
            conn.exec_driver_sql(app_role_statements()[0])  # creates the role if missing
            # Straight to the driver: SQLAlchemy would read a % in the password as a parameter.
            conn.connection.driver_connection.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(APP_ROLE), sql.Literal(password)
                )
            )
    finally:
        engine.dispose()


def save_secrets(client: httpx.Client, vault: str, token: str, values: dict[str, str]) -> None:
    for name, value in values.items():
        response = client.put(
            f"{vault.rstrip('/')}/secrets/{name}",
            params={"api-version": "7.4"},
            headers={"Authorization": f"Bearer {token}"},
            json={"value": value},
        )
        if response.status_code != 200:
            raise SystemExit(f"Key Vault refused {name}: HTTP {response.status_code}")


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not re.fullmatch(r"https://[a-z0-9-]+\.vault\.azure\.net/?", argv[0]):
        print("Usage: set_database.py https://<vault>.vault.azure.net  (address on stdin)")
        return 2
    admin = direct_url(sys.stdin.read())
    token = AzureCliCredential(process_timeout=60).get_token("https://vault.azure.net/.default")
    password = secrets.token_urlsafe(32)
    try:
        enable_app_login(admin, password)
    except sa.exc.SQLAlchemyError as error:
        # The driver's message can repeat the address, so only its type is shown.
        raise SystemExit(f"Could not set up the database: {type(error).__name__}") from None
    with httpx.Client(timeout=30) as client:
        save_secrets(client, argv[0], token.token, {
            "database-url-admin": admin.render_as_string(hide_password=False),
            "database-url-app": with_login(admin, APP_ROLE, password).render_as_string(
                hide_password=False
            ),
        })
    print("Database ready: both addresses are in the vault.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
