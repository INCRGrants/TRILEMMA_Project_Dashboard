from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import requests


EAFO_URLS = [
    "https://alternative-fuels-observatory.ec.europa.eu/transport-mode/road/latvia",
    "https://alternative-fuels-observatory.ec.europa.eu/transport-mode/road/latvia/vehicles-and-fleet",
    "https://alternative-fuels-observatory.ec.europa.eu/transport-mode/road/latvia/infrastructure",
]


def fetch_text(url: str) -> str:
    response = requests.get(
        url,
        timeout=30,
        headers={
            "User-Agent": "TRILEMMA-Research-Prototype/1.0",
        },
    )
    response.raise_for_status()
    return response.text


def extract_candidate_urls(base_url: str, html: str) -> list[str]:
    patterns = [
        r'https?://[^"\']+',
        r'["\']([^"\']+\.(?:js|json|csv|xlsx|geojson|api)[^"\']*)["\']',
        r'["\']([^"\']*/api/[^"\']*)["\']',
        r'["\']([^"\']*/data/[^"\']*)["\']',
    ]

    candidates: set[str] = set()

    for pattern in patterns:
        for match in re.findall(pattern, html, flags=re.IGNORECASE):
            if isinstance(match, tuple):
                match = match[0]

            value = str(match).strip()

            if not value:
                continue

            if value.startswith("//"):
                value = "https:" + value

            if value.startswith("/"):
                value = urljoin(base_url, value)

            if any(
                keyword in value.lower()
                for keyword in [
                    "api",
                    "json",
                    "csv",
                    "xlsx",
                    "geojson",
                    "chart",
                    "vehicle",
                    "fleet",
                    "charging",
                    "recharging",
                    "infrastructure",
                    "eafo",
                ]
            ):
                candidates.add(value)

    return sorted(candidates)


def extract_script_urls(base_url: str, html: str) -> list[str]:
    script_sources = re.findall(
        r'<script[^>]+src=["\']([^"\']+)["\']',
        html,
        flags=re.IGNORECASE,
    )

    return sorted(
        {
            urljoin(base_url, source)
            for source in script_sources
        }
    )


def main() -> None:
    output_dir = Path("data/interim/eafo_inspection")
    output_dir.mkdir(parents=True, exist_ok=True)

    all_candidates: set[str] = set()
    all_scripts: set[str] = set()

    for url in EAFO_URLS:
        print(f"\nInspecting: {url}")

        html = fetch_text(url)

        safe_name = (
            url.replace("https://", "")
            .replace("http://", "")
            .replace("/", "_")
            .replace("-", "_")
        )

        html_path = output_dir / f"{safe_name}.html"
        html_path.write_text(html, encoding="utf-8")

        print(f"Saved HTML: {html_path}")

        candidates = extract_candidate_urls(url, html)
        scripts = extract_script_urls(url, html)

        all_candidates.update(candidates)
        all_scripts.update(scripts)

        print("\nCandidate data URLs:")
        for candidate in candidates[:80]:
            print(f"  {candidate}")

        print("\nScript URLs:")
        for script in scripts[:80]:
            print(f"  {script}")

    candidate_path = output_dir / "candidate_urls.txt"
    candidate_path.write_text(
        "\n".join(sorted(all_candidates)),
        encoding="utf-8",
    )

    script_path = output_dir / "script_urls.txt"
    script_path.write_text(
        "\n".join(sorted(all_scripts)),
        encoding="utf-8",
    )

    print("\nSaved:")
    print(f"  {candidate_path}")
    print(f"  {script_path}")


if __name__ == "__main__":
    main()