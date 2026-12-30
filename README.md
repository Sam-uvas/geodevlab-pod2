# GeoDev Lab Africa – Pod 2
## Automated Spatial Data Quality Assurance and Validation System

### Project Overview

The GeoDev Lab Africa Pod 2 project is a modular Python-based spatial data quality assurance and validation system. It provides a reusable workflow for discovering, loading, validating, analysing and reporting on vector spatial datasets.

The system builds on the original Pod 2 collaborative project architecture and integrates the group's validation modules into a configurable processing pipeline.

It is designed to identify spatial data quality issues before datasets are used in GIS analysis, infrastructure planning, environmental assessment and other geospatial applications.

### Project Objectives

- Discover and load supported spatial datasets.
- Validate coordinate reference systems and attribute schemas.
- Identify missing and blank attribute values.
- Detect duplicate records.
- Identify missing, empty and invalid geometries.
- Evaluate spatial relationships against an Area of Interest (AOI).
- Generate structured validation reports.
- Support modular, configurable and repeatable QA workflows.

### System Architecture

The application follows a modular processing architecture:

```text
Spatial Data
     |
     v
Data Ingestion
     |
     v
Configuration and Profile Selection
     |
     v
CRS and Schema Validation
     |
     v
Attribute Validation
     |
     v
Geometry and AOI Validation
     |
     v
Results Aggregation
     |
     v
Reporting and Visualisation
```

### Core Modules

| Module | Responsibility |
|---|---|
| `config_loader.py` | Loads project configuration. |
| `common/logger.py` | Application logging. |
| `ingestion/loader.py` | Spatial data discovery and ingestion. |
| `validation/crs_schema.py` | CRS and schema validation. |
| `validation/attribute_validation.py` | Attribute quality and duplicate detection. |
| `validation/geometry_aoi.py` | Geometry and AOI validation. |
| `validation/geometry_remediation.py` | Geometry remediation functionality. |
| `validation/geometry_review.py` | Geometry review functionality. |
| `reporting/aggregator.py` | Aggregates validation findings. |
| `reporting/pipeline.py` | Integrates the validation workflow. |
| `reporting/report_generator.py` | Generates JSON reports. |
| `reporting/remediation_report.py` | Produces remediation reporting. |
| `reporting/map_generator.py` | Generates spatial QA visualisations. |

### Technology Stack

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

### Installation

Clone the repository:

```bash
git clone https://github.com/Sam-uvas/geodevlab-pod2.git
cd geodevlab-pod2
```

Install dependencies using uv:

```bash
uv sync
```

Activate the virtual environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Configuration

The main configuration file is:

`config/config.yaml`

Validation profiles define settings such as expected CRS, required attribute fields, extra-field handling and duplicate detection.

Review the configuration before running the pipeline against a new dataset.

### Running the Application

Display available command options:

```bash
geodevlab-pod --help
```

Run validation using a configured profile:

```bash
geodevlab-pod --profile osm --input data/input/lagos --aoi data/aoi/lagos_aoi.gpkg --output data/output/lagos_validation
```

The application supports:

- Validation profile selection.
- Custom input directories.
- Custom output directories.
- Optional AOI input.
- Custom configuration files.
- Recursive input discovery.

### Validation Reports

The integrated pipeline generates:

- `summary_report.json`
- `detailed_report.json`

The reports provide an overview of processing outcomes and more detailed validation findings.

An overall `WARNING` status indicates that processing completed but one or more quality checks identified issues requiring attention. It does not necessarily indicate a failed execution.

### Lagos Validation Case Study

A Lagos spatial dataset was used to exercise the integrated processing workflow.

Recorded validation execution:

| Metric | Result |
|---|---:|
| Files discovered | 1 |
| Files loaded | 1 |
| Load failures | 0 |
| Features analysed | 1,070,528 |
| Total issue entries | 8 |
| Overall status | WARNING |

The results demonstrate that the pipeline can process a large multi-layer spatial dataset and generate structured reports.

The eight issue entries should not be interpreted as eight unique defective geometries without examining the individual findings.

### Automated Testing

Run the test suite:

```bash
python -m pytest tests/ -q
```

Latest recorded test result:

**148 tests passed.**

### Project Structure

```text
geodevlab_pod/
├── config/
├── docs/
├── src/
│   ├── common/
│   ├── geodevlab_pod/
│   ├── ingestion/
│   ├── reporting/
│   ├── validation/
│   └── config_loader.py
├── tests/
├── pyproject.toml
├── uv.lock
├── .gitignore
└── README.md
```

### Collaboration and Attribution

This repository builds on the collaborative GeoDev Lab Africa Pod 2 project.

Original group repository:
https://github.com/JamesBarnabas/geodevlab_pod

The original group architecture and collaborative foundation are acknowledged. Subsequent integration, refinements, additional reporting capabilities and documented enhancements are maintained in this repository.

This repository is intended to preserve the group's work while demonstrating continued technical development and improvement.

### Future Development

Potential areas for further development include:

- Expanded validation profiles.
- Improved spatial data remediation workflows.
- Additional reporting and visualisation capabilities.
- Performance optimisation for large spatial datasets.
- Further integration with geospatial data engineering platforms.

---

**GeoDev Lab Africa | Pod 2**  
Automated Spatial Data Quality Assurance and Validation System
