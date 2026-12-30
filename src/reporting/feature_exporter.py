"""Export feature-level spatial QA results to GeoPackage and CSV."""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd


def _json_value(value: Any) -> str:
    """Serialize issue details safely for CSV and GeoPackage attributes."""
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(value)


def _layer_name(source_key: str, used: set[str]) -> str:
    """Create a valid, unique GeoPackage layer name."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", Path(source_key).stem).strip("_")
    name = name or "dataset"
    name = name[:50]
    candidate = name
    counter = 2
    while candidate.lower() in used:
        suffix = f"_{counter}"
        candidate = f"{name[:50-len(suffix)]}{suffix}"
        counter += 1
    used.add(candidate.lower())
    return candidate


def _positions_for_labels(index: pd.Index, labels: list) -> set[int]:
    """Resolve validator index labels to row positions, preserving duplicate labels."""
    positions_by_label: dict[Any, list[int]] = defaultdict(list)
    for position, label in enumerate(index.tolist()):
        try:
            positions_by_label[label].append(position)
        except TypeError:
            continue

    positions: set[int] = set()
    for label in labels:
        try:
            positions.update(positions_by_label.get(label, []))
        except TypeError:
            continue
    return positions


def _add_labels(
    issues: dict[int, list[dict]],
    gdf: gpd.GeoDataFrame,
    labels: list,
    code: str,
    detail: str,
) -> None:
    for position in _positions_for_labels(gdf.index, labels):
        issues[position].append({"code": code, "detail": detail})


def _add_all(
    issues: dict[int, list[dict]],
    count: int,
    code: str,
    detail: str,
) -> None:
    for position in range(count):
        issues[position].append({"code": code, "detail": detail})


def _collect_feature_issues(
    gdf: gpd.GeoDataFrame,
    validation_results: list[dict],
) -> dict[int, list[dict]]:
    """Reconstruct feature-level findings from existing validator results."""
    issues: dict[int, list[dict]] = defaultdict(list)
    count = len(gdf)

    for result in validation_results:
        module = result.get("module")
        details = result.get("details", {}) or {}

        if module == "geometry_validation":
            for key, code, description in (
                ("missing_geometries", "MISSING_GEOMETRY", "Geometry is missing."),
                ("empty_geometries", "EMPTY_GEOMETRY", "Geometry is empty."),
                ("invalid_geometries", "INVALID_GEOMETRY", "Geometry is invalid."),
            ):
                labels = details.get(key, {}).get("feature_indices", [])
                _add_labels(issues, gdf, labels, code, description)

        elif module == "attribute_validation":
            attributes = details.get("attributes", {}) or {}
            for field in attributes.get("missing_fields", []) or []:
                _add_all(
                    issues, count, "MISSING_REQUIRED_ATTRIBUTE",
                    f"Required attribute '{field}' is absent from the dataset.",
                )

            for group, code, description in (
                ("null_values", "NULL_ATTRIBUTE", "A configured required attribute is null."),
                ("blank_values", "BLANK_ATTRIBUTE", "A configured required attribute is blank."),
            ):
                for field, finding in (attributes.get(group, {}) or {}).items():
                    labels = finding.get("feature_indices", [])
                    _add_labels(
                        issues, gdf, labels, code,
                        f"Field '{field}': {description}",
                    )

            duplicates = details.get("duplicates", {}) or {}
            for duplicate_type, code in (
                ("exact", "EXACT_DUPLICATE"),
                ("selected_fields", "SELECTED_FIELD_DUPLICATE"),
            ):
                finding = duplicates.get(duplicate_type, {}) or {}
                labels = finding.get("duplicate_feature_indices", [])
                fields = finding.get("fields", [])
                field_text = f" Fields: {', '.join(map(str, fields))}." if fields else ""
                _add_labels(
                    issues, gdf, labels, code,
                    f"Feature belongs to a {duplicate_type.replace('_', ' ')} duplicate group.{field_text}",
                )

        elif module == "crs_schema_validation":
            crs = details.get("crs", {}) or {}
            for message in crs.get("issues", []) or []:
                _add_all(issues, count, "CRS_ISSUE", str(message))

            schema = details.get("schema", {}) or {}
            for field in schema.get("missing_fields", []) or []:
                _add_all(
                    issues, count, "MISSING_REQUIRED_FIELD",
                    f"Required field '{field}' is absent from the dataset.",
                )
            for mismatch in schema.get("type_mismatches", []) or []:
                _add_all(
                    issues, count, "FIELD_TYPE_MISMATCH",
                    f"Field '{mismatch.get('field')}' expected "
                    f"{mismatch.get('expected_type')}, received "
                    f"{mismatch.get('actual_type')}.",
                )
            for field in schema.get("unexpected_fields", []) or []:
                _add_all(
                    issues, count, "UNEXPECTED_FIELD",
                    f"Unexpected field '{field}' is present.",
                )

    return dict(issues)


def export_feature_results(
    pipeline_result: dict,
    loaded_layers: dict[str, gpd.GeoDataFrame],
    output_directory: str | Path = "data/output",
) -> dict:
    """
    Write clean_data.gpkg, flagged_issues.gpkg and flagged_issues.csv.

    A feature is clean only when no feature-level finding applies to it.
    Dataset-wide CRS/schema findings are applied to every feature in that
    dataset. AOI outside/intersection classifications are not automatically
    treated as failures.
    """
    output_path = Path(output_directory)
    output_path.mkdir(parents=True, exist_ok=True)

    clean_path = output_path / "clean_data.gpkg"
    flagged_path = output_path / "flagged_issues.gpkg"
    csv_path = output_path / "flagged_issues.csv"

    # Replace previous export files so stale layers/records cannot survive.
    for path in (clean_path, flagged_path, csv_path):
        if path.exists():
            path.unlink()

    csv_rows: list[dict] = []
    clean_count = 0
    flagged_count = 0
    clean_layers = 0
    flagged_layers = 0
    used_clean_names: set[str] = set()
    used_flagged_names: set[str] = set()

    datasets = pipeline_result.get("datasets", {})

    for source_key, gdf in loaded_layers.items():
        if not isinstance(gdf, gpd.GeoDataFrame):
            continue

        dataset_result = datasets.get(source_key, {})
        validation_results = dataset_result.get("validation_results", [])
        feature_issues = _collect_feature_issues(gdf, validation_results)

        clean_positions = [
            position for position in range(len(gdf))
            if position not in feature_issues
        ]
        flagged_positions = sorted(feature_issues)

        clean_gdf = gdf.iloc[clean_positions].copy()
        flagged_gdf = gdf.iloc[flagged_positions].copy()

        if not clean_gdf.empty:
            layer = _layer_name(source_key, used_clean_names)
            clean_gdf.to_file(
                clean_path, layer=layer, driver="GPKG",
                mode="w" if not clean_path.exists() else "a",
                index=False,
            )
            clean_layers += 1

        if not flagged_gdf.empty:
            layer = _layer_name(source_key, used_flagged_names)
            flagged_gdf = flagged_gdf.copy()
            flagged_gdf["qa_status"] = "FLAGGED"
            flagged_gdf["issue_codes"] = [
                ";".join(dict.fromkeys(item["code"] for item in feature_issues[pos]))
                for pos in flagged_positions
            ]
            flagged_gdf["issue_details"] = [
                _json_value(feature_issues[pos])
                for pos in flagged_positions
            ]
            flagged_gdf["source_file"] = source_key
            flagged_gdf["source_fid"] = [
                str(gdf.index[pos]) for pos in flagged_positions
            ]
            flagged_gdf.to_file(
                flagged_path, layer=layer, driver="GPKG",
                mode="w" if not flagged_path.exists() else "a",
                index=False,
            )
            flagged_layers += 1

            for position in flagged_positions:
                items = feature_issues[position]
                csv_rows.append({
                    "source_file": source_key,
                    "source_fid": str(gdf.index[position]),
                    "qa_status": "FLAGGED",
                    "issue_codes": ";".join(
                        dict.fromkeys(item["code"] for item in items)
                    ),
                    "issue_details": _json_value(items),
                })

        clean_count += len(clean_gdf)
        flagged_count += len(flagged_gdf)

    csv_fields = [
        "source_file", "source_fid", "qa_status",
        "issue_codes", "issue_details",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(csv_rows)

    return {
        "clean_data": str(clean_path),
        "flagged_issues": str(flagged_path),
        "flagged_issues_csv": str(csv_path),
        "clean_features": clean_count,
        "flagged_features": flagged_count,
        "clean_layers": clean_layers,
        "flagged_layers": flagged_layers,
    }
