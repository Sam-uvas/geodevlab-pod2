import json
from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path


def _json_default(value):
    """Convert common Python and geospatial values into JSON-compatible values."""
    if isinstance(value, Path):
        return value.as_posix()

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    # Support NumPy scalar values without requiring NumPy as a direct dependency.
    if hasattr(value, "item") and callable(value.item):
        return value.item()

    # Support CRS-like objects.
    if value.__class__.__name__ == "CRS":
        return str(value)

    # Support geometry-like objects.
    if hasattr(value, "wkt"):
        return value.wkt

    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON serializable"
    )
def _validate_pipeline_result(pipeline_result):
    """Check that the pipeline result has the structure needed for reporting."""
    if not isinstance(pipeline_result, Mapping):
        raise TypeError("pipeline_result must be a dictionary-like object")

    required_keys = {
        "profile_name",
        "total_discovered",
        "total_loaded",
        "total_load_failures",
        "total_features",
        "total_issues",
        "overall_status",
        "datasets",
    }

    missing_keys = required_keys.difference(pipeline_result)

    if missing_keys:
        missing = ", ".join(sorted(missing_keys))
        raise ValueError(f"Pipeline result is missing required keys: {missing}")

    if not isinstance(pipeline_result["datasets"], Mapping):
        raise TypeError("pipeline_result['datasets'] must be dictionary-like")

    valid_statuses = {"PASSED", "WARNING", "FAILED"}

    if pipeline_result["overall_status"] not in valid_statuses:
        raise ValueError("Pipeline result contains an invalid overall status")


def _extract_aoi_summary(dataset: Mapping) -> dict | None:
    """Extract compact AOI statistics without feature-index arrays."""
    for result in dataset.get("validation_results", []):
        if result.get("module") != "geometry_validation":
            continue

        aoi = result.get("details", {}).get("aoi_analysis")
        if not isinstance(aoi, Mapping):
            return None

        details = aoi.get("details", {})

        return {
            "status": aoi.get("status"),
            "within_aoi": details.get("within_aoi", {}).get("count", 0),
            "intersecting_aoi": details.get("intersecting_aoi", {}).get("count", 0),
            "outside_aoi": details.get("outside_aoi", {}).get("count", 0),
            "excluded_features": details.get("excluded_features", {}).get("count", 0),
        }

    return None


def generate_reports(
    pipeline_result: Mapping,
    output_directory: str | Path = "data/output",
) -> dict:
    """
    Generate summary and detailed JSON reports from a pipeline result.

    The original pipeline result is not modified.

    Returns the paths of the generated report files.
    """
    _validate_pipeline_result(pipeline_result)

    output_path = Path(output_directory)
    output_path.mkdir(parents=True, exist_ok=True)

    summary = {
        "report_type": "summary",
        "profile_name": pipeline_result["profile_name"],
        "overall_status": pipeline_result["overall_status"],
        "total_discovered": pipeline_result["total_discovered"],
        "total_loaded": pipeline_result["total_loaded"],
        "total_load_failures": pipeline_result["total_load_failures"],
        "total_features": pipeline_result["total_features"],
        "total_issues": pipeline_result["total_issues"],
        "datasets": {
            dataset_name: {
                "source": dataset.get("source", dataset_name),
                "status": dataset.get("status"),
                "total_features": dataset.get("total_features"),
                "total_issues": dataset.get("total_issues"),
                **(
                    {"aoi_analysis": aoi_summary}
                    if (aoi_summary := _extract_aoi_summary(dataset)) is not None
                    else {}
                ),
            }
            for dataset_name, dataset in pipeline_result["datasets"].items()
        },
    }

    detailed = {
        "report_type": "detailed",
        **dict(pipeline_result),
    }

    summary_path = output_path / "summary_report.json"
    detailed_path = output_path / "detailed_report.json"

    summary_temp_path = output_path / "summary_report.tmp"
    detailed_temp_path = output_path / "detailed_report.tmp"

    try:
        summary_temp_path.write_text(
            json.dumps(
                summary,
                indent=4,
                ensure_ascii=False,
                default=_json_default,
            ),
            encoding="utf-8",
        )

        detailed_temp_path.write_text(
            json.dumps(
                detailed,
                indent=4,
                ensure_ascii=False,
                default=_json_default,
            ),
            encoding="utf-8",
        )

        summary_temp_path.replace(summary_path)
        detailed_temp_path.replace(detailed_path)

    finally:
        summary_temp_path.unlink(missing_ok=True)
        detailed_temp_path.unlink(missing_ok=True)

    return {
        "summary_report": str(summary_path),
        "detailed_report": str(detailed_path),
    }



