from pathlib import Path

import geopandas as gpd
import pandas as pd
from pandas.api import types as ptypes
from pyproj import CRS

from src.config_loader import load_config


def _matches_type(series: pd.Series, expected_type: str) -> bool:
    """Check whether a pandas Series matches an expected data type."""

    values = series.dropna()
    actual_type = expected_type.lower()

    if actual_type == "integer":
        return ptypes.is_integer_dtype(series.dtype)

    if actual_type == "float":
        return ptypes.is_float_dtype(series.dtype)

    if actual_type == "number":
        return ptypes.is_numeric_dtype(series.dtype)

    if actual_type == "string":
        if values.empty:
            return False

        if ptypes.is_string_dtype(series.dtype):
            return all(isinstance(value, str) for value in values)
        return False

    if actual_type == "boolean":
        return ptypes.is_bool_dtype(series.dtype)

    if actual_type == "datetime":
        return ptypes.is_datetime64_any_dtype(series.dtype)

    raise ValueError(f"Unsupported expected data type: {expected_type}")


def validate_crs_schema(
    gdf: gpd.GeoDataFrame,
    profile_name: str,
    config_path: str | Path = "config/config.yaml",
) -> dict:
    """
    Validate CRS and attribute schema using a YAML configuration profile.

    The original GeoDataFrame is never modified.

    Supported expected field types:
    integer, float, number, string, boolean and datetime.
    """

    total_features = len(gdf) if isinstance(gdf, gpd.GeoDataFrame) else 0

    def failed_result(message: str) -> dict:
        return {
            "module": "crs_schema_validation",
            "status": "FAILED",
            "total_features": total_features,
            "issues_found": 0,
            "details": {"error": message},
        }

    if not isinstance(gdf, gpd.GeoDataFrame):
        return failed_result("Input must be a GeoDataFrame")

    try:
        config = load_config(config_path)

        validation_config = config.get("validation", {})
        profiles = validation_config.get("profiles", {})

        if not isinstance(profiles, dict):
            return failed_result("Validation profiles must be a dictionary")

        profile = profiles.get(profile_name)

        if not isinstance(profile, dict):
            return failed_result(
                f"Validation profile not found or invalid: {profile_name}"
            )

        expected_crs = profile.get("expected_crs")
        required_fields = profile.get("required_fields", {})
        allow_extra_fields = profile.get("allow_extra_fields", True)

        if not isinstance(required_fields, dict):
            return failed_result("required_fields must be a dictionary")

        if expected_crs is None and not required_fields:
            return failed_result(
                "Profile must define an expected_crs or required_fields"
            )


        if not isinstance(allow_extra_fields, bool):
            return failed_result("allow_extra_fields must be true or false")

        for field_name, expected_type in required_fields.items():
            if not isinstance(field_name, str) or not isinstance(expected_type, str):
                return failed_result(
                    "Field names and expected data types must be strings"
                )

        if expected_crs is not None:
            try:
                expected_crs = CRS.from_user_input(expected_crs)
            except Exception:
                return failed_result(
                    f"Invalid expected CRS in profile: {expected_crs}"
                )

        unsupported_types = {
            field_type.lower()
            for field_type in required_fields.values()
        } - {"integer", "float", "number", "string", "boolean", "datetime"}

        if unsupported_types:
            return failed_result(
                f"Unsupported expected data types: {sorted(unsupported_types)}"
            )

        # CRS validation
        actual_crs = gdf.crs
        crs_issues = []

        if actual_crs is None:
            crs_issues.append("Dataset has no defined CRS")

        elif expected_crs is not None:
            if CRS.from_user_input(actual_crs) != expected_crs:
                crs_issues.append(
                    f"CRS mismatch: expected {expected_crs}, "
                    f"received {actual_crs}"
                )

        # Schema validation
        dataset_fields = set(gdf.columns)
        missing_fields = []
        type_mismatches = []

        for field_name, expected_type in required_fields.items():
            if field_name not in dataset_fields:
                missing_fields.append(field_name)
                continue

            if not _matches_type(gdf[field_name], expected_type):
                type_mismatches.append({
                    "field": field_name,
                    "expected_type": expected_type,
                    "actual_type": str(gdf[field_name].dtype),
                })

        geometry_field = gdf.geometry.name
        unexpected_fields = []

        if not allow_extra_fields:
            unexpected_fields = sorted(
                dataset_fields
                - set(required_fields)
                - {geometry_field}
            )

        issues_found = (
            len(crs_issues)
            + len(missing_fields)
            + len(type_mismatches)
            + len(unexpected_fields)
        )

        status = "WARNING" if issues_found else "PASSED"

        return {
            "module": "crs_schema_validation",
            "status": status,
            "total_features": total_features,
            "issues_found": issues_found,
            "details": {
                "profile": profile_name,
                "crs": {
                    "actual": str(actual_crs) if actual_crs else None,
                    "expected": str(expected_crs) if expected_crs else None,
                    "issues": crs_issues,
                },
                "schema": {
                    "missing_fields": missing_fields,
                    "type_mismatches": type_mismatches,
                    "unexpected_fields": unexpected_fields,
                },
            },
        }

    except Exception as error:
        return failed_result(str(error))
