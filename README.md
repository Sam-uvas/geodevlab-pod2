# GeoDev Lab Africa – Pod 2
## Automated Spatial Data Quality Assurance and Validation System

## 1. Project Overview

The GeoDev Lab Africa Pod 2 project is a modular Python-based spatial data quality assurance and validation system.

It provides a reusable workflow for discovering, loading, validating, analysing and reporting on vector spatial datasets.

The system integrates the group's validation modules into a configurable processing pipeline, enabling users to identify spatial data quality issues before datasets are used in GIS analysis, infrastructure planning, environmental assessment and other geospatial applications.

The application is designed to support different spatial datasets through configurable validation profiles rather than being restricted to a single geographic area or dataset.

## 2. Project Objectives

- Discover and load supported spatial datasets.
- Validate coordinate reference systems and attribute schemas.
- Identify missing and blank attribute values.
- Detect duplicate records.
- Identify missing, empty and invalid geometries.
- Evaluate spatial relationships against an Area of Interest (AOI).
- Aggregate validation findings.
- Generate structured JSON validation reports.
- Generate dynamic GIS visualisations from validation results.
- Support modular, configurable and repeatable QA workflows.

## 3. System Architecture

The application follows a modular processing architecture.

```text
                 SPATIAL DATA
                      |
                      v
                 DATA INGESTION
                      |
                      v
             CONFIGURATION AND PROFILES
                      |
                      v
             CRS AND SCHEMA VALIDATION
                      |
                      v
              ATTRIBUTE VALIDATION
                      |
                      v
             GEOMETRY AND AOI VALIDATION
                      |
                      v
              RESULTS AGGREGATION
                      |
                      v
               REPORT GENERATION
                      |
             +--------+--------+
             |                 |
             v                 v
         JSON REPORTS      GIS MAPS
```

The pipeline coordinates the individual modules and produces consolidated validation outputs.

## 4. Core Modules

| Module | Responsibility |
|---|---|
| `config_loader.py` | Loads project configuration and validation settings. |
| `common/logger.py` | Application logging. |
| `ingestion/loader.py` | Spatial data discovery and ingestion. |
| `validation/crs_schema.py` | CRS and schema validation. |
| `validation/attribute_validation.py` | Attribute quality and duplicate detection. |
| `validation/geometry_aoi.py` | Geometry and AOI validation. |
| `validation/geometry_remediation.py` | Geometry remediation functionality. |
| `validation/geometry_review.py` | Geometry review functionality. |
| `reporting/aggregator.py` | Aggregates validation findings. |
| `reporting/pipeline.py` | Integrates validation, reporting and map generation. |
| `reporting/report_generator.py` | Generates JSON validation reports. |
| `reporting/remediation_report.py` | Produces remediation reporting. |
| `reporting/map_generator.py` | Generates the original project-specific spatial QA visualisations. |
| `reporting/dynamic_map_generator.py` | Generates spatial visualisations dynamically from pipeline results. |

## 5. Technology Stack

The project uses the following technologies:

- Python
- GeoPandas
- Shapely
- PyProj
- Rasterio
- Pandas
- Matplotlib
- PyYAML
- Pytest
- uv

## 6. Installation

Clone the repository:

```bash
git clone https://github.com/Sam-uvas/geodevlab-pod2.git
cd geodevlab-pod2
```

Install project dependencies:

```bash
uv sync
```

Activate the virtual environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

## 7. Configuration

The main configuration file is:

`config/config.yaml`

Validation profiles define settings such as:

- Expected coordinate reference system.
- Required attribute fields.
- Extra-field handling.
- Duplicate detection settings.
- Supported spatial data formats.
- Input and output directories.

Review the configuration before running the application against a new dataset.

## 8. Running the Application

Display available command options:

```powershell
geodevlab-pod --help
```

Run validation using a configured profile:

```powershell
geodevlab-pod --profile osm `
  --input data/input/lagos `
  --output data/output/lagos_validation
```

Run validation with an Area of Interest:

```powershell
geodevlab-pod --profile osm `
  --input data/input/lagos `
  --output data/output/lagos_validation `
  --aoi data/aoi/lagos_aoi.gpkg
```

The application supports:

- Validation profile selection.
- Custom input directories.
- Custom output directories.
- Optional AOI input.
- Custom configuration files.
- Recursive input discovery.

## 9. Validation Methodology

The integrated validation workflow includes the following stages:

### 9.1 Data ingestion

Discovers supported spatial files, loads spatial layers and records ingestion outcomes.

### 9.2 CRS and schema validation

Checks coordinate reference systems and evaluates dataset schemas against configured validation requirements.

### 9.3 Attribute validation

Evaluates attribute quality, including missing and blank values and configured duplicate detection.

### 9.4 Geometry and AOI validation

Evaluates geometry conditions, including:

- Missing geometries.
- Empty geometries.
- Invalid geometries.
- AOI spatial relationships, when an AOI is provided.

### 9.5 Results aggregation

Combines individual validation results into consolidated dataset-level and overall processing summaries.

## 10. Generated Outputs

The integrated pipeline generates two principal JSON reports:

- `summary_report.json`
- `detailed_report.json`

### Feature-level QA exports

The integrated pipeline also generates three feature-level outputs:

- `clean_data.gpkg` — features that pass the configured feature-level checks.
- `flagged_issues.gpkg` — features with one or more detected quality issues, retaining their original attributes and geometries alongside QA metadata.
- `flagged_issues.csv` — a tabular record of flagged features, including source identifiers, issue codes and issue details.

Multiple issue codes are preserved when a feature fails more than one check. Original input datasets are not modified.

The GeoPackage outputs support multiple input layers, with unique output layer names generated automatically.

It also generates dynamic GIS visualisations.

### Dynamic GIS maps

| Map | Description |
|---|---|
| `01_spatial_coverage.png` | Displays the spatial coverage of loaded datasets. |
| `02_geometry_findings.png` | Visualises detected geometry findings. |
| `03_executive_overview.png` | Presents an overview of validation results and processing metrics. |
| `04_aoi_compliance.png` | Optional AOI visualisation generated when an AOI is supplied. |

The standard dynamic map workflow generates the first three maps. AOI visualisation depends on the availability of a suitable AOI dataset.

Typical output structure:

```text
data/
└── output/
    └── dataset_name/
        ├── summary_report.json
        ├── detailed_report.json
        └── maps/
            ├── 01_spatial_coverage.png
            ├── 02_geometry_findings.png
            ├── 03_executive_overview.png
            └── 04_aoi_compliance.png
```

The fourth map is conditional and will not necessarily be present in every execution.

An overall `WARNING` status indicates that processing completed but one or more quality checks identified issues requiring attention. It does not necessarily indicate a failed execution.

## 11. Validation Demonstrations

### 11.1 Lagos validation case study

A Lagos spatial dataset was used to exercise the original integrated validation workflow.

Recorded validation execution:

| Metric | Result |
|---|---:|
| Files discovered | 1 |
| Files loaded | 1 |
| Load failures | 0 |
| Features analysed | 1,070,528 |
| Total issue entries | 8 |
| Overall status | WARNING |

The results demonstrate the system's ability to process a large multi-layer spatial dataset and generate structured validation reports.

The eight issue entries should not be interpreted as eight unique defective geometries without examining the individual findings.

### 11.2 Houston test dataset

A separate Houston OpenStreetMap GeoPackage was used to test the integrated pipeline and dynamic map-generation functionality.

Recorded execution:

| Metric | Result |
|---|---:|
| Files discovered | 1 |
| Files loaded | 1 |
| Load failures | 0 |
| Features analysed | 1,052,050 |
| Total issue entries | 50 |
| Overall status | WARNING |
| Dynamic maps generated | 3 |

The Houston dataset served as a test input to demonstrate processing at scale and the generation of spatial QA visualisations.

It is not the primary geographic focus of the project.

## 12. Automated Testing and Quality Assurance

The project includes automated tests for its validation and reporting components.

Run the complete test suite:

```powershell
python -m pytest tests/ -q
```

Verified regression test result following the dynamic map integration:

**154 tests passed in 14.05 seconds.**

The successful test execution provides evidence that the integrated changes did not introduce failures in the existing automated test suite.

## 13. Project Structure

```text
geodevlab_pod/
├── config/
├── data/
├── docs/
├── src/
│   ├── common/
│   ├── geodevlab_pod/
│   ├── ingestion/
│   ├── reporting/
│   │   ├── aggregator.py
│   │   ├── dynamic_map_generator.py
│   │   ├── map_generator.py
│   │   ├── pipeline.py
│   │   └── report_generator.py
│   ├── validation/
│   └── config_loader.py
├── tests/
├── pyproject.toml
├── uv.lock
├── .gitignore
└── README.md
```

## 14. Known Limitations and Future Development

Potential areas for further development include:

- Expanded validation profiles for different spatial data applications.
- Improved spatial data remediation workflows.
- Additional reporting and visualisation capabilities.
- Further performance optimisation for large spatial datasets.
- Expanded AOI compliance mapping and spatial analysis.
- Integration with geospatial data engineering platforms.

AOI-related outputs depend on the availability, validity and suitability of the supplied boundary dataset.

## 15. Collaboration and Attribution

This repository builds on the collaborative GeoDev Lab Africa Pod 2 project.

Original group repository:

https://github.com/JamesBarnabas/geodevlab_pod

The original group architecture and collaborative foundation are acknowledged.

Subsequent integration, refinements, additional reporting capabilities and documented enhancements are maintained in this repository.

This repository preserves the collaborative foundation while demonstrating continued technical development and improvement.

---

**GeoDev Lab Africa | Pod 2**

*Automated Spatial Data Quality Assurance and Validation System*
