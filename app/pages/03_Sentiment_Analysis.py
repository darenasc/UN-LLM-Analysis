from logos import CORRELAID_LOGO  # type: ignore
import pandas as pd  # type: ignore
import plotly.express as px  # type: ignore
import streamlit as st

from un_llm_analysis.analysis.sentiment import (
    calculate_category_frequency,
)
from un_llm_analysis.database import (
    get_db_connection,
    get_min_max_dates_with_table,
    get_sentiment_models,
    get_sentiment_results_between_dates,
)

st.logo(
    CORRELAID_LOGO,
    link="https://mentoring.correlaid.org",
    size="large",
)

st.title("Sentiment and tone analysis in Briefings")
st.divider()

conn = get_db_connection()
min_date, max_date = get_min_max_dates_with_table(conn=conn, table="sentiment_analysis")
if min_date == "" and max_date == "":
    st.warning(
        "No Sentiment and tone analysis data. You can populate the sentiment_analysis table using the code in `notebooks/sentiment_analysis/sentiment_analysis_tone.ipynb`."
    )

st.sidebar.caption(
    f"Suggested Sentiment and tone analysis date range between: `{min_date}` and `{max_date}`"
)

start_date = st.sidebar.date_input("Start date", min_date or datetime.now())
end_date = st.sidebar.date_input("End date", max_date or datetime.now())
analysis_type = st.sidebar.selectbox(
    "Select analysis type",
    ["Sentiment", "Tone"],
).lower()
# model selection from the database
models_sentiment = get_sentiment_models(conn=conn)
model_choice = st.sidebar.selectbox(
    "Model",
    models_sentiment,
)
default_level = "day"
level_choice = st.sidebar.pills(
    "level", options=["day", "week", "month", "year"], default=default_level
)


def create_analysis_plot(
    model: str,
    start_date: str,
    end_date: str,
    analysis_type: str = "sentiment",
    level: str = level_choice,
):
    """
    Create a sentiment or tone frequency line chart.
    Args:
        model: Model name used for the analysis.
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.
        analysis_type: Either 'sentiment' or 'tone'.
    Returns:
        Plotly figure, or an empty dictionary if no data exists.
    """

    if analysis_type not in ["sentiment", "tone"]:
        raise ValueError("analysis_type must be sentiment or tone")

    conn = get_db_connection()

    try:
        # Fetch analysis results.
        df = get_sentiment_results_between_dates(
            conn=conn,
            start_date=start_date,
            end_date=end_date,
        )

        if df.empty:
            return None

        # Filter by selected model.
        if "model_name" in df.columns:
            df_copy = df[df["model_name"] == model].copy()

        if df_copy.empty:
            return None

        # Calculate frequency.
        analysis_frequency = calculate_category_frequency(
            df=df_copy,
            level=level,
            analysis_type=analysis_type,
        )

        if analysis_frequency.empty:
            return None

        # Create line chart.
        fig = px.line(
            analysis_frequency,
            x="period",
            y="frequency",
            color=analysis_type,
            markers=True,
            title=(
                f"Frequency of {analysis_type.title()} "
                f"in UN Briefings between "
                f"{start_date} and {end_date}"
            ),
            labels={
                "period": level.capitalize(),
                "frequency": "Frequency",
                analysis_type: analysis_type.title(),
            },
        )

        return fig

    finally:
        conn.close()


fig = create_analysis_plot(
    model=str(model_choice),
    start_date=start_date.strftime("%Y-%m-%d"),
    end_date=end_date.strftime("%Y-%m-%d"),
    analysis_type=analysis_type,
    level=level_choice,
)

if fig is not None:
    st.plotly_chart(
        fig,
        width="stretch",
    )
else:
    st.warning(
        f"No {analysis_type} analysis data between "
        f"{start_date:%Y-%m-%d} and {end_date:%Y-%m-%d}"
    )

# # Reference note: This code is adapted from the SDG Mentions page (app/pages/02_SDG_Mentions.py) to create a similar functionality for sentiment and tone analysis. The structure and logic are inspired by the original code,
# # but it has been modified to suit the specific requirements of sentiment and tone analysis
