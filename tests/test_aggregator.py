import pytest

from src.reporting.aggregator import aggregate_validation_results


def make_result(
    module="test_module",
    status="PASSED",
    total_features=100,
    issues_found=0,
    details=None,
):
    return {
        "module": module,
        "status": status,
        "total_features": total_features,
        "issues_found": issues_found,
        "details": details or {},
    }


def test_all_passed_results_return_passed():
    results = [
        make_result("crs_schema_validation"),
        make_result("attribute_validation"),
        make_result("geometry_validation"),
    ]

    summary = aggregate_validation_results(results)

    assert summary["status"] == "PASSED"
    assert summary["total_features"] == 100
    assert summary["total_issues"] == 0
    assert summary["total_modules"] == 3


def test_warning_overrides_passed():
    results = [
        make_result("crs_schema_validation"),
        make_result("attribute_validation", "WARNING", issues_found=4),
    ]

    summary = aggregate_validation_results(results)

    assert summary["status"] == "WARNING"
    assert summary["total_issues"] == 4


def test_failed_overrides_warning_and_passed():
    results = [
        make_result("crs_schema_validation"),
        make_result("attribute_validation", "WARNING", issues_found=4),
        make_result("geometry_validation", "FAILED", issues_found=2),
    ]

    summary = aggregate_validation_results(results)

    assert summary["status"] == "FAILED"
    assert summary["total_issues"] == 6


def test_nested_aoi_warning_is_included():
    results = [
        make_result(
            "geometry_validation",
            details={
                "aoi_analysis": make_result(
                    "aoi_analysis",
                    "WARNING",
                    issues_found=5,
                )
            },
        )
    ]

    summary = aggregate_validation_results(results)

    assert summary["status"] == "WARNING"
    assert summary["total_issues"] == 5
    assert summary["total_modules"] == 1


def test_nested_aoi_failure_overrides_passed_geometry():
    results = [
        make_result(
            "geometry_validation",
            details={
                "aoi_analysis": make_result(
                    "aoi_analysis",
                    "FAILED",
                )
            },
        )
    ]

    summary = aggregate_validation_results(results)

    assert summary["status"] == "FAILED"


def test_empty_results_raise_value_error():
    with pytest.raises(ValueError):
        aggregate_validation_results([])


def test_invalid_status_raises_value_error():
    results = [make_result(status="UNKNOWN")]

    with pytest.raises(ValueError, match="Invalid validation status"):
        aggregate_validation_results(results)


def test_inconsistent_feature_counts_raise_value_error():
    results = [
        make_result("module_one", total_features=100),
        make_result("module_two", total_features=90),
    ]

    with pytest.raises(ValueError, match="inconsistent feature counts"):
        aggregate_validation_results(results)


def test_invalid_issue_count_raises_value_error():
    results = [make_result(issues_found=-1)]

    with pytest.raises(ValueError, match="issues_found"):
        aggregate_validation_results(results)


def test_invalid_aoi_result_raises_type_error():
    results = [
        make_result(
            details={"aoi_analysis": "invalid"}
        )
    ]

    with pytest.raises(TypeError, match="AOI analysis result"):
        aggregate_validation_results(results)


def test_invalid_aoi_issue_count_raises_value_error():
    results = [
        make_result(
            details={
                "aoi_analysis": make_result(
                    "aoi_analysis",
                    "WARNING",
                    issues_found=-1,
                )
            }
        )
    ]

    with pytest.raises(ValueError, match="AOI issues_found"):
        aggregate_validation_results(results)


def test_non_sequence_input_raises_type_error():
    with pytest.raises(TypeError):
        aggregate_validation_results("invalid")
