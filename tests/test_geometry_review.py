from datetime import datetime

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon

from src.validation.geometry_review import review_geometry_repairs


def make_preview(
    repair_status="SUCCESS",
    measurement_status="SUCCESS",
    geometry=None,
    source_ids=None,
):
    if geometry is None:
        geometry = Polygon([
            (0, 0),
            (2, 0),
            (2, 2),
            (0, 2),
            (0, 0),
        ])

    if source_ids is None:
        source_ids = [101, 102]

    return gpd.GeoDataFrame(
        {
            "source_id": source_ids,
            "repair_status": [repair_status] * len(source_ids),
            "measurement_status": [measurement_status] * len(source_ids),
            "classification": ["SAFE_CANDIDATE"] * len(source_ids),
            "repaired_valid": [True] * len(source_ids),
        },
        geometry=[geometry] * len(source_ids),
        crs="EPSG:4326",
    )


def test_successful_repair_can_be_approved():
    preview = make_preview()

    result = review_geometry_repairs(
        preview,
        [{"source_id": 101, "decision": "APPROVED"}],
        reviewer="Sam",
    )

    approved = result[result["source_id"] == 101].iloc[0]

    assert approved["review_status"] == "APPROVED"
    assert approved["reviewer"] == "Sam"
    assert approved["reviewed_at"] is not None


def test_repair_can_be_rejected():
    preview = make_preview()

    result = review_geometry_repairs(
        preview,
        [{"source_id": 101, "decision": "REJECTED"}],
        reviewer="Sam",
    )

    assert result.iloc[0]["review_status"] == "REJECTED"


def test_repair_can_be_deferred():
    preview = make_preview()

    result = review_geometry_repairs(
        preview,
        [{
            "source_id": 101,
            "decision": "DEFERRED",
            "comment": "Requires further inspection",
        }],
        reviewer="Sam",
    )

    deferred = result.iloc[0]

    assert deferred["review_status"] == "DEFERRED"
    assert deferred["review_comment"] == "Requires further inspection"


def test_unreviewed_features_remain_pending():
    preview = make_preview()

    result = review_geometry_repairs(
        preview,
        [{"source_id": 101, "decision": "APPROVED"}],
        reviewer="Sam",
    )

    assert result.iloc[0]["review_status"] == "APPROVED"
    assert result.iloc[1]["review_status"] == "PENDING"
    assert pd.isna(result.iloc[1]["reviewer"])


def test_failed_measurement_cannot_be_approved():
    preview = make_preview(
        measurement_status="FAILED",
    )

    with pytest.raises(ValueError, match="failed measurement"):
        review_geometry_repairs(
            preview,
            [{"source_id": 101, "decision": "APPROVED"}],
            reviewer="Sam",
        )


def test_failed_repair_cannot_be_approved():
    preview = make_preview(
        repair_status="FAILED",
    )

    with pytest.raises(ValueError, match="failed repair"):
        review_geometry_repairs(
            preview,
            [{"source_id": 101, "decision": "APPROVED"}],
            reviewer="Sam",
        )


def test_invalid_geometry_cannot_be_approved():
    invalid_geometry = Polygon([
        (0, 0),
        (2, 2),
        (2, 0),
        (0, 2),
        (0, 0),
    ])

    preview = make_preview(geometry=invalid_geometry)

    with pytest.raises(ValueError, match="invalid geometry"):
        review_geometry_repairs(
            preview,
            [{"source_id": 101, "decision": "APPROVED"}],
            reviewer="Sam",
        )


def test_duplicate_source_ids_are_rejected():
    preview = make_preview(source_ids=[101, 101])

    with pytest.raises(ValueError, match="Source IDs must be unique"):
        review_geometry_repairs(
            preview,
            [],
            reviewer="Sam",
        )


def test_duplicate_decisions_are_rejected():
    preview = make_preview()

    decisions = [
        {"source_id": 101, "decision": "APPROVED"},
        {"source_id": 101, "decision": "REJECTED"},
    ]

    with pytest.raises(ValueError, match="Duplicate review decision"):
        review_geometry_repairs(
            preview,
            decisions,
            reviewer="Sam",
        )


def test_unknown_source_id_is_rejected():
    preview = make_preview()

    with pytest.raises(ValueError, match="unknown source IDs"):
        review_geometry_repairs(
            preview,
            [{"source_id": 999, "decision": "APPROVED"}],
            reviewer="Sam",
        )


def test_invalid_decision_is_rejected():
    preview = make_preview()

    with pytest.raises(ValueError, match="Unsupported review decision"):
        review_geometry_repairs(
            preview,
            [{"source_id": 101, "decision": "MAYBE"}],
            reviewer="Sam",
        )


def test_empty_reviewer_is_rejected():
    preview = make_preview()

    with pytest.raises(ValueError, match="reviewer"):
        review_geometry_repairs(
            preview,
            [],
            reviewer=" ",
        )


def test_review_does_not_modify_original_preview():
    preview = make_preview()

    original_columns = list(preview.columns)
    original_statuses = preview["repair_status"].tolist()

    result = review_geometry_repairs(
        preview,
        [{"source_id": 101, "decision": "APPROVED"}],
        reviewer="Sam",
    )

    assert "review_status" not in preview.columns
    assert list(preview.columns) == original_columns
    assert preview["repair_status"].tolist() == original_statuses
    assert "review_status" in result.columns


def test_review_timestamp_is_valid_iso_format():
    preview = make_preview()

    result = review_geometry_repairs(
        preview,
        [{"source_id": 101, "decision": "APPROVED"}],
        reviewer="Sam",
    )

    timestamp = result.iloc[0]["reviewed_at"]
    parsed = datetime.fromisoformat(timestamp)

    assert parsed.tzinfo is not None
    assert parsed.utcoffset().total_seconds() == 0


def test_review_comment_is_preserved():
    preview = make_preview()

    result = review_geometry_repairs(
        preview,
        [{
            "source_id": 101,
            "decision": "APPROVED",
            "comment": "Checked against source imagery",
        }],
        reviewer="Sam",
    )

    assert (
        result.iloc[0]["review_comment"]
        == "Checked against source imagery"
    )



def test_review_required_geometry_cannot_be_approved():
    preview = make_preview()
    preview["classification"] = "REVIEW_REQUIRED"

    with pytest.raises(ValueError, match="requiring review"):
        review_geometry_repairs(
            preview,
            [{"source_id": 101, "decision": "APPROVED"}],
            reviewer="Sam",
        )
