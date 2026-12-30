import json
from collections import Counter
from pathlib import Path

import pandas as pd


VALID_REVIEW_STATUSES = {
    "APPROVED",
    "REJECTED",
    "DEFERRED",
    "PENDING",
}


def _clean_value(value):
    """Convert scalar pandas and NumPy values into JSON-safe values."""
    if value is None:
        return None

    if hasattr(value, "item") and callable(value.item):
        value = value.item()

    if pd.api.types.is_scalar(value) and pd.isna(value):
        return None

    return value


def generate_remediation_report(
    preview,
    reviewed=None,
    source_dataset="unknown",
    measurement_crs=None,
    area_tolerance_percent=1.0,
    output_directory="data/output",
):
    """Generate an independent geometry remediation report."""

    required_columns = {
        "source_index",
        "source_id",
        "original_type",
        "repaired_type",
        "repair_status",
        "measurement_status",
        "repaired_valid",
        "area_change_percent",
        "polygon_component_count",
        "line_remnant_count",
        "line_remnant_length_m",
        "point_remnant_count",
        "classification",
    }

    if not isinstance(preview, pd.DataFrame):
        raise TypeError("preview must be a pandas DataFrame")

    missing = required_columns.difference(preview.columns)
    if missing:
        raise ValueError(
            f"Preview is missing required columns: {sorted(missing)}"
        )

    if preview["source_id"].isna().any():
        raise ValueError("Preview contains missing source IDs")

    if preview["source_id"].duplicated().any():
        raise ValueError("Preview contains duplicate source IDs")

    if not isinstance(area_tolerance_percent, (int, float)):
        raise TypeError("area_tolerance_percent must be numeric")

    if (
        isinstance(area_tolerance_percent, bool)
        or not pd.notna(area_tolerance_percent)
        or area_tolerance_percent < 0
    ):
        raise ValueError("area_tolerance_percent must be non-negative")

    if reviewed is not None:
        if not isinstance(reviewed, pd.DataFrame):
            raise TypeError("reviewed must be a pandas DataFrame")

        review_columns = {
            "source_id",
            "review_status",
            "reviewer",
            "reviewed_at",
            "review_comment",
        }

        missing_review = review_columns.difference(reviewed.columns)

        if missing_review:
            raise ValueError(
                f"Reviewed data is missing required columns: "
                f"{sorted(missing_review)}"
            )

        if reviewed["source_id"].isna().any():
            raise ValueError("Reviewed data contains missing source IDs")

        if reviewed["source_id"].duplicated().any():
            raise ValueError("Reviewed data contains duplicate source IDs")

        preview_ids = set(preview["source_id"])
        reviewed_ids = set(reviewed["source_id"])

        if preview_ids != reviewed_ids:
            raise ValueError(
                "Reviewed source IDs must exactly match preview source IDs"
            )

        if not reviewed["review_status"].isin(
            VALID_REVIEW_STATUSES
        ).all():
            raise ValueError("Reviewed data contains invalid review statuses")

        records = preview.merge(
            reviewed[
                [
                    "source_id",
                    "review_status",
                    "reviewer",
                    "reviewed_at",
                    "review_comment",
                ]
            ],
            on="source_id",
            how="left",
            validate="one_to_one",
        )
    else:
        records = preview.copy()
        records["review_status"] = "PENDING"
        records["reviewer"] = None
        records["reviewed_at"] = None
        records["review_comment"] = None

    repair_counts = Counter(preview["repair_status"].fillna("UNKNOWN"))
    classification_counts = Counter(
        preview["classification"].fillna("UNKNOWN")
    )
    review_counts = Counter(records["review_status"])

    feature_columns = list(required_columns) + [
        "review_status",
        "reviewer",
        "reviewed_at",
        "review_comment",
    ]

    features = [
        {
            column: _clean_value(row[column])
            for column in feature_columns
        }
        for _, row in records.iterrows()
    ]

    report = {
        "report_type": "geometry_remediation",
        "source_dataset": str(source_dataset),
        "source_crs": (
            str(preview.crs)
            if getattr(preview, "crs", None) is not None
            else None
        ),
        "measurement_crs": (
            str(measurement_crs)
            if measurement_crs is not None
            else None
        ),
        "area_tolerance_percent": float(area_tolerance_percent),
        "total_features_assessed": len(preview),
        "repair_summary": {
            "successful": repair_counts["SUCCESS"],
            "failed": repair_counts["FAILED"],
            "safe_candidates": classification_counts["SAFE_CANDIDATE"],
            "review_required": classification_counts["REVIEW_REQUIRED"],
        },
        "remnant_summary": {
            "polygon_components": int(
                preview["polygon_component_count"].fillna(0).sum()
            ),
            "line_remnants": int(
                preview["line_remnant_count"].fillna(0).sum()
            ),
            "line_remnant_length_m": float(
                preview["line_remnant_length_m"].fillna(0).sum()
            ),
            "point_remnants": int(
                preview["point_remnant_count"].fillna(0).sum()
            ),
        },
        "review_summary": {
            "approved": review_counts["APPROVED"],
            "rejected": review_counts["REJECTED"],
            "deferred": review_counts["DEFERRED"],
            "pending": review_counts["PENDING"],
        },
        "features": features,
    }

    output_path = Path(output_directory)
    output_path.mkdir(parents=True, exist_ok=True)

    report_path = output_path / "remediation_report.json"
    temporary_path = output_path / "remediation_report.tmp"

    try:
        temporary_path.write_text(
            json.dumps(
                report,
                indent=4,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )
        temporary_path.replace(report_path)
    finally:
        temporary_path.unlink(missing_ok=True)

    return str(report_path)
