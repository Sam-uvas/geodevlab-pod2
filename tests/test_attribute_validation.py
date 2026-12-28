import geopandas as gpd
import yaml
from shapely.geometry import Point

from src.validation.attribute_validation import validate_attributes


def create_config(tmp_path, profile):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump({
            "validation": {
                "profiles": {
                    "test_profile": profile
                }
            }
        }),
        encoding="utf-8",
    )
    return config_path


def create_dataset():
    return gpd.GeoDataFrame(
        {
            "asset_id": [1, 2, 3],
            "asset_name": ["Road A", "Road B", "Road C"],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
            Point(50, 60),
        ],
        crs="EPSG:4326",
    )


def test_valid_attributes_pass(tmp_path):
    gdf = create_dataset()
    config = create_config(
        tmp_path,
        {
            "required_fields": {
                "asset_id": "integer",
                "asset_name": "string",
            }
        },
    )

    result = validate_attributes(gdf, "test_profile", config)

    assert result["status"] == "PASSED"
    assert result["total_features"] == 3
    assert result["issues_found"] == 0


def test_missing_required_field_is_reported(tmp_path):
    gdf = create_dataset().drop(columns=["asset_name"])
    config = create_config(
        tmp_path,
        {"required_fields": {"asset_name": "string"}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert result["details"]["attributes"]["missing_fields"] == ["asset_name"]


def test_null_values_are_reported(tmp_path):
    gdf = create_dataset()
    gdf.loc[1, "asset_name"] = None
    config = create_config(
        tmp_path,
        {"required_fields": {"asset_name": "string"}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    null_result = result["details"]["attributes"]["null_values"]["asset_name"]

    assert result["status"] == "WARNING"
    assert null_result["count"] == 1
    assert null_result["feature_indices"] == [1]


def test_blank_and_whitespace_values_are_reported(tmp_path):
    gdf = create_dataset()
    gdf.loc[0, "asset_name"] = ""
    gdf.loc[2, "asset_name"] = "   "
    config = create_config(
        tmp_path,
        {"required_fields": {"asset_name": "string"}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    blank_result = result["details"]["attributes"]["blank_values"]["asset_name"]

    assert result["status"] == "WARNING"
    assert blank_result["count"] == 2
    assert blank_result["feature_indices"] == [0, 2]


def test_exact_duplicates_are_detected(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [1, 1, 2],
            "asset_name": ["Road A", "Road A", "Road B"],
        },
        geometry=[
            Point(10, 20),
            Point(10, 20),
            Point(30, 40),
        ],
        crs="EPSG:4326",
    )
    config = create_config(
        tmp_path,
        {"duplicate_detection": {"exact": True}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    exact = result["details"]["duplicates"]["exact"]

    assert result["status"] == "WARNING"
    assert exact["duplicate_feature_indices"] == [0, 1]
    assert exact["groups"] == [
        {"feature_indices": [0, 1], "count": 2}
    ]


def test_different_geometries_are_not_exact_duplicates(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [1, 1],
            "asset_name": ["Road A", "Road A"],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
        ],
        crs="EPSG:4326",
    )
    config = create_config(
        tmp_path,
        {"duplicate_detection": {"exact": True}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    exact = result["details"]["duplicates"]["exact"]

    assert exact["duplicate_feature_indices"] == []
    assert exact["groups"] == []


def test_selected_field_duplicates_are_detected(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [100, 100, 200],
            "asset_name": ["Road A", "Road B", "Road C"],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
            Point(50, 60),
        ],
        crs="EPSG:4326",
    )
    config = create_config(
        tmp_path,
        {"duplicate_detection": {"fields": ["asset_id"]}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    selected = result["details"]["duplicates"]["selected_fields"]

    assert result["status"] == "WARNING"
    assert selected["duplicate_feature_indices"] == [0, 1]
    assert selected["groups"] == [
        {"feature_indices": [0, 1], "count": 2}
    ]


def test_incomplete_selected_keys_are_excluded(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [None, None, 100],
            "asset_name": ["Road A", "Road B", "Road C"],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
            Point(50, 60),
        ],
        crs="EPSG:4326",
    )
    config = create_config(
        tmp_path,
        {"duplicate_detection": {"fields": ["asset_id"]}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    selected = result["details"]["duplicates"]["selected_fields"]

    assert selected["duplicate_feature_indices"] == []
    assert selected["groups"] == []


def test_original_dataset_is_not_modified(tmp_path):
    gdf = create_dataset()
    original = gdf.copy(deep=True)
    config = create_config(
        tmp_path,
        {
            "required_fields": {"asset_name": "string"},
            "duplicate_detection": {
                "exact": True,
                "fields": ["asset_id"],
            },
        },
    )

    validate_attributes(gdf, "test_profile", config)

    assert gdf.equals(original)
    assert gdf.crs == original.crs


def test_unknown_profile_returns_failed(tmp_path):
    gdf = create_dataset()
    config = create_config(
        tmp_path,
        {"required_fields": {"asset_id": "integer"}},
    )

    result = validate_attributes(gdf, "unknown_profile", config)

    assert result["status"] == "FAILED"
    assert "error" in result["details"]


def test_result_contract_has_exactly_five_keys(tmp_path):
    gdf = create_dataset()
    config = create_config(
        tmp_path,
        {"required_fields": {"asset_id": "integer"}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    assert set(result.keys()) == {
        "module",
        "status",
        "total_features",
        "issues_found",
        "details",
    }

def test_selected_duplicates_with_repeated_index_labels(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [100, 100, 200],
            "asset_name": ["Road A", "Road B", "Road C"],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
            Point(50, 60),
        ],
        crs="EPSG:4326",
        index=[5, 5, 8],
    )

    config = create_config(
        tmp_path,
        {"duplicate_detection": {"fields": ["asset_id"]}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    selected = result["details"]["duplicates"]["selected_fields"]

    assert result["status"] == "WARNING"
    assert selected["duplicate_feature_indices"] == [5, 5]
    assert selected["groups"][0]["count"] == 2


def test_exact_duplicates_with_missing_geometry(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [100, 100],
            "asset_name": ["Road A", "Road A"],
        },
        geometry=[None, None],
        crs="EPSG:4326",
    )

    config = create_config(
        tmp_path,
        {"duplicate_detection": {"exact": True}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    exact = result["details"]["duplicates"]["exact"]

    assert result["status"] == "WARNING"
    assert exact["duplicate_feature_indices"] == [0, 1]
    assert exact["groups"][0]["count"] == 2


def test_blank_selected_keys_are_excluded_from_duplicates(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": ["", "   ", "100", "100"],
            "asset_name": ["Road A", "Road B", "Road C", "Road D"],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
            Point(50, 60),
            Point(70, 80),
        ],
        crs="EPSG:4326",
    )

    config = create_config(
        tmp_path,
        {"duplicate_detection": {"fields": ["asset_id"]}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    selected = result["details"]["duplicates"]["selected_fields"]

    assert selected["duplicate_feature_indices"] == [2, 3]
    assert selected["groups"][0]["count"] == 2

def test_profile_with_no_enabled_checks_returns_failed(tmp_path):
    gdf = create_dataset()

    config = create_config(
        tmp_path,
        {
            "required_fields": {},
            "duplicate_detection": {
                "exact": False,
                "fields": [],
            },
        },
    )

    result = validate_attributes(gdf, "test_profile", config)

    assert result["status"] == "FAILED"
    assert "at least one" in result["details"]["error"]

def test_multiple_selected_duplicate_groups_are_reported(tmp_path):
    gdf = gpd.GeoDataFrame(
        {
            "asset_id": [100, 100, 200, 200, 300],
            "asset_name": [
                "Road A",
                "Road B",
                "Road C",
                "Road D",
                "Road E",
            ],
        },
        geometry=[
            Point(10, 20),
            Point(30, 40),
            Point(50, 60),
            Point(70, 80),
            Point(90, 100),
        ],
        crs="EPSG:4326",
    )

    config = create_config(
        tmp_path,
        {"duplicate_detection": {"fields": ["asset_id"]}},
    )

    result = validate_attributes(gdf, "test_profile", config)

    selected = result["details"]["duplicates"]["selected_fields"]

    assert result["status"] == "WARNING"
    assert selected["duplicate_feature_indices"] == [0, 1, 2, 3]
    assert len(selected["groups"]) == 2
    assert [group["count"] for group in selected["groups"]] == [2, 2]
    assert result["issues_found"] == 2
