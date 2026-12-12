# About the project

UN LLM Analysis is a CorrelAid mentoring project that explores data analysis and
natural language processing techniques using United Nations noon briefing data.

The project was developed collaboratively through the CorrelAid mentoring
programme. It includes tools for scraping, extracting, storing, and analysing
UN noon briefing data.

# Requirements:

- [Python 3.12](https://www.python.org/downloads/release/python-31213/)
- [`uv`](https://docs.astral.sh/uv/#installation)

# Set up the project

```bash
# Clone the repository and install dependencies
git clone https://github.com/darenasc/UN-LLM-Analysis.git
cd UN-LLM-Analysis

# Create the virtual environment and install dependencies
uv sync
```

# Usage

```bash
# Activate virtual environment to run the commands below
# On Unix/macOS:
source .venv/bin/activate

# On Windows:
.venv\Scripts\activate

# Deactivate virtual environment
deactivate
```

## CLI `briefings`

The following commands can be used from the terminal.

```
briefings [OPTIONS] COMMAND [ARGS]...

  update              Download briefings for a given date or range of dates
  check               Check existence of stored briefing data for a given date.
  init-db             Initialize the database from schema.
  load                Load briefings from JSON files into database.
  query               Query briefings from the database.
  update-and-process  Download and process the briefings.
  stats               Show database statistics.
```

## CLI scraper update

Download UN noon briefings and save them as JSON.

```bash
# usage: briefings update [-h] [--overwrite] (DATE [DATE] | --since DATE)

# Update briefing for a single date
briefings update 2026-08-12

# Update briefings for a date range
briefings update 2026-08-01 2026-08-12

# Update briefings since a given date:
briefings update --since 2026-08-01
```

## CLI scraper check

Check if a briefing for a given date has already been downloaded and stored as JSON.

```bash
# usage: briefings check [-h] DATE

briefings check 2026-08-12
```

Scraped raw data location:
  `data/raw/briefings/YYYY/YYYY-MM/YYYY-MM-DD.json`

## CLI database

Command line interface to initialise, load and query the database.

```bash
briefings init-db
briefings load 2026-08-12 2026-08-12
briefings load --since 2026-08-12 --dry-run
briefings query --date 2026-08-12
briefings query --status available
briefings stats
```

## CLI download and process

```bash
# Download and process the briefings between the dates `since` and `until`
briefings update-and-process --since 2026-08-12 --until 2026-08-17 --model qwen3.5:4b --sdg --issues --sentiment-analysis --country-mentions
```

## `extractor` module

Extract structured content from a scraped briefing JSON file.

```py
from pathlib import Path

from un_llm_analysis.config import RAW_DATA_DIR
from un_llm_analysis.extractor import extract_briefing

briefing = extract_briefing(RAW_DATA_DIR / "briefings" / "2026" / "2026-08" / "2026-08-12.json")
```

The extracted result includes speaker information, sections, and full text when available.

## `streamlit app`

This project adds a streamlit app to visualise some of the data and analysis.
Run the following command from the terminal to launch it.

```bash
# Start a streamlit app

streamlit run app/Dashboard.py
```

The app will be running locally in http://localhost:8501

# Project resources

The project includes tools and documentation for collecting and analyzing UN noon briefing data.
