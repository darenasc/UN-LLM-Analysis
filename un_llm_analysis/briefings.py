"""CLI for managing the UN noon briefing project.

This module provides command-line interface for:
- Downloading briefings from from the web
- Initializing the database from schema
- Loading extracted briefings from JSON files
- Querying briefings by date or status
- Displaying database statistics

briefings [OPTIONS]
  update   Download briefings for a given date or range of dates
  check    Check existence of stored briefing data for a given date.
  init-db  Initialize the database from schema.
  load     Load briefings from JSON files into database.
  query    Query briefings from the database.
  stats    Show database statistics.
"""

import sys
from typing import Annotated, Optional

from loguru import logger
import pendulum
import typer

from un_llm_analysis.config import BRIEFINGS_DB_PATH
from un_llm_analysis.database import (
    create_database,
    get_db_connection,
    load_briefings_between_dates,
    query_briefing_by_date,
    query_briefing_by_status,
    show_stats,
)
from un_llm_analysis.scraper import (
    FetchStatus,
    _is_briefing_scraped,
    scrape_between_dates,
)

app = typer.Typer()


@app.command()
def update(
    since: Annotated[
        str, typer.Option("--since", help="Date to download briefings")
    ] = pendulum.today(tz="America/New_York").format("YYYY-MM-DD"),
    until: Annotated[Optional[str], typer.Option("--until", help="End date for briefings")] = None,
    overwrite: Annotated[
        bool,
        typer.Option(
            "--overwrite", help="Re-download and overwrite existing data instead of skipping it"
        ),
    ] = False,
):
    """Download briefings for a given date or range of dates

    Download UN noon briefings and save them as JSON.

    Use positional dates or the --since option, but do not combine them.

    --overwrite may be added to any form.

    Scraped raw data location:
      PROJ_ROOT/data/raw/briefings/YYYY/YYYY-MM/YYYY-MM-DD.json
    """
    start_date = pendulum.parse(since).date()
    end_date = pendulum.parse(until).date() if until else start_date

    logger.info(f"Updating briefings from {start_date} to {end_date}, {overwrite=} ...")
    scrape_between_dates(start_date, end_date, overwrite=overwrite)
    logger.info("Update complete.")


@app.command()
def check(
    check_date: Annotated[
        str, typer.Option("--date", help="Date to check for existing briefings")
    ],
):
    """Check existence of stored briefing data for a given date.

    Check if a briefing for a given date has already been downloaded and stored as JSON.

    Example:
        briefings check 2026-08-12

    Scraped raw data location:
        PROJ_ROOT/data/raw/briefings/YYYY/YYYY-MM/YYYY-MM-DD.json
    """
    if _is_briefing_scraped(briefing_date=pendulum.parse(check_date).date()):
        logger.info(f"Briefing for {check_date} exists in the data directory.")
    else:
        logger.info(f"Briefing for {check_date} does NOT exist in the data directory.")


@app.command()
def init_db(
    db_path: Annotated[str, typer.Option("--db-path", help="Path to the database file")] = str(
        BRIEFINGS_DB_PATH
    ),
):
    """Initialize the database from schema.

    Create the database file and tables from the SQL schema
    """
    logger.info(f"Initializing database at {db_path} ...")
    create_database(db_path=db_path)
    # TODO add list of tables and rows per table
    logger.info("Database initialized.")


@app.command()
def load(
    since: Annotated[
        str,
        typer.Option(
            "--since",
            help="Load from the given date through today, inclusive. Format: YYYY-MM-DD.",
        ),
    ] = pendulum.today(tz="America/New_York").format("YYYY-MM-DD"),
    until: Annotated[
        Optional[str],
        typer.Option(
            "--until", help="End date for loading briefings to the database. Format: YYYY-MM-DD."
        ),
    ] = None,
    overwrite: Annotated[
        bool,
        typer.Option(help="Re-load and overwrite existing data instead of skipping it."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(help="Preview what would be loaded without actually loading."),
    ] = False,
):
    """Load briefings from JSON files into database.

    Load extracted briefings from JSON files into the database.

    Examples:
        briefings load 2023-01-01
        briefings load 2023-01-01 2023-12-31
        briefings load --since 2023-01-01

        --overwrite and --dry-run may be added to any form.
    """
    start_date = pendulum.parse(since).date()
    end_date = pendulum.parse(until).date() if until else start_date

    logger.info(f"Loading briefings from {start_date} to {end_date}, {overwrite=}, {dry_run=}...")
    success = load_briefings_between_dates(
        start_date=start_date,
        end_date=end_date,
        conn=get_db_connection(db_path=str(BRIEFINGS_DB_PATH)),
        overwrite=overwrite,
        dry_run=dry_run,
    )
    if not success:
        sys.exit(1)


@app.command()
def query(
    query_date: Annotated[
        str, typer.Option("--date", help="Date of the briefing to query. Format: YYYY-MM-DD.")
    ] = pendulum.today(tz="America/New_York").format("YYYY-MM-DD"),
    status: Annotated[
        FetchStatus, typer.Option("--status", help="Status of the briefing to query.")
    ] = "available",
):
    """Query briefings from the database.

    Query and display briefings by date or status
    """
    if query_date:
        query_briefing_by_date(
            query_date=pendulum.parse(query_date).date(),
            conn=get_db_connection(db_path=str(BRIEFINGS_DB_PATH)),
        )
    else:
        query_briefing_by_status(
            status=status, conn=get_db_connection(db_path=str(BRIEFINGS_DB_PATH))
        )


@app.command()
def download_and_analyse(
    since: Annotated[
        str,
        typer.Option(
            "--since",
            help="Download and analyse from the given date through today, inclusive. Format: YYYY-MM-DD.",
        ),
    ] = pendulum.today(tz="America/New_York").format("YYYY-MM-DD"),
    until: Annotated[
        str,
        typer.Option(
            "--until", help="End date for downloading and analysing. Format: YYYY-MM-DD."
        ),
    ] = None,
):
    """"""
    pass


@app.command()
def stats(
    db_path: Annotated[str, typer.Option("--db-path", help="Path to the database file.")] = str(
        BRIEFINGS_DB_PATH
    ),
):
    """Show database statistics.

    Display statistics about the database contents
    """
    show_stats(conn=get_db_connection(db_path=db_path))


if __name__ == "__main__":
    app()
