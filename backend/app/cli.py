"""Command line: `python -m app.cli <command>`."""

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer

from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.domain import users
from app.validation import LOCALES, is_valid_email, normalize_email

cli = typer.Typer(no_args_is_help=True, add_completion=False)


def _check_email(email: str) -> str:
    if not is_valid_email(email):
        raise typer.BadParameter(f"not a valid email address: {email!r}")
    return normalize_email(email)


async def _upsert(email: str, **kwargs: object) -> list[str]:
    engine = make_engine(get_settings().database_url)
    try:
        async with make_sessionmaker(engine)() as db:
            user = await users.upsert_user(db, email, **kwargs)  # type: ignore[arg-type]
            await db.commit()
            return user.roles
    finally:
        await engine.dispose()


@cli.command("create-admin")
def create_admin(email: Annotated[str, typer.Argument(help="Email address of the admin")]) -> None:
    """Create a user with role `admin`, or add the role to an existing user."""
    email = _check_email(email)
    roles = asyncio.run(_upsert(email, roles=["admin"], add_roles=True))
    typer.echo(f"{email}: {','.join(roles)}")


@cli.command("create-user")
def create_user(
    email: Annotated[str, typer.Argument(help="Email address")],
    roles: Annotated[str, typer.Option(help="Comma-separated: client, contractor, admin")] = "client",
    locale: Annotated[str | None, typer.Option(help="hr or en")] = None,
    name: Annotated[str | None, typer.Option(help="Display name")] = None,
) -> None:
    """Create a user, or set the roles of an existing one. Skips the whitelist."""
    email = _check_email(email)
    if locale is not None and locale not in LOCALES:
        raise typer.BadParameter(f"locale must be one of {', '.join(LOCALES)}")
    if name is not None and len(name) > 100:
        raise typer.BadParameter("name is longer than 100 characters")
    try:
        role_list = users.clean_roles(roles.split(","))
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    result = asyncio.run(_upsert(email, roles=role_list, locale=locale, name=name))
    typer.echo(f"{email}: {','.join(result)}")


@cli.command("export-openapi")
def export_openapi(path: Annotated[Path, typer.Argument(help="Where to write openapi.json")]) -> None:
    """Write the OpenAPI schema (used to generate the frontend's typed API client)."""
    from app.main import app

    path.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    typer.echo(f"wrote {path}")


if __name__ == "__main__":
    cli()
