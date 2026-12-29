import geopandas as gpd
import yaml
from shapely.geometry import Point

from src.reporting.pipeline import run_validation_pipeline


def create_config(tmp_path):
    config_path = tmp_path / "config.yaml"

    config = {
        "input": {
            "directory": str(tmp_path / "input"),
            "supported_formats": [".shp", ".gpkg", ".geojson"],
            "recursive": False,
        },
        "validation": {
            "profiles": {
                "test_profile": {
                    "expected_crs": "EPSG:4326",
                    "required_fields": {
                        "asset_id": "integer",
                        "asset_name": "string",
                    },
                    "allow_extra_fields": True,
                    "duplicate_detection": {
                        "exact": True,
                        "fields": ["asset_id"],
                    },
                }
            }
        }
    }

    config_path.write_text(
        yaml.safe_dump(config),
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


def create_input_directory(tmp_path):
    input_directory = tmp_path / "input"
    input_directory.mkdir()
    return input_directory


def test_valid_pipeline_passes_all_modules(tmp_path):
    input_directory = create_input_directory(tmp_path)
    config_path = create_config(tmp_path)

    create_dataset().to_file(
        input_directory / "assets.gpkg",
        driver="GPKG",
    )

    result = run_validation_pipeline(
        profile_name="test_profile",
        input_directory=input_directory,
        config_path=config_path,
    )

    assert result["overall_status"] == "PASSED"
    assert result["total_discovered"] == 1
    assert result["total_loaded"] == 1
    assert result["total_load_failures"] == 0
    assert result["total_features"] == 3
    assert result["total_issues"] == 0

    dataset_result = result["datasets"]["assets.gpkg"]

    assert dataset_result["status"] == "PASSED"
    assert len(dataset_result["validation_results"]) == 3


def test_invalid_aoi_path_fails_aoi_analysis(tmp_path):
    input_directory = create_input_directory(tmp_path)
    config_path = create_config(tmp_path)

    create_dataset().to_file(
        input_directory / "assets.gpkg",
        driver="GPKG",
    )

    result = run_validation_pipeline(
        profile_name="test_profile",
        input_directory=input_directory,
        aoi_path=tmp_path / "missing_aoi.gpkg",
        config_path=config_path,
    )

    assert result["overall_status"] == "FAILED"

    dataset_result = result["datasets"]["assets.gpkg"]
    geometry_result = dataset_result["validation_results"][2]
    aoi_result = geometry_result["details"]["aoi_analysis"]

    assert dataset_result["status"] == "FAILED"
    assert aoi_result["status"] == "FAILED"
    assert "error" in aoi_result["details"]


def test_unreadable_spatial_file_is_reported(tmp_path):
    input_directory = create_input_directory(tmp_path)
    config_path = create_config(tmp_path)

    broken_file = input_directory / "broken.gpkg"
    broken_file.write_text(
        "This is not a valid GeoPackage.",
        encoding="utf-8",
    )

    result = run_validation_pipeline(
        profile_name="test_profile",
        input_directory=input_directory,
        config_path=config_path,
    )

    assert result["overall_status"] == "FAILED"
    assert result["total_discovered"] == 1
    assert result["total_loaded"] == 0
    assert result["total_load_failures"] == 1

    dataset_result = result["datasets"]["broken.gpkg"]

    assert dataset_result["status"] == "FAILED"
    assert dataset_result["validation_results"][0]["module"] == "data_ingestion"


def test_empty_input_directory_returns_warning(tmp_path):
    input_directory = create_input_directory(tmp_path)
    config_path = create_config(tmp_path)

    result = run_validation_pipeline(
        profile_name="test_profile",
        input_directory=input_directory,
        config_path=config_path,
    )

    assert result["overall_status"] == "WARNING"
    assert result["total_discovered"] == 0
    assert result["total_loaded"] == 0
    assert result["total_features"] == 0
    assert result["datasets"] == {}


def test_empty_profile_name_is_rejected(tmp_path):
    result_directory = create_input_directory(tmp_path)

    try:
        run_validation_pipeline(
            profile_name=" ",
            input_directory=result_directory,
        )
    except ValueError as error:
        assert "profile_name must be a non-empty string" in str(error)
    else:
        raise AssertionError("An empty profile name should raise ValueError")

def test_validation_and_reporting_integration(tmp_path):
    from src.reporting.pipeline import run_validation_and_report

    input_directory = create_input_directory(tmp_path)
    config_path = create_config(tmp_path)
    output_directory = tmp_path / "reports"

    create_dataset().to_file(
        input_directory / "assets.gpkg",
        driver="GPKG",
    )

    result = run_validation_and_report(
        profile_name="test_profile",
        input_directory=input_directory,
        config_path=config_path,
        output_directory=output_directory,
    )

    pipeline_result = result["pipeline_result"]
    report_paths = result["report_paths"]

    assert pipeline_result["overall_status"] == "PASSED"

    assert (output_directory / "summary_report.json").exists()
    assert (output_directory / "detailed_report.json").exists()

    assert report_paths["summary_report"].endswith("summary_report.json")
    assert report_paths["detailed_report"].endswith("detailed_report.json")
