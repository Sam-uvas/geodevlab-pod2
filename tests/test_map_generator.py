import pytest

from src.reporting.map_generator import evenly_spaced_indices, validate_report_metrics


def _report_layer(count, geometry_status="PASSED"):
    return {
        "total_features": count,
        "status": geometry_status,
        "total_issues": 8 if geometry_status == "WARNING" else 0,
        "validation_results": [
            {"module": "crs_schema_validation", "status": "PASSED"},
            {"module": "attribute_validation", "status": "PASSED"},
            {
                "module": "geometry_validation",
                "status": geometry_status,
                "issues_found": 4 if geometry_status == "WARNING" else 0,
                "details": {
                    "invalid_geometries": {
                        "count": 4 if geometry_status == "WARNING" else 0,
                        "features": [{"feature_index": index, "source_id": str(index)} for index in range(4)]
                        if geometry_status == "WARNING" else [],
                    },
                    "aoi_analysis": {
                        "details": {
                            "within_aoi": {"count": 1},
                            "intersecting_aoi": {"count": 0},
                            "outside_aoi": {"count": 0},
                            "excluded_features": {"count": 0},
                        },
                    },
                },
            },
        ],
    }


def _reports():
    counts = {
        "points": 12_539,
        "lines": 71_754,
        "multilinestrings": 37,
        "multipolygons": 986_120,
        "other_relations": 78,
    }
    summary_datasets = {}
    detailed_datasets = {}
    for layer, count in counts.items():
        key = f"lagos_osm.gpkg::{layer}"
        status = "WARNING" if layer == "multipolygons" else "PASSED"
        summary_datasets[key] = {
            "total_features": count,
            "status": status,
            "total_issues": 8 if layer == "multipolygons" else 0,
            "aoi_analysis": {
                "within_aoi": 1,
                "intersecting_aoi": 0,
                "outside_aoi": 0,
                "excluded_features": 0,
            },
        }
        detailed_datasets[key] = _report_layer(count, status)
    return (
        {"overall_status": "WARNING", "total_features": 1_070_528, "total_issues": 8,
         "datasets": summary_datasets},
        {"overall_status": "WARNING", "total_features": 1_070_528,
         "datasets": detailed_datasets},
    )


def test_evenly_spaced_indices_are_bounded_and_stable():
    assert evenly_spaced_indices(10, 4) == [0, 3, 6, 9]
    assert evenly_spaced_indices(3, 5) == [0, 1, 2]
    assert evenly_spaced_indices(5, 1) == [2]
    assert evenly_spaced_indices(0, 5) == []


def test_report_metrics_accept_verified_results():
    summary, detailed = _reports()
    validate_report_metrics(summary, detailed)


def test_report_metrics_reject_unexpected_total():
    summary, detailed = _reports()
    summary["total_features"] -= 1
    with pytest.raises(ValueError, match="Summary report metrics"):
        validate_report_metrics(summary, detailed)


def test_report_metrics_reject_summary_status_mismatch():
    summary, detailed = _reports()
    summary["datasets"]["lagos_osm.gpkg::points"]["status"] = "WARNING"
    with pytest.raises(ValueError, match="summary status"):
        validate_report_metrics(summary, detailed)