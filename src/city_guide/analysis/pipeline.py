"""Reproducible Adult analysis. Offline by default; pandas tables + scipy tests."""
import argparse
import hashlib
import json
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2, chi2_contingency, fisher_exact
from statsmodels.stats.contingency_tables import StratifiedTable
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

URL = "https://archive.ics.uci.edu/static/public/2/adult.zip"
COLUMNS = ["age", "workclass", "fnlwgt", "education", "education-num",
           "marital-status", "occupation", "relationship", "race", "sex",
           "capital-gain", "capital-loss", "hours-per-week", "native-country", "income"]
NUMERIC = ["age", "fnlwgt", "education-num", "capital-gain", "capital-loss", "hours-per-week"]
BINS = [0, 20, 39, 40, 49, 59, 99]
LABELS = ["1–20", "21–39", "40", "41–49", "50–59", "60–99"]
GROUPS = ["40", ">40"]


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def download(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=120) as response:
        content = response.read()
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_bytes(content)
        with zipfile.ZipFile(temporary) as archive:
            if not {"adult.data", "adult.test"}.issubset(archive.namelist()):
                raise ValueError("Архив не содержит обе части Adult")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    write_json(path.with_suffix(".json"), {
        "source": URL, "doi": "10.24432/C5XW20",
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "license": "CC BY 4.0", "creators": "Barry Becker; Ronny Kohavi",
        "historical_data_year": 1994})


def read_snapshot(path):
    manifest = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError("Контрольная сумма Adult не совпадает с манифестом")
    parts = []
    with zipfile.ZipFile(path) as archive:
        for name in ("adult.data", "adult.test"):
            with archive.open(name) as source:
                frame = pd.read_csv(source, names=COLUMNS, dtype="string", comment="|", skipinitialspace=True)
            frame["source_file"] = name
            frame["source_row"] = np.arange(1, len(frame) + 1)
            parts.append(frame)
    return pd.concat(parts, ignore_index=True)


def prepare(raw):
    frame = raw.copy()
    for column in COLUMNS:
        frame[column] = frame[column].str.strip().replace({"?": pd.NA, "": pd.NA})
    frame["income"] = frame["income"].str.rstrip(".")
    for column in NUMERIC:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    stats = {"raw_rows": len(raw), "source_rows": raw.groupby("source_file").size().to_dict(),
             "missing_after_normalization": {c: int(v) for c, v in frame[COLUMNS].isna().sum().items()},
             "identical_feature_rows_retained": int(frame.duplicated(COLUMNS).sum())}
    valid = (frame["income"].isin(["<=50K", ">50K"]) &
             frame["hours-per-week"].between(1, 99) & frame["hours-per-week"].mod(1).eq(0)).fillna(False)
    stats["excluded_invalid_research_fields"] = int((~valid).sum())
    frame = frame.loc[valid].copy()
    frame["high_income"] = frame["income"].eq(">50K").astype(int)
    frame["hours_band"] = pd.cut(frame["hours-per-week"], BINS, labels=LABELS)
    frame["hours_group"] = np.where(frame["hours-per-week"] > 40, ">40",
                                    np.where(frame["hours-per-week"] == 40, "40", "<40"))
    stats.update(clean_rows=len(frame), missing_occupation=int(frame["occupation"].isna().sum()),
                 hypothesis_rows=int(frame["hours-per-week"].ge(40).sum()),
                 under_40_excluded_from_hypothesis=int(frame["hours-per-week"].lt(40).sum()),
                 occupation_hypothesis_rows=int((frame["hours-per-week"].ge(40) & frame["occupation"].notna()).sum()))
    return frame, stats


def contingency(frame):
    return pd.crosstab(frame["hours_group"], frame["high_income"]).reindex(index=GROUPS, columns=[0, 1], fill_value=0)


def proportions(frame, by):
    grouped = frame.groupby(by, observed=True)["high_income"].agg(n="size", high="sum")
    grouped["share"] = grouped["high"] / grouped["n"]
    low, high = proportion_confint(grouped["high"].to_numpy(), grouped["n"].to_numpy(), method="wilson")
    grouped["ci_low"], grouped["ci_high"] = low, high
    return grouped.reset_index()


def hypothesis(frame):
    sample = frame.loc[frame["hours-per-week"].ge(40)]
    table = contingency(sample)
    if (table.sum(axis=1) == 0).any() or (table.sum(axis=0) == 0).any():
        raise ValueError("Для проверки необходимы обе группы часов и обе категории дохода")
    stat, p, dof, expected = chi2_contingency(table, correction=False)
    if expected.min() < 5:
        raise ValueError("Ожидаемые частоты основной χ²-проверки меньше 5")
    n = table.sum(axis=1)
    shares = table[1] / n
    # Rows: 40, >40. Columns: low, high. OR describes >40 versus 40.
    odds_ratio = float(table.loc[">40", 1] * table.loc["40", 0] /
                       (table.loc[">40", 0] * table.loc["40", 1]))
    result = {"h0": "Доля дохода >50K одинакова при 40 и более 40 часах в неделю",
              "h1": "Доли различаются", "alpha": 0.05, "n": int(n.sum()),
              "table": {g: {str(c): int(table.loc[g, c]) for c in [0, 1]} for g in GROUPS},
              "chi2": float(stat), "dof": int(dof), "min_expected": float(expected.min()),
              "p_value": float(p), "p_display": "<1e-300" if p < 1e-300 else f"{p:.6g}",
              "reject_h0": bool(p < .05), "shares": shares.to_dict(),
              "difference_pp": float(100 * (shares[">40"] - shares["40"])),
              "risk_ratio": float(shares[">40"] / shares["40"]), "odds_ratio": odds_ratio,
              "cramers_v": float(np.sqrt(stat / n.sum())),
              "survey_weights_used_in_tests": False}
    records, strata = [], []
    for occupation, part in sample.dropna(subset=["occupation"]).groupby("occupation"):
        t = contingency(part)
        if (t.sum(axis=1) == 0).any():
            continue
        if (t.sum(axis=0) == 0).any():
            test, op, minimum = "Fisher", 1.0, 0.0
        else:
            _, op, _, exp = chi2_contingency(t, correction=False)
            minimum = float(exp.min())
            test = "chi2"
            if minimum < 5:
                test, op = "Fisher", fisher_exact(t).pvalue
        a, b = t.loc["40", 1], t.loc[">40", 1]
        n40, nplus = t.loc["40"].sum(), t.loc[">40"].sum()
        records.append(dict(occupation=occupation, n_40=int(n40), high_40=int(a),
                            n_over40=int(nplus), high_over40=int(b), share_40=float(a/n40),
                            share_over40=float(b/nplus), difference_pp=float(100*(b/nplus-a/n40)),
                            test=test, min_expected=minimum, p_value=float(op)))
        if (t.sum(axis=0) > 0).all():
            strata.append(t.to_numpy(dtype=float))
    occupations = pd.DataFrame(records)
    occupations["p_holm"] = multipletests(occupations["p_value"], method="holm")[1]
    occupations["reject_holm"] = occupations["p_holm"] < .05
    stratified = StratifiedTable(np.stack(strata, axis=2))
    cmh = stratified.test_null_odds(correction=False)
    result["occupation_adjusted"] = {"n": int(sum(t.sum() for t in strata)), "strata": len(strata),
        "chi2_cmh": float(cmh.statistic), "p_value": float(chi2.sf(cmh.statistic, 1)),
        "p_display": f"{chi2.sf(cmh.statistic, 1):.6g}",
        "common_odds_ratio": float(stratified.oddsratio_pooled),
        "common_odds_ratio_ci95": list(map(float, stratified.oddsratio_pooled_confint())),
        "positive_differences": int(occupations["difference_pp"].gt(0).sum()),
        "significant_holm": int(occupations["reject_holm"].sum())}
    # Descriptive sensitivity only; these weights do not reconstruct the survey design.
    weighted = {}
    for g, part in sample.groupby("hours_group"):
        weighted[g] = float(np.average(part["high_income"], weights=part["fnlwgt"]))
    result["fnlwgt_weighted_shares_descriptive_only"] = weighted
    return result, occupations, table


def plots(frame, output, occupations):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
    summary = proportions(frame, "hours_band")
    fig, ax = plt.subplots(figsize=(9, 5))
    x = np.arange(len(summary))
    pct = summary["share"].to_numpy() * 100
    errors = np.vstack([pct-summary["ci_low"]*100, summary["ci_high"]*100-pct])
    ax.bar(x, pct, color="#35758b", yerr=errors, capsize=4)
    ax.set(xticks=x, xticklabels=summary["hours_band"], xlabel="Рабочие часы в неделю",
           ylabel="Доля дохода >50 000 долларов, %", ylim=(0, max(pct)+12), title="Доход по диапазонам рабочих часов")
    for i, row in summary.iterrows():
        ax.text(i, row["share"]*100+2.4, f"{row['share']:.1%}\nn={row['n']:,}".replace(",", " "), ha="center", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(.5, .01, "Интервалы — 95% Уилсона; невзвешенные доли записей Adult (1994)", ha="center", fontsize=9)
    fig.tight_layout(rect=(0,.04,1,1)); fig.savefig(output / "income_by_hours.png", dpi=180); plt.close(fig)

    data = occupations.sort_values("share_40").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(10, 7))
    y = np.arange(len(data))
    for offset, prefix, label, color in [(-.15,"40","40 часов", "#35758b"),(.15,"over40",">40 часов", "#b65b32")]:
        lo, hi = proportion_confint(data[f"high_{prefix}"].to_numpy(), data[f"n_{prefix}"].to_numpy(), method="wilson")
        v = data[f"share_{prefix}"].to_numpy()
        ax.errorbar(v*100, y+offset, xerr=np.maximum(0, np.vstack([v-lo, hi-v])*100), fmt="o", capsize=3, label=label, color=color)
    ax.set(yticks=y, yticklabels=[f"{r.occupation} ({r.n_40}/{r.n_over40})" for r in data.itertuples()],
           xlabel="Доля дохода >50 000 долларов, %", title="Сравнение внутри профессиональных групп", xlim=(0,100))
    ax.legend(loc="lower right"); ax.grid(axis="x",alpha=.2); ax.spines[["top", "right"]].set_visible(False)
    fig.text(.5,.01,"В скобках: n при 40/>40 ч. Интервалы — 95% Уилсона; без поправки на множественность",ha="center",fontsize=9)
    fig.tight_layout(rect=(0,.04,1,1)); fig.savefig(output / "income_by_occupation.png",dpi=180); plt.close(fig)
    overall = proportions(frame.loc[frame["hours-per-week"].ge(40)], "hours_group").set_index("hours_group").loc[GROUPS]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(["40 часов", ">40 часов"], overall["share"]*100, color=["#35758b", "#b65b32"])
    for i, row in enumerate(overall.itertuples()):
        ax.text(i, row.share*100+1, f"{row.share:.2%}; n={row.n:,}".replace(",", " "), ha="center")
    ax.set(ylabel="Доля дохода >50 000 долларов, %", ylim=(0,50), title="Основное сравнение: 40 и более 40 часов в неделю")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(output / "income_comparison.png", dpi=180); plt.close(fig)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Рабочие часы и доход: Adult / Census Income")
    parser.add_argument("--archive", type=Path, default=Path("data/raw/adult.zip"))
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument("--processed", type=Path, default=Path("data/processed/adult.csv"))
    parser.add_argument("--download", action="store_true", help="Загрузить отсутствующий архив и манифест UCI")
    args = parser.parse_args()
    try:
        if not args.archive.exists():
            if not args.download:
                parser.error("Нет архива: используйте --download")
            download(args.archive)
        frame, cleaning = prepare(read_snapshot(args.archive))
        result, occupations, table = hypothesis(frame)
        args.output.mkdir(parents=True, exist_ok=True)
        args.processed.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(args.processed, index=False)
        write_json(args.output / "cleaning.json", cleaning)
        write_json(args.output / "hypothesis.json", result)
        occupations.to_csv(args.output / "occupation_comparison.csv", index=False)
        table.to_csv(args.output / "contingency.csv")
        plots(frame, args.output, occupations).to_csv(args.output / "hours_summary.csv", index=False)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, pd.errors.ParserError) as exc:
        raise SystemExit(f"Ошибка анализа: {exc}") from exc
    print(f"Adult: {len(frame)} записей; χ²={result['chi2']:.3f}; p {result['p_display']}; результаты: {args.output}")


if __name__ == "__main__":
    main()
