import logging
from pathlib import Path

import geopandas as gpd
from math import isfinite
from pyproj import CRS, Transformer

from src.ingestion.loader import load_all_spatial_data
from src.validation.crs_schema import validate_crs_schema
from src.validation.attribute_validation import validate_attributes
from src.validation.geometry_aoi import validate_geometries
from src.reporting.aggregator import aggregate_validation_results


logger = logging.getLogger("geodevlab_pod2")



def _calculate_geographic_context(gdf: gpd.GeoDataFrame) -> dict:
    """
    Estimate geographic coverage from a dataset's spatial extent.

    The extent is transformed to EPSG:4326 using sampled boundary
    coordinates. This does not establish administrative identity.
    """
    if gdf.crs is None:
        return {
            "status": "UNAVAILABLE",
            "reason": "Dataset has no defined CRS.",
            "interpretation": (
                "Geographic coverage cannot be estimated reliably "
                "without a source CRS."
            ),
        }

    if gdf.empty or gdf.geometry.isna().all():
        return {
            "status": "UNAVAILABLE",
            "reason": "Dataset contains no usable geometries.",
        }

    try:
        min_x, min_y, max_x, max_y = gdf.total_bounds

        if not all(isfinite(value) for value in (min_x, min_y, max_x, max_y)):
            raise ValueError("Dataset extent contains non-finite coordinates.")

        if min_x > max_x or min_y > max_y:
            raise ValueError("Dataset extent is invalid.")

        source_crs = CRS.from_user_input(gdf.crs)
        target_crs = CRS.from_epsg(4326)

        # Sample all four extent edges to better represent
        # nonlinear coordinate transformations.
        steps = 40
        coordinates = []

        for index in range(steps + 1):
            fraction = index / steps
            x = min_x + fraction * (max_x - min_x)
            y = min_y + fraction * (max_y - min_y)

            coordinates.extend([
                (x, min_y),
                (x, max_y),
                (min_x, y),
                (max_x, y),
            ])

        if source_crs == target_crs:
            transformed = coordinates
        else:
            transformer = Transformer.from_crs(
                source_crs,
                target_crs,
                always_xy=True,
            )
            transformed = [
                transformer.transform(x, y)
                for x, y in coordinates
            ]

        valid = [
            (lon, lat)
            for lon, lat in transformed
            if isfinite(lon)
            and isfinite(lat)
            and -180 <= lon <= 180
            and -90 <= lat <= 90
        ]

        if not valid:
            raise ValueError(
                "Extent could not be transformed into valid geographic coordinates."
            )

        west = min(point[0] for point in valid)
        south = min(point[1] for point in valid)
        east = max(point[0] for point in valid)
        north = max(point[1] for point in valid)

        return {
            "status": "ESTIMATED",
            "source_crs": str(source_crs),
            "reporting_crs": "EPSG:4326",
            "extent": {
                "west": west,
                "south": south,
                "east": east,
                "north": north,
            },
            "centre": {
                "longitude": (west + east) / 2,
                "latitude": (south + north) / 2,
            },
            "interpretation": (
                "Approximate spatial coverage derived from the dataset "
                "extent. This does not verify the intended study area "
                "or an administrative boundary."
            ),
        }

    except Exception as error:
        return {
            "status": "UNAVAILABLE",
            "source_crs": str(gdf.crs),
            "reason": str(error),
        }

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
        config_path=config_path,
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
            "geographic_context": _calculate_geographic_context(gdf),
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

    pipeline_output = {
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

    pipeline_output["_loaded_layers"] = ingestion["loaded_layers"]
    return pipeline_output

def run_validation_and_report(
    profile_name: str,
    input_directory=None,
    aoi_path=None,
    recursive=None,
    config_path="config/config.yaml",
    output_directory="data/output",
) -> dict:
    """
    Run validation, generate JSON reports and create dynamic GIS maps.
    """
    from src.config_loader import load_config
    from src.reporting.report_generator import generate_reports
    from src.reporting.dynamic_map_generator import generate_pipeline_maps

    pipeline_result = run_validation_pipeline(
        profile_name=profile_name,
        input_directory=input_directory,
        aoi_path=aoi_path,
        recursive=recursive,
        config_path=config_path,
    )

    loaded_layers = pipeline_result.pop("_loaded_layers", {})

    from src.reporting.feature_exporter import export_feature_results

    export_result = export_feature_results(
        pipeline_result=pipeline_result,
        loaded_layers=loaded_layers,
        output_directory=output_directory,
    )

    report_paths = generate_reports(
        pipeline_result,
        output_directory=output_directory,
    )

    config = load_config(config_path)
    effective_input = (
        Path(input_directory)
        if input_directory is not None
        else Path(config["input"]["directory"])
    )

    map_result = generate_pipeline_maps(
        pipeline_result=pipeline_result,
        input_directory=effective_input,
        output_directory=Path(output_directory) / "maps",
        aoi_path=aoi_path,
    )

    return {
        "pipeline_result": pipeline_result,
        "report_paths": report_paths,
        "map_result": map_result,
        "export_result": export_result,
    }
