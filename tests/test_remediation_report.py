import json

import geopandas as gpd
import pandas as pd
import pytest

from shapely.geometry import Point

from src.reporting.remediation_report import (
    generate_remediation_report,
)


def create_preview():
    return gpd.GeoDataFrame(
        {
            "source_index": [0, 1],
            "source_id": ["101", "102"],
            "original_type": ["MultiPolygon", "MultiPolygon"],
            "repaired_type": ["GeometryCollection", "MultiPolygon"],
            "repair_status": ["SUCCESS", "SUCCESS"],
            "measurement_status": ["SUCCESS", "SUCCESS"],
            "repaired_valid": [True, True],
            "area_change_percent": [0.01, 0.02],
            "polygon_component_count": [1, 1],
            "line_remnant_count": [8, 0],
            "line_remnant_length_m": [273.49, 0.0],
            "point_remnant_count": [0, 0],
            "classification": ["REVIEW_REQUIRED", "SAFE_CANDIDATE"],
        },
        geometry=[Point(0, 0), Point(1, 1)],
        crs="EPSG:4326",
    )


def test_report_creation_and_structure(tmp_path):
    path = generate_remediation_report(
        create_preview(),
        source_dataset="lagos_osm.gpkg",
        measurement_crs="EPSG:32631",
        output_directory=tmp_path,
    )

    report = json.loads(open(path, encoding="utf-8").read())

    assert report["report_type"] == "geometry_remediation"
    assert report["source_dataset"] == "lagos_osm.gpkg"
    assert report["measurement_crs"] == "EPSG:32631"
    assert report["total_features_assessed"] == 2


def test_repair_summary(tmp_path):
    path = generate_remediation_report(
        create_preview(), output_directory=tmp_path
    )
    report = json.loads(open(path, encoding="utf-8").read())

    assert report["repair_summary"] == {
        "successful": 2,
        "failed": 0,
        "safe_candidates": 1,
        "review_required": 1,
    }


def test_remnant_summary(tmp_path):
    path = generate_remediation_report(
        create_preview(), output_directory=tmp_path
    )
    report = json.loads(open(path, encoding="utf-8").read())

    assert report["remnant_summary"]["line_remnants"] == 8
    assert report["remnant_summary"]["line_remnant_length_m"] == 273.49


def test_pending_review_defaults(tmp_path):
    path = generate_remediation_report(
        create_preview(), output_directory=tmp_path
    )
    report = json.loads(open(path, encoding="utf-8").read())

    assert report["review_summary"]["pending"] == 2
    assert report["review_summary"]["approved"] == 0


def test_human_review_decisions_are_reported(tmp_path):
    reviewed = create_preview().copy()
    reviewed["review_status"] = ["APPROVED", "REJECTED"]
    reviewed["reviewer"] = ["Analyst", "Analyst"]
    reviewed["reviewed_at"] = ["2026-12-30T10:00:00", "2026-12-30T10:00:00"]
    reviewed["review_comment"] = ["Accepted", "Not suitable"]

    path = generate_remediation_report(
        create_preview(),
        reviewed=reviewed,
        output_directory=tmp_path,
    )

    report = json.loads(open(path, encoding="utf-8").read())

    assert report["review_summary"]["approved"] == 1
    assert report["review_summary"]["rejected"] == 1
    assert report["review_summary"]["pending"] == 0


def test_empty_preview_is_supported(tmp_path):
    preview = create_preview().iloc[0:0].copy()

    path = generate_remediation_report(
        preview, output_directory=tmp_path
    )

    report = json.loads(open(path, encoding="utf-8").read())
    assert report["total_features_assessed"] == 0


def test_missing_required_columns_are_rejected(tmp_path):
    preview = create_preview().drop(columns=["classification"])

    with pytest.raises(ValueError, match="missing required columns"):
        generate_remediation_report(preview, output_directory=tmp_path)


def test_original_preview_is_not_modified(tmp_path):
    preview = create_preview()
    original = preview.copy(deep=True)

    generate_remediation_report(
        preview, output_directory=tmp_path
    )

    pd.testing.assert_frame_equal(preview, original)


def test_invalid_reviewed_data_is_rejected(tmp_path):
    reviewed = create_preview()
    reviewed["review_status"] = ["APPROVED", "PENDING"]

    with pytest.raises(ValueError, match="missing required columns"):
        generate_remediation_report(
            create_preview(),
            reviewed=reviewed,
            output_directory=tmp_path,
        )

def test_duplicate_preview_source_ids_are_rejected(tmp_path):
    preview = create_preview()
    preview.loc[1, "source_id"] = "101"

    with pytest.raises(ValueError, match="duplicate source IDs"):
        generate_remediation_report(
            preview, output_directory=tmp_path
        )


def test_missing_preview_source_ids_are_rejected(tmp_path):
    preview = create_preview()
    preview.loc[0, "source_id"] = None

    with pytest.raises(ValueError, match="missing source IDs"):
        generate_remediation_report(
            preview, output_directory=tmp_path
        )


def test_mismatched_review_source_ids_are_rejected(tmp_path):
    preview = create_preview()
    reviewed = preview.copy()

    reviewed["source_id"] = ["101", "999"]
    reviewed["review_status"] = ["PENDING", "APPROVED"]
    reviewed["reviewer"] = ["Analyst", "Analyst"]
    reviewed["reviewed_at"] = [None, None]
    reviewed["review_comment"] = [None, None]

    with pytest.raises(ValueError, match="exactly match"):
        generate_remediation_report(
            preview,
            reviewed=reviewed,
            output_directory=tmp_path,
        )


def test_invalid_review_status_is_rejected(tmp_path):
    preview = create_preview()
    reviewed = preview.copy()

    reviewed["review_status"] = ["APPROVED", "INVALID"]
    reviewed["reviewer"] = ["Analyst", "Analyst"]
    reviewed["reviewed_at"] = [None, None]
    reviewed["review_comment"] = [None, None]

    with pytest.raises(ValueError, match="invalid review statuses"):
        generate_remediation_report(
            preview,
            reviewed=reviewed,
            output_directory=tmp_path,
        )
