import csv

import geopandas as gpd
from shapely.geometry import Point, Polygon

from src.reporting.feature_exporter import export_feature_results


def make_gdf(geometries, values=None, index=None):
    if values is None:
        values = list(range(len(geometries)))

    return gpd.GeoDataFrame(
        {"asset_id": values, "geometry": geometries},
        geometry="geometry",
        crs="EPSG:4326",
        index=index,
    )


def make_pipeline_result(source_key, validation_results=None):
    return {
        "datasets": {
            source_key: {
                "validation_results": validation_results or [],
            }
        }
    }


def test_valid_features_are_exported_as_clean(tmp_path):
    source = "sample.gpkg"
    gdf = make_gdf([Point(10, 20), Point(11, 21)])

    result = export_feature_results(
        make_pipeline_result(source),
        {source: gdf},
        tmp_path,
    )

    assert result["clean_features"] == 2
    assert result["flagged_features"] == 0
    assert result["clean_layers"] == 1
    assert (tmp_path / "clean_data.gpkg").exists()
    assert (tmp_path / "flagged_issues.csv").exists()
    assert not (tmp_path / "flagged_issues.gpkg").exists()


def test_invalid_geometry_is_exported_as_flagged(tmp_path):
    source = "sample.gpkg"

    invalid_polygon = Polygon([
        (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
    ])

    gdf = make_gdf(
        [Point(10, 20), invalid_polygon],
        index=[100, 200],
    )

    validation = [{
        "module": "geometry_validation",
        "details": {
            "invalid_geometries": {
                "feature_indices": [200]
            }
        }
    }]

    result = export_feature_results(
        make_pipeline_result(source, validation),
        {source: gdf},
        tmp_path,
    )

    assert result["clean_features"] == 1
    assert result["flagged_features"] == 1

    flagged = gpd.read_file(
        tmp_path / "flagged_issues.gpkg"
    )

    assert len(flagged) == 1
    assert flagged.iloc[0]["source_fid"] == "200"
    assert flagged.iloc[0]["qa_status"] == "FLAGGED"
    assert "INVALID_GEOMETRY" in flagged.iloc[0]["issue_codes"]


def test_missing_required_field_flags_all_features(tmp_path):
    source = "sample.gpkg"
    gdf = make_gdf([Point(10, 20), Point(11, 21)])

    validation = [{
        "module": "attribute_validation",
        "details": {
            "attributes": {
                "missing_fields": ["asset_name"]
            }
        }
    }]

    result = export_feature_results(
        make_pipeline_result(source, validation),
        {source: gdf},
        tmp_path,
    )

    assert result["clean_features"] == 0
    assert result["flagged_features"] == 2

    flagged = gpd.read_file(
        tmp_path / "flagged_issues.gpkg"
    )

    assert len(flagged) == 2
    assert flagged["issue_codes"].str.contains(
        "MISSING_REQUIRED_ATTRIBUTE"
    ).all()


def test_multiple_issue_codes_are_preserved(tmp_path):
    source = "sample.gpkg"

    invalid_polygon = Polygon([
        (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
    ])

    gdf = make_gdf(
        [Point(10, 20), invalid_polygon],
        index=[10, 20],
    )

    validation = [
        {
            "module": "geometry_validation",
            "details": {
                "invalid_geometries": {
                    "feature_indices": [20]
                }
            }
        },
        {
            "module": "attribute_validation",
            "details": {
                "attributes": {
                    "null_values": {
                        "asset_id": {
                            "count": 1,
                            "feature_indices": [20],
                        }
                    }
                },
                "duplicates": {
                    "exact": {
                        "duplicate_feature_indices": [20]
                    }
                }
            }
        },
    ]

    export_feature_results(
        make_pipeline_result(source, validation),
        {source: gdf},
        tmp_path,
    )

    flagged = gpd.read_file(
        tmp_path / "flagged_issues.gpkg"
    )

    codes = set(flagged.iloc[0]["issue_codes"].split(";"))

    assert codes == {
        "INVALID_GEOMETRY",
        "NULL_ATTRIBUTE",
        "EXACT_DUPLICATE",
    }


def test_multiple_layers_receive_unique_output_names(tmp_path):
    first_key = "sample.gpkg::points"
    second_key = "sample.gpkg::lines"

    first = make_gdf([Point(10, 20)])
    second = make_gdf([Point(11, 21)])

    result = export_feature_results(
        {
            "datasets": {
                first_key: {"validation_results": []},
                second_key: {"validation_results": []},
            }
        },
        {
            first_key: first,
            second_key: second,
        },
        tmp_path,
    )

    assert result["clean_features"] == 2
    assert result["clean_layers"] == 2

    from pyogrio import list_layers

    layers = list_layers(tmp_path / "clean_data.gpkg")

    assert len(layers) == 2
    assert layers[0][0].lower() != layers[1][0].lower()


def test_empty_input_creates_csv_without_feature_records(tmp_path):
    result = export_feature_results(
        {"datasets": {}},
        {},
        tmp_path,
    )

    assert result["clean_features"] == 0
    assert result["flagged_features"] == 0
    assert result["clean_layers"] == 0
    assert result["flagged_layers"] == 0

    csv_path = tmp_path / "flagged_issues.csv"

    assert csv_path.exists()

    with csv_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as file:
        rows = list(csv.DictReader(file))

    assert rows == []
