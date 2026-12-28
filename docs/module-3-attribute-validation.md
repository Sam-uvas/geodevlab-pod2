# Module 3: Attribute Validation & Duplicate Detection

## 1. Purpose

Module 3 validates the quality of attribute data in a spatial dataset.

It identifies:
- Missing required fields.
- Null values in required fields.
- Blank or whitespace-only values in required fields.
- Exact duplicate records.
- Duplicate records based on user-selected fields.

The module is designed to work independently and as part of the Automated Spatial Data QA Tool.

It follows the project principle of non-destructive validation. The input GeoDataFrame is never intentionally modified, and identified issues are reported for review rather than automatically corrected or deleted.

## 2. Location

Implementation:

`src/validation/attribute_validation.py`

Tests:

`tests/test_attribute_validation.py`

Configuration:

`config/config.yaml`

## 3. Function interface

```python
validate_attributes(
    gdf: gpd.GeoDataFrame,
    profile_name: str,
    config_path: str | Path = "config/config.yaml",
) -> dict
```

### Parameters

| Parameter | Description |
|---|---|
| `gdf` | Input GeoDataFrame containing spatial features and attributes. |
| `profile_name` | Name of the validation profile in the YAML configuration. |
| `config_path` | Path to the YAML configuration file. Defaults to `config/config.yaml`. |

### Return value

The function returns a dictionary following the shared project validation result contract.

## 4. Configuration

Module 3 uses the existing YAML validation profiles.

Example:

```yaml
validation:
  profiles:
    infrastructure:
      required_fields:
        asset_id: "integer"
        asset_name: "string"

      duplicate_detection:
        exact: true
        fields:
          - asset_id
```

This example is illustrative. It is not an active project profile.

### Configuration options

| Setting | Type | Description |
|---|---|---|
| `required_fields` | Dictionary | Fields that must exist and whose values must be checked for null and blank entries. |
| `duplicate_detection.exact` | Boolean | Enables exact duplicate detection when true. |
| `duplicate_detection.fields` | List | Fields used to identify duplicate attribute keys. |

At least one validation check must be enabled.

A profile containing no required fields, `exact: false`, and an empty duplicate field list is rejected.

Selected duplicate fields must exist in the input dataset and must not be repeated in the configuration list.

## 5. Attribute validation

### 5.1 Required fields

The module checks whether every configured required field exists in the GeoDataFrame.

Missing fields are reported by field name.

### 5.2 Null values

For existing required fields, the module uses pandas null detection to identify missing values.

Examples include:
- `None`
- `NaN`
- Other values recognised as null by pandas.

The report includes the number of affected records and their original GeoDataFrame index labels.

### 5.3 Blank values

For object and string-like fields, empty strings and whitespace-only strings are identified as blank values.

Examples:

```text
""
"   "
"\t"
```

Blank strings and null values are reported separately.

## 6. Duplicate detection

### 6.1 Exact duplicate records

When `duplicate_detection.exact` is enabled, the module compares all non-geometry attributes and the geometry representation.

Geometry is converted to Well-Known Binary hexadecimal representation (WKB hex) for comparison.

Two records are considered exact duplicates when their compared attribute values and geometry representations match.

Consequently, records with identical attributes but different geometries are not exact duplicates.

Missing geometries are represented as null comparison values. Records with otherwise identical attributes and missing geometries can therefore be classified as exact duplicates.

### 6.2 Selected-field duplicates

Selected-field duplicate detection compares only the configured fields.

For example:

```yaml
duplicate_detection:
  fields:
    - asset_id
```

If two or more records share the same complete `asset_id` value, they are reported as a duplicate group.

The comparison excludes records where a selected key contains a null or blank string.

This avoids treating multiple incomplete identifiers as valid duplicate keys.

### 6.3 Duplicate groups

Duplicate results include:
- Original feature index labels.
- Number of records in each group.
- All identified duplicate feature index labels.

The module uses positional row identities internally to reduce ambiguity when the original GeoDataFrame contains repeated index labels.

## 7. Result structure

The module follows the common project result contract:

```python
{
    "module": "attribute_validation",
    "status": "PASSED",
    "total_features": 100,
    "issues_found": 0,
    "details": {}
}
```

The five required keys are:

| Key | Description |
|---|---|
| `module` | Identifies the validation module. |
| `status` | `PASSED`, `WARNING`, or `FAILED`. |
| `total_features` | Number of input features. |
| `issues_found` | Number of reported issue categories and duplicate groups. |
| `details` | Detailed validation findings. |

### Status meanings

- `PASSED`: Validation checks completed without reported issues.
- `WARNING`: Validation completed and identified one or more data quality issues.
- `FAILED`: Validation could not be completed because of invalid input, configuration, or an execution error.

### Issue-count interpretation

`issues_found` counts findings, not affected records.

For example:
- One missing required field contributes one issue.
- A required field containing null values contributes one issue category.
- One duplicate group contributes one issue.

If a duplicate group contains five features, it contributes one duplicate-group issue, while all five feature indices are reported.

Exact duplicate and selected-field duplicate checks are independent. The same records may be reported by both checks when both are enabled.

## 8. Non-destructive behaviour

Module 3 is a reporting and validation component.

It does not:
- Delete duplicate records.
- Fill missing attribute values.
- Replace blank values.
- Modify attribute values.
- Reproject spatial data.
- Repair geometries.

The original GeoDataFrame is preserved.

## 9. Error handling

The module returns a `FAILED` result when:
- The input is not a GeoDataFrame.
- The requested profile does not exist.
- The configuration structure is invalid.
- Required configuration settings are malformed.
- Selected duplicate fields are missing.
- No validation checks are enabled.
- An unexpected execution error occurs.

Unexpected errors are logged using Python's logging framework.

## 10. Testing

The Module 3 test suite is located at:

`tests/test_attribute_validation.py`

The tests cover:
- Valid attribute data.
- Missing required fields.
- Null values.
- Blank and whitespace-only values.
- Exact duplicate records.
- Different geometries with matching attributes.
- Selected-field duplicate detection.
- Incomplete selected keys.
- Original dataset preservation.
- Unknown validation profiles.
- The five-key result contract.
- Repeated GeoDataFrame index labels.
- Exact duplicates with missing geometries.
- Blank selected duplicate keys.
- Profiles with no enabled checks.
- Multiple selected duplicate groups.

Run the Module 3 tests:

```powershell
uv run pytest tests/test_attribute_validation.py -v
```

Run the complete project test suite:

```powershell
uv run pytest -q
```

## 11. Current verification

At the time of this documentation update:
- Module 3 has 16 passing tests.
- The complete project suite has 59 passing tests.

These results describe the verified state before any subsequent code changes.

## 12. Known limitations and future improvements

Potential future enhancements include:
- Configurable case-insensitive duplicate matching.
- Normalisation of whitespace and text values before comparison.
- Configurable null and blank policies for optional fields.
- Stable feature identifiers in addition to GeoDataFrame index labels.
- More detailed reporting of affected feature records.
- Support and tests for complex object-valued attribute columns.
- Performance testing on large spatial datasets.

These enhancements should be introduced through agreed project requirements and additional tests.

## 13. Integration with Module 5

Module 5 is responsible for coordinating validation modules and collecting their results.

It can call Module 3 using the same loaded GeoDataFrame and selected validation profile used by the other applicable validation modules.

The returned dictionary follows the shared five-key result contract and can be included in the consolidated QA report.

Module 3 does not generate the final project report independently.
