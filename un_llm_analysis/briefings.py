"""CLI for managing the UN noon briefing project.

This module provides command-line interface for:
- Downloading briefings from from the web
- Initializing the database from schema
- Loading extracted briefings from JSON files
- Querying briefings by date or status
- Download and process briefings in the same call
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

import sys
from typing import Annotated, Optional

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

app = typer.Typer()


@app.command()
def update(
    since: Annotated[
        str,
        typer.Option(
            "--since",
            help="Date to download briefings",
        ),
    ] = pendulum.today(tz="America/New_York").format("YYYY-MM-DD"),
    until: Annotated[
        Optional[str],
        typer.Option(
            "--until",
            help="End date for briefings",
        ),
    ] = None,
    overwrite: Annotated[
        bool,
        typer.Option(
            help="Re-download and overwrite existing data instead of skipping it",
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
        str,
        typer.Option(
            "--date",
            help="Date to check for existing briefings",
        ),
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
    db_path: Annotated[
        str,
        typer.Option(
            "--db-path",
            help="Path to the database file",
        ),
    ] = str(BRIEFINGS_DB_PATH),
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
            "--until",
            help="End date for loading briefings to the database. Format: YYYY-MM-DD.",
        ),
    ] = None,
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
        str,
        typer.Option(
            "--date",
            help="Date of the briefing to query. Format: YYYY-MM-DD.",
        ),
    ] = pendulum.today(tz="America/New_York").format("YYYY-MM-DD"),
    status: Annotated[
        FetchStatus,
        typer.Option(
            "--status",
            help="Status of the briefing to query.",
        ),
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
def update_and_process(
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
            "--until",
            help="End date for downloading and analysing. Format: YYYY-MM-DD.",
        ),
    ] = None,
    model: Annotated[
        str,
        typer.Option(
            help="Model to use for analysis.",
        ),
    ] = "qwen3.5:4b",
    temperature: Annotated[
        float,
        typer.Option(
            help="Temperature for the model.",
        ),
    ] = 0.0,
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
    """
    logger.info(f"Running full process from {since} to {until}")
    logger.info("Downloading briefings from the web...")
    until = until or since
    update(since=since, until=until, overwrite=overwrite)

    logger.info("Loading data to the database...")
    load(since=since, until=until, overwrite=overwrite)

    if sdg:
        logger.info("Extracting SDG mentions from sections...")
        conn = get_db_connection()
        extract_sdg_mentions_from_sections(
            conn=conn, start_date=since, end_date=until, model=model, overwrite=overwrite
        )

    if country_mentions:
        logger.info("Processing country mentions...")
        conn = get_db_connection()
        process_country_mentions(
            conn=conn, start_date=since, end_date=until, model=model, overwrite=overwrite
        )

    if issues:
        logger.info("Mapping issues to sections...")
        config = GenerationConfig()
        conn = get_db_connection()
        map_issue_to_sections(
            conn=conn,
            start_date=since,
            end_date=until,
            model=model,
            config=config,
            overwrite=overwrite,
            use_mlflow=False,
        )

    if sentiment_analysis:
        with get_db_connection(BRIEFINGS_DB_PATH) as conn:
            briefings = get_briefings_between_dates(conn, since, until)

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
            start_date=since,
            end_date=until,
            model_name=model,
            temperature=temperature,
            overwrite=overwrite,
            use_mlflow=False,
        )
        logger.info(summary)


@app.command()
def stats(
    db_path: Annotated[
        str,
        typer.Option(
            "--db-path",
            help="Path to the database file.",
        ),
    ] = str(BRIEFINGS_DB_PATH),
):
    """Show database statistics.

    Display statistics about the database contents
    """
    show_stats(conn=get_db_connection(db_path=db_path))


if __name__ == "__main__":
    app()
