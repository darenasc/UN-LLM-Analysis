"""CLI for managing the UN noon briefing project.

This module provides command-line interface for:
- Downloading briefings from the web
- Initializing the database from schema
- Loading extracted briefings from JSON files
- Querying briefings by date or status
- Downloading and processing briefings in the same call
- Displaying database statistics

briefings [OPTIONS]
  update              Download briefings for a given date or range of dates
  check               Check existence of stored briefing data for a given date.
  init-db             Initialize the database from schema.
  load                Load briefings from JSON files into database.
  query               Query briefings from the database.
  update-and-process  Download and process the briefings.
  stats               Show database statistics.
"""

from pathlib import Path
import sys
from typing import Annotated, Literal

from loguru import logger
import pandas as pd
import pendulum
from tqdm import tqdm
import typer

from un_llm_analysis.analysis.countries import process_country_mentions
from un_llm_analysis.analysis.issue import (
    GenerationConfig,
    map_issue_to_sections,
)
from un_llm_analysis.analysis.sdg import extract_sdg_mentions_from_sections
from un_llm_analysis.analysis.sentiment import run_sentiment_analysis
from un_llm_analysis.config import BRIEFINGS_DB_PATH
from un_llm_analysis.database import (
    create_database,
    get_briefings_between_dates,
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

DateOption = Annotated[
    pendulum.Date | None,
    typer.Option(
        "--date",
        "-d",
        parser=pendulum.Date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="Single date. Cannot be combined with --since or --until.",
    ),
]
"""CLI option for specifying a single date."""

SinceOption = Annotated[
    pendulum.Date | None,
    typer.Option(
        "--since",
        "-s",
        parser=pendulum.Date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="Start date (inclusive).",
    ),
]
"""CLI option for specifying the start date."""

UntilOption = Annotated[
    pendulum.Date | None,
    typer.Option(
        "--until",
        "-u",
        parser=pendulum.Date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="End date (inclusive). Requires --since. Defaults to today.",
    ),
]
"""CLI option for specifying the end date."""


DbPathOption = Annotated[
    Path,
    typer.Option(
        "--db-path",
        help="Path to the database file",
    ),
]
"""CLI option for specifying the database path. """


def _resolve_date_range(
    date: pendulum.Date | None = None,
    since: pendulum.Date | None = None,
    until: pendulum.Date | None = None,
) -> tuple[pendulum.Date, pendulum.Date]:
    """Resolve and validate the inclusive date range."""
    if date is not None:
        if since is not None or until is not None:
            raise typer.BadParameter("--date cannot be combined with --since or --until.")
        return date, date

    if since is None:
        raise typer.BadParameter("Either --date or --since is required.")

    end_date = until or pendulum.today(tz="America/New_York").date()
    start_date = since

    if start_date > end_date:
        raise typer.BadParameter(f"--since cannot be later than {end_date}.")

    return start_date, end_date


app = typer.Typer()


@app.command()
def update(
    date: DateOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    overwrite: Annotated[
        bool,
        typer.Option(
            help="Re-download and overwrite existing data instead of skipping it",
        ),
    ] = False,
):
    """Download briefings for a given date or range of dates.

    Download UN noon briefings and save them as JSON.

    Specify either --date for a single day or --since for a date range.
    If --until is omitted, the range ends today (America/New_York).

    Example:
        - briefings update --date 2023-01-01
        - briefings update --since 2023-01-01
        - briefings update --since 2023-01-01 --until 2023-12-31

    --overwrite may be added to any form.

    Scraped raw data location:
      PROJ_ROOT/data/raw/briefings/YYYY/YYYY-MM/YYYY-MM-DD.json
    """
    _start_date, _end_date = _resolve_date_range(date=date, since=since, until=until)

    logger.info(f"Updating briefings from {_start_date} to {_end_date}, {overwrite=} ...")
    scrape_between_dates(start_date=_start_date, end_date=_end_date, overwrite=overwrite)
    logger.info("Update complete.")


@app.command()
def check(
    date: Annotated[
        pendulum.Date,
        typer.Argument(
            parser=pendulum.Date.fromisoformat,
            metavar="YYYY-MM-DD",
            help="Date to check for existing briefings.",
        ),
    ],
):
    """Check existence of stored briefing data for a given date.

    Check if a briefing for a given date has already been downloaded and stored as JSON.

    Example:
        - briefings check 2026-08-12

    Scraped raw data location:
        PROJ_ROOT/data/raw/briefings/YYYY/YYYY-MM/YYYY-MM-DD.json
    """
    if _is_briefing_scraped(briefing_date=date):
        logger.info(f"Briefing for {date} exists in the data directory.")
    else:
        logger.info(f"Briefing for {date} does NOT exist in the data directory.")


@app.command()
def init_db(
    db_path: DbPathOption = BRIEFINGS_DB_PATH,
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
    date: DateOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    overwrite: Annotated[
        bool,
        typer.Option(
            help="Re-load and overwrite existing data instead of skipping it.",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(
            help="Preview what would be loaded without actually loading.",
        ),
    ] = False,
    db_path: DbPathOption = BRIEFINGS_DB_PATH,
):
    """Load briefings from JSON files into database.

    Load extracted briefings from JSON files into the database.

    Example:
        - briefings load --date 2023-01-01
        - briefings load --since 2023-01-01
        - briefings load --since 2023-01-01 --until 2023-12-31

    --overwrite and --dry-run may be added to any form.
    """
    _start_date, _end_date = _resolve_date_range(date=date, since=since, until=until)

    logger.info(
        f"Loading briefings from {_start_date} to {_end_date}, {overwrite=}, {dry_run=}..."
    )
    success = load_briefings_between_dates(
        start_date=_start_date,
        end_date=_end_date,
        conn=get_db_connection(db_path=str(db_path)),
        overwrite=overwrite,
        dry_run=dry_run,
    )
    if not success:
        sys.exit(1)


@app.command()
def query(
    date: Annotated[
        pendulum.Date | None,
        typer.Argument(
            parser=pendulum.Date.fromisoformat,
            metavar="YYYY-MM-DD",
            help="Date of the briefing to query.",
        ),
    ] = None,
    status: Annotated[
        Literal[FetchStatus, "all"],
        typer.Option(
            "--status",
            help="Status of the briefing to query.",
        ),
    ] = "available",
    db_path: DbPathOption = BRIEFINGS_DB_PATH,
):
    """Query briefings from the database.

    Query and display briefings by date or status

    Example:
        - briefings query 2023-01-01
        - briefings query --status available
    """
    if date:
        query_briefing_by_date(
            query_date=date,
            conn=get_db_connection(db_path=str(db_path)),
        )
    else:
        query_briefing_by_status(
            status=status,
            conn=get_db_connection(db_path=str(db_path)),
        )


@app.command()
def update_and_process(
    date: DateOption = None,
    since: SinceOption = None,
    until: UntilOption = None,
    model: Annotated[str, typer.Option(help="Model to use for analysis.")] = "qwen3.5:4b",
    temperature: Annotated[float, typer.Option(help="Temperature for the model.")] = 0.0,
    overwrite: Annotated[
        bool,
        typer.Option(
            help="Re-load and overwrite existing data instead of skipping it.",
        ),
    ] = False,
    sdg: Annotated[
        bool,
        typer.Option(
            help="Include SDG data in the analysis.",
        ),
    ] = True,
    issues: Annotated[
        bool,
        typer.Option(
            help="Include issue data in the analysis.",
        ),
    ] = True,
    sentiment_analysis: Annotated[
        bool,
        typer.Option(
            help="Include sentiment analysis in the analysis.",
        ),
    ] = True,
    country_mentions: Annotated[
        bool,
        typer.Option(
            help="Include country mention data in the analysis.",
        ),
    ] = True,
):
    """Download and process the briefings.

    - Download briefings
    - Load briefings to the database
    - Process SDG
    - Process issues
    - Process sentiment analysis
    - Process country mentions

    Example:
        - briefings update_and_process --date 2023-01-01
        - briefings update_and_process --since 2023-01-01
        - briefings update_and_process --since 2023-01-01 --until 2023-12-31
    """
    _start_date, _end_date = _resolve_date_range(date=date, since=since, until=until)

    logger.info(f"Running full process from {_start_date} to {_end_date}")
    logger.info("Downloading briefings from the web...")
    update(
        since=_start_date,
        until=_end_date,
        overwrite=overwrite,
    )

    logger.info("Loading data to the database...")
    load(
        since=_start_date,
        until=_end_date,
        overwrite=overwrite,
    )

    if sdg:
        logger.info("Extracting SDG mentions from sections...")
        conn = get_db_connection()
        extract_sdg_mentions_from_sections(
            conn=conn,
            start_date=_start_date.format("YYYY-MM-DD"),
            end_date=_end_date.format("YYYY-MM-DD"),
            model=model,
            overwrite=overwrite,
        )

    if country_mentions:
        logger.info("Processing country mentions...")
        conn = get_db_connection()
        process_country_mentions(
            conn=conn,
            start_date=_start_date.format("YYYY-MM-DD"),
            end_date=_end_date.format("YYYY-MM-DD"),
            model=model,
            overwrite=overwrite,
        )

    if issues:
        logger.info("Mapping issues to sections...")
        config = GenerationConfig(temperature=temperature)
        conn = get_db_connection()
        map_issue_to_sections(
            conn=conn,
            start_date=_start_date.format("YYYY-MM-DD"),
            end_date=_end_date.format("YYYY-MM-DD"),
            model=model,
            config=config,
            overwrite=overwrite,
            use_mlflow=False,
        )

    if sentiment_analysis:
        with get_db_connection(BRIEFINGS_DB_PATH) as conn:
            briefings = get_briefings_between_dates(
                conn, _start_date.format("YYYY-MM-DD"), _end_date.format("YYYY-MM-DD")
            )

        rows = []
        for briefing in tqdm(briefings):
            for _, section in enumerate(briefing.sections, start=1):
                rows.append(
                    {
                        "section_id": section.section_id,
                        "briefing_id": section.briefing_id,
                        "briefing_date": briefing.briefing_date,
                        "section_title": section.title,
                        "section_text": section.text,
                    }
                )

        section_data = pd.DataFrame(rows)
        summary = run_sentiment_analysis(
            section_data=section_data,
            start_date=_start_date.format("YYYY-MM-DD"),
            end_date=_end_date.format("YYYY-MM-DD"),
            model_name=model,
            temperature=temperature,
            overwrite=overwrite,
            use_mlflow=False,
        )
        logger.info(summary)

    logger.info("Full process completed.")


@app.command()
def stats(
    db_path: DbPathOption = BRIEFINGS_DB_PATH,
):
    """Show database statistics.

    Display statistics about the database contents
    """
    show_stats(conn=get_db_connection(db_path=db_path))


if __name__ == "__main__":
    app()
