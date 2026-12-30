import geopandas as gpd
import pytest
from shapely.geometry import Polygon, MultiPolygon

from src.validation.geometry_remediation import preview_geometry_repairs


def make_invalid_polygon():
    # Bow-tie polygon with a self-intersection.
    return Polygon([
        (28.20, -25.70),
        (28.22, -25.68),
        (28.20, -25.68),
        (28.22, -25.70),
        (28.20, -25.70),
    ])


def make_test_gdf():
    invalid = make_invalid_polygon()
    valid = Polygon([
        (28.24, -25.70),
        (28.26, -25.70),
        (28.26, -25.68),
        (28.24, -25.68),
        (28.24, -25.70),
    ])

    return gpd.GeoDataFrame(
        {"osm_id": [100, 200]},
        geometry=[invalid, valid],
        crs="EPSG:4326",
    )


def test_invalid_geometry_is_repaired():
    result = preview_geometry_repairs(make_test_gdf())

    assert len(result) == 1
    assert result.iloc[0]["source_id"] == 100
    assert bool(result.iloc[0]["repaired_valid"]) is True


def test_valid_geometry_is_not_included():
    result = preview_geometry_repairs(make_test_gdf())

    assert 200 not in result["source_id"].tolist()


def test_original_dataset_is_not_modified():
    gdf = make_test_gdf()
    original = gdf.geometry.iloc[0].wkt

    preview_geometry_repairs(gdf)

    assert gdf.geometry.iloc[0].wkt == original


def test_repair_result_preserves_source_identifier():
    result = preview_geometry_repairs(make_test_gdf())

    assert result.iloc[0]["source_id"] == 100
    assert result.iloc[0]["source_index"] == 0


def test_invalid_tolerance_is_rejected():
    with pytest.raises(ValueError):
        preview_geometry_repairs(
            make_test_gdf(),
            area_tolerance_percent=-1,
        )


def test_missing_crs_is_rejected():
    gdf = make_test_gdf().set_crs(None, allow_override=True)

    with pytest.raises(ValueError):
        preview_geometry_repairs(gdf)


def test_repaired_output_has_a_valid_geometry():
    result = preview_geometry_repairs(make_test_gdf())

    assert result.geometry.is_valid.all()


def test_repair_classification_is_valid():
    result = preview_geometry_repairs(make_test_gdf())

    assert result.iloc[0]["classification"] in {
        "SAFE_CANDIDATE",
        "REVIEW_REQUIRED",
        "REPAIR_FAILED",
    }


def test_empty_dataset_returns_empty_preview():
    gdf = gpd.GeoDataFrame(
        {"osm_id": []},
        geometry=gpd.GeoSeries([], crs="EPSG:4326"),
        crs="EPSG:4326",
    )

    result = preview_geometry_repairs(gdf)

    assert result.empty
    assert result.crs == gdf.crs


def test_unknown_feature_index_returns_empty_preview():
    result = preview_geometry_repairs(
        make_test_gdf(),
        feature_indices=[999],
    )

    assert result.empty


def test_invalid_area_crs_is_rejected():
    with pytest.raises(ValueError, match="Invalid area CRS"):
        preview_geometry_repairs(
            make_test_gdf(),
            area_crs="EPSG:999999",
        )


def test_missing_source_id_field_is_handled():
    gdf = make_test_gdf().drop(columns=["osm_id"])

    result = preview_geometry_repairs(gdf)

    assert len(result) == 1
    assert result.iloc[0]["source_id"] is None


def test_zero_area_geometry_requires_review():
    # Symmetric bow-tie in a projected CRS: its original planar area is zero.
    zero_area = Polygon([
        (500000, 7150000),
        (500002, 7150002),
        (500000, 7150002),
        (500002, 7150000),
        (500000, 7150000),
    ])

    gdf = gpd.GeoDataFrame(
        {"osm_id": [100]},
        geometry=[zero_area],
        crs="EPSG:32735",
    )

    result = preview_geometry_repairs(
        gdf,
        area_crs="EPSG:32735",
    )

    repaired = result.iloc[0]

    assert repaired["original_area_m2"] == 0
    assert repaired["classification"] == "REVIEW_REQUIRED"

def test_duplicate_index_labels_preserve_matching_features():
    gdf = make_test_gdf()
    gdf.index = [5, 5]

    result = preview_geometry_repairs(
        gdf,
        feature_indices=[5],
    )

    assert len(result) == 1
    assert result.iloc[0]["source_id"] == 100


def test_duplicate_index_labels_select_all_matching_invalid_features():
    invalid_1 = make_invalid_polygon()
    invalid_2 = Polygon([
        (28.28, -25.70),
        (28.30, -25.68),
        (28.28, -25.68),
        (28.30, -25.70),
        (28.28, -25.70),
    ])

    gdf = gpd.GeoDataFrame(
        {"osm_id": [100, 300]},
        geometry=[invalid_1, invalid_2],
        crs="EPSG:4326",
        index=[5, 5],
    )

    result = preview_geometry_repairs(
        gdf,
        feature_indices=[5],
    )

    assert len(result) == 2
    assert set(result["source_id"]) == {100, 300}


def test_geographic_area_crs_is_rejected():
    with pytest.raises(ValueError, match="projected"):
        preview_geometry_repairs(
            make_test_gdf(),
            area_crs="EPSG:4326",
        )


def test_measurement_failure_does_not_mark_successful_repair_as_failed(
    monkeypatch,
):
    import src.validation.geometry_remediation as remediation

    def simulate_measurement_failure(geometry):
        raise RuntimeError("Simulated area measurement failure")

    monkeypatch.setattr(
        remediation,
        "_polygonal_area",
        simulate_measurement_failure,
    )

    result = remediation.preview_geometry_repairs(make_test_gdf())

    repaired = result.iloc[0]

    assert repaired["repair_status"] == "SUCCESS"
    assert repaired["measurement_status"] == "FAILED"
    assert bool(repaired["repaired_valid"]) is True
    assert repaired["classification"] == "REVIEW_REQUIRED"
    assert repaired["repair_error"] is None
    assert "Simulated area measurement failure" in repaired["measurement_error"]
    assert repaired.geometry.is_valid
