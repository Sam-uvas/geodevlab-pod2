from collections.abc import Mapping, Sequence


VALID_STATUSES = {"PASSED", "WARNING", "FAILED"}


def aggregate_validation_results(results: Sequence[Mapping]) -> dict:
    """
    Aggregate validation results into one overall quality assessment.

    FAILED takes precedence over WARNING, which takes precedence
    over PASSED.

    Nested AOI analysis results are included in the assessment.
    """

    if isinstance(results, (str, bytes)) or not isinstance(results, Sequence):
        raise TypeError("results must be a sequence of validation result dictionaries")

    if not results:
        raise ValueError("At least one validation result is required")

    module_results = []
    statuses = []
    total_features = None
    total_issues = 0

    for result in results:
        if not isinstance(result, Mapping):
            raise TypeError("Each validation result must be a dictionary-like object")

        status = result.get("status")

        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid validation status: {status}")

        issues_found = result.get("issues_found")

        if not isinstance(issues_found, int) or isinstance(issues_found, bool) or issues_found < 0:
            raise ValueError("issues_found must be a non-negative integer")

        module_results.append(dict(result))
        statuses.append(status)
        total_issues += issues_found

        feature_count = result.get("total_features")

        if not isinstance(feature_count, int) or isinstance(feature_count, bool) or feature_count < 0:
            raise ValueError("total_features must be a non-negative integer")

        if total_features is None:
            total_features = feature_count
        elif total_features != feature_count:
            raise ValueError("Validation results contain inconsistent feature counts")

        details = result.get("details", {})

        if isinstance(details, Mapping):
            aoi_result = details.get("aoi_analysis")

            if aoi_result is not None:
                if not isinstance(aoi_result, Mapping):
                    raise TypeError("AOI analysis result must be dictionary-like")

                aoi_status = aoi_result.get("status")

                if aoi_status not in VALID_STATUSES:
                    raise ValueError(f"Invalid AOI analysis status: {aoi_status}")

                aoi_issues = aoi_result.get("issues_found")

                if (
                    not isinstance(aoi_issues, int)
                    or isinstance(aoi_issues, bool)
                    or aoi_issues < 0
                ):
                    raise ValueError(
                        "AOI issues_found must be a non-negative integer"
                    )

                statuses.append(aoi_status)
                total_issues += aoi_issues

    if "FAILED" in statuses:
        overall_status = "FAILED"
    elif "WARNING" in statuses:
        overall_status = "WARNING"
    else:
        overall_status = "PASSED"

    return {
        "status": overall_status,
        "total_features": total_features,
        "total_issues": total_issues,
        "total_modules": len(module_results),
        "module_results": module_results,
    }
