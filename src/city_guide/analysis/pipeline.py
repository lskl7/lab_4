import argparse
import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

URL = "https://download.geonames.org/export/dump/cities15000.zip"
COLUMNS = [
    "geoname_id",
    "name",
    "ascii_name",
    "alternate_names",
    "latitude",
    "longitude",
    "feature_class",
    "feature_code",
    "country_code",
    "alternate_countries",
    "admin1",
    "admin2",
    "admin3",
    "admin4",
    "population",
    "elevation",
    "dem",
    "timezone",
    "modified_at",
]


def download(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    response = httpx.get(URL, timeout=120, follow_redirects=True)
    response.raise_for_status()
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_bytes(response.content)
        with zipfile.ZipFile(temporary) as archive:
            if "cities15000.txt" not in archive.namelist():
                raise ValueError("В архиве отсутствует cities15000.txt")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    manifest = {
        "source": URL,
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "license": "CC BY 4.0 — GeoNames",
    }
    path.with_suffix(".json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def read_snapshot(path: Path) -> pd.DataFrame:
    manifest_path = path.with_suffix(".json")
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != manifest["sha256"]:
            raise ValueError("Контрольная сумма архива не совпадает с манифестом.")
    with zipfile.ZipFile(path) as archive, archive.open("cities15000.txt") as source:
        return pd.read_csv(source, sep="\t", names=COLUMNS, dtype="string")










