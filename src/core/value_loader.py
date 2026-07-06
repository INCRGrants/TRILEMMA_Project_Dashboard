from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.core.scoring import prepare_indicator_values
from src.core.value_schema import (
    read_indicator_values_template_or_file,
    validate_indicator_values_not_empty,
    write_indicator_values_template,
)


def load_indicator_values_csv(path: str | Path) -> pd.DataFrame:
    """
    Loads standardized indicator values from CSV.

    Required structure:
    country | year | indicator_id | value | unit | source | quality_status

    Optional columns may also be present:
    retrieval_date | source_url | notes
    """
    values_df = read_indicator_values_template_or_file(path)

    validate_indicator_values_not_empty(values_df)

    prepared_df = prepare_indicator_values(values_df)

    return prepared_df


def create_indicator_values_template_csv(
    output_path: str | Path,
    include_optional_columns: bool = True,
) -> Path:
    """
    Creates an empty indicator_values CSV template.

    This does not create demo data.
    """
    return write_indicator_values_template(
        output_path=output_path,
        include_optional_columns=include_optional_columns,
    )