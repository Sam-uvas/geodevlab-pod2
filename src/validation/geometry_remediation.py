from __future__ import annotations

from collections.abc import Iterable
from math import isfinite

import geopandas as gpd
import shapely


VALID_CLASSIFICATIONS = {
    "NOT_REQUIRED",
    "SAFE_CANDIDATE",
    "REVIEW_REQUIRED",
    "REPAIR_FAILED",
}


def _flatten_components(geometry):
    """Recursively extract individual geometry components."""
    if geometry is None or geometry.is_empty:
        return []

    if hasattr(geometry, "geoms"):
        components = []
        for part in geometry.geoms:
            components.extend(_flatten_components(part))
        return components

    return [geometry]


def _polygonal_area(geometry):
    """Calculate the combined area of polygon components."""
    return sum(
        component.area
        for component in _flatten_components(geometry)
        if component.geom_type == "Polygon"
    )


def _component_statistics(geometry):
    """Count polygon, line and point components."""
    components = _flatten_components(geometry)

    lines = [
        part for part in components
        if part.geom_type in ("LineString", "LinearRing")
    ]

    points = [
        part for part in components
        if part.geom_type == "Point"
    ]

    polygons = [
        part for part in components
        if part.geom_type == "Polygon"
    ]

    return {
        "polygon_component_count": len(polygons),
        "line_remnant_count": len(lines),
        "line_remnant_length_m": sum(part.length for part in lines),
        "point_remnant_count": len(points),
    }


def _resolve_area_crs(gdf, area_crs=None):
    """Resolve an explicit or locally estimated measurement CRS."""
    if area_crs is None:
        try:
            area_crs = gdf.estimate_utm_crs()
        except Exception as error:
            raise ValueError(
                "Could not estimate a suitable local UTM CRS. "
                "Supply an explicit projected area_crs."
            ) from error

        if area_crs is None:
            raise ValueError(
                "Could not estimate a suitable local UTM CRS. "
                "Supply an explicit projected area_crs."
            )

    return _validate_area_crs(gdf, area_crs)


def _validate_area_crs(gdf, area_crs):
    """Require a valid projected CRS with metre units."""
    try:
        crs = gpd.GeoSeries(
            [],
            crs=gdf.crs,
        ).to_crs(area_crs).crs
    except Exception as error:
        raise ValueError(f"Invalid area CRS: {area_crs}") from error

    if not crs.is_projected:
        raise ValueError(
            f"Area CRS must be projected, not geographic: {area_crs}"
        )

    axes = crs.axis_info[:2]

    if (
        len(axes) < 2
        or any(
            axis.unit_conversion_factor is None
            or abs(axis.unit_conversion_factor - 1.0) > 1e-9
            for axis in axes
        )
    ):
        raise ValueError(
            f"Area CRS must use metres for horizontal measurements: {area_crs}"
        )

    return crs


def preview_geometry_repairs(
    gdf: gpd.GeoDataFrame,
    feature_indices: Iterable | None = None,
    area_crs: str | None = None,
    area_tolerance_percent: float = 1.0,
    source_id_field: str = "osm_id",
) -> gpd.GeoDataFrame:
    """
    Preview invalid geometry repairs without modifying the source dataset.

    Geometry repair and measurement are tracked independently.

    The complete make_valid result is retained, including non-polygonal
    components. Measurement failures do not invalidate successful repairs.
    """

    if not isinstance(gdf, gpd.GeoDataFrame):
        raise TypeError("gdf must be a GeoDataFrame")

    if gdf.crs is None:
        raise ValueError("The input GeoDataFrame must have a CRS")

    if not isinstance(area_tolerance_percent, (int, float)):
        raise TypeError("area_tolerance_percent must be numeric")

    if (
        isinstance(area_tolerance_percent, bool)
        or not isfinite(area_tolerance_percent)
        or area_tolerance_percent < 0
    ):
        raise ValueError(
            "area_tolerance_percent must be a finite non-negative number"
        )

    if gdf.empty:
        return gpd.GeoDataFrame(
            columns=["geometry"],
            geometry="geometry",
            crs=gdf.crs,
        )

    area_crs_object = _resolve_area_crs(gdf, area_crs)

    selected_indices = (
        set(feature_indices)
        if feature_indices is not None
        else None
    )

    records = []
    repaired_geometries = []

    for index, row in gdf.iterrows():
        if (
            selected_indices is not None
            and index not in selected_indices
        ):
            continue

        original = row.geometry

        if original is None or original.is_empty:
            continue

        if shapely.is_valid(original):
            continue

        source_id = (
            row[source_id_field]
            if source_id_field in gdf.columns
            else None
        )

        original_reason = shapely.is_valid_reason(original)
        original_type = original.geom_type

        # Stage 1: Geometry repair.
        try:
            repaired = shapely.make_valid(original)

            if repaired is None or repaired.is_empty:
                raise ValueError("Repair produced an empty geometry")

            if not shapely.is_valid(repaired):
                raise ValueError("Repaired geometry is still invalid")

        except Exception as error:
            repaired = original

            record = {
                "source_index": index,
                "source_id": source_id,
                "original_type": original_type,
                "repaired_type": None,
                "validity_reason": original_reason,
                "repair_status": "FAILED",
                "measurement_status": "NOT_ATTEMPTED",
                "repaired_valid": False,
                "original_area_m2": None,
                "repaired_polygon_area_m2": None,
                "area_difference_m2": None,
                "area_change_percent": None,
                "polygon_component_count": None,
                "line_remnant_count": None,
                "line_remnant_length_m": None,
                "point_remnant_count": None,
                "classification": "REPAIR_FAILED",
                "repair_error": str(error),
                "measurement_error": None,
            }

            records.append(record)
            repaired_geometries.append(repaired)
            continue

        # Stage 2: Measurement. A failure here must not undo the repair.
        try:
            original_projected = gpd.GeoSeries(
                [original],
                crs=gdf.crs,
            ).to_crs(area_crs_object).iloc[0]

            repaired_projected = gpd.GeoSeries(
                [repaired],
                crs=gdf.crs,
            ).to_crs(area_crs_object).iloc[0]

            original_area = original_projected.area
            repaired_area = _polygonal_area(repaired_projected)

            area_difference = repaired_area - original_area

            area_change_percent = (
                abs(area_difference) / abs(original_area) * 100
                if original_area != 0
                else None
            )

            statistics = _component_statistics(repaired_projected)

            same_type = repaired.geom_type == original_type

            no_remnants = (
                statistics["line_remnant_count"] == 0
                and statistics["point_remnant_count"] == 0
            )

            within_tolerance = (
                area_change_percent is not None
                and area_change_percent <= area_tolerance_percent
            )

            if same_type and no_remnants and within_tolerance:
                classification = "SAFE_CANDIDATE"
            else:
                classification = "REVIEW_REQUIRED"

            if classification not in VALID_CLASSIFICATIONS:
                raise ValueError(
                    f"Unexpected repair classification: {classification}"
                )

            record = {
                "source_index": index,
                "source_id": source_id,
                "original_type": original_type,
                "repaired_type": repaired.geom_type,
                "validity_reason": original_reason,
                "repair_status": "SUCCESS",
                "measurement_status": "SUCCESS",
                "repaired_valid": True,
                "original_area_m2": original_area,
                "repaired_polygon_area_m2": repaired_area,
                "area_difference_m2": area_difference,
                "area_change_percent": area_change_percent,
                **statistics,
                "classification": classification,
                "repair_error": None,
                "measurement_error": None,
            }

        except Exception as error:
            record = {
                "source_index": index,
                "source_id": source_id,
                "original_type": original_type,
                "repaired_type": repaired.geom_type,
                "validity_reason": original_reason,
                "repair_status": "SUCCESS",
                "measurement_status": "FAILED",
                "repaired_valid": True,
                "original_area_m2": None,
                "repaired_polygon_area_m2": None,
                "area_difference_m2": None,
                "area_change_percent": None,
                "polygon_component_count": None,
                "line_remnant_count": None,
                "line_remnant_length_m": None,
                "point_remnant_count": None,
                "classification": "REVIEW_REQUIRED",
                "repair_error": None,
                "measurement_error": str(error),
            }

        records.append(record)
        repaired_geometries.append(repaired)

    return gpd.GeoDataFrame(
        records,
        geometry=repaired_geometries,
        crs=gdf.crs,
    )
