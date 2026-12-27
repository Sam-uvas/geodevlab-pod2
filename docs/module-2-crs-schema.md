# Module 2 Technical Documentation
## CRS and Schema Validation

**Project:** Automated Spatial Data QA & Validation Tool  
**Module:** 2 – CRS and Schema Validation  
**Implementation:** Python, GeoPandas, Pandas, PyProj and YAML  
**Source file:** `src/validation/crs_schema.py`  
**Test file:** `tests/test_crs_schema.py`  
**Git branch:** `module-2-crs-schema`  
**Implementation commit:** `095399d`

---

# 1. Executive Summary

Module 2 is responsible for validating the Coordinate Reference System (CRS) and attribute schema of incoming vector spatial datasets.

The module evaluates whether a dataset complies with requirements defined in a YAML validation profile.

It is designed as a reusable validation component rather than a dataset-specific script. Validation requirements are supplied through configuration, allowing the same implementation to evaluate different spatial datasets without modifying the Python source code.

The module is non-destructive. It identifies and reports validation issues without automatically modifying the original dataset.

Its output follows the project's standard five-key validation result contract, allowing the validation results to be consumed by the wider QA pipeline.

## 1.1 Primary objectives

The module aims to:

1. Identify datasets with missing CRS definitions.
2. Compare actual and expected CRS definitions.
3. Identify missing required attribute fields.
4. Evaluate whether attribute fields have the expected data types.
5. Identify unexpected fields when additional fields are prohibited.
6. Return structured validation findings.
7. Preserve the original spatial dataset.
8. Support integration with the central validation and reporting workflow.

## 1.2 Scope

The module covers two main validation areas:

| Validation area | Responsibility |
|---|---|
| CRS validation | Checks CRS availability and expected CRS compliance |
| Schema validation | Checks required fields, expected data types and unexpected fields |

The module does not perform geometry validity checks, duplicate detection, null-value validation or spatial analysis. Those responsibilities belong to other validation modules.

---

# 2. Position Within the Project Architecture

The Automated Spatial Data QA & Validation Tool is organised into five modules.

| Module | Responsibility |
|---|---|
| Module 1 | Data Ingestion and Configuration |
| Module 2 | CRS and Schema Validation |
| Module 3 | Attribute Validation and Duplicate Detection |
| Module 4 | Geometry Validation and AOI Analysis |
| Module 5 | Integration, Reporting and Testing |

## 2.1 Module 2 workflow

The processing sequence is:

1. Receive an input GeoDataFrame.
2. Receive the name of a YAML validation profile.
3. Load the project configuration.
4. Retrieve the selected validation profile.
5. Validate the profile configuration.
6. Inspect the dataset CRS.
7. Compare the actual CRS against the expected CRS, if specified.
8. Inspect required attribute fields.
9. Evaluate expected field data types.
10. Identify unexpected fields when prohibited.
11. Calculate the number of detected issues.
12. Assign a validation status.
13. Return the structured result.

## 2.2 Logical workflow

Input GeoDataFrame + YAML configuration  
↓  
Load validation profile  
↓  
Validate configuration  
↓  
CRS validation  
↓  
Schema validation  
↓  
Count detected issues  
↓  
Assign PASSED / WARNING / FAILED  
↓  
Return standard validation result

---

# 3. Technology Stack and Dependencies

The implementation uses the following Python libraries.

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| GeoPandas | Spatial dataset and GeoDataFrame handling |
| Pandas | Attribute data and data-type inspection |
| PyProj | CRS interpretation and comparison |
| PyYAML | Reading YAML configuration |
| Pytest | Automated testing |

## 3.1 Direct dependencies

The module imports:

```python
from pathlib import Path

import geopandas as gpd
import pandas as pd
from pandas.api import types as ptypes
from pyproj import CRS

from src.config_loader import load_config
```

PyProj is explicitly declared in `pyproject.toml`:

```toml
"pyproj>=3.8.0",
```

The dependency is also recorded in `uv.lock`.

The project configuration loader from Module 1 is reused. Module 2 does not introduce a separate YAML loading implementation.

---

# 4. Source Code Organisation

The implementation is located in:

```text
geodevlab_pod/
│
├── config/
│   └── config.yaml
│
├── docs/
│   └── module-2-crs-schema.md
│
├── src/
│   ├── config_loader.py
│   │
│   └── validation/
│       └── crs_schema.py
│
├── tests/
│   └── test_crs_schema.py
│
├── pyproject.toml
└── uv.lock
```

## 4.1 Main implementation

`src/validation/crs_schema.py`

Contains:

- `_matches_type()`
- `validate_crs_schema()`

## 4.2 Automated tests

`tests/test_crs_schema.py`

Contains the automated tests used to verify the expected behaviour of the module.

## 4.3 Configuration

`config/config.yaml`

Contains the project's general configuration and the validation profiles section.

---

# 5. Configuration Design

Module 2 uses YAML configuration profiles to define validation requirements.

This design separates validation rules from the Python implementation.

A profile describes the expected characteristics of a dataset. The validation engine evaluates an input dataset against those requirements.

## 5.1 Current project configuration

The current configuration contains:

```yaml
validation:
  profiles: {}
```

The empty profiles dictionary is intentional because the project has not yet established a final dataset-specific validation profile.

## 5.2 Illustrative validation profile

The following example demonstrates how a profile can be configured:

```yaml
validation:
  profiles:
    example_profile:
      expected_crs: "EPSG:4326"

      required_fields:
        asset_id: "integer"
        asset_name: "string"

      allow_extra_fields: true
```

This is an illustrative example, not an approved project dataset schema.

## 5.3 Configuration properties

| Property | Data structure | Description |
|---|---|---|
| `profiles` | Dictionary | Contains named validation profiles |
| `expected_crs` | String or CRS-compatible input | Expected CRS identifier |
| `required_fields` | Dictionary | Field names and their expected types |
| `allow_extra_fields` | Boolean | Controls whether additional fields are permitted |

### expected_crs

Defines the expected Coordinate Reference System.

Examples of valid CRS inputs include:

- `EPSG:4326`
- `EPSG:3857`
- `EPSG:32735`
- `EPSG:32736`

The examples above are identifiers, not recommendations for a particular dataset.

When an expected CRS is supplied, the actual dataset CRS is compared against it using PyProj.

If no expected CRS is supplied, the module checks whether the dataset has a defined CRS but does not enforce a particular CRS.

### required_fields

Defines the fields that must exist in the input dataset.

For example:

```yaml
required_fields:
  asset_id: "integer"
  asset_name: "string"
```

The module checks whether each field exists and whether its Pandas data type satisfies the configured expectation.

### allow_extra_fields

Controls whether fields beyond those specified in `required_fields` are accepted.

- `true`: Additional fields are allowed.
- `false`: Additional non-geometry fields are reported as unexpected.

The active geometry column is excluded from unexpected-field detection.

### Profile validation

The module rejects profiles that:

- Cannot be found.
- Are not dictionaries.
- Define an invalid `required_fields` structure.
- Contain unsupported expected data types.
- Contain an invalid expected CRS.
- Use an invalid `allow_extra_fields` value.
- Define neither an expected CRS nor required fields.

---

# 6. CRS Validation Logic

CRS validation evaluates whether the spatial dataset has a defined Coordinate Reference System and whether it matches the configured expectation.

## 6.1 Missing CRS

If the GeoDataFrame has no defined CRS:

```python
gdf.crs is None
```

The module records:

```text
Dataset has no defined CRS
```

This produces a validation warning.

## 6.2 Expected CRS comparison

When an expected CRS is supplied, PyProj interprets the configured CRS and compares it against the dataset CRS.

The comparison is based on CRS definitions rather than simply comparing their textual representations.

Conceptually:

```python
CRS.from_user_input(actual_crs) != expected_crs
```

If the CRS definitions differ, a CRS mismatch is recorded.

## 6.3 CRS validation behaviour

| Dataset CRS | Expected CRS | Result |
|---|---|---|
| Defined and matching | Specified | PASSED, subject to other checks |
| Defined but different | Specified | WARNING |
| Missing | Specified | WARNING |
| Defined | Not specified | No CRS mismatch enforced |
| Missing | Not specified | WARNING |

## 6.4 Important limitation

The module does not automatically reproject spatial data.

A CRS mismatch is reported for review. The original coordinate values and CRS definition are not changed.

This is important because automatically assigning or transforming a CRS without understanding the dataset's coordinate reference could introduce spatial inaccuracies.

---

# 7. Schema Validation Logic

Schema validation evaluates the attribute structure of the input GeoDataFrame.

It checks:

1. Required field existence.
2. Expected data types.
3. Unexpected fields when additional fields are prohibited.

## 7.1 Required-field detection

Each configured required field is checked against the dataset columns.

If a field does not exist, it is added to the `missing_fields` list.

Example:

```yaml
required_fields:
  asset_id: "integer"
  asset_name: "string"
```

If `asset_name` is absent, the result reports:

```python
{
    "missing_fields": ["asset_name"]
}
```

## 7.2 Data-type validation

The helper function:

```python
_matches_type(series, expected_type)
```

evaluates whether a Pandas Series matches the configured expected type.

Supported types:

| Expected type | Validation behaviour |
|---|---|
| `integer` | Checks integer dtype |
| `float` | Checks floating-point dtype |
| `number` | Checks numeric dtype |
| `string` | Checks string-compatible dtype and non-null values |
| `boolean` | Checks Boolean dtype |
| `datetime` | Checks datetime64-compatible dtype |

### Important distinction

This is a data-type validation mechanism. It is not a complete attribute-quality validation mechanism.

For example, the following are not comprehensively checked by Module 2:

- Null values in required fields.
- Blank strings.
- Invalid business codes.
- Values outside an allowed range.
- Duplicate identifiers.

These checks belong to Module 3.

An all-null string field is reported as a type mismatch because the implementation cannot confirm that the field contains string values.

## 7.3 Unexpected-field detection

When:

```yaml
allow_extra_fields: false
```

the module compares the dataset columns with the required fields and active geometry column.

Any additional attribute fields are reported in:

```python
unexpected_fields
```

When:

```yaml
allow_extra_fields: true
```

additional fields are accepted.

---

# 8. Main Function Reference

## 8.1 Function signature

```python
validate_crs_schema(
    gdf: gpd.GeoDataFrame,
    profile_name: str,
    config_path: str | Path = "config/config.yaml",
) -> dict
```

## 8.2 Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `gdf` | GeoDataFrame | Yes | Spatial dataset being validated |
| `profile_name` | String | Yes | Name of the selected validation profile |
| `config_path` | String or Path | No | Configuration file location |

The default configuration path is:

`config/config.yaml`

## 8.3 Return value

The function returns a Python dictionary containing exactly five top-level keys.

```python
{
    "module": "...",
    "status": "...",
    "total_features": 0,
    "issues_found": 0,
    "details": {}
}
```

The detailed findings are stored inside `details`.

---

# 9. Standard Result Contract

The implementation follows the project's standard result contract.

| Key | Expected content |
|---|---|
| `module` | Validation module identifier |
| `status` | PASSED, WARNING or FAILED |
| `total_features` | Number of dataset features examined |
| `issues_found` | Number of detected validation issues |
| `details` | Detailed validation findings or execution error |

## 9.1 Successful result example

Illustrative output:

```python
{
    "module": "crs_schema_validation",
    "status": "PASSED",
    "total_features": 2,
    "issues_found": 0,
    "details": {
        "profile": "example_profile",
        "crs": {
            "actual": "EPSG:4326",
            "expected": "EPSG:4326",
            "issues": []
        },
        "schema": {
            "missing_fields": [],
            "type_mismatches": [],
            "unexpected_fields": []
        }
    }
}
```

## 9.2 Warning result example

Illustrative output:

```python
{
    "module": "crs_schema_validation",
    "status": "WARNING",
    "total_features": 2,
    "issues_found": 2,
    "details": {
        "profile": "example_profile",
        "crs": {
            "actual": "EPSG:3857",
            "expected": "EPSG:4326",
            "issues": [
                "CRS mismatch: expected EPSG:4326, received EPSG:3857"
            ]
        },
        "schema": {
            "missing_fields": ["asset_name"],
            "type_mismatches": [],
            "unexpected_fields": []
        }
    }
}
```

## 9.3 Failed result example

Illustrative output:

```python
{
    "module": "crs_schema_validation",
    "status": "FAILED",
    "total_features": 2,
    "issues_found": 0,
    "details": {
        "error": "Validation profile not found or invalid: unknown_profile"
    }
}
```

### Status interpretation

**PASSED**

Validation completed without detected CRS or schema issues.

**WARNING**

Validation completed, but one or more CRS or schema issues were detected.

**FAILED**

Validation could not be completed because of invalid input, configuration or an execution error.

A FAILED result may report zero `issues_found`. This is because the module distinguishes dataset validation findings from failures that prevent validation from being completed.

The integration layer must therefore interpret the `status` field rather than relying exclusively on `issues_found`.

---

# 10. Error Handling

The function returns a FAILED result for errors that prevent validation from completing.

Examples include:

- Input is not a GeoDataFrame.
- Configuration file does not exist.
- Configuration cannot be parsed.
- Validation profiles are incorrectly structured.
- Requested profile does not exist.
- Expected CRS cannot be interpreted.
- Unsupported expected data type is configured.
- An unexpected execution error occurs.

The current implementation catches general exceptions and places their error message in `details["error"]`.

It does not currently provide a separate error-code taxonomy or dedicated exception hierarchy.

---

# 11. Non-destructive Processing

Non-destructive validation is a core design principle of Module 2.

The module inspects the supplied GeoDataFrame but does not intentionally modify it.

It does not:

- Reproject coordinates.
- Assign a new CRS.
- Rename fields.
- Delete fields.
- Change attribute values.
- Delete features.
- Repair geometries.
- Modify the original dataset on disk.

The automated test `test_original_dataset_is_not_modified` verifies that the input GeoDataFrame remains unchanged during validation.

---

# 12. Usage Instructions

The function can be used independently of the full validation pipeline.

## 12.1 Load a spatial dataset

```python
import geopandas as gpd

gdf = gpd.read_file("data/input/example.gpkg")
```

## 12.2 Import the validation function

```python
from src.validation.crs_schema import validate_crs_schema
```

## 12.3 Execute validation

```python
result = validate_crs_schema(
    gdf=gdf,
    profile_name="example_profile",
    config_path="config/config.yaml",
)
```

## 12.4 Inspect the result

```python
print(result["status"])
print(result["issues_found"])
print(result["details"])
```

The example requires a configured `example_profile` and an existing input dataset.

## 12.5 Run project tests

From the repository root:

Run Module 2 tests:

```powershell
uv run pytest tests/test_crs_schema.py -v
```

Run the full test suite:

```powershell
uv run pytest -v
```

---

# 13. Automated Testing and Verification

Module 2 has 14 automated tests.

| Test | Purpose |
|---|---|
| `test_valid_crs_and_schema` | Valid CRS and schema |
| `test_missing_crs` | Missing CRS detection |
| `test_crs_mismatch` | Expected CRS comparison |
| `test_missing_required_field` | Required field detection |
| `test_incorrect_field_type` | Attribute type mismatch |
| `test_unexpected_field` | Additional field detection |
| `test_unknown_profile` | Missing profile handling |
| `test_original_dataset_is_not_modified` | Non-destructive behaviour |
| `test_empty_profile_is_rejected` | Empty profile validation |
| `test_unsupported_field_type_is_rejected` | Unsupported type handling |
| `test_invalid_expected_crs_is_rejected` | Invalid CRS configuration |
| `test_malformed_yaml_is_rejected` | YAML parsing error handling |
| `test_all_null_string_field_is_flagged` | All-null string field handling |
| `test_result_contract_has_exactly_five_keys` | Result structure compliance |

## 13.1 Test results

Module 2:

`14 passed`

Full project:

`42 passed`

These results reflect the test execution performed during the implementation and review process.

They should be rerun after any subsequent changes.

---

# 14. Integration Guide for Module 5

Module 5 is responsible for coordinating the validation modules and consolidating their outputs.

Module 2 exposes the following callable function:

```python
validate_crs_schema(
    gdf,
    profile_name,
    config_path="config/config.yaml",
)
```

## 14.1 Calling Module 2

An integration layer can call the function as follows:

```python
from src.validation.crs_schema import validate_crs_schema

crs_schema_result = validate_crs_schema(
    gdf=dataset,
    profile_name="example_profile",
    config_path="config/config.yaml",
)
```

The returned dictionary can then be collected by the central validation workflow.

## 14.2 Integration responsibilities

Module 5 should:

1. Supply a valid GeoDataFrame.
2. Supply the appropriate validation profile name.
3. Execute Module 2.
4. Capture the returned dictionary.
5. Preserve the complete result, including nested details.
6. Distinguish WARNING from FAILED.
7. Include the result in the consolidated QA report.

## 14.3 Integration considerations

The following matters must be agreed upon by the project team:

- How profile names are selected for different datasets.
- Whether every dataset must have a configured expected CRS.
- How multiple validation profiles are managed.
- How module-level errors affect the overall QA execution status.
- How nested validation details are represented in the final report.

Module 2 is independently callable, but the complete Module 5 integration has not yet been verified.

---

# 15. Known Limitations and Future Improvements

The current implementation provides the agreed CRS and schema validation functionality.

The following are potential future improvements, not existing features.

| Area | Potential improvement |
|---|---|
| Error handling | Introduce more specific validation error categories |
| Logging | Integrate structured module-level logging |
| Geometry column | Improve handling of GeoDataFrames without an active geometry column |
| Data types | Consider additional expected types and explicit coercion policies |
| Schema | Support optional fields and richer field constraints |
| Configuration | Add configuration schema validation |
| Testing | Expand integration and file-based dataset tests |
| Reporting | Provide more structured machine-readable findings |

Future improvements should preserve the non-destructive design.

---

# 16. Git and Version Control

The implementation was developed on a dedicated local branch.

Branch:

`module-2-crs-schema`

Implementation commit:

`095399d`

Commit message:

`feat: add configurable CRS and schema validation`

The implementation commit includes:

- `config/config.yaml`
- `pyproject.toml`
- `uv.lock`
- `src/validation/crs_schema.py`
- `tests/test_crs_schema.py`

The implementation was committed locally.

No push to the original repository was performed.

---

# 17. Handover Summary

Module 2 provides a reusable, configuration-driven mechanism for validating the CRS and attribute schema of vector spatial datasets.

It reuses the project's existing configuration loader, relies on GeoPandas, Pandas and PyProj for validation, and returns results using the common five-key validation contract.

Its principal design characteristics are:

- Dataset-independent configuration.
- Independent execution.
- Non-destructive validation.
- Structured validation results.
- Automated test coverage.
- Compatibility with the planned central integration workflow.

The standalone implementation and its current test suite have been completed.

The remaining project-level work is to agree on real validation profiles and integrate Module 2 with the other validation modules through Module 5.

**End of Module 2 Technical Documentation**
