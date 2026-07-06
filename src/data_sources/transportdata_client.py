from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import pandas as pd
import requests


TRANSPORTDATA_BASE_URL = "https://www.transportdata.gov.lv"
TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS = 60

TRANSPORTDATA_EV_DATASET_ID = "429625"
TRANSPORTDATA_EV_DATASET_UUID = "a377a160-baa1-4b67-b4e8-6612cd289e22"
TRANSPORTDATA_EV_SAMPLE_XML_URL = (
    "https://www.transportdata.gov.lv/npp-test/latvia_0.xml"
)


@dataclass
class TransportdataFileInfo:
    dataset: int | None
    files: list[dict[str, Any]]


@dataclass
class TransportdataXmlInspectionResult:
    xml_path: Path
    element_stats_df: pd.DataFrame
    relevant_elements_df: pd.DataFrame
    candidate_counts_df: pd.DataFrame


def strip_namespace(tag: str) -> str:
    """
    Converts:
    {namespace}elementName -> elementName
    """
    return re.sub(r"^\{.*\}", "", str(tag))


def get_transportdata_api_key(
    api_key: str | None = None,
) -> str:
    """
    Resolves API key from argument or environment variable.

    PowerShell example:
    $env:TRANSPORTDATA_API_KEY="your-key-here"
    """
    resolved_api_key = api_key or os.getenv("TRANSPORTDATA_API_KEY")

    if not resolved_api_key:
        raise ValueError(
            "Transportdata API key is missing. "
            "Pass api_key=... or set TRANSPORTDATA_API_KEY environment variable."
        )

    return resolved_api_key


def build_headers(
    api_key: str | None = None,
    require_api_key: bool = False,
) -> dict[str, str]:
    headers = {
        "User-Agent": "TRILEMMA-Research-Prototype/1.0",
        "Accept": "application/json,application/xml,text/xml,*/*",
    }

    if require_api_key:
        headers["x-api-key"] = get_transportdata_api_key(api_key)

    return headers


def fetch_public_metadata_json(
    dataset_id: str = TRANSPORTDATA_EV_DATASET_ID,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """
    Public metadata endpoint.

    GET /lv/public/metadata/data?dataset_id=...
    """
    active_session = session or requests.Session()

    response = active_session.get(
        f"{TRANSPORTDATA_BASE_URL}/lv/public/metadata/data",
        params={
            "dataset_id": dataset_id,
        },
        headers=build_headers(),
        timeout=TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError(
            "Unexpected metadata response structure. Expected JSON object."
        )

    return payload


def fetch_dcat_metadata_xml(
    dataset_uuid: str = TRANSPORTDATA_EV_DATASET_UUID,
    output_path: str | Path = "data/interim/transportdata/metadata_dcat.xml",
    session: requests.Session | None = None,
) -> Path:
    """
    Public/subscriber DCAT metadata endpoint.

    GET /api/v1/subscriber/metadata_dcat/{dataset_id}
    """
    active_session = session or requests.Session()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    response = active_session.get(
        f"{TRANSPORTDATA_BASE_URL}/api/v1/subscriber/metadata_dcat/{dataset_uuid}",
        headers=build_headers(),
        timeout=TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    output_path.write_bytes(response.content)

    return output_path


def fetch_all_dcat_metadata_xml(
    output_path: str | Path = "data/interim/transportdata/all_metadata_dcat.xml",
    session: requests.Session | None = None,
) -> Path:
    """
    Gets all DCAT metadata.

    GET /api/v1/subscriber/metadata_dcat
    """
    active_session = session or requests.Session()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    response = active_session.get(
        f"{TRANSPORTDATA_BASE_URL}/api/v1/subscriber/metadata_dcat",
        headers=build_headers(),
        timeout=TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    output_path.write_bytes(response.content)

    return output_path


def get_subscribed_file_info(
    api_key: str | None = None,
    session: requests.Session | None = None,
) -> TransportdataFileInfo:
    """
    Requires x-api-key.

    GET /api/v1/metadata/file/info

    The API key identifies the subscribed dataset.
    """
    active_session = session or requests.Session()

    response = active_session.get(
        f"{TRANSPORTDATA_BASE_URL}/api/v1/metadata/file/info",
        headers=build_headers(
            api_key=api_key,
            require_api_key=True,
        ),
        timeout=TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Unexpected file info response. Expected JSON object.")

    files = payload.get("files") or []

    if not isinstance(files, list):
        raise ValueError("Unexpected file info response. 'files' must be a list.")

    dataset_value = payload.get("dataset")

    try:
        dataset = int(dataset_value) if dataset_value is not None else None
    except ValueError:
        dataset = None

    return TransportdataFileInfo(
        dataset=dataset,
        files=files,
    )


def download_subscribed_file(
    file_id: str,
    file_format: str = "xml",
    output_path: str | Path = "data/interim/transportdata/subscribed_file.xml",
    api_key: str | None = None,
    session: requests.Session | None = None,
) -> Path:
    """
    Requires x-api-key.

    POST /api/v1/get/file/download-file

    If the dataset distribution mode is data change stream, OpenAPI says file_id='1'.
    Otherwise file_id should come from /api/v1/metadata/file/info.
    """
    active_session = session or requests.Session()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    response = active_session.post(
        f"{TRANSPORTDATA_BASE_URL}/api/v1/get/file/download-file",
        headers=build_headers(
            api_key=api_key,
            require_api_key=True,
        ),
        json={
            "file_id": str(file_id),
            "format": file_format,
        },
        timeout=TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS,
    )

    if response.status_code == 204:
        raise ValueError("Dataset does not have any data at the moment.")

    response.raise_for_status()

    output_path.write_bytes(response.content)

    return output_path


def download_sample_xml(
    url: str = TRANSPORTDATA_EV_SAMPLE_XML_URL,
    output_path: str | Path = "data/interim/transportdata/latvia_0.xml",
    session: requests.Session | None = None,
) -> Path:
    """
    Downloads public sample XML from metadata.
    """
    active_session = session or requests.Session()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    response = active_session.get(
        url,
        headers={
            "User-Agent": "TRILEMMA-Research-Prototype/1.0",
            "Accept": "application/xml,text/xml,*/*",
        },
        timeout=TRANSPORTDATA_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    output_path.write_bytes(response.content)

    return output_path


def load_xml_root(path: str | Path) -> ET.Element:
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"XML file not found: {path}")

    tree = ET.parse(path)

    return tree.getroot()


def collect_element_statistics(root: ET.Element) -> pd.DataFrame:
    counter: Counter[str] = Counter()

    for element in root.iter():
        counter[strip_namespace(element.tag)] += 1

    rows = [
        {
            "element_name": element_name,
            "count": count,
        }
        for element_name, count in counter.most_common()
    ]

    return pd.DataFrame(rows)


def collect_relevant_elements(root: ET.Element) -> pd.DataFrame:
    relevant_keywords = [
        "charging",
        "charge",
        "charger",
        "station",
        "point",
        "connector",
        "evse",
        "electric",
        "fuel",
        "refill",
        "status",
        "price",
        "tariff",
        "operator",
        "location",
        "latitude",
        "longitude",
    ]

    rows: list[dict[str, Any]] = []

    for element in root.iter():
        element_name = strip_namespace(element.tag)
        element_name_lower = element_name.lower()

        if not any(keyword in element_name_lower for keyword in relevant_keywords):
            continue

        text = element.text.strip() if element.text else ""

        rows.append(
            {
                "element_name": element_name,
                "text": text[:300],
                "attributes": str(element.attrib),
            }
        )

    return pd.DataFrame(rows)


def count_candidate_objects(element_stats_df: pd.DataFrame) -> pd.DataFrame:
    if element_stats_df.empty:
        return pd.DataFrame(columns=["candidate_type", "element_name", "count"])

    candidate_rules = {
        "charging_station": [
            "chargingStation",
            "electricChargingStation",
            "fuelStation",
            "parkingFacility",
            "facility",
        ],
        "charging_point_or_evse": [
            "chargingPoint",
            "electricChargingPoint",
            "evse",
            "equipment",
            "connector",
        ],
        "status": [
            "status",
            "availability",
            "occupation",
        ],
        "price_or_tariff": [
            "price",
            "tariff",
            "payment",
        ],
        "location": [
            "location",
            "latitude",
            "longitude",
            "point",
        ],
    }

    rows: list[dict[str, Any]] = []

    for candidate_type, keywords in candidate_rules.items():
        for _, row in element_stats_df.iterrows():
            element_name = str(row["element_name"])
            element_name_lower = element_name.lower()

            if any(keyword.lower() in element_name_lower for keyword in keywords):
                rows.append(
                    {
                        "candidate_type": candidate_type,
                        "element_name": element_name,
                        "count": int(row["count"]),
                    }
                )

    if not rows:
        return pd.DataFrame(columns=["candidate_type", "element_name", "count"])

    return pd.DataFrame(rows).sort_values(
        by=[
            "candidate_type",
            "count",
        ],
        ascending=[
            True,
            False,
        ],
    ).reset_index(drop=True)


def inspect_transportdata_xml(
    xml_path: str | Path,
    output_dir: str | Path = "data/interim/transportdata",
) -> TransportdataXmlInspectionResult:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    xml_path = Path(xml_path)

    root = load_xml_root(xml_path)

    element_stats_df = collect_element_statistics(root)
    relevant_elements_df = collect_relevant_elements(root)
    candidate_counts_df = count_candidate_objects(element_stats_df)

    element_stats_df.to_csv(
        output_dir / "transportdata_element_stats.csv",
        index=False,
        encoding="utf-8-sig",
    )

    relevant_elements_df.to_csv(
        output_dir / "transportdata_relevant_elements.csv",
        index=False,
        encoding="utf-8-sig",
    )

    candidate_counts_df.to_csv(
        output_dir / "transportdata_candidate_counts.csv",
        index=False,
        encoding="utf-8-sig",
    )

    return TransportdataXmlInspectionResult(
        xml_path=xml_path,
        element_stats_df=element_stats_df,
        relevant_elements_df=relevant_elements_df,
        candidate_counts_df=candidate_counts_df,
    )


def choose_latest_file_id(file_info: TransportdataFileInfo) -> str:
    """
    Chooses the last/largest file_id from file info response.
    """
    if not file_info.files:
        raise ValueError("No files found in subscribed dataset file info.")

    parsed_files: list[tuple[int, dict[str, Any]]] = []

    for file_metadata in file_info.files:
        raw_file_id = file_metadata.get("file_id")

        try:
            file_id_int = int(raw_file_id)
        except (TypeError, ValueError):
            continue

        parsed_files.append((file_id_int, file_metadata))

    if not parsed_files:
        raise ValueError("Could not parse any numeric file_id from file info.")

    selected_file_id, _ = sorted(parsed_files, key=lambda item: item[0])[-1]

    return str(selected_file_id)