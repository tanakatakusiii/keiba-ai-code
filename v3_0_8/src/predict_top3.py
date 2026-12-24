r"""
v3_0_8 のモデル（pl_model.py）で予想を作り、data/05predict/pred_日付.csv に保存するスクリプト（v3_0_8/src で実行）

使い方:
    py -3.14 predict_top3.py 20261128 20261129            これからのレース（全期間で学習したモデル）
    py -3.14 predict_top3.py 20261128 20261129 --refresh  出走馬の過去成績も取り直す（枠順の確定後はこれで）
    py -3.14 predict_top3.py 20261121 20261122 --eval     終わったレース（2025年までで学習したモデル。サイトでは「事後」扱い）
    py -3.14 predict_top3.py --past 20261024              特徴量の表にある日を、eval のモデルでまとめて予想する（この日から）

予想を作った日時・モデル・枠順が決まっていたかは data/05predict/meta.json に残す
オッズがそろったレースはオッズのモデル（current.json の odds_version）で予想する。発売前のレースはオッズなしのモデル。
当日など、オッズが出たあとに --refresh で取り直すと、オッズのモデルに切り替わる
"""
import argparse
import json
from pathlib import Path

import pandas as pd

import calib_fix
import horse_memo
import pl_model as M
import predict as P
import train as T

META_PATH = P.OUTPUT_DIR / "meta.json"
COLS = ["race_id", "horse_id", "umaban", "tansho_odds", "popularity", "win_prob", "top3_prob", "top3_raw", "pred_rank", "top3_rank", "馬名", "memo", "model_version"]


def save(df: pd.DataFrame, which: str) -> None:
    df = df.assign(memo=[json.dumps(m, ensure_ascii=False) for m in horse_memo.build(df)])
    meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.is_file() else {}
    for date, d in df.groupby("date"):
        day = str(date).replace("-", "")
        d = d.copy()
        d["pred_rank"] = d.groupby("race_id")["win_prob"].rank(ascending=False, method="first").astype(int)
        d["top3_rank"] = d.groupby("race_id")["top3_prob"].rank(ascending=False, method="first").astype(int)
        d[COLS].sort_values(["race_id", "top3_rank"]).to_csv(P.OUTPUT_DIR / f"pred_{day}.csv", sep="\t", index=False)
        meta[day] = {"made": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"), "model": which, "version": M.VERSION, "odds_version": M.ODDS_VERSION,
                     "odds_races": int(d.loc[d["model_version"] == M.ODDS_VERSION, "race_id"].nunique()) if M.ODDS_VERSION else 0,
                     "races": int(d["race_id"].nunique()),
                     "gate_fixed": bool(d["umaban"].notna().all())}
        print(day, meta[day], flush=True)
    META_PATH.write_text(json.dumps(dict(sorted(meta.items())), ensure_ascii=False, indent=1), encoding="utf-8")


def _run(df: pd.DataFrame, which: str, version: str) -> pd.DataFrame:
    cols = json.loads(M.columns_path(version).read_text(encoding="utf-8"))
    out = pd.concat([df, M.predict(M.load_models(which, version), df, cols)], axis=1)
    out["top3_raw"] = out["top3_prob"]
    if version == M.VERSION:
        out["top3_prob"] = calib_fix.apply(out, out["top3_raw"])  # 癖の補正（本命の強気など）。オッズなしのモデルだけ
    out["model_version"] = version
    return out


def attach(df: pd.DataFrame, which: str) -> pd.DataFrame:
    """オッズがそろったレースはオッズのモデル（ODDS_VERSION）、まだのレースはオッズなしのモデルで予想する"""
    df = df.reset_index(drop=True)
    use = M.odds_features.has_odds(df) if M.ODDS_VERSION else pd.Series(False, index=df.index)
    parts = [_run(df[k].reset_index(drop=True), which, v) for k, v in [(~use, M.VERSION), (use, M.ODDS_VERSION)] if k.any()]
    out = pd.concat(parts, ignore_index=True)
    print(f"オッズのモデルで予想 {out.loc[out['model_version'] == M.ODDS_VERSION, 'race_id'].nunique()}R / "
          f"オッズなし {out.loc[out['model_version'] == M.VERSION, 'race_id'].nunique()}R", flush=True)
    return out


def past(start: str) -> None:
    data = M.load_data()
    start = pd.Timestamp(start).strftime("%Y-%m-%d")
    assert start >= "2026-07-01", "eval のモデルは 2026年6月までのデータを使っている"
    data = data[data["date"] >= start].reset_index(drop=True)
    names = pd.read_csv(P.COMMON_RAWDF_DIR / "results.csv", sep="\t", usecols=["race_id", "horse_id", "馬名"], dtype=str)
    data = data.merge(names.drop_duplicates(["race_id", "horse_id"]), on=["race_id", "horse_id"], how="left")
    redo = with_stopped_horses(start)
    if redo is not None:
        data = pd.concat([data[~data["race_id"].isin(redo["race_id"])], redo], ignore_index=True)
        for c in T.CATEGORICAL_COLS:
            data[c] = data[c].astype("category")
    save(attach(data, "eval"), "eval")


def with_stopped_horses(start: str) -> pd.DataFrame | None:
    """
    特徴量の表には競走中止の馬が入っていない（着順がないため）。出走はしているので、
    競走中止のあったレースは、結果の表の出走馬から予想のときと同じ手順で作り直す
    """
    raw = P.COMMON_RAWDF_DIR
    results = pd.read_csv(raw / "results.csv", sep="\t", dtype=str)
    info = pd.read_csv(raw / "race_info.csv", sep="\t", dtype=str).drop_duplicates("race_id")
    info["d"] = pd.to_datetime(info["info2"].str.extract(r"(\d{4}年\d{2}月\d{2}日)")[0], format="%Y年%m月%d日").dt.strftime("%Y-%m-%d")
    stopped = set(results.loc[results["着順"].isin(["中", "失"]), "race_id"])
    target = info[info["race_id"].isin(stopped) & (info["d"] >= start)]
    tmp = P.PREPROCESSED_DIR.parent / "05predict" / "tmp_stopped"
    tmp.mkdir(exist_ok=True)
    parts = []
    for day, g in target.groupby("d"):
        rows = results[results["race_id"].isin(g["race_id"]) & ~results["着順"].isin(["取", "除"])]
        rows.to_csv(tmp / "shutuba.csv", sep="\t", index=False)
        g.drop(columns="d").to_csv(tmp / "shutuba_info.csv", sep="\t", index=False)
        P.preprocessig.process_shutuba(input_dir=tmp, output_dir=tmp)
        P.preprocessig.process_info_results(input_dir=tmp, output_dir=tmp, save_filename="shutuba_info.csv")
        P.FeatureCreator(results_filepath=tmp / "shutuba.csv", race_info_filepath=tmp / "shutuba_info.csv", output_dir=tmp,
                         output_filename="features.csv").create_features()
        f = pd.read_csv(tmp / "features.csv", sep="\t")
        history = pd.read_csv(P.FEATURES_DIR / "features.csv", sep="\t", usecols=["race_id", "horse_id", "date", "trainer_id"])
        f = M.add_for_prediction(P.add_oikiri_features_for_pred(f, history).reset_index(drop=True))
        parts.append(f.merge(rows[["race_id", "horse_id", "馬名"]], on=["race_id", "horse_id"], how="left"))
        print("競走中止のあったレース", day, len(g), flush=True)
    return pd.concat(parts, ignore_index=True) if parts else None


def offline_entries(dates: list[str], weather: str, ground: str) -> None:
    """
    前に予想した日の、保存済みの出馬表・オッズ・追い切りをそのまま使う（取り直さない）
    """
    ids = sorted({r for d in dates for r in pd.read_csv(P.OUTPUT_DIR / f"pred_{d}.csv", sep="\t", dtype=str)["race_id"]})
    html, odds = P.COMMON_HTML_DIR / "shutuba", P.COMMON_HTML_DIR / "odds"
    P.creat_rawdf.create_shutuba([html / f"{i}.bin" for i in ids], [odds / f"{i}.json" for i in ids], weather=weather, ground=ground, save_dir=P.COMMON_RAWDF_DIR)
    rows = [r for i in ids for r in P.fetch_oikiri.parse_oikiri((P.COMMON_HTML_DIR / "oikiri_pred" / f"{i}.bin").read_bytes(), i)]
    pd.DataFrame(rows, columns=["race_id", "horse_id", "oikiri_rank", "oikiri_comment"]).to_csv(P.OIKIRI_PRED_PATH, sep="\t", index=False)


def upcoming(dates: list[str], which: str, weather: str, ground: str, refresh: bool, offline: bool = False) -> None:
    if offline:
        offline_entries(dates, weather, ground)
    else:
        P.scrape_oikiri(P.scrape_entries(dates, weather, ground, refresh))
    features = P.create_pred_features().reset_index(drop=True)
    data = M.add_for_prediction(features)
    for c in T.CATEGORICAL_COLS:
        data[c] = data[c].astype("category")
    names = pd.read_csv(P.COMMON_RAWDF_DIR / "shutuba.csv", sep="\t", usecols=["race_id", "horse_id", "馬名"], dtype=str)
    data = data.merge(names.drop_duplicates(["race_id", "horse_id"]), on=["race_id", "horse_id"], how="left")
    save(attach(data, which), which)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dates", nargs="*")
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--past", default=None)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--offline", action="store_true", help="保存済みの出馬表で予想し直す")
    ap.add_argument("--weather", default="晴")
    ap.add_argument("--ground", default="良")
    a = ap.parse_args()
    if a.past:
        past(a.past)
    if a.dates:
        upcoming(a.dates, "eval" if a.eval else "full", a.weather, a.ground, a.refresh, a.offline)


if __name__ == "__main__":
    main()
