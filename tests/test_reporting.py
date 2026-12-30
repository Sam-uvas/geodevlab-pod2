import json

import pytest

from src.reporting.report_generator import generate_reports


def create_pipeline_result():
    return {
        "profile_name": "test_profile",
        "input_directory": "data/input",
        "total_discovered": 1,
        "total_loaded": 1,
        "total_load_failures": 0,
        "total_features": 3,
        "total_issues": 1,
        "overall_status": "WARNING",
        "datasets": {
            "assets.gpkg": {
                "source": "assets.gpkg",
                "total_features": 3,
                "status": "WARNING",
                "total_issues": 1,
                "validation_results": [
                    {
                        "module": "attribute_validation",
                        "status": "WARNING",
                        "total_features": 3,
                        "issues_found": 1,
                        "details": {
                            "attributes": {
                                "null_values": {
                                    "asset_name": {
                                        "count": 1,
                                        "feature_indices": [2],
                                    }
                                }
                            }
                        },
                    }
                ],
                "summary": {
                    "status": "WARNING",
                    "total_features": 3,
                    "total_issues": 1,
                    "total_modules": 1,
                    "module_results": [],
                },
            }
        },
    }


def test_generate_reports_creates_both_json_files(tmp_path):
    result = create_pipeline_result()

    report_paths = generate_reports(result, tmp_path)

    summary_path = tmp_path / "summary_report.json"
    detailed_path = tmp_path / "detailed_report.json"

    assert summary_path.exists()
    assert detailed_path.exists()

    assert report_paths["summary_report"] == str(summary_path)
    assert report_paths["detailed_report"] == str(detailed_path)


def test_summary_report_contains_overall_and_dataset_results(tmp_path):
    generate_reports(create_pipeline_result(), tmp_path)

    summary_path = tmp_path / "summary_report.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    assert summary["report_type"] == "summary"
    assert summary["profile_name"] == "test_profile"
    assert summary["overall_status"] == "WARNING"
    assert summary["total_discovered"] == 1
    assert summary["total_features"] == 3
    assert summary["total_issues"] == 1

    assert summary["datasets"]["assets.gpkg"] == {
        "source": "assets.gpkg",
        "status": "WARNING",
        "total_features": 3,
        "total_issues": 1,
    }


def test_detailed_report_preserves_validation_findings(tmp_path):
    generate_reports(create_pipeline_result(), tmp_path)

    detailed_path = tmp_path / "detailed_report.json"
    detailed = json.loads(detailed_path.read_text(encoding="utf-8"))

    findings = detailed["datasets"]["assets.gpkg"]["validation_results"][0]

    assert detailed["report_type"] == "detailed"
    assert findings["module"] == "attribute_validation"
    assert findings["status"] == "WARNING"
    assert findings["details"]["attributes"]["null_values"]["asset_name"][
        "feature_indices"
    ] == [2]


def test_report_generation_does_not_modify_pipeline_result(tmp_path):
    result = create_pipeline_result()
    original = json.loads(json.dumps(result))

    generate_reports(result, tmp_path)

    assert result == original


def test_output_directory_is_created_when_missing(tmp_path):
    output_directory = tmp_path / "nested" / "reports"

    generate_reports(create_pipeline_result(), output_directory)

    assert (output_directory / "summary_report.json").exists()
    assert (output_directory / "detailed_report.json").exists()


def test_non_mapping_pipeline_result_is_rejected(tmp_path):
    with pytest.raises(TypeError, match="dictionary-like"):
        generate_reports("not a pipeline result", tmp_path)


def test_missing_pipeline_result_keys_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="missing required keys"):
        generate_reports({"profile_name": "test_profile"}, tmp_path)


def test_invalid_overall_status_is_rejected(tmp_path):
    result = create_pipeline_result()
    result["overall_status"] = "UNKNOWN"

    with pytest.raises(ValueError, match="invalid overall status"):
        generate_reports(result, tmp_path)

def test_geospatial_and_python_values_are_json_serializable(tmp_path):
    from datetime import datetime
    from pathlib import Path

    import numpy as np
    from pyproj import CRS
    from shapely.geometry import Point

    result = create_pipeline_result()

    findings = result["datasets"]["assets.gpkg"]["validation_results"][0]

    findings["details"]["serialization_test"] = {
        "path": Path("data/input/assets.gpkg"),
        "timestamp": datetime(2026, 12, 28, 3, 30),
        "feature_count": np.int64(3),
        "crs": CRS.from_epsg(4326),
        "geometry": Point(10, 20),
    }

    generate_reports(result, tmp_path)

    detailed = json.loads(
        (tmp_path / "detailed_report.json").read_text(encoding="utf-8")
    )

    values = detailed["datasets"]["assets.gpkg"]["validation_results"][0][
        "details"
    ]["serialization_test"]

    assert values["path"] == "data/input/assets.gpkg"
    assert values["timestamp"] == "2026-12-28T03:30:00"
    assert values["feature_count"] == 3
    assert values["crs"] == "EPSG:4326"
    assert values["geometry"] == "POINT (10 20)"

def test_summary_report_contains_compact_aoi_statistics(tmp_path):
    result = create_pipeline_result()

    result["datasets"]["assets.gpkg"]["validation_results"].append({
        "module": "geometry_validation",
        "status": "PASSED",
        "details": {
            "aoi_analysis": {
                "status": "PASSED",
                "details": {
                    "within_aoi": {
                        "count": 2,
                        "feature_indices": [0, 1],
                    },
                    "intersecting_aoi": {
                        "count": 1,
                        "feature_indices": [2],
                    },
                    "outside_aoi": {
                        "count": 0,
                        "feature_indices": [],
                    },
                    "excluded_features": {
                        "count": 0,
                    },
                },
            },
        },
    })

    generate_reports(result, tmp_path)

    summary = json.loads(
        (tmp_path / "summary_report.json").read_text(encoding="utf-8")
    )

    aoi = summary["datasets"]["assets.gpkg"]["aoi_analysis"]

    assert aoi == {
        "status": "PASSED",
        "within_aoi": 2,
        "intersecting_aoi": 1,
        "outside_aoi": 0,
        "excluded_features": 0,
    }

    assert "feature_indices" not in aoi


def test_detailed_report_preserves_aoi_feature_indices(tmp_path):
    result = create_pipeline_result()

    result["datasets"]["assets.gpkg"]["validation_results"].append({
        "module": "geometry_validation",
        "status": "PASSED",
        "details": {
            "aoi_analysis": {
                "status": "PASSED",
                "details": {
                    "within_aoi": {
                        "count": 2,
                        "feature_indices": [0, 1],
                    },
                    "intersecting_aoi": {
                        "count": 0,
                        "feature_indices": [],
                    },
                    "outside_aoi": {
                        "count": 0,
                        "feature_indices": [],
                    },
                    "excluded_features": {"count": 0},
                },
            },
        },
    })

    generate_reports(result, tmp_path)

    detailed = json.loads(
        (tmp_path / "detailed_report.json").read_text(encoding="utf-8")
    )

    aoi = detailed["datasets"]["assets.gpkg"]["validation_results"][1][
        "details"
    ]["aoi_analysis"]

    assert aoi["details"]["within_aoi"]["feature_indices"] == [0, 1]


def test_summary_report_omits_aoi_when_analysis_is_unavailable(tmp_path):
    result = create_pipeline_result()

    generate_reports(result, tmp_path)

    summary = json.loads(
        (tmp_path / "summary_report.json").read_text(encoding="utf-8")
    )

    assert "aoi_analysis" not in summary["datasets"]["assets.gpkg"]
