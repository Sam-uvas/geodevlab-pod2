
from pathlib import Path
import geopandas as gpd
from src.common.logger import setup_logger
from src.config_loader import load_config

CONFIG_PATH = Path("config/config.yaml")
config = load_config(CONFIG_PATH)

logger = setup_logger(
    log_directory=config["logging"]["directory"],
    log_file_name=config["logging"]["filename"],
    log_level=config["logging"]["level"]
)


def load_spatial_data(file_path):

    file_path = Path(file_path)

    logger.info(f"Loading spatial dataset from: {file_path}")

    # Check whether the file exists
    if not file_path.exists():
        raise FileNotFoundError(
            f"Spatial dataset not found: {file_path}"
        )

    # Check supported file formats
    supported_formats = {
        extension.lower()
        for extension in config["input"]["supported_formats"]
    }

    if file_path.suffix.lower() not in supported_formats:
        raise ValueError(
            f"Unsupported file format: {file_path.suffix}. "
            f"Supported formats are: {supported_formats}"
        )

    # Read the spatial dataset using GeoPandas
    try:
        gdf = gpd.read_file(file_path)
        logger.info(f"Successfully loaded spatial dataset with {len(gdf)} records.")

    except Exception as error:
        logger.exception(
            f"Failed to read spatial dataset from {file_path}"
        )
        raise RuntimeError(
            f"Could not read spatial dataset: {file_path}"
        ) from error

    return gdf

def discover_spatial_files(input_directory=None, recursive=None):
    """
    Discover spatial files in the input directory based on configuration.
    """
    if recursive is not None and not isinstance(recursive, bool):
        raise TypeError("recursive must be True or False.")

    if input_directory is None:
        input_directory = config["input"]["directory"]

    input_directory = Path(input_directory)

    logger.info(
        f"Discovering spatial files in directory: {input_directory}"
    )

    # Check whether the input directory exists
    if not input_directory.exists():
        raise FileNotFoundError(
            f"Input directory not found: {input_directory}"
        )

    # Check whether the path is a directory
    if not input_directory.is_dir():
        raise NotADirectoryError(
            f"Input path is not a directory: {input_directory}"
        )

    # Retrieve supported file formats
    supported_formats = {
        extension.lower()
        for extension in config["input"]["supported_formats"]
    }

    # Retrieve recursive setting
    if recursive is None:
        recursive = config["input"]["recursive"]

    spatial_files = []

    # Choose the appropriate search method
    if recursive:
        files_to_check = input_directory.rglob("*")
    else:
        files_to_check = input_directory.iterdir()

    # Examine each item and collect supported spatial files
    for file_path in files_to_check:
        if file_path.is_file() and file_path.suffix.lower() in supported_formats:
            spatial_files.append(file_path)

    logger.info(
        f"Discovered {len(spatial_files)} supported spatial dataset(s)."
    )

    return spatial_files


def load_all_spatial_data(input_directory=None, recursive=None):
    """
    Discover and load spatial files and their individual layers.

    Preserves the legacy file-level loaded dictionary while exposing
    every spatial layer through loaded_layers.
    """

    root_directory = Path(
        input_directory
        if input_directory is not None
        else config["input"]["directory"]
    ).resolve()

    spatial_files = discover_spatial_files(
        input_directory=input_directory,
        recursive=recursive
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
                layers = load_spatial_layers(file_path)

                if not layers:
                    raise ValueError(
                        f"No spatial layers found in {file_path}"
                    )

                # Preserve the legacy file-level result.
                first_layer = next(iter(layers.values()))
                loaded_datasets[dataset_key] = first_layer

                # Expose every layer independently.
                for layer_name, gdf in layers.items():
                    if len(layers) == 1:
                        layer_key = dataset_key
                    else:
                        layer_key = f"{dataset_key}::{layer_name}"

                    loaded_layers[layer_key] = gdf

                total_layers_loaded += len(layers)

            else:
                dataset = load_spatial_data(file_path)

                loaded_datasets[dataset_key] = dataset
                loaded_layers[dataset_key] = dataset

                total_layers_loaded += 1

        except Exception as error:
            failed_datasets[dataset_key] = str(error)
            logger.exception(
                "Failed to load %s: %s",
                dataset_key,
                error
            )

    return {
        "total_discovered": len(spatial_files),
        "total_loaded": len(loaded_datasets),
        "total_failed": len(failed_datasets),
        "total_layers_loaded": total_layers_loaded,
        "loaded": loaded_datasets,
        "loaded_layers": loaded_layers,
        "failed": failed_datasets
    }


def load_spatial_layers(file_path):
    """
    Load every spatial layer from a GeoPackage.

    Returns:
        dict: Layer names mapped to their GeoDataFrames.
    """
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

        loaded_layers = {}

        for layer_name in layer_information["name"]:
            logger.info(
                "Loading layer '%s' from %s",
                layer_name,
                file_path,
            )

            loaded_layers[layer_name] = gpd.read_file(
                file_path,
                layer=layer_name,
            )

        logger.info(
            "Successfully loaded %s layer(s) from %s",
            len(loaded_layers),
            file_path,
        )

        return loaded_layers

    except Exception as error:
        logger.exception(
            "Failed to load layers from %s",
            file_path,
        )
        raise RuntimeError(
            f"Could not load spatial layers: {file_path}"
        ) from error
