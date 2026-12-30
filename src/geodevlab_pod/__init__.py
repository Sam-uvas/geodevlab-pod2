import argparse
import sys
from pathlib import Path


def _add_project_root():
    """Make the repository's src namespace available to the CLI."""
    current = Path.cwd().resolve()

    for candidate in (current, *current.parents):
        if (
            (candidate / "pyproject.toml").is_file()
            and (candidate / "src").is_dir()
        ):
            project_root = str(candidate)

            if project_root not in sys.path:
                sys.path.insert(0, project_root)

            return

    raise RuntimeError(
        "Could not locate the project root. "
        "Run this command from inside the project repository."
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="geodevlab-pod",
        description="Automated Spatial Data QA and Validation Tool",
    )

    parser.add_argument("--profile", required=True)
    parser.add_argument("--input", dest="input_directory")
    parser.add_argument("--output", dest="output_directory",
                        default="data/output")
    parser.add_argument("--config", dest="config_path",
                        default="config/config.yaml")
    parser.add_argument("--aoi", dest="aoi_path")
    parser.add_argument("--recursive", action="store_true")

    args = parser.parse_args()

    try:
        _add_project_root()

        from src.reporting.pipeline import run_validation_and_report

        result = run_validation_and_report(
            profile_name=args.profile,
            input_directory=args.input_directory,
            aoi_path=args.aoi_path,
            recursive=True if args.recursive else None,
            config_path=args.config_path,
            output_directory=args.output_directory,
        )

        pipeline = result["pipeline_result"]
        reports = result["report_paths"]
        maps = result["map_result"]

        print("\n========== SPATIAL DATA QA RESULTS ==========")
        print(f"Profile: {pipeline['profile_name']}")
        print(f"Overall status: {pipeline['overall_status']}")
        print(f"Files discovered: {pipeline['total_discovered']}")
        print(f"Files loaded: {pipeline['total_loaded']}")
        print(f"Load failures: {pipeline['total_load_failures']}")
        print(f"Features analysed: {pipeline['total_features']}")
        print(f"Total issues: {pipeline['total_issues']}")

        print("\n========== GENERATED REPORTS ==========")
        print(f"Summary report: {reports['summary_report']}")
        print(f"Detailed report: {reports['detailed_report']}")

        print("\n========== GENERATED GIS MAPS ==========")
        for map_name, map_path in maps["generated_maps"].items():
            print(f"{map_name}: {map_path}")

        if maps.get("skipped_datasets"):
            print("\nSkipped datasets:")
            for item in maps["skipped_datasets"]:
                print(f"- {item}")

        print("\nProcessing completed.")

        return 1 if pipeline["overall_status"] == "FAILED" else 0

    except Exception as error:
        import traceback
        traceback.print_exc()
        print(f"\nApplication error: {error!r}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
