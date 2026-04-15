"""
AI Orchestrator – Deterministic CSV Profiler.

Profiles a CSV file WITHOUT using an LLM. Extracts:
  - Column types (int / float / string / date)
  - Null counts and percentages
  - Sample values
  - Key column detection (retailer, upc, sku patterns)
  - Filter column detection (low-cardinality categoricals)
  - Metric column detection (numeric columns)

This removes ambiguity before any LLM agent touches the data.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd

from app.schemas.ingestion import (
    ColumnProfile,
    DataProfile,
    InferredDtype,
)

logger = logging.getLogger(__name__)

# Patterns that suggest a column is an identifier / join key
_KEY_PATTERNS: list[re.Pattern] = [
    re.compile(r"^(upc|sku|id|code|key)$", re.IGNORECASE),
    re.compile(r"_(id|code|key|upc|sku)$", re.IGNORECASE),
]

# Patterns that suggest a column is a categorical filter
_FILTER_PATTERNS: list[re.Pattern] = [
    re.compile(
        r"^(retailer|category|brand|division|channel|region|segment|"
        r"sub_category|sub_segment|manufacturer|outlet_type|ppg)$",
        re.IGNORECASE,
    ),
]

# Max unique values for a column to be considered a categorical filter
_MAX_FILTER_CARDINALITY: int = 50


def profile_csv(file_path: str | Path) -> DataProfile:
    """Profile a CSV file and return a structured DataProfile.

    Parameters
    ----------
    file_path : str | Path
        Absolute or relative path to the CSV file.

    Returns
    -------
    DataProfile
        Structured profile with per-column analysis.

    Raises
    ------
    FileNotFoundError
        If the CSV file does not exist.
    ValueError
        If the CSV is empty or cannot be parsed.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    logger.info("Profiling CSV: %s", path.name)

    df = pd.read_csv(path, low_memory=False)
    if df.empty:
        raise ValueError(f"CSV file '{path.name}' is empty (0 rows).")

    columns: list[ColumnProfile] = []
    key_cols: list[str] = []
    filter_cols: list[str] = []
    metric_cols: list[str] = []

    for original_col in df.columns:
        col = _normalize_column_name(original_col)
        series = df[original_col]

        # --- Type inference ---
        dtype = _infer_dtype(series)

        # --- Null analysis ---
        null_count = int(series.isna().sum())
        null_pct = round(null_count / len(df) * 100, 2) if len(df) > 0 else 0.0

        # --- Unique values ---
        non_null = series.dropna()
        unique_count = int(non_null.nunique())

        # --- Sample values ---
        samples = non_null.head(5).astype(str).tolist()

        # --- Min / Max (numeric and date) ---
        min_val, max_val = _get_min_max(series, dtype)

        # --- Key detection ---
        is_key = _is_potential_key(col, unique_count, len(df))

        # --- Filter detection ---
        is_filter = _is_potential_filter(col, unique_count)

        # --- Domain values (for low-cardinality categoricals) ---
        domain = None
        if is_filter and unique_count <= _MAX_FILTER_CARDINALITY:
            domain = sorted(non_null.astype(str).unique().tolist())

        profile = ColumnProfile(
            name=col,
            original_name=original_col,
            inferred_dtype=dtype,
            null_count=null_count,
            null_pct=null_pct,
            unique_count=unique_count,
            sample_values=samples,
            min_value=min_val,
            max_value=max_val,
            is_potential_key=is_key,
            is_potential_filter=is_filter,
            domain_values=domain,
        )
        columns.append(profile)

        if is_key:
            key_cols.append(col)
        if is_filter:
            filter_cols.append(col)
        if dtype in (InferredDtype.FLOAT, InferredDtype.INTEGER) and not is_key:
            metric_cols.append(col)

    result = DataProfile(
        filename=path.name,
        row_count=len(df),
        column_count=len(df.columns),
        columns=columns,
        detected_key_columns=key_cols,
        detected_filter_columns=filter_cols,
        detected_metric_columns=metric_cols,
    )

    logger.info(
        "Profile complete: %d rows, %d cols, %d keys, %d filters, %d metrics.",
        result.row_count,
        result.column_count,
        len(key_cols),
        len(filter_cols),
        len(metric_cols),
    )
    return result


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _normalize_column_name(name: str) -> str:
    """Normalize a column name to lowercase snake_case."""
    s = name.strip()
    s = re.sub(r"[^\w\s]", "", s)       # remove special chars
    s = re.sub(r"\s+", "_", s)          # spaces to underscores
    s = re.sub(r"_+", "_", s)           # collapse multiple underscores
    return s.lower().strip("_")


def _infer_dtype(series: pd.Series) -> InferredDtype:
    """Infer the semantic data type of a pandas Series."""
    non_null = series.dropna()
    if non_null.empty:
        return InferredDtype.UNKNOWN

    # Check if already numeric
    if pd.api.types.is_integer_dtype(series):
        return InferredDtype.INTEGER
    if pd.api.types.is_float_dtype(series):
        return InferredDtype.FLOAT

    # Try numeric conversion
    numeric = pd.to_numeric(non_null, errors="coerce")
    if numeric.notna().sum() / len(non_null) > 0.8:
        # Check if all non-null values are whole numbers
        valid = numeric.dropna()
        if len(valid) > 0 and (valid == valid.astype(int)).all():
            return InferredDtype.INTEGER
        return InferredDtype.FLOAT

    # Try date conversion
    try:
        dates = pd.to_datetime(non_null.head(100), errors="coerce", infer_datetime_format=True)
        if dates.notna().sum() / min(len(non_null), 100) > 0.8:
            return InferredDtype.DATE
    except Exception:
        pass

    # Check boolean
    bool_values = {"true", "false", "yes", "no", "0", "1", "t", "f", "y", "n"}
    if non_null.astype(str).str.lower().isin(bool_values).sum() / len(non_null) > 0.9:
        return InferredDtype.BOOLEAN

    return InferredDtype.STRING


def _get_min_max(
    series: pd.Series,
    dtype: InferredDtype,
) -> tuple[str | None, str | None]:
    """Return (min, max) as strings for numeric/date columns."""
    if dtype not in (InferredDtype.INTEGER, InferredDtype.FLOAT, InferredDtype.DATE):
        return None, None

    non_null = series.dropna()
    if non_null.empty:
        return None, None

    try:
        if dtype == InferredDtype.DATE:
            dates = pd.to_datetime(non_null, errors="coerce").dropna()
            if dates.empty:
                return None, None
            return str(dates.min()), str(dates.max())
        else:
            numeric = pd.to_numeric(non_null, errors="coerce").dropna()
            if numeric.empty:
                return None, None
            return str(numeric.min()), str(numeric.max())
    except Exception:
        return None, None


def _is_potential_key(col_name: str, unique_count: int, row_count: int) -> bool:
    """Detect if a column is likely a primary/join key."""
    # Name-based detection
    for pattern in _KEY_PATTERNS:
        if pattern.search(col_name):
            return True

    # High uniqueness ratio (> 80%) suggests a key
    if row_count > 0 and unique_count / row_count > 0.8:
        return True

    return False


def _is_potential_filter(col_name: str, unique_count: int) -> bool:
    """Detect if a column is likely a categorical filter."""
    # Name-based detection
    for pattern in _FILTER_PATTERNS:
        if pattern.search(col_name):
            return True

    # Low cardinality suggests a filter/dropdown
    if 2 <= unique_count <= _MAX_FILTER_CARDINALITY:
        return True

    return False
