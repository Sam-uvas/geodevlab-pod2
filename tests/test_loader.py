import geopandas as gpd
import pytest
from shapely.geometry import Point
from src.ingestion.loader import (
    load_spatial_data,
    load_all_spatial_data
)

def test_load_spatial_data (tmp_path):
    # Creatw a temporary GeoPackage file

    dataset_path = tmp_path/"sample.gpkg"

    #create a small spatial dataset with a point
    sample_data = gpd.GeoDataFrame(
        {"name": ["test location"]},
        geometry = [Point (7.5, 9.0)],
        crs = "EPSG:4326"
    )
    # save the sample dataset
    sample_data.to_file(dataset_path, driver="GPKG")

    #Load the dataset using our loader function
    loaded_data = load_spatial_data(dataset_path)

    #check that the dataset loaded correctly
    assert len(loaded_data) == 1
    assert loaded_data.iloc[0]["name"] == "test location"
    assert loaded_data.crs.to_epsg() == 4326

def test_missing_file_raises_error(tmp_path):
    missing_file = tmp_path/"missing_file.gpkg"
    with pytest.raises(FileNotFoundError):
        load_spatial_data(missing_file)

def test_unsupported_file_format_raises_error(tmp_path):
    unsupported_file = tmp_path/"unsupported_file.txt"
    unsupported_file.touch()
    with pytest.raises(ValueError):
        load_spatial_data(unsupported_file)

def test_unreadable_file_raises_error(tmp_path):
    invalid_file = tmp_path/"invalid_file.gpkg"

    #create an empty file to simulate an unreadable dataset
    invalid_file.write_text("This is not a valid spatial dataset")
    with pytest.raises(RuntimeError, match="Could not read spatial dataset"):
        load_spatial_data(invalid_file)

def test_load_all_spatial_data(tmp_path):

    # Create a temporary input directory
    input_directory = tmp_path / "input"
    input_directory.mkdir()

    # Create a valid spatial dataset
    valid_file = input_directory / "roads.gpkg"

    sample_data = gpd.GeoDataFrame(
        {"name": ["test road"]},
        geometry=[Point(7.5, 9.0)],
        crs="EPSG:4326"
    )

    sample_data.to_file(valid_file, driver="GPKG")

    # Create an invalid spatial dataset
    invalid_file = input_directory / "buildings.gpkg"
    invalid_file.write_text(
        "This is not a valid spatial dataset",
        encoding="utf-8"
    )

    # Run the batch loader
    results = load_all_spatial_data(
        input_directory=input_directory,
        recursive=False
    )

    # Check the successful dataset
    assert "roads.gpkg" in results["loaded"]
    assert len(results["loaded"]["roads.gpkg"]) == 1

    # Check the failed dataset
    assert "buildings.gpkg" in results["failed"]
        # Check the processing summary
    assert results["total_discovered"] == 2
    assert results["total_loaded"] == 1
    assert results["total_failed"] == 1
def test_load_all_spatial_data_with_empty_directory(tmp_path):

    # Create an empty input directory
    input_directory = tmp_path / "empty_input"
    input_directory.mkdir()

    # Run the batch loader
    results = load_all_spatial_data(
        input_directory=input_directory,
        recursive=False
    )

    # Confirm that no datasets were loaded or failed
    assert results["loaded"] == {}
    assert results["failed"] == {}
        # Check the processing summary
    assert results["total_discovered"] == 0
    assert results["total_loaded"] == 0
    assert results["total_failed"] == 0
def test_empty_directory_logs_warning(tmp_path, caplog):

    input_directory = tmp_path / "empty_input"
    input_directory.mkdir()

    with caplog.at_level("WARNING"):
        load_all_spatial_data(
            input_directory=input_directory,
            recursive=False
        )

    assert "No supported spatial datasets found." in caplog.text

def test_load_all_spatial_data_preserves_duplicate_filenames(tmp_path):
    input_directory = tmp_path / "input"

    roads_directory = input_directory / "roads"
    buildings_directory = input_directory / "buildings"

    roads_directory.mkdir(parents=True)
    buildings_directory.mkdir(parents=True)

    roads_file = roads_directory / "assets.gpkg"
    buildings_file = buildings_directory / "assets.gpkg"

    roads_data = gpd.GeoDataFrame(
        {"name": ["road dataset"]},
        geometry=[Point(10, 20)],
        crs="EPSG:4326"
    )

    buildings_data = gpd.GeoDataFrame(
        {"name": ["building dataset"]},
        geometry=[Point(30, 40)],
        crs="EPSG:4326"
    )

    roads_data.to_file(roads_file, driver="GPKG")
    buildings_data.to_file(buildings_file, driver="GPKG")

    results = load_all_spatial_data(
        input_directory=input_directory,
        recursive=True
    )

    assert results["total_discovered"] == 2
    assert results["total_loaded"] == 2
    assert results["total_failed"] == 0

    assert "roads/assets.gpkg" in results["loaded"]
    assert "buildings/assets.gpkg" in results["loaded"]

    assert (
        results["loaded"]["roads/assets.gpkg"].iloc[0]["name"]
        == "road dataset"
    )

    assert (
        results["loaded"]["buildings/assets.gpkg"].iloc[0]["name"]
        == "building dataset"
    )


def test_load_spatial_layers_loads_all_layers(tmp_path):
    from src.ingestion.loader import load_spatial_layers

    gpkg_path = tmp_path / "multi_layer.gpkg"

    points = gpd.GeoDataFrame(
        {"name": ["Point A", "Point B"]},
        geometry=[Point(10, 20), Point(30, 40)],
        crs="EPSG:4326",
    )

    roads = gpd.GeoDataFrame(
        {"name": ["Road A"]},
        geometry=[Point(50, 60)],
        crs="EPSG:4326",
    )

    points.to_file(
        gpkg_path,
        layer="points",
        driver="GPKG",
    )

    roads.to_file(
        gpkg_path,
        layer="roads",
        driver="GPKG",
        mode="a",
    )

    layers = load_spatial_layers(gpkg_path)

    assert set(layers) == {"points", "roads"}
    assert len(layers["points"]) == 2
    assert len(layers["roads"]) == 1
    assert layers["points"].crs.to_epsg() == 4326
    assert layers["roads"].crs.to_epsg() == 4326


def test_load_spatial_layers_rejects_unsupported_format(tmp_path):
    from src.ingestion.loader import load_spatial_layers

    unsupported_file = tmp_path / "data.geojson"
    unsupported_file.touch()

    with pytest.raises(ValueError, match="only supports GeoPackage"):
        load_spatial_layers(unsupported_file)


def test_load_spatial_layers_missing_file_raises_error(tmp_path):
    from src.ingestion.loader import load_spatial_layers

    missing_file = tmp_path / "missing.gpkg"

    with pytest.raises(FileNotFoundError):
        load_spatial_layers(missing_file)
