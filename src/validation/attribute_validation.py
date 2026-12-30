import logging
from pathlib import Path
import pickle
import sqlite3
import tempfile

import geopandas as gpd
import pandas as pd

from src.config_loader import load_config

logger = logging.getLogger(__name__)


def _feature_indices(
    gdf: gpd.GeoDataFrame,
    positions: list[int],
) -> list:
    """Translate row positions into original GeoDataFrame index labels."""
    return [gdf.index[position] for position in positions]


def _build_duplicate_groups(
    comparison: pd.DataFrame,
    duplicate_mask: pd.Series,
    gdf: gpd.GeoDataFrame,
) -> list[dict]:
    """Build duplicate groups using positional row identities."""

    # Reset the index so repeated original labels cannot affect grouping.
    comparison = comparison.reset_index(drop=True)
    duplicate_mask = duplicate_mask.reset_index(drop=True)

    duplicate_positions = [
        position
        for position, duplicated in enumerate(duplicate_mask.tolist())
        if duplicated
    ]

    if not duplicate_positions:
        return []

    duplicate_rows = comparison.iloc[duplicate_positions].copy()

    # Group by the comparison columns, not the original GeoDataFrame index.
    grouped = duplicate_rows.groupby(
        list(comparison.columns),
        dropna=False,
        sort=False,
    )

    groups = []

    for positions in grouped.indices.values():
        positions = sorted(int(position) for position in positions)

        if len(positions) > 1:
            original_positions = [
                duplicate_positions[position] for position in positions
            ]

            groups.append({
                "feature_indices": _feature_indices(gdf, original_positions),
                "count": len(original_positions),
            })

    return groups



def _find_exact_duplicate_groups(gdf: gpd.GeoDataFrame) -> list[dict]:
    """Find exact duplicate rows using disk-backed SQLite storage."""

    geometry_column = gdf.geometry.name
    attribute_columns = [
        column for column in gdf.columns
        if column != geometry_column
    ]

    def normalise(value):
        if value is None:
            return ("__NULL_VALUE__",)

        try:
            missing = pd.isna(value)
            if isinstance(missing, bool) and missing:
                return ("__NULL_VALUE__",)
        except (TypeError, ValueError):
            pass

        if hasattr(value, "item"):
            try:
                value = value.item()
            except (ValueError, AttributeError):
                pass

        return value

    groups = []

    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = Path(temp_dir) / "exact_duplicates.sqlite"

        connection = sqlite3.connect(database_path)

        try:
            connection.execute(
                "CREATE TABLE records "
                "(row_key BLOB NOT NULL, position INTEGER NOT NULL)"
            )

            cursor = connection.cursor()
            geometries = gdf.geometry

            for position, values in enumerate(
                gdf[attribute_columns].itertuples(
                    index=False, name=None
                )
            ):
                attributes = tuple(
                    normalise(value) for value in values
                )

                geometry = geometries.iloc[position]
                geometry_wkb = (
                    geometry.wkb if geometry is not None else None
                )

                row_key = pickle.dumps(
                    (attributes, geometry_wkb),
                    protocol=pickle.HIGHEST_PROTOCOL,
                )

                cursor.execute(
                    "INSERT INTO records (row_key, position) VALUES (?, ?)",
                    (sqlite3.Binary(row_key), position),
                )

            connection.commit()

            duplicate_keys = cursor.execute(
                """
                SELECT row_key
                FROM records
                GROUP BY row_key
                HAVING COUNT(*) > 1
                ORDER BY MIN(position)
                """
            ).fetchall()

            for (row_key,) in duplicate_keys:
                positions = [
                    record[0]
                    for record in cursor.execute(
                        """
                        SELECT position
                        FROM records
                        WHERE row_key = ?
                        ORDER BY position
                        """,
                        (row_key,),
                    ).fetchall()
                ]

                groups.append({
                    "positions": positions,
                    "count": len(positions),
                })

        finally:
            connection.close()

    return groups



def validate_attributes(
    gdf: gpd.GeoDataFrame,
    profile_name: str,
    config_path: str | Path = "config/config.yaml",
) -> dict:
    """
    Validate required attributes and detect duplicate records.

    The original GeoDataFrame is never modified.

    Null and blank values are checked in configured required fields.
    Exact duplicates compare all attributes and geometry.
    Selected-field duplicates compare configured fields only.
    """

    total_features = len(gdf) if isinstance(gdf, gpd.GeoDataFrame) else 0

    def failed_result(message: str) -> dict:
        logger.error("Attribute validation failed: %s", message)

        return {
            "module": "attribute_validation",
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
        if not isinstance(validation_config, dict):
            return failed_result(
                "Validation configuration must be a dictionary"
            )

        profiles = validation_config.get("profiles", {})
        if not isinstance(profiles, dict):
            return failed_result(
                "Validation profiles must be a dictionary"
            )

        profile = profiles.get(profile_name)
        if not isinstance(profile, dict):
            return failed_result(
                f"Validation profile not found or invalid: {profile_name}"
            )

        required_fields = profile.get("required_fields", {})
        duplicate_config = profile.get("duplicate_detection", {})

        if not isinstance(required_fields, dict):
            return failed_result("required_fields must be a dictionary")

        if not isinstance(duplicate_config, dict):
            return failed_result(
                "duplicate_detection must be a dictionary"
            )

        for field_name in required_fields:
            if not isinstance(field_name, str):
                return failed_result(
                    "Required field names must be strings"
                )

        exact_enabled = duplicate_config.get("exact", False)
        selected_fields = duplicate_config.get("fields", [])

        if not isinstance(exact_enabled, bool):
            return failed_result(
                "duplicate_detection.exact must be true or false"
            )

        if not isinstance(selected_fields, list) or not all(
            isinstance(field, str) for field in selected_fields
        ):
            return failed_result(
                "duplicate_detection.fields must be a list of strings"
            )

        if len(selected_fields) != len(set(selected_fields)):
            return failed_result(
                "Selected duplicate fields must not contain duplicates"
            )

        if not required_fields and not exact_enabled and not selected_fields:
            return failed_result(
                "Profile must enable at least one attribute or duplicate check"
            )

        missing_selected_fields = [
            field for field in selected_fields if field not in gdf.columns
        ]

        if missing_selected_fields:
            return failed_result(
                f"Selected duplicate fields not found: {missing_selected_fields}"
            )

        # Attribute validation
        missing_fields = []
        null_values = {}
        blank_values = {}

        for field_name in required_fields:
            if field_name not in gdf.columns:
                missing_fields.append(field_name)
                continue

            series = gdf[field_name]

            null_positions = [
                position
                for position, is_null in enumerate(series.isna().tolist())
                if is_null
            ]

            if null_positions:
                null_values[field_name] = {
                    "count": len(null_positions),
                    "feature_indices": _feature_indices(
                        gdf, null_positions
                    ),
                }

            if (
                pd.api.types.is_string_dtype(series.dtype)
                or series.dtype == object
            ):
                blank_positions = [
                    position
                    for position, value in enumerate(series.tolist())
                    if isinstance(value, str) and value.strip() == ""
                ]

                if blank_positions:
                    blank_values[field_name] = {
                        "count": len(blank_positions),
                        "feature_indices": _feature_indices(
                            gdf, blank_positions
                        ),
                    }

        # Exact duplicate detection: all attributes plus geometry.
        exact_duplicates = {
            "duplicate_feature_indices": [],
            "groups": [],
        }

        if exact_enabled and len(gdf) > 1:
            disk_groups = _find_exact_duplicate_groups(gdf)

            exact_positions = sorted(
                position
                for group in disk_groups
                for position in group["positions"]
            )

            exact_duplicates = {
                "duplicate_feature_indices": _feature_indices(
                    gdf, exact_positions
                ),
                "groups": [
                    {
                        "feature_indices": _feature_indices(
                            gdf, group["positions"]
                        ),
                        "count": group["count"],
                    }
                    for group in disk_groups
                ],
            }

        # Selected-field duplicate detection.
        selected_duplicates = {
            "fields": selected_fields,
            "duplicate_feature_indices": [],
            "groups": [],
        }

        if selected_fields and len(gdf) > 1:
            comparison = gdf[selected_fields].copy().reset_index(drop=True)

            complete_key_mask = comparison.notna().all(axis=1)

            for field in selected_fields:
                if (
                    pd.api.types.is_string_dtype(comparison[field].dtype)
                    or comparison[field].dtype == object
                ):
                    complete_key_mask &= comparison[field].map(
                        lambda value: not (
                            isinstance(value, str) and value.strip() == ""
                        )
                    )

            eligible_positions = [
                position
                for position, eligible in enumerate(
                    complete_key_mask.tolist()
                )
                if eligible
            ]

            eligible_comparison = comparison.iloc[
                eligible_positions
            ].copy()

            eligible_duplicate_mask = eligible_comparison.duplicated(
                keep=False
            )

            duplicate_eligible_positions = [
                position
                for position, duplicated in enumerate(
                    eligible_duplicate_mask.tolist()
                )
                if duplicated
            ]

            selected_positions = [
                eligible_positions[position]
                for position in duplicate_eligible_positions
            ]

            selected_duplicates = {
                "fields": selected_fields,
                "duplicate_feature_indices": _feature_indices(
                    gdf, selected_positions
                ),
                "groups": _build_duplicate_groups(
                    eligible_comparison,
                    eligible_duplicate_mask,
                    gdf.iloc[eligible_positions],
                ),
            }

        issues_found = (
            len(missing_fields)
            + len(null_values)
            + len(blank_values)
            + len(exact_duplicates["groups"])
            + len(selected_duplicates["groups"])
        )

        status = "WARNING" if issues_found else "PASSED"

        result = {
            "module": "attribute_validation",
            "status": status,
            "total_features": total_features,
            "issues_found": issues_found,
            "details": {
                "profile": profile_name,
                "attributes": {
                    "missing_fields": missing_fields,
                    "null_values": null_values,
                    "blank_values": blank_values,
                },
                "duplicates": {
                    "exact": exact_duplicates,
                    "selected_fields": selected_duplicates,
                },
            },
        }

        logger.info(
            "Attribute validation completed: status=%s, issues=%s",
            status,
            issues_found,
        )

        return result

    except Exception as error:
        logger.exception(
            "Unexpected error during attribute validation"
        )
        return failed_result(str(error))
