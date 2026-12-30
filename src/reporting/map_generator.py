"""Generate presentation maps from the completed Lagos validation run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import matplotlib
import pyogrio

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from pyproj import CRS


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AOI = ROOT / "data/aoi/lagos_aoi.gpkg"
DEFAULT_INPUT = ROOT / "data/input/lagos/lagos_osm.gpkg"
DEFAULT_OUTPUT = ROOT / "data/output/lagos_state_boundary_validation/maps"
DEFAULT_SUMMARY = ROOT / "data/output/lagos_state_boundary_validation/summary_report.json"
DEFAULT_DETAILED = ROOT / "data/output/lagos_state_boundary_validation/detailed_report.json"

MAP_CRS = CRS.from_epsg(32631)
LAYER_NAMES = ("points", "lines", "multilinestrings", "multipolygons", "other_relations")
EXPECTED_FEATURES = {
    "points": 12_539,
    "lines": 71_754,
    "multilinestrings": 37,
    "multipolygons": 986_120,
    "other_relations": 78,
}
COLORS = {
    "navy": "#17324D",
    "teal": "#168C83",
    "teal_light": "#B8DDD7",
    "orange": "#DB7A32",
    "red": "#B94343",
    "ink": "#263746",
    "muted": "#657786",
    "grid": "#DCE5E9",
    "white": "#FFFFFF",
}
LAYER_COLORS = {
    "points": COLORS["navy"],
    "lines": COLORS["teal"],
    "multilinestrings": COLORS["orange"],
    "multipolygons": COLORS["teal_light"],
    "other_relations": COLORS["ink"],
}
RELATIONSHIP_COLORS = {
    "within_aoi": COLORS["teal"],
    "intersecting_aoi": COLORS["orange"],
    "outside_aoi": COLORS["red"],
}
DISPLAY_NAMES = {
    "points": "Points",
    "lines": "Lines",
    "multilinestrings": "Multilinestrings",
    "multipolygons": "Multipolygons",
    "other_relations": "Other relations",
}


def evenly_spaced_indices(total: int, limit: int) -> list[int]:
    """Return deterministic, evenly spaced zero-based positions."""
    if total < 0 or limit < 0:
        raise ValueError("total and limit must be non-negative")
    if total == 0 or limit == 0:
        return []
    if total <= limit:
        return list(range(total))
    if limit == 1:
        return [(total - 1) // 2]
    return [(position * (total - 1)) // (limit - 1) for position in range(limit)]


def validate_report_metrics(summary: dict[str, Any], detailed: dict[str, Any]) -> None:
    """Fail closed if the supplied reports do not match the verified run."""
    expected_overall = ("WARNING", 1_070_528, 8)
    actual_overall = (
        summary.get("overall_status"),
        summary.get("total_features"),
        summary.get("total_issues"),
    )
    if actual_overall != expected_overall:
        raise ValueError(f"Summary report metrics differ from verified results: {actual_overall}")
    if detailed.get("overall_status") != "WARNING" or detailed.get("total_features") != 1_070_528:
        raise ValueError("Detailed report overall metrics differ from verified results")

    summary_datasets = summary.get("datasets", {})
    detailed_datasets = detailed.get("datasets", {})
    for layer, expected_count in EXPECTED_FEATURES.items():
        key = f"lagos_osm.gpkg::{layer}"
        summary_data = summary_datasets.get(key)
        detailed_data = detailed_datasets.get(key)
        if summary_data is None or detailed_data is None:
            raise ValueError(f"Validation reports are missing the {layer} dataset")
        if summary_data.get("total_features") != expected_count:
            raise ValueError(f"Unexpected feature count for {layer}")
        if detailed_data.get("total_features") != expected_count:
            raise ValueError(f"Detailed feature count differs for {layer}")
        expected_status = "WARNING" if layer == "multipolygons" else "PASSED"
        expected_issues = 8 if layer == "multipolygons" else 0
        if summary_data.get("status") != expected_status:
            raise ValueError(f"Unexpected summary status for {layer}")
        if summary_data.get("total_issues") != expected_issues:
            raise ValueError(f"Unexpected summary issue count for {layer}")
        if detailed_data.get("status") != expected_status:
            raise ValueError(f"Detailed dataset status differs for {layer}")
        if detailed_data.get("total_issues") != expected_issues:
            raise ValueError(f"Detailed issue count differs for {layer}")
        results = {item.get("module"): item for item in detailed_data.get("validation_results", [])}
        for module in ("crs_schema_validation", "attribute_validation"):
            if results.get(module, {}).get("status") != "PASSED":
                raise ValueError(f"{module} did not pass for {layer}")

        if results.get("geometry_validation", {}).get("status") != expected_status:
            raise ValueError(f"Unexpected geometry status for {layer}")

        aoi = summary_data.get("aoi_analysis", {})
        if any(name not in aoi for name in ("within_aoi", "intersecting_aoi", "outside_aoi", "excluded_features")):
            raise ValueError(f"Summary AOI counts are incomplete for {layer}")
        detailed_aoi = results["geometry_validation"].get("details", {}).get("aoi_analysis", {}).get("details", {})
        for category in ("within_aoi", "intersecting_aoi", "outside_aoi", "excluded_features"):
            if detailed_aoi.get(category, {}).get("count") != aoi[category]:
                raise ValueError(f"Summary and detailed AOI counts differ for {layer}/{category}")

    multipolygons = detailed_datasets["lagos_osm.gpkg::multipolygons"]
    geometry = next(
        item for item in multipolygons["validation_results"]
        if item.get("module") == "geometry_validation"
    )
    invalid = geometry.get("details", {}).get("invalid_geometries", {})
    invalid_features = invalid.get("features", [])
    if invalid.get("count") != 4 or len(invalid_features) != 4:
        raise ValueError("Expected four feature-level invalid multipolygon findings")
    if geometry.get("issues_found") != 4:
        raise ValueError("Unexpected geometry issue count in detailed report")


def _read_fids(source: Path, layer: str, feature_indices: list[int]) -> gpd.GeoDataFrame:
    """Read only requested rows, translating validation indices to GeoPackage FIDs."""
    if not feature_indices:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    frame = pyogrio.read_dataframe(
        source,
        layer=layer,
        fids=[int(index) + 1 for index in feature_indices],
    )
    if len(frame) != len(feature_indices):
        raise ValueError(f"Could not retrieve all requested {layer} feature FIDs")
    return frame


def _project(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    if frame.crs is None:
        raise ValueError("A source layer has no CRS")
    return frame.to_crs(MAP_CRS)


def _aoi_geometry(aoi_path: Path) -> gpd.GeoDataFrame:
    layers = gpd.list_layers(aoi_path)
    if layers.empty:
        raise ValueError(f"No AOI layer found in {aoi_path}")
    frame = gpd.read_file(aoi_path, layer=layers.iloc[0]["name"])
    if frame.empty or frame.crs is None:
        raise ValueError("The replacement AOI has no usable geometry or CRS")
    return _project(frame)


def _setup_figure(title: str, subtitle: str, size: tuple[float, float] = (12, 9)):
    fig, ax = plt.subplots(figsize=size, facecolor=COLORS["white"])
    fig.subplots_adjust(left=0.07, right=0.94, bottom=0.12, top=0.84)
    fig.suptitle(title, x=0.07, y=0.95, ha="left", color=COLORS["navy"],
                 fontsize=21, fontweight="bold")
    fig.text(0.07, 0.905, subtitle, ha="left", color=COLORS["muted"], fontsize=10)
    ax.set_facecolor("#F6F9FA")
    ax.set_axis_off()
    return fig, ax


def _set_extent(ax, frames: list[gpd.GeoDataFrame], pad: float = 0.08) -> None:
    bounds = [frame.total_bounds for frame in frames if not frame.empty]
    if not bounds:
        raise ValueError("No geometries are available to establish map extent")
    min_x = min(bound[0] for bound in bounds)
    min_y = min(bound[1] for bound in bounds)
    max_x = max(bound[2] for bound in bounds)
    max_y = max(bound[3] for bound in bounds)
    width = max(max_x - min_x, 1)
    height = max(max_y - min_y, 1)
    margin = max(width, height) * pad
    ax.set_xlim(min_x - margin, max_x + margin)
    ax.set_ylim(min_y - margin, max_y + margin)
    ax.set_aspect("equal", adjustable="box")


def _north_arrow(ax) -> None:
    ax.annotate("N", xy=(0.94, 0.89), xytext=(0.94, 0.80), xycoords="axes fraction",
                textcoords="axes fraction", ha="center", va="center",
                color=COLORS["navy"], fontsize=11, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": COLORS["navy"], "lw": 1.5})


def _scale_bar(ax) -> None:
    min_x, max_x = ax.get_xlim()
    min_y, max_y = ax.get_ylim()
    width_km = (max_x - min_x) / 1000
    target = width_km * 0.16
    magnitude = 10 ** int(len(str(max(1, int(target)))) - 1)
    normalized = target / magnitude
    step = 1 if normalized < 1.5 else 2 if normalized < 3.5 else 5 if normalized < 7.5 else 10
    bar_km = step * magnitude
    x_start = min_x + (max_x - min_x) * 0.055
    x_end = x_start + bar_km * 1000
    y = min_y + (max_y - min_y) * 0.065
    ax.plot([x_start, x_end], [y, y], color=COLORS["navy"], lw=3, solid_capstyle="butt", zorder=20)
    ax.plot([x_start, x_start], [y - 100, y + 100], color=COLORS["navy"], lw=1.2, zorder=20)
    ax.plot([x_end, x_end], [y - 100, y + 100], color=COLORS["navy"], lw=1.2, zorder=20)
    label = f"{bar_km:g} km"
    ax.text((x_start + x_end) / 2, y + (max_y - min_y) * 0.012, label,
            ha="center", va="bottom", color=COLORS["navy"], fontsize=8,
            bbox={"facecolor": COLORS["white"], "edgecolor": "none", "alpha": 0.88, "pad": 2})


def _map_footer(fig, source_text: str) -> None:
    fig.text(0.07, 0.055, f"Map CRS: UTM zone 31N (EPSG:32631)  |  {source_text}",
             ha="left", color=COLORS["muted"], fontsize=8)


def _panel_text(panel, x: float, y: float, text: str, **kwargs) -> None:
    panel.text(x, y, text, transform=panel.transAxes, **kwargs)


def _save_map(fig, output: Path, filename: str) -> Path:
    path = output / filename
    fig.savefig(path, dpi=300, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)
    return path


def _sample_frame(source: Path, layer: str, total: int, limit: int) -> gpd.GeoDataFrame:
    return _project(_read_fids(source, layer, evenly_spaced_indices(total, limit)))


def _plot_layer(frame: gpd.GeoDataFrame, ax, layer: str, *, zorder: int = 2) -> None:
    if frame.empty:
        return
    usable = frame.loc[frame.geometry.notna() & ~frame.geometry.is_empty]
    if layer == "multipolygons":
        usable = usable.loc[usable.geometry.is_valid]
        if not usable.empty:
            usable.plot(ax=ax, color=COLORS["teal_light"], edgecolor=COLORS["teal"],
                        linewidth=0.18, alpha=0.55, zorder=zorder, rasterized=True)
    elif layer in ("lines", "multilinestrings"):
        usable.plot(ax=ax, color=LAYER_COLORS[layer], linewidth=0.45 if layer == "lines" else 1.2,
                    alpha=0.72, zorder=zorder, rasterized=True)
    elif layer == "points":
        usable.plot(ax=ax, color=LAYER_COLORS[layer], markersize=2, alpha=0.62,
                    zorder=zorder, rasterized=True)


def _load_report_data(summary_path: Path, detailed_path: Path):
    with summary_path.open(encoding="utf-8") as stream:
        summary = json.load(stream)
    with detailed_path.open(encoding="utf-8") as stream:
        detailed = json.load(stream)
    validate_report_metrics(summary, detailed)
    return summary, detailed


def _build_aoi_map(aoi: gpd.GeoDataFrame, output: Path) -> Path:
    fig, ax = _setup_figure("Lagos State Area of Interest", "Replacement administrative boundary used for the final validation run")
    aoi.plot(ax=ax, color=COLORS["teal_light"], edgecolor=COLORS["navy"], linewidth=1.8,
             alpha=0.72, zorder=3)
    _set_extent(ax, [aoi], pad=0.1)
    _north_arrow(ax)
    _scale_bar(ax)
    ax.legend(handles=[Patch(facecolor=COLORS["teal_light"], edgecolor=COLORS["navy"],
                             label="Lagos State AOI boundary")],
              loc="upper left", frameon=True, facecolor=COLORS["white"], edgecolor=COLORS["grid"], fontsize=9)
    _map_footer(fig, "Source: data/aoi/lagos_aoi.gpkg")
    return _save_map(fig, output, "01_lagos_state_aoi.png")


def _build_coverage_map(source: Path, aoi: gpd.GeoDataFrame, output: Path) -> Path:
    limits = {"points": 2_500, "lines": 3_000, "multilinestrings": 37,
              "multipolygons": 5_000, "other_relations": 78}
    frames = {
        layer: _sample_frame(source, layer, EXPECTED_FEATURES[layer], limits[layer])
        for layer in LAYER_NAMES
    }
    fig, ax = _setup_figure("OSM Spatial Dataset Coverage", "Five source layers shown over the replacement Lagos AOI")
    for layer in ("multipolygons", "lines", "multilinestrings", "points"):
        _plot_layer(frames[layer], ax, layer, zorder=2 + LAYER_NAMES.index(layer))
    relation_frame = frames["other_relations"]
    if not relation_frame.empty:
        relation_points = relation_frame.copy()
        relation_points.geometry = relation_points.geometry.representative_point()
        relation_points.plot(ax=ax, color=COLORS["ink"], marker="^", markersize=20,
                             alpha=0.9, zorder=8, rasterized=True)
    aoi.plot(ax=ax, facecolor="none", edgecolor=COLORS["navy"], linewidth=1.35, zorder=10)
    _set_extent(ax, [aoi, *frames.values()], pad=0.055)
    _north_arrow(ax)
    _scale_bar(ax)
    legend_handles = [
        Patch(facecolor=COLORS["teal_light"], edgecolor=COLORS["teal"], label="Multipolygons (5,000 sampled)"),
        Line2D([], [], color=COLORS["teal"], lw=1.5, label="Lines (3,000 sampled)"),
        Line2D([], [], color=COLORS["orange"], lw=1.8, label="Multilinestrings (37; all)"),
        Line2D([], [], color=COLORS["navy"], marker="o", lw=0, markersize=4, label="Points (2,500 sampled)"),
        Line2D([], [], color=COLORS["ink"], marker="^", lw=0, markersize=6, label="Other relations (78; representative points)"),
        Line2D([], [], color=COLORS["navy"], lw=1.5, label="AOI boundary"),
    ]
    ax.legend(handles=legend_handles, loc="upper left", ncol=2, fontsize=8,
              frameon=True, facecolor=COLORS["white"], edgecolor=COLORS["grid"])
    fig.text(0.07, 0.079,
             "Deterministic, evenly spaced source-row samples; sampled layers are not complete coverage. Other-relations symbols mark representative points.",
             ha="left", color=COLORS["muted"], fontsize=8)
    _map_footer(fig, "Source: data/input/lagos/lagos_osm.gpkg; AOI: data/aoi/lagos_aoi.gpkg")
    return _save_map(fig, output, "02_osm_spatial_dataset_coverage.png")


def _build_geometry_map(source: Path, aoi: gpd.GeoDataFrame, detailed: dict[str, Any], output: Path) -> Path:
    dataset = detailed["datasets"]["lagos_osm.gpkg::multipolygons"]
    result = next(item for item in dataset["validation_results"] if item.get("module") == "geometry_validation")
    invalid_features = result["details"]["invalid_geometries"]["features"]
    indices = [int(item["feature_index"]) for item in invalid_features]
    invalid = _project(_read_fids(source, "multipolygons", indices))
    source_ids = [str(value) for value in invalid["osm_id"].tolist()]
    expected_ids = [str(item["source_id"]) for item in invalid_features]
    if source_ids != expected_ids:
        raise ValueError(f"Retrieved invalid feature IDs {source_ids} differ from report {expected_ids}")

    fig, ax = _setup_figure("Geometry Quality Findings", "Confirmed invalid multipolygons reported by final geometry validation")
    aoi.boundary.plot(ax=ax, color=COLORS["navy"], linewidth=0.7, alpha=0.35, zorder=1)
    invalid.plot(ax=ax, facecolor="#F5B28A", edgecolor=COLORS["red"], linewidth=1.6,
                 alpha=0.78, zorder=4)
    marker_points = invalid.geometry.representative_point()
    ax.scatter(marker_points.x, marker_points.y, color=COLORS["red"], edgecolor=COLORS["white"],
               linewidth=0.8, s=36, zorder=6)
    for point, source_id in zip(marker_points, source_ids):
        ax.annotate(source_id, (point.x, point.y), xytext=(5, 6), textcoords="offset points",
                    fontsize=8, color=COLORS["navy"], fontweight="bold",
                    bbox={"facecolor": COLORS["white"], "edgecolor": "none", "alpha": 0.85, "pad": 1.5})
    _set_extent(ax, [aoi, invalid], pad=0.1)
    _north_arrow(ax)
    _scale_bar(ax)
    ax.legend(handles=[Patch(facecolor="#F5B28A", edgecolor=COLORS["red"],
                             label="Invalid multipolygon (4 confirmed)")],
              loc="upper left", frameon=True, facecolor=COLORS["white"], edgecolor=COLORS["grid"], fontsize=9)
    details_text = "\n".join(f"{item['source_id']}  |  {item['validity_reason']}" for item in invalid_features)
    fig.text(0.07, 0.075, details_text, ha="left", va="bottom", color=COLORS["ink"], fontsize=8)
    _map_footer(fig, "Source: final detailed report and matching source geometries")
    return _save_map(fig, output, "03_geometry_quality_findings.png")


def _aoi_indices(detailed_data: dict[str, Any], category: str) -> list[int]:
    result = next(
        item for item in detailed_data["validation_results"]
        if item.get("module") == "geometry_validation"
    )
    aoi = result["details"]["aoi_analysis"]["details"]
    return [int(index) for index in aoi[category]["feature_indices"]]


def _build_aoi_compliance_map(source: Path, aoi: gpd.GeoDataFrame, summary: dict[str, Any],
                              detailed: dict[str, Any], output: Path) -> Path:
    sample_limit = 100
    selected: dict[str, dict[str, gpd.GeoDataFrame]] = {}
    extent_frames = [aoi]
    for layer in LAYER_NAMES:
        key = f"lagos_osm.gpkg::{layer}"
        summary_data = summary["datasets"][key]
        detailed_data = detailed["datasets"][key]
        selected[layer] = {}
        for category in RELATIONSHIP_COLORS:
            category_indices = _aoi_indices(detailed_data, category)
            if len(category_indices) != int(summary_data["aoi_analysis"][category]):
                raise ValueError(f"Detailed and summary AOI counts differ for {layer}/{category}")
            take = evenly_spaced_indices(len(category_indices), sample_limit)
            chosen = [category_indices[position] for position in take]
            frame = _project(_read_fids(source, layer, chosen))
            selected[layer][category] = frame
            extent_frames.append(frame)

    fig = plt.figure(figsize=(15, 9), facecolor=COLORS["white"])
    ax = fig.add_axes([0.06, 0.16, 0.64, 0.68])
    panel = fig.add_axes([0.74, 0.18, 0.23, 0.65])
    panel.set_axis_off()
    fig.suptitle("AOI Compliance", x=0.06, y=0.95, ha="left", color=COLORS["navy"],
                 fontsize=21, fontweight="bold")
    fig.text(0.06, 0.905, "Report-classified spatial relationships; mapped features are a deterministic sample",
             ha="left", color=COLORS["muted"], fontsize=10)
    ax.set_facecolor("#F6F9FA")

    for layer in ("multipolygons", "lines", "multilinestrings", "other_relations", "points"):
        for category in ("outside_aoi", "intersecting_aoi", "within_aoi"):
            frame = selected[layer][category]
            if frame.empty:
                continue
            if layer == "other_relations":
                geometry = frame.geometry.representative_point()
                ax.scatter(geometry.x, geometry.y, marker="^", s=14,
                           color=RELATIONSHIP_COLORS[category], alpha=0.72, zorder=5)
            elif layer == "points":
                frame.plot(ax=ax, color=RELATIONSHIP_COLORS[category], markersize=3,
                           alpha=0.75, zorder=6, rasterized=True)
            elif layer == "multipolygons":
                frame = frame.loc[frame.geometry.is_valid]
                if not frame.empty:
                    frame.plot(ax=ax, color=RELATIONSHIP_COLORS[category], edgecolor="none",
                               alpha=0.3, zorder=2, rasterized=True)
            else:
                frame.plot(ax=ax, color=RELATIONSHIP_COLORS[category], linewidth=0.65,
                           alpha=0.65, zorder=3, rasterized=True)
    aoi.plot(ax=ax, facecolor="none", edgecolor=COLORS["navy"], linewidth=1.25, zorder=8)
    _set_extent(ax, extent_frames, pad=0.045)
    _north_arrow(ax)
    _scale_bar(ax)
    ax.legend(handles=[
        Line2D([], [], color=COLORS["teal"], marker="o", lw=0, markersize=5, label="Within AOI"),
        Line2D([], [], color=COLORS["orange"], marker="o", lw=0, markersize=5, label="Intersects boundary, not within"),
        Line2D([], [], color=COLORS["red"], marker="o", lw=0, markersize=5, label="Outside AOI"),
        Line2D([], [], color=COLORS["navy"], lw=1.5, label="AOI boundary"),
    ], loc="upper left", ncol=2, fontsize=8, frameon=True, facecolor=COLORS["white"], edgecolor=COLORS["grid"])

    _panel_text(panel, 0, 1, "Verified counts", fontsize=12, fontweight="bold", color=COLORS["navy"], va="top")
    y = 0.92
    for layer in LAYER_NAMES:
        values = summary["datasets"][f"lagos_osm.gpkg::{layer}"]["aoi_analysis"]
        _panel_text(panel, 0, y, DISPLAY_NAMES[layer], fontsize=9, fontweight="bold", color=COLORS["ink"], va="top")
        y -= 0.045
        _panel_text(panel, 0.02, y,
                   f"Within {values['within_aoi']:,}  |  Boundary {values['intersecting_aoi']:,}\nOutside {values['outside_aoi']:,}  |  Excluded {values['excluded_features']:,}",
                   fontsize=8, color=COLORS["muted"], va="top", linespacing=1.5)
        y -= 0.105
    _panel_text(panel, 0, y - 0.01, "Display method", fontsize=9, fontweight="bold", color=COLORS["navy"], va="top")
    _panel_text(panel, 0, y - 0.055,
               f"Up to {sample_limit} evenly spaced features\nper layer/category. Counts are complete\nreport totals. Other relations use representative\npoints. Invalid, missing, or empty geometries\nare excluded from AOI predicates.",
               fontsize=8, color=COLORS["muted"], va="top", linespacing=1.55)
    fig.text(0.06, 0.08, "AOI predicates match src/validation/geometry_aoi.py: within; intersects and not within; not intersects.",
             ha="left", color=COLORS["muted"], fontsize=8)
    fig.text(0.06, 0.055, "Map CRS: UTM zone 31N (EPSG:32631)  |  Source counts and categories: final validation reports",
             ha="left", color=COLORS["muted"], fontsize=8)
    return _save_map(fig, output, "04_aoi_compliance.png")


def _build_executive_map(source: Path, aoi: gpd.GeoDataFrame, summary: dict[str, Any], output: Path) -> Path:
    samples = {
        "multipolygons": _sample_frame(source, "multipolygons", EXPECTED_FEATURES["multipolygons"], 4_000),
        "lines": _sample_frame(source, "lines", EXPECTED_FEATURES["lines"], 2_000),
        "points": _sample_frame(source, "points", EXPECTED_FEATURES["points"], 1_500),
    }
    fig = plt.figure(figsize=(16, 9), facecolor=COLORS["white"])
    ax = fig.add_axes([0.055, 0.14, 0.57, 0.72])
    panel = fig.add_axes([0.66, 0.15, 0.30, 0.70])
    panel.set_axis_off()
    fig.suptitle("Lagos Spatial QA | Executive Overview", x=0.055, y=0.95, ha="left",
                 color=COLORS["navy"], fontsize=21, fontweight="bold")
    fig.text(0.055, 0.905, "Automated Spatial Data QA & Validation Tool  |  GeoDev Lab Africa Pod 2",
             ha="left", color=COLORS["muted"], fontsize=10)
    ax.set_facecolor("#F6F9FA")
    _plot_layer(samples["multipolygons"], ax, "multipolygons", zorder=2)
    _plot_layer(samples["lines"], ax, "lines", zorder=3)
    _plot_layer(samples["points"], ax, "points", zorder=4)
    aoi.plot(ax=ax, facecolor="none", edgecolor=COLORS["navy"], linewidth=1.35, zorder=8)
    _set_extent(ax, [aoi, *samples.values()], pad=0.05)
    _north_arrow(ax)
    _scale_bar(ax)
    ax.legend(handles=[
        Patch(facecolor=COLORS["teal_light"], edgecolor=COLORS["teal"], label="Multipolygons (sample)"),
        Line2D([], [], color=COLORS["teal"], lw=1.5, label="Lines (sample)"),
        Line2D([], [], color=COLORS["navy"], marker="o", lw=0, markersize=4, label="Points (sample)"),
        Line2D([], [], color=COLORS["navy"], lw=1.5, label="Lagos AOI"),
    ], loc="upper left", fontsize=8, frameon=True, facecolor=COLORS["white"], edgecolor=COLORS["grid"])

    _panel_text(panel, 0, 1.0, "OVERALL  WARNING", fontsize=13, fontweight="bold", color=COLORS["orange"], va="top",
               bbox={"boxstyle": "round,pad=0.4", "facecolor": "#FFF3E8", "edgecolor": "#F0C39F"})
    _panel_text(panel, 0, 0.88, "1,070,528 features  |  8 reported issues", fontsize=11,
               fontweight="bold", color=COLORS["navy"], va="top")
    _panel_text(panel, 0, 0.80, "Dataset layer", fontsize=8, fontweight="bold", color=COLORS["muted"], va="top")
    _panel_text(panel, 0.53, 0.80, "Features", fontsize=8, fontweight="bold", color=COLORS["muted"], va="top")
    _panel_text(panel, 0.78, 0.80, "Status", fontsize=8, fontweight="bold", color=COLORS["muted"], va="top")
    y = 0.75
    for layer in LAYER_NAMES:
        data = summary["datasets"][f"lagos_osm.gpkg::{layer}"]
        _panel_text(panel, 0, y, DISPLAY_NAMES[layer], fontsize=9, color=COLORS["ink"], va="top")
        _panel_text(panel, 0.53, y, f"{data['total_features']:,}", fontsize=9, color=COLORS["ink"], va="top")
        _panel_text(panel, 0.78, y, data["status"], fontsize=8, fontweight="bold",
                   color=COLORS["orange"] if data["status"] == "WARNING" else COLORS["teal"], va="top")
        y -= 0.075
    panel.plot([0, 1], [y - 0.01, y - 0.01], color=COLORS["grid"], lw=1, transform=panel.transAxes, clip_on=False)
    _panel_text(panel, 0, y - 0.055, "CRS / schema: PASS across all five\nlayers\nAttributes: PASS across all five layers",
               fontsize=8, color=COLORS["teal"], va="top", linespacing=1.6)
    _panel_text(panel, 0, y - 0.16,
               "MULTIPOLYGON FINDINGS\n4 invalid geometries confirmed.\nThe same 4 features are excluded from\nAOI predicates. The 8 reported issues\nare not 8 distinct invalid shapes.",
               fontsize=8, color=COLORS["ink"], va="top", linespacing=1.55,
               bbox={"boxstyle": "square,pad=0.55", "facecolor": "#FFF8F2", "edgecolor": "#F0C39F"})
    _panel_text(panel, 0, 0.03, "Map display uses deterministic samples;\nreport counts are complete.",
               fontsize=8, color=COLORS["muted"], va="bottom")
    fig.text(0.055, 0.07, "Map CRS: UTM zone 31N (EPSG:32631)  |  Sample is for visual context, not a complete feature rendering",
             ha="left", color=COLORS["muted"], fontsize=8)
    return _save_map(fig, output, "05_executive_spatial_qa_overview.png")


def generate_maps(aoi_path: Path = DEFAULT_AOI, input_path: Path = DEFAULT_INPUT,
                  summary_path: Path = DEFAULT_SUMMARY, detailed_path: Path = DEFAULT_DETAILED,
                  output_dir: Path = DEFAULT_OUTPUT) -> list[Path]:
    """Create all five PNG maps without modifying input data or reports."""
    aoi_path = Path(aoi_path)
    input_path = Path(input_path)
    summary_path = Path(summary_path)
    detailed_path = Path(detailed_path)
    output_dir = Path(output_dir)
    summary, detailed = _load_report_data(summary_path, detailed_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    aoi = _aoi_geometry(aoi_path)

    layer_info = {row["name"]: row for row in gpd.list_layers(input_path).to_dict("records")}
    if set(LAYER_NAMES).difference(layer_info):
        raise ValueError("Input GeoPackage does not contain all five expected OSM layers")
    for layer, expected in EXPECTED_FEATURES.items():
        info = pyogrio.read_info(input_path, layer=layer)
        if info["features"] != expected:
            raise ValueError(f"Source feature count for {layer} differs from verified report")

    outputs = [
        _build_aoi_map(aoi, output_dir),
        _build_coverage_map(input_path, aoi, output_dir),
        _build_geometry_map(input_path, aoi, detailed, output_dir),
        _build_aoi_compliance_map(input_path, aoi, summary, detailed, output_dir),
        _build_executive_map(input_path, aoi, summary, output_dir),
    ]
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aoi", type=Path, default=DEFAULT_AOI)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--detailed", type=Path, default=DEFAULT_DETAILED)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    paths = generate_maps(args.aoi, args.input, args.summary, args.detailed, args.output)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()