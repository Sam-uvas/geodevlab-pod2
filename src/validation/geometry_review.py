from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone

import geopandas as gpd
import shapely


VALID_DECISIONS = {
    "APPROVED",
    "REJECTED",
    "DEFERRED",
}


def review_geometry_repairs(
    preview: gpd.GeoDataFrame,
    decisions: Iterable[Mapping],
    reviewer: str,
    source_id_field: str = "source_id",
) -> gpd.GeoDataFrame:
    """
    Apply analyst decisions to a geometry repair preview.

    The original preview is never modified.

    Each decision must contain:
        source_id: Original feature identifier.
        decision: APPROVED, REJECTED or DEFERRED.
        comment: Optional reviewer comment.

    Approval is permitted only when repair and measurement succeeded
    and the proposed geometry is valid.
    """

    if not isinstance(preview, gpd.GeoDataFrame):
        raise TypeError("preview must be a GeoDataFrame")

    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("reviewer must be a non-empty string")

    required_columns = {
        source_id_field,
        "repair_status",
        "measurement_status",
        "classification",
        "repaired_valid",
    }

    missing_columns = required_columns.difference(preview.columns)

    if missing_columns:
        raise ValueError(
            f"Preview is missing required columns: {sorted(missing_columns)}"
        )

    if preview[source_id_field].isna().any():
        raise ValueError("Every preview feature must have a source ID")

    if preview[source_id_field].duplicated().any():
        raise ValueError("Source IDs must be unique in the review preview")

    decision_map = {}

    for item in decisions:
        if not isinstance(item, Mapping):
            raise TypeError("Each decision must be a mapping")

        if "source_id" not in item or "decision" not in item:
            raise ValueError(
                "Each decision requires source_id and decision"
            )

        source_id = item["source_id"]
        decision = item["decision"]

        if source_id is None:
            raise ValueError("Decision source_id cannot be empty")

        if not isinstance(decision, str):
            raise TypeError("Decision must be a string")

        decision = decision.strip().upper()

        if decision not in VALID_DECISIONS:
            raise ValueError(f"Unsupported review decision: {decision}")

        if source_id in decision_map:
            raise ValueError(
                f"Duplicate review decision for source ID: {source_id}"
            )

        comment = item.get("comment", "")

        if not isinstance(comment, str):
            raise TypeError("Review comment must be a string")

        decision_map[source_id] = {
            "decision": decision,
            "comment": comment.strip(),
        }

    known_ids = set(preview[source_id_field])

    unknown_ids = set(decision_map).difference(known_ids)

    if unknown_ids:
        raise ValueError(
            f"Review decisions contain unknown source IDs: "
            f"{sorted(unknown_ids, key=str)}"
        )

    result = preview.copy(deep=True)

    timestamp = datetime.now(timezone.utc).isoformat()

    review_statuses = []
    reviewers = []
    timestamps = []
    comments = []

    for _, row in result.iterrows():
        source_id = row[source_id_field]
        review = decision_map.get(source_id)

        if review is None:
            status = "PENDING"
            comment = None
            reviewed_by = None
            reviewed_at = None

        else:
            status = review["decision"]
            comment = review["comment"]
            reviewed_by = reviewer.strip()
            reviewed_at = timestamp

            if status == "APPROVED":
                if row["repair_status"] != "SUCCESS":
                    raise ValueError(
                        f"Cannot approve failed repair: {source_id}"
                    )

                if row["measurement_status"] != "SUCCESS":
                    raise ValueError(
                        f"Cannot approve failed measurement: {source_id}"
                    )

                if row["classification"] != "SAFE_CANDIDATE":
                    raise ValueError(
                        f"Cannot approve geometry requiring review: {source_id}"
                    )

                if not bool(row["repaired_valid"]):
                    raise ValueError(
                        f"Cannot approve geometry not marked valid: {source_id}"
                    )

                if row.geometry is None or row.geometry.is_empty:
                    raise ValueError(
                        f"Cannot approve empty geometry: {source_id}"
                    )

                if not shapely.is_valid(row.geometry):
                    raise ValueError(
                        f"Cannot approve invalid geometry: {source_id}"
                    )

        review_statuses.append(status)
        reviewers.append(reviewed_by)
        timestamps.append(reviewed_at)
        comments.append(comment)

    result["review_status"] = review_statuses
    result["reviewer"] = reviewers
    result["reviewed_at"] = timestamps
    result["review_comment"] = comments

    return result
