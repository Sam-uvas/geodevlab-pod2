import logging
from pathlib import Path

import geopandas as gpd

from src.config_loader import load_config

logger = logging.getLogger("geodevlab_pod2")


def _get_config(config_path="config/config.yaml"):
    """Load configuration when a loader operation is requested."""
    return load_config(config_path)


def load_spatial_data(
    file_path,
    config_path="config/config.yaml",
):
    """Load one supported spatial dataset."""
    file_path = Path(file_path)
    config = _get_config(config_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Spatial dataset not found: {file_path}"
        )

    supported_formats = {
        extension.lower()
        for extension in config["input"]["supported_formats"]
    }

    if file_path.suffix.lower() not in supported_formats:
        raise ValueError(
            f"Unsupported file format: {file_path.suffix}. "
            f"Supported formats are: {supported_formats}"
        )

    logger.info("Loading spatial dataset from: %s", file_path)

    try:
        gdf = gpd.read_file(file_path)
        logger.info(
            "Successfully loaded spatial dataset with %s records.",
            len(gdf),
        )
        return gdf

    except Exception as error:
        logger.exception(
            "Failed to read spatial dataset from %s",
            file_path,
        )
        raise RuntimeError(
            f"Could not read spatial dataset: {file_path}"
        ) from error


def discover_spatial_files(
    input_directory=None,
    recursive=None,
    config_path="config/config.yaml",
):
    """Discover supported spatial files."""
    config = _get_config(config_path)

    if recursive is not None and not isinstance(recursive, bool):
        raise TypeError("recursive must be True or False.")

    if input_directory is None:
        input_directory = config["input"]["directory"]

    input_directory = Path(input_directory)

    if not input_directory.exists():
        raise FileNotFoundError(
            f"Input directory not found: {input_directory}"
        )

    if not input_directory.is_dir():
        raise NotADirectoryError(
            f"Input path is not a directory: {input_directory}"
        )

    supported_formats = {
        extension.lower()
        for extension in config["input"]["supported_formats"]
    }

    if recursive is None:
        recursive = config["input"]["recursive"]

    files_to_check = (
        input_directory.rglob("*")
        if recursive
        else input_directory.iterdir()
    )

    spatial_files = sorted(
        (
            path for path in files_to_check
            if path.is_file()
            and path.suffix.lower() in supported_formats
        ),
        key=lambda path: path.as_posix().lower(),
    )

    logger.info(
        "Discovered %s supported spatial dataset(s).",
        len(spatial_files),
    )

    return spatial_files


def load_spatial_layers(
    file_path,
    config_path="config/config.yaml",
):
    """Load every spatial layer from a GeoPackage."""
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Spatial dataset not found: {file_path}"
        )

    if file_path.suffix.lower() != ".gpkg":
        raise ValueError(
            "load_spatial_layers only supports GeoPackage files."
        )

    try:
        layer_information = gpd.list_layers(file_path)

        if layer_information.empty:
            raise ValueError(
                f"No spatial layers found in: {file_path}"
            )

        return {
            layer_name: gpd.read_file(
                file_path,
                layer=layer_name,
            )
            for layer_name in layer_information["name"]
        }

    except Exception as error:
        logger.exception(
            "Failed to load layers from %s",
            file_path,
        )
        raise RuntimeError(
            f"Could not load spatial layers: {file_path}"
        ) from error


def load_all_spatial_data(
    input_directory=None,
    recursive=None,
    config_path="config/config.yaml",
):
    """Discover and load files and individual GeoPackage layers."""
    config = _get_config(config_path)

    root_directory = Path(
        input_directory
        if input_directory is not None
        else config["input"]["directory"]
    ).resolve()

    spatial_files = discover_spatial_files(
        input_directory=input_directory,
        recursive=recursive,
        config_path=config_path,
    )

    if not spatial_files:
        logger.warning("No supported spatial datasets found.")

    loaded_datasets = {}
    loaded_layers = {}
    failed_datasets = {}
    total_layers_loaded = 0

    for file_path in spatial_files:
        dataset_key = file_path.resolve().relative_to(
            root_directory
        ).as_posix()

        try:
            if file_path.suffix.lower() == ".gpkg":
                layers = load_spatial_layers(
                    file_path,
                    config_path=config_path,
                )

                if not layers:
                    raise ValueError(
                        f"No spatial layers found in {file_path}"
                    )

                loaded_datasets[dataset_key] = next(
                    iter(layers.values())
                )

                for layer_name, gdf in layers.items():
                    layer_key = (
                        dataset_key
                        if len(layers) == 1
                        else f"{dataset_key}::{layer_name}"
                    )
                    loaded_layers[layer_key] = gdf

                total_layers_loaded += len(layers)

            else:
                dataset = load_spatial_data(
                    file_path,
                    config_path=config_path,
                )

                loaded_datasets[dataset_key] = dataset
                loaded_layers[dataset_key] = dataset
                total_layers_loaded += 1

        except Exception as error:
            failed_datasets[dataset_key] = str(error)
            logger.exception(
                "Failed to load %s: %s",
                dataset_key,
                error,
            )

    return {
        "total_discovered": len(spatial_files),
        "total_loaded": len(loaded_datasets),
        "total_failed": len(failed_datasets),
        "total_layers_loaded": total_layers_loaded,
        "loaded": loaded_datasets,
        "loaded_layers": loaded_layers,
        "failed": failed_datasets,
    }
