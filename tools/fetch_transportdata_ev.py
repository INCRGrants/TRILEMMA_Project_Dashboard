from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_sources.transportdata_client import (
    choose_latest_file_id,
    download_sample_xml,
    download_subscribed_file,
    fetch_public_metadata_json,
    get_subscribed_file_info,
    inspect_transportdata_xml,
)


def command_metadata(args: argparse.Namespace) -> None:
    metadata = fetch_public_metadata_json(
        dataset_id=args.dataset_id,
    )

    print("\nTransportdata public metadata")
    print("=" * 36)

    for key in [
        "nid",
        "uuid",
        "field_dataset_name",
        "field_dataset_description",
        "field_publisher_name",
        "field_update_frequency",
        "field_data_format_model",
        "field_data_format_schema",
        "field_field_data_format_syntax",
        "field_source_url",
        "field_snapshot_url",
        "field_field_data_sample",
        "field_access_interface",
        "field_downloadable",
    ]:
        print(f"{key}: {metadata.get(key)}")


def command_sample(args: argparse.Namespace) -> None:
    xml_path = download_sample_xml(
        output_path=args.output_path,
    )

    result = inspect_transportdata_xml(
        xml_path=xml_path,
        output_dir=args.output_dir,
    )

    print("\nTransportdata sample XML inspected")
    print("=" * 40)
    print(f"XML path:               {result.xml_path}")
    print(f"Unique XML elements:    {len(result.element_stats_df)}")
    print(f"Element stats CSV:      {Path(args.output_dir) / 'transportdata_element_stats.csv'}")
    print(f"Relevant elements CSV:  {Path(args.output_dir) / 'transportdata_relevant_elements.csv'}")
    print(f"Candidate counts CSV:   {Path(args.output_dir) / 'transportdata_candidate_counts.csv'}")

    print("\nCandidate object counts")
    print("-" * 40)

    if result.candidate_counts_df.empty:
        print("No candidate charging/location/status/price elements detected.")
    else:
        print(result.candidate_counts_df.head(100).to_string(index=False))


def command_file_info(args: argparse.Namespace) -> None:
    file_info = get_subscribed_file_info(
        api_key=args.api_key,
    )

    print("\nTransportdata subscribed file info")
    print("=" * 40)
    print(f"Dataset: {file_info.dataset}")

    if not file_info.files:
        print("No files returned.")
        return

    print("\nFiles:")
    for file_metadata in file_info.files:
        print(
            f"  file_id={file_metadata.get('file_id')} | "
            f"name={file_metadata.get('file_name')} | "
            f"size={file_metadata.get('file_size')}"
        )


def command_download(args: argparse.Namespace) -> None:
    file_id = args.file_id

    if file_id is None:
        file_info = get_subscribed_file_info(
            api_key=args.api_key,
        )
        file_id = choose_latest_file_id(file_info)

    xml_path = download_subscribed_file(
        file_id=file_id,
        file_format=args.format,
        output_path=args.output_path,
        api_key=args.api_key,
    )

    result = inspect_transportdata_xml(
        xml_path=xml_path,
        output_dir=args.output_dir,
    )

    print("\nTransportdata subscribed XML downloaded and inspected")
    print("=" * 56)
    print(f"File ID:                {file_id}")
    print(f"XML path:               {result.xml_path}")
    print(f"Unique XML elements:    {len(result.element_stats_df)}")
    print(f"Element stats CSV:      {Path(args.output_dir) / 'transportdata_element_stats.csv'}")
    print(f"Relevant elements CSV:  {Path(args.output_dir) / 'transportdata_relevant_elements.csv'}")
    print(f"Candidate counts CSV:   {Path(args.output_dir) / 'transportdata_candidate_counts.csv'}")

    print("\nCandidate object counts")
    print("-" * 56)

    if result.candidate_counts_df.empty:
        print("No candidate charging/location/status/price elements detected.")
    else:
        print(result.candidate_counts_df.head(100).to_string(index=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch and inspect transportdata.gov.lv EV charging dataset."
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    metadata_parser = subparsers.add_parser(
        "metadata",
        help="Fetch public metadata JSON.",
    )

    metadata_parser.add_argument(
        "--dataset-id",
        type=str,
        default="429625",
        help="Dataset numeric ID.",
    )

    sample_parser = subparsers.add_parser(
        "sample",
        help="Download and inspect public sample XML.",
    )

    sample_parser.add_argument(
        "--output-path",
        type=str,
        default="data/interim/transportdata/latvia_0.xml",
        help="Where sample XML will be saved.",
    )

    sample_parser.add_argument(
        "--output-dir",
        type=str,
        default="data/interim/transportdata",
        help="Inspection output directory.",
    )

    file_info_parser = subparsers.add_parser(
        "file-info",
        help="Get subscribed dataset file info. Requires x-api-key.",
    )

    file_info_parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="Transportdata API key. If omitted, TRANSPORTDATA_API_KEY is used.",
    )

    download_parser = subparsers.add_parser(
        "download",
        help="Download subscribed file. Requires x-api-key.",
    )

    download_parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="Transportdata API key. If omitted, TRANSPORTDATA_API_KEY is used.",
    )

    download_parser.add_argument(
        "--file-id",
        type=str,
        default=None,
        help="File ID. If omitted, latest file_id from file-info is used.",
    )

    download_parser.add_argument(
        "--format",
        type=str,
        default="xml",
        choices=[
            "xml",
            "geojson",
        ],
        help="Download format.",
    )

    download_parser.add_argument(
        "--output-path",
        type=str,
        default="data/interim/transportdata/transportdata_ev_charging.xml",
        help="Where downloaded file will be saved.",
    )

    download_parser.add_argument(
        "--output-dir",
        type=str,
        default="data/interim/transportdata",
        help="Inspection output directory.",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "metadata":
        command_metadata(args)
        return

    if args.command == "sample":
        command_sample(args)
        return

    if args.command == "file-info":
        command_file_info(args)
        return

    if args.command == "download":
        command_download(args)
        return

    raise ValueError(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    main()