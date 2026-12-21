from unittest.mock import Mock

import pandas as pd
import pytest

from un_llm_analysis.analysis import sentiment
from un_llm_analysis.analysis.sentiment import (
    calculate_category_frequency,
    get_existing_sentiment_analysis,
    run_sentiment_analysis,
)


def test_get_existing_sentiment_analysis(conn, monkeypatch):
    """Test the existing sentiment analysis function."""

    sample_results = pd.DataFrame(
        [
            {
                "analysis_id": 1,
                "model_name": "llama3.2:latest",
                "briefing_date": "2026-11-01",
                "section_id": 101,
                "status": "success",
            },
            {
                "analysis_id": 1,
                "model_name": "llama3.2:latest",
                "briefing_date": "2026-11-02",
                "section_id": 102,
                "status": "success",
            },
        ]
    )

    monkeypatch.setattr(
        sentiment,
        "get_sentiment_results_between_dates",
        Mock(return_value=sample_results),
    )

    result = get_existing_sentiment_analysis(
        conn=conn,
        start_date="2026-11-01",
        end_date="2026-11-02",
        model_name="llama3.2:latest",
    )

    assert not result.empty
    assert result.iloc[0]["analysis_id"] == 1
    assert result.iloc[0]["model_name"] == "llama3.2:latest"
    assert result.iloc[0]["min_date"] == "2026-11-01"
    assert result.iloc[0]["max_date"] == "2026-11-02"
    assert result.iloc[0]["total_sections"] == 2


def test_run_sentiment_analysis(monkeypatch, conn):
    """Test the main sentiment analysis workflow."""

    # Mock MLflow tracking
    mlflow_run = Mock()
    mlflow_run.__enter__ = Mock(return_value=mlflow_run)
    mlflow_run.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(
        sentiment.mlflow,
        "set_experiment",
        Mock(),
    )
    monkeypatch.setattr(
        sentiment.mlflow,
        "start_run",
        lambda **kwargs: mlflow_run,
    )
    monkeypatch.setattr(
        sentiment,
        "_check_ollama_model_exists",
        lambda model: True,
    )
    monkeypatch.setattr(
        sentiment,
        "run_model_prompt",
        lambda **kwargs: {
            "response": ('{"sentiment": "Neutral", "tone": "Neutral/Informational"}')
        },
    )
    monkeypatch.setattr(
        sentiment,
        "get_existing_sentiment_analysis",
        lambda *args, **kwargs: pd.DataFrame(),
    )
    monkeypatch.setattr(
        sentiment,
        "get_db_connection",
        lambda db_path=None: conn,
    )
    monkeypatch.setattr(sentiment.mlflow, "log_params", Mock())
    monkeypatch.setattr(sentiment.mlflow, "log_text", Mock())
    monkeypatch.setattr(sentiment.mlflow, "log_metrics", Mock())

    # Sample briefing section
    section_data = pd.DataFrame(
        [
            {
                "briefing_id": 10,
                "section_id": 101,
                "briefing_date": "2026-11-01",
                "section_text": "The United Nations discussed climate change.",
            }
        ]
    )

    # Execute the function
    result = run_sentiment_analysis(
        section_data=section_data,
        start_date="2026-11-01",
        end_date="2026-11-01",
    )

    # Verify the result
    assert result["status"] == "completed"
    assert result["analysis_id"] > 0
    assert result["successful_sections"] == 1
    assert result["failed_sections"] == 0


@pytest.mark.parametrize(
    "plot_by",
    ["day", "week", "month", "year"],
)
def test_calculate_category_frequency(plot_by):
    """Test the calculate_category_frequency function."""

    # Sample data
    sample_data = pd.DataFrame(
        [
            {"briefing_date": "2026-11-01", "sentiment": "Positive"},
            {"briefing_date": "2026-11-01", "sentiment": "Negative"},
            {"briefing_date": "2026-11-02", "sentiment": "Neutral"},
            {"briefing_date": "2026-11-02", "sentiment": "Positive"},
        ]
    )

    # Call the function
    result = sentiment.calculate_category_frequency(
        df=sample_data,
        plot_by=plot_by,
        analysis_type="sentiment",
    )

    # Verify the result
    assert not result.empty
    assert set(result.columns) == {"period", "sentiment", "frequency"}
    assert result["frequency"].sum() == 4
