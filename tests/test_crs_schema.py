import geopandas as gpd
from shapely.geometry import Point

from src.validation.crs_schema import validate_crs_schema


def create_config(tmp_path, profile):
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        f"""
validation:
  profiles:
    test_profile:
{profile}
""",
        encoding="utf-8",
    )
    return config_path


def create_dataset(crs="EPSG:4326"):
    return gpd.GeoDataFrame(
        {
            "asset_id": [1, 2],
            "asset_name": ["Asset A", "Asset B"],
        },
        geometry=[Point(10, 20), Point(30, 40)],
        crs=crs,
    )


VALID_PROFILE = """      expected_crs: "EPSG:4326"
      required_fields:
        asset_id: "integer"
        asset_name: "string"
      allow_extra_fields: true"""


def test_valid_crs_and_schema(tmp_path):
    gdf = create_dataset()
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "PASSED"
    assert result["total_features"] == 2
    assert result["issues_found"] == 0


def test_missing_crs(tmp_path):
    gdf = create_dataset(crs=None)
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert "Dataset has no defined CRS" in result["details"]["crs"]["issues"]


def test_crs_mismatch(tmp_path):
    gdf = create_dataset(crs="EPSG:3857")
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert len(result["details"]["crs"]["issues"]) == 1


def test_missing_required_field(tmp_path):
    gdf = create_dataset().drop(columns=["asset_name"])
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert result["details"]["schema"]["missing_fields"] == ["asset_name"]


def test_incorrect_field_type(tmp_path):
    gdf = create_dataset()
    gdf["asset_id"] = gdf["asset_id"].astype(float)
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert len(result["details"]["schema"]["type_mismatches"]) == 1


def test_unexpected_field(tmp_path):
    gdf = create_dataset()
    gdf["extra_notes"] = ["Note A", "Note B"]

    profile = """      expected_crs: "EPSG:4326"
      required_fields:
        asset_id: "integer"
        asset_name: "string"
      allow_extra_fields: false"""

    config = create_config(tmp_path, profile)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert result["details"]["schema"]["unexpected_fields"] == ["extra_notes"]


def test_unknown_profile(tmp_path):
    gdf = create_dataset()
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "unknown_profile", config)

    assert result["status"] == "FAILED"
    assert "error" in result["details"]


def test_original_dataset_is_not_modified(tmp_path):
    gdf = create_dataset()
    original = gdf.copy(deep=True)
    config = create_config(tmp_path, VALID_PROFILE)

    validate_crs_schema(gdf, "test_profile", config)

    assert gdf.equals(original)
    assert gdf.crs == original.crs


def test_empty_profile_is_rejected(tmp_path):
    gdf = create_dataset()
    config = create_config(tmp_path, "      {}")

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "FAILED"
    assert "expected_crs or required_fields" in result["details"]["error"]


def test_unsupported_field_type_is_rejected(tmp_path):
    gdf = create_dataset()
    profile = """      required_fields:
        asset_id: "currency"
      """
    config = create_config(tmp_path, profile)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "FAILED"
    assert "Unsupported expected data types" in result["details"]["error"]


def test_invalid_expected_crs_is_rejected(tmp_path):
    gdf = create_dataset()
    profile = """      expected_crs: "NOT_A_VALID_CRS"
      """
    config = create_config(tmp_path, profile)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "FAILED"
    assert "Invalid expected CRS" in result["details"]["error"]


def test_malformed_yaml_is_rejected(tmp_path):
    gdf = create_dataset()
    config = tmp_path / "config.yaml"
    config.write_text(
        "validation:\n  profiles:\n    test_profile: [invalid",
        encoding="utf-8",
    )

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "FAILED"
    assert "error" in result["details"]


def test_all_null_string_field_is_flagged(tmp_path):
    gdf = create_dataset()
    gdf["asset_name"] = [None, None]
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "WARNING"
    assert result["details"]["schema"]["type_mismatches"][0]["field"] == "asset_name"


def test_result_contract_has_exactly_five_keys(tmp_path):
    gdf = create_dataset()
    config = create_config(tmp_path, VALID_PROFILE)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert set(result.keys()) == {
        "module",
        "status",
        "total_features",
        "issues_found",
        "details",
    }

def test_profile_without_validation_rules_is_rejected(tmp_path):
    gdf = create_dataset()
    profile = """      expected_crs: null
      required_fields: {}
      allow_extra_fields: true"""

    config = create_config(tmp_path, profile)

    result = validate_crs_schema(gdf, "test_profile", config)

    assert result["status"] == "FAILED"
    assert "expected_crs or required_fields" in result["details"]["error"]
