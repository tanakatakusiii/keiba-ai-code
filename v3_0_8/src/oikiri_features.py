"""
追い切り評価（common/data/rawdf/oikiri.csv）から特徴量を作るモジュール
学習（train.py）と予測（predict.py）で同じ処理を使う
"""
from pathlib import Path

import pandas as pd

COMMON_RAWDF_DIR = Path("..", "..", "common", "data", "rawdf")
OIKIRI_PATH = COMMON_RAWDF_DIR / "oikiri.csv"
OIKIRI_PRED_PATH = COMMON_RAWDF_DIR / "oikiri_pred.csv"
RANK_SCORE = {"A": 4, "B": 3, "C": 2, "D": 1}
RANK_COLS = ["oikiri_score", "oikiri_score_race_diff", "oikiri_score_race_rank"]
HIST_COLS = ["oikiri_prev_score", "oikiri_score_change", "oikiri_horse_mean3", "oikiri_vs_trainer", "oikiri_race_mean"]


def load_oikiri(path: Path = OIKIRI_PATH) -> pd.DataFrame:
    oikiri = pd.read_csv(path, sep="\t", dtype={"race_id": str, "horse_id": str})
    oikiri = oikiri.drop_duplicates(["race_id", "horse_id"])
    oikiri["oikiri_score"] = oikiri["oikiri_rank"].map(RANK_SCORE)
    return oikiri[["race_id", "horse_id", "oikiri_score"]]


def add_oikiri_features(features: pd.DataFrame, oikiri: pd.DataFrame) -> pd.DataFrame:
    """
    評価と、同じレースの馬どうしの比較、今回より前の評価との比較を列に加える
    featuresは date の文字列（yyyy-mm-dd）を持つこと。行の順番と列の型は変えない
    """
    features = features.reset_index(drop=True)
    keys = pd.DataFrame({"race_id": features["race_id"].astype(str), "horse_id": features["horse_id"].astype(str)})
    score = keys.merge(oikiri, on=["race_id", "horse_id"], how="left")["oikiri_score"]

    work = pd.DataFrame({
        "race_id": keys["race_id"],
        "horse_id": keys["horse_id"],
        "date": features["date"].astype(str),
        "trainer_id": features["trainer_id"].astype(str).str.replace(r"\.0$", "", regex=True),
        "oikiri_score": score,
    }).sort_values(["date", "race_id"])
    by_race = work.groupby("race_id")["oikiri_score"]
    work["oikiri_score_race_diff"] = work["oikiri_score"] - by_race.transform("mean")
    work["oikiri_score_race_rank"] = by_race.rank(ascending=False, pct=True)
    work["oikiri_race_mean"] = by_race.transform("mean")

    by_horse = work.groupby("horse_id")["oikiri_score"]
    work["oikiri_prev_score"] = by_horse.shift(1)
    work["oikiri_score_change"] = work["oikiri_score"] - work["oikiri_prev_score"]
    work["oikiri_horse_mean3"] = by_horse.transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    trainer_mean = work.groupby("trainer_id")["oikiri_score"].transform(lambda s: s.shift(1).expanding().mean())
    work["oikiri_vs_trainer"] = work["oikiri_score"] - trainer_mean

    new_cols = work[RANK_COLS + HIST_COLS].sort_index()
    return pd.concat([features.drop(columns=RANK_COLS + HIST_COLS, errors="ignore"), new_cols], axis=1)


def add_oikiri_features_for_pred(pred: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """
    予測するレースの評価に、過去のレースの評価を合わせて特徴量を作る
    history: 過去のレースの race_id, horse_id, date, trainer_id
    """
    oikiri = pd.concat([load_oikiri(), load_oikiri(OIKIRI_PRED_PATH)]).drop_duplicates(["race_id", "horse_id"], keep="last")
    history = history[history["date"].astype(str) < pred["date"].astype(str).min()]
    cols = ["race_id", "horse_id", "date", "trainer_id"]
    merged = add_oikiri_features(pd.concat([history[cols], pred[cols]], ignore_index=True), oikiri)
    new_cols = merged[RANK_COLS + HIST_COLS].tail(len(pred)).reset_index(drop=True)
    return pd.concat([pred.reset_index(drop=True).drop(columns=RANK_COLS + HIST_COLS, errors="ignore"), new_cols], axis=1)
