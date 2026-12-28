import logging
from pathlib import Path

import geopandas as gpd

from src.ingestion.loader import load_all_spatial_data
from src.validation.crs_schema import validate_crs_schema
from src.validation.attribute_validation import validate_attributes
from src.validation.geometry_aoi import validate_geometries
from src.reporting.aggregator import aggregate_validation_results


logger = logging.getLogger("geodevlab_pod2")


def _failed_result(module: str, total_features: int, error: Exception) -> dict:
    """Create a standard FAILED result when a module raises an exception."""
    return {
        "module": module,
        "status": "FAILED",
        "total_features": total_features,
        "issues_found": 0,
        "details": {"error": str(error)},
    }


def run_validation_pipeline(
    profile_name: str,
    input_directory=None,
    aoi_path=None,
    recursive=None,
    config_path="config/config.yaml",
) -> dict:
    """
    Run the complete spatial data quality validation pipeline.

    Datasets are loaded through Module 1, validated independently
    by Modules 2, 3 and 4, and aggregated into dataset-level results.

    Original input datasets are not modified.
    """

    if not isinstance(profile_name, str) or not profile_name.strip():
        raise ValueError("profile_name must be a non-empty string")

    # 1. Load all spatial datasets.
    ingestion = load_all_spatial_data(
        input_directory=input_directory,
        recursive=recursive,
    )

    # 2. Load the optional AOI once for all datasets.
    aoi = None
    aoi_error = None

    if aoi_path is not None:
        try:
            aoi = gpd.read_file(Path(aoi_path))

            if not isinstance(aoi, gpd.GeoDataFrame):
                raise TypeError("AOI input did not produce a GeoDataFrame")

            logger.info("AOI loaded successfully from %s", aoi_path)

        except Exception as error:
            aoi_error = str(error)
            logger.exception("Failed to load AOI from %s", aoi_path)

    datasets = {}

    # 3. Record datasets that could not be loaded.
    for dataset_key, error in ingestion["failed"].items():
        failed_result = _failed_result(
            "data_ingestion",
            0,
            RuntimeError(error),
        )

        summary = aggregate_validation_results([failed_result])

        datasets[dataset_key] = {
            "source": dataset_key,
            "total_features": 0,
            "status": summary["status"],
            "total_issues": summary["total_issues"],
            "validation_results": [failed_result],
            "summary": summary,
        }

    # 4. Validate every successfully loaded dataset.
    for dataset_key, gdf in ingestion["loaded_layers"].items():
        total_features = len(gdf)
        validation_results = []

        # Module 2: CRS and schema validation.
        try:
            result = validate_crs_schema(
                gdf,
                profile_name=profile_name,
                config_path=config_path,
            )
        except Exception as error:
            logger.exception(
                "CRS and schema validation failed for %s",
                dataset_key,
            )
            result = _failed_result(
                "crs_schema_validation",
                total_features,
                error,
            )

        validation_results.append(result)

        # Module 3: Attribute validation.
        try:
            result = validate_attributes(
                gdf,
                profile_name=profile_name,
                config_path=config_path,
            )
        except Exception as error:
            logger.exception(
                "Attribute validation failed for %s",
                dataset_key,
            )
            result = _failed_result(
                "attribute_validation",
                total_features,
                error,
            )

        validation_results.append(result)

        # Module 4: Geometry validation and optional AOI analysis.
        try:
            result = validate_geometries(gdf, aoi=aoi)

            if aoi_error is not None:
                result.setdefault("details", {})["aoi_analysis"] = {
                    "module": "aoi_analysis",
                    "status": "FAILED",
                    "total_features": total_features,
                    "issues_found": 0,
                    "details": {"error": aoi_error},
                }

        except Exception as error:
            logger.exception(
                "Geometry validation failed for %s",
                dataset_key,
            )
            result = _failed_result(
                "geometry_validation",
                total_features,
                error,
            )

            if aoi_error is not None:
                result["details"]["aoi_analysis"] = {
                    "module": "aoi_analysis",
                    "status": "FAILED",
                    "total_features": total_features,
                    "issues_found": 0,
                    "details": {"error": aoi_error},
                }

        validation_results.append(result)

        # 5. Aggregate the validation results for this dataset.
        summary = aggregate_validation_results(validation_results)

        datasets[dataset_key] = {
            "source": dataset_key,
            "total_features": total_features,
            "status": summary["status"],
            "total_issues": summary["total_issues"],
            "validation_results": validation_results,
            "summary": summary,
        }

    # 6. Calculate the overall pipeline status.
    dataset_statuses = [
        dataset["status"] for dataset in datasets.values()
    ]

    if "FAILED" in dataset_statuses:
        overall_status = "FAILED"
    elif "WARNING" in dataset_statuses:
        overall_status = "WARNING"
    else:
        overall_status = "PASSED" if datasets else "WARNING"

    return {
        "profile_name": profile_name,
        "input_directory": str(input_directory) if input_directory is not None else None,
        "total_discovered": ingestion["total_discovered"],
        "total_loaded": ingestion["total_loaded"],
        "total_load_failures": ingestion["total_failed"],
        "total_features": sum(
            dataset["total_features"] for dataset in datasets.values()
        ),
        "total_issues": sum(
            dataset["total_issues"] for dataset in datasets.values()
        ),
        "overall_status": overall_status,
        "datasets": datasets,
    }

def run_validation_and_report(
    profile_name: str,
    input_directory=None,
    aoi_path=None,
    recursive=None,
    config_path="config/config.yaml",
    output_directory="data/output",
) -> dict:
    """
    Run spatial validation and generate summary and detailed JSON reports.

    Returns both the pipeline results and generated report paths.
    """
    from src.reporting.report_generator import generate_reports

    pipeline_result = run_validation_pipeline(
        profile_name=profile_name,
        input_directory=input_directory,
        aoi_path=aoi_path,
        recursive=recursive,
        config_path=config_path,
    )

    report_paths = generate_reports(
        pipeline_result,
        output_directory=output_directory,
    )

    return {
        "pipeline_result": pipeline_result,
        "report_paths": report_paths,
    }
