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


def prepare(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    frame = raw.copy()
    stats = {"raw_rows": len(frame), "raw_missing": frame.isna().sum().to_dict()}
    numeric = ["geoname_id", "latitude", "longitude", "population", "elevation", "dem"]
    for column in numeric:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["modified_at"] = pd.to_datetime(frame["modified_at"], errors="coerce")
    for column in ["name", "country_code", "timezone"]:
        frame[column] = frame[column].str.strip().replace("", pd.NA)
    valid = (
        frame["geoname_id"].gt(0)
        & frame["geoname_id"].mod(1).eq(0)
        & frame["name"].notna()
        & frame["country_code"].str.fullmatch(r"[A-Z]{2}").fillna(False)
        & frame["feature_class"].eq("P")
        & frame["latitude"].between(-90, 90)
        & frame["longitude"].between(-180, 180)
        & frame["population"].gt(0)
        & frame["population"].mod(1).eq(0)
    ).fillna(False)
    stats["invalid_rows"] = int((~valid).sum())
    frame = frame.loc[valid].sort_values("modified_at", na_position="first")
    stats["duplicate_ids"] = int(frame.duplicated("geoname_id").sum())
    frame = frame.drop_duplicates("geoname_id", keep="last").copy()
    frame = frame.sort_values("geoname_id").reset_index(drop=True)
    frame[["geoname_id", "population"]] = frame[["geoname_id", "population"]].astype(
        "int64"
    )
    frame["abs_latitude"] = frame["latitude"].abs().astype(float)
    frame["log10_population"] = np.log10(frame["population"].astype(float))
    stats["clean_rows"] = len(frame)
    stats["countries"] = int(frame["country_code"].nunique())
    stats["clean_missing"] = frame.isna().sum().to_dict()
    return frame, stats


def hypothesis(frame: pd.DataFrame) -> dict:
    if len(frame) < 3:
        raise ValueError("Для исследования нужны как минимум три корректных города.")
    if frame["population"].nunique() < 2 or frame["abs_latitude"].nunique() < 2:
        raise ValueError("Проверка корреляции невозможна для постоянного признака.")
    rho = frame["population"].corr(frame["abs_latitude"], method="spearman")
    result = spearmanr(frame["population"], frame["abs_latitude"])
    alpha = 0.05
    return {
        "h0": "Ранговая корреляция населения и абсолютной широты равна нулю.",
        "h1": "Ранговая корреляция населения и абсолютной широты отличается от нуля.",
        "n": len(frame),
        "rho": float(rho),
        "p_value": float(result.pvalue),
        "alpha": alpha,
        "reject_h0": bool(result.pvalue < alpha),
    }


def plots(frame: pd.DataFrame, output: Path) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.hist(frame["log10_population"], bins=45, color="#287c8e", edgecolor="white")
    ax.set(
        xlabel="log₁₀(население)",
        ylabel="Количество городов",
        title="Распределение населения городов GeoNames",
    )
    fig.tight_layout()
    fig.savefig(output / "population_distribution.png", dpi=160)
    plt.close(fig)

    top = frame.nlargest(15, "population").sort_values("population")
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.barh(
        top["name"] + " (" + top["country_code"] + ")",
        top["population"] / 1_000_000,
        color="#287c8e",
    )
    ax.set(
        xlabel="Население, млн человек", title="15 крупнейших городов в снимке GeoNames"
    )
    fig.tight_layout()
    fig.savefig(output / "top_cities.png", dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 6))
    ax.scatter(
        frame["abs_latitude"],
        frame["population"],
        s=5,
        alpha=0.2,
        color="#287c8e",
        rasterized=True,
    )
    ax.set_yscale("log")
    ax.set(
        xlabel="Абсолютная широта, градусы",
        ylabel="Население (логарифмическая шкала)",
        title="Население и удалённость города от экватора",
    )
    ax.grid(alpha=0.15)
    fig.tight_layout()
    fig.savefig(output / "latitude_population.png", dpi=160)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Анализ снимка GeoNames cities15000.")
    parser.add_argument(
        "--archive", type=Path, default=Path("data/raw/cities15000.zip")
    )
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument(
        "--download", action="store_true", help="Скачать отсутствующий снимок"
    )
    args = parser.parse_args()
    try:
        if not args.archive.exists():
            if not args.download:
                parser.error("Архив не найден. Добавьте --download для загрузки.")
            download(args.archive)
        frame, cleaning = prepare(read_snapshot(args.archive))
        test = hypothesis(frame)
        args.output.mkdir(parents=True, exist_ok=True)
        processed = Path("data/processed")
        processed.mkdir(parents=True, exist_ok=True)
        frame.to_csv(processed / "cities.csv", index=False)
        for name, payload in [("cleaning.json", cleaning), ("hypothesis.json", test)]:
            (args.output / name).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        plots(frame, args.output)
    except (
        httpx.HTTPError,
        OSError,
        ValueError,
        zipfile.BadZipFile,
        pd.errors.ParserError,
    ) as exc:
        raise SystemExit(f"Ошибка анализа: {exc}") from exc
    print(f"Подготовлено {len(frame)} городов. Результаты: {args.output}")


if __name__ == "__main__":
    main()
