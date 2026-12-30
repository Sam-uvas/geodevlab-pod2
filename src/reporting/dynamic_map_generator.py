from pathlib import Path
import math

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _safe_name(value):
    return "".join(
        character if character.isalnum() or character in "-_" else "_"
        for character in value
    ).strip("_")


def _geometry_result(dataset):
    for result in dataset.get("validation_results", []):
        if result.get("module") == "geometry_validation":
            return result
    return {}


def _load_layer(input_root, dataset_key):
    if "::" in dataset_key:
        relative_path, layer_name = dataset_key.rsplit("::", 1)
        return gpd.read_file(input_root / relative_path, layer=layer_name)

    return gpd.read_file(input_root / dataset_key)


def _project_layers(layers):
    usable = [frame for frame in layers if frame.crs is not None and not frame.empty]

    if not usable:
        return []

    combined = gpd.GeoDataFrame(
        geometry=[
            geometry
            for frame in usable
            for geometry in frame.geometry
            if geometry is not None and not geometry.is_empty
        ],
        crs=usable[0].crs,
    )

    target_crs = combined.estimate_utm_crs()

    if target_crs is None:
        target_crs = usable[0].crs

    return [
        frame.to_crs(target_crs)
        for frame in usable
        if frame.crs is not None
    ]


def _save(fig, path):
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _plot_coverage(datasets, output_path, title):
    fig, ax = plt.subplots(figsize=(12, 10))

    plotted = 0

    for name, frame in datasets:
        if frame.empty:
            continue

        sample = frame
        if len(sample) > 30000:
            sample = sample.iloc[
                list(range(0, len(sample), math.ceil(len(sample) / 30000)))
            ]

        sample.plot(
            ax=ax,
            markersize=0.5,
            linewidth=0.35,
            alpha=0.55,
            label=name,
        )
        plotted += 1

    ax.set_title(title, fontsize=17, fontweight="bold", loc="left")
    ax.set_axis_off()

    if plotted:
        ax.legend(loc="lower left", fontsize=8, frameon=True)
    else:
        ax.text(0.5, 0.5, "No mappable spatial features", ha="center")

    _save(fig, output_path)


def _plot_findings(datasets, output_path, title):
    fig, ax = plt.subplots(figsize=(12, 10))
    plotted = 0

    for name, frame, indices in datasets:
        valid_indices = [
            index for index in indices
            if isinstance(index, int) and 0 <= index < len(frame)
        ]

        if not valid_indices:
            continue

        findings = frame.iloc[valid_indices]
        findings = findings[
            findings.geometry.notna() & ~findings.geometry.is_empty
        ]

        if findings.empty:
            continue

        findings.plot(
            ax=ax,
            color="#D94841",
            edgecolor="#7F1D1D",
            linewidth=0.7,
            markersize=12,
            label=f"{name} ({len(findings)})",
        )
        plotted += len(findings)

    ax.set_title(title, fontsize=17, fontweight="bold", loc="left")
    ax.set_axis_off()

    if plotted:
        ax.legend(loc="lower left", fontsize=8, frameon=True)
    else:
        ax.text(
            0.5, 0.5,
            "No feature-level invalid geometry findings available",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )

    _save(fig, output_path)


def _plot_executive(datasets, pipeline_result, output_path, title):
    fig, ax = plt.subplots(figsize=(12, 10))

    for name, frame in datasets:
        if frame.empty:
            continue

        sample = frame
        if len(sample) > 15000:
            sample = sample.iloc[
                list(range(0, len(sample), math.ceil(len(sample) / 15000)))
            ]

        sample.plot(ax=ax, alpha=0.35, linewidth=0.25)

    metrics = (
        f"Overall status: {pipeline_result.get('overall_status', 'UNKNOWN')}\n"
        f"Features analysed: {pipeline_result.get('total_features', 0):,}\n"
        f"Issue entries: {pipeline_result.get('total_issues', 0):,}\n"
        f"Datasets/layers: {len(pipeline_result.get('datasets', {})):,}"
    )

    ax.text(
        0.02, 0.02, metrics,
        transform=ax.transAxes,
        fontsize=10,
        verticalalignment="bottom",
        bbox={"boxstyle": "round,pad=0.7", "facecolor": "white", "alpha": 0.9},
    )

    ax.set_title(title, fontsize=17, fontweight="bold", loc="left")
    ax.set_axis_off()

    _save(fig, output_path)


def _plot_aoi(datasets, aoi_path, output_path, title):
    aoi = gpd.read_file(aoi_path)

    if aoi.empty or aoi.crs is None:
        raise ValueError("AOI is empty or has no defined CRS")

    fig, ax = plt.subplots(figsize=(12, 10))
    aoi.plot(ax=ax, facecolor="none", edgecolor="#D94841", linewidth=1.8)

    for name, frame in datasets:
        if not frame.empty:
            frame.plot(ax=ax, alpha=0.25, linewidth=0.3, label=name)

    ax.set_title(title, fontsize=17, fontweight="bold", loc="left")
    ax.set_axis_off()
    ax.legend(loc="lower left", fontsize=8)

    _save(fig, output_path)


def generate_pipeline_maps(
    pipeline_result,
    input_directory,
    output_directory,
    aoi_path=None,
):
    """Generate data-driven GIS maps from completed pipeline results."""

    input_root = Path(input_directory).resolve()
    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)

    raw_layers = []
    skipped = []

    for dataset_key, dataset in pipeline_result.get("datasets", {}).items():
        try:
            frame = _load_layer(input_root, dataset_key)

            if frame.crs is None:
                skipped.append(f"{dataset_key}: undefined CRS")
                continue

            if frame.empty:
                skipped.append(f"{dataset_key}: empty layer")
                continue

            raw_layers.append((dataset_key, frame, dataset))

        except Exception as error:
            skipped.append(f"{dataset_key}: {error}")

    if not raw_layers:
        raise ValueError(
            "No spatial layers with a defined CRS could be mapped. "
            + "; ".join(skipped)
        )

    reference_crs = raw_layers[0][1].crs
    reference_layers = [
        frame.to_crs(reference_crs)
        for _, frame, _ in raw_layers
    ]

    combined = gpd.GeoDataFrame(
        geometry=[
            geometry
            for frame in reference_layers
            for geometry in frame.geometry
            if geometry is not None and not geometry.is_empty
        ],
        crs=reference_crs,
    )

    target_crs = combined.estimate_utm_crs() or reference_crs

    loaded = []
    findings = []

    for (dataset_key, original_frame, dataset), frame in zip(
        raw_layers, reference_layers
    ):
        projected_frame = frame.to_crs(target_crs)
        loaded.append((dataset_key, projected_frame))

        geometry_result = _geometry_result(dataset)
        details = geometry_result.get("details", {})
        invalid = details.get("invalid_geometries", {})
        indices = invalid.get("feature_indices", [])

        if indices:
            findings.append((dataset_key, projected_frame, indices))

    if not loaded:
        raise ValueError(
            "No spatial layers with a defined CRS could be mapped. "
            + "; ".join(skipped)
        )

    title = Path(input_root).name.replace("_", " ").title()

    coverage_path = output_root / "01_spatial_coverage.png"
    findings_path = output_root / "02_geometry_findings.png"
    executive_path = output_root / "03_executive_overview.png"

    _plot_coverage(
        loaded,
        coverage_path,
        f"{title} | Spatial Coverage",
    )

    _plot_findings(
        findings,
        findings_path,
        f"{title} | Invalid Geometry Findings",
    )

    _plot_executive(
        loaded,
        pipeline_result,
        executive_path,
        f"{title} | Executive Spatial QA Overview",
    )

    generated = {
        "spatial_coverage": str(coverage_path),
        "geometry_findings": str(findings_path),
        "executive_overview": str(executive_path),
    }

    if aoi_path is not None:
        aoi_path = Path(aoi_path)

        if aoi_path.exists():
            aoi_output = output_root / "04_aoi_compliance.png"
            _plot_aoi(
                loaded,
                aoi_path,
                aoi_output,
                f"{title} | AOI Spatial Overview",
            )
            generated["aoi_overview"] = str(aoi_output)

    return {
        "generated_maps": generated,
        "skipped_datasets": skipped,
    }
