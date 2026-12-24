"""
3着以内を当てるモデル（Plackett-Luce）で使う特徴量を作るモジュール。学習と予測で同じ処理を使う

騎手の直近・重賞成績、回りと距離、名騎手×名馬のタッグ、着差・クラスの上向き・枠
（exp/ の検証スクリプト exp_v308.py・exp_top3.py・exp_form.py から移した。どれも今回より前の日の情報だけで作る）
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import preprocessig

RAWDF_DIR = Path("..", "..", "common", "data", "rawdf")
MAPPING_DIR = RAWDF_DIR.parent / "mapping"
SMOOTHING = 30
PRIOR_WIN, PRIOR_TOP3 = 0.07, 0.21
BIG_RACE_CLASS = 5  # オープン以上（5: オープン, 6〜8: 重賞）
RIGHT_PLACES = {"札幌", "函館", "福島", "中山", "京都", "阪神", "小倉"}
LEFT_PLACES = {"東京", "新潟", "中京"}
JRA_PLACES = "札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉"
TOP_JOCKEY_TOP3 = 0.35  # 直近1年の3着内率がこれ以上の騎手を名騎手とする
TOP_HORSE_RANK = 3  # レース内の強さが上から何番目までを名馬とする
TABLE_END = pd.Timestamp("2023-01-01")  # 枠のふつうの着順は2023年より前のレースで作る
GATE_BUCKETS = 5
MIN_TABLE_RUNS = 30
BIG_WIN = 0.3  # これ以上の差をつけた勝ちを楽勝とみなす（秒）
NEAR_DIST = 200

JK_COLS = [
    "jk_n365", "jk_win365", "jk_top3_365", "jk_big_n", "jk_big_win", "jk_big_top3",
    "jk_win365_race_diff", "jk_win365_race_rank", "jk_big_top3_race_diff", "jk_upgrade",
]
COURSE_COLS = [
    "same_around_n", "same_around_rank_ratio", "other_around_rank_ratio", "around_gap",
    "top3_dist_mean", "top3_dist_gap", "best_dist_gap", "abs_distance_change",
]
TAG_COLS = ["horse_power", "horse_power_rank", "tag_score", "tag_score_race_rank", "is_tag"]
MARGIN_COLS = ["last_smargin", "mean3_smargin", "best5_smargin", "n_big_win5", "sim_best_smargin", "sim_n"]
CLASS_COLS = ["rr_trend3", "margin_trend3", "same_class_n", "same_class_improve", "same_class_smargin", "above_class_n"]
GATE_COLS = ["gate_resid_last", "gate_resid_mean5", "gate_adj_rr_mean5", "gate_exp_now"]
EXTRA_COLS = JK_COLS + COURSE_COLS + TAG_COLS + MARGIN_COLS + CLASS_COLS + GATE_COLS
HISTORY_COLS = ["race_id", "horse_id", "date", "jockey_id", "race_class", "rank"]



def rolling_rate(features: pd.DataFrame, key: pd.Series, counted: pd.Series, window: str, prefix: str) -> pd.DataFrame:
    """
    key ごとの、今回より前の日の window の間の出走数・勝率・3着内率（counted が真のレースだけ数える）
    少ない出走数でぶれないよう、全体の平均に寄せる
    """
    rank = pd.to_numeric(features["rank"], errors="coerce")
    use = rank.notna() & counted
    runs = pd.DataFrame({
        "key": key.astype(str).to_numpy(), "date": pd.to_datetime(features["date"]).to_numpy(),
        "n": use.astype(int).to_numpy(), "win": (use & (rank == 1)).astype(int).to_numpy(),
        "top3": (use & (rank <= 3)).astype(int).to_numpy(),
    })
    daily = runs.groupby(["key", "date"], as_index=False)[["n", "win", "top3"]].sum().sort_values("date")
    rolled = daily.set_index("date").groupby("key")[["n", "win", "top3"]].rolling(window, closed="left").sum().reset_index()
    merged = runs[["key", "date"]].merge(rolled, on=["key", "date"], how="left")
    n = merged["n"].fillna(0).to_numpy()
    return pd.DataFrame({
        f"{prefix}_n": n,
        f"{prefix}_win": (merged["win"].fillna(0).to_numpy() + SMOOTHING * PRIOR_WIN) / (n + SMOOTHING),
        f"{prefix}_top3": (merged["top3"].fillna(0).to_numpy() + SMOOTHING * PRIOR_TOP3) / (n + SMOOTHING),
    }, index=features.index)


def add_jockey(features: pd.DataFrame) -> pd.DataFrame:
    jockey = features["jockey_id"].astype(str)
    big = features["race_class"].astype(int) >= BIG_RACE_CLASS
    every = pd.Series(True, index=features.index)
    recent = rolling_rate(features, jockey, every, "365D", "jk")
    big_rate = rolling_rate(features, jockey, every & big.reindex(features.index), "1095D", "jk_big")
    out = pd.DataFrame(index=features.index)
    out["jk_n365"], out["jk_win365"], out["jk_top3_365"] = recent["jk_n"], recent["jk_win"], recent["jk_top3"]
    out["jk_big_n"], out["jk_big_win"], out["jk_big_top3"] = big_rate["jk_big_n"], big_rate["jk_big_win"], big_rate["jk_big_top3"]
    race = features["race_id"]
    out["jk_win365_race_diff"] = out["jk_win365"] - out["jk_win365"].groupby(race).transform("mean")
    out["jk_win365_race_rank"] = out["jk_win365"].groupby(race).rank(ascending=False, method="min")
    out["jk_big_top3_race_diff"] = out["jk_big_top3"] - out["jk_big_top3"].groupby(race).transform("mean")
    # 前走（このデータの中の、同じ馬の1つ前のレース）の騎手と比べて、今回の騎手がどれだけ上か
    order = features.assign(_d=pd.to_datetime(features["date"])).sort_values(["_d", "race_id"]).index
    prev = out.loc[order, "jk_win365"].groupby(features.loc[order, "horse_id"]).shift(1)
    out["jk_upgrade"] = out["jk_win365"] - prev.reindex(features.index)
    return out


def horse_history() -> pd.DataFrame:
    usecols = ["horse_id", "日付", "開催", "距離", "着順", "頭数"]
    hist = pd.read_csv(RAWDF_DIR / "horse_json_results.csv", sep="\t", dtype={"horse_id": str}, usecols=usecols)
    hist["date_h"] = pd.to_datetime(hist["日付"])
    hist["rank_num"] = pd.to_numeric(hist["着順"], errors="coerce")
    hist["n_horses"] = pd.to_numeric(hist["頭数"], errors="coerce")
    hist["dist"] = pd.to_numeric(hist["距離"].astype(str).str[1:], errors="coerce")
    place = hist["開催"].astype(str).str.extract(f"({JRA_PLACES})")[0]
    hist["around_h"] = np.where(place.isin(RIGHT_PLACES), 0, np.where(place.isin(LEFT_PLACES), 1, -1))
    hist = hist.dropna(subset=["rank_num"]).sort_values(["horse_id", "date_h"]).drop_duplicates(["horse_id", "date_h"])
    hist["rr"] = (hist["rank_num"] - 1) / (hist["n_horses"] - 1).clip(lower=1)
    return hist


def add_course(features: pd.DataFrame) -> pd.DataFrame:
    """
    今回より前の走だけから作る（地方・海外の走は回りを数えない）
    """
    hist = horse_history()
    hist = hist[hist["horse_id"].isin(set(features["horse_id"].astype(str)))].copy()
    g = hist.groupby("horse_id")
    for a in [0, 1]:
        hit = (hist["around_h"] == a).astype(int)
        hist[f"n_{a}"] = hit.groupby(hist["horse_id"]).cumsum()
        hist[f"rr_sum_{a}"] = (hist["rr"] * hit).groupby(hist["horse_id"]).cumsum()
    top3 = (hist["rank_num"] <= 3).astype(int)
    hist["n_top3"] = top3.groupby(hist["horse_id"]).cumsum()
    hist["dist_top3_sum"] = (hist["dist"].fillna(0) * top3).groupby(hist["horse_id"]).cumsum()
    # 一番良かった走（着順の割合が最小）の距離
    best_rr = g["rr"].cummin()
    hist["best_dist"] = hist["dist"].where(hist["rr"] == best_rr).groupby(hist["horse_id"]).ffill()
    hist["last_dist"] = hist["dist"]
    keep = ["horse_id", "date_h", "n_0", "rr_sum_0", "n_1", "rr_sum_1", "n_top3", "dist_top3_sum", "best_dist", "last_dist"]

    left = pd.DataFrame({
        "idx": features.index, "horse_id": features["horse_id"].astype(str).to_numpy(),
        "date_dt": pd.to_datetime(features["date"]).to_numpy(),
    }).sort_values("date_dt")
    m = pd.merge_asof(left, hist[keep].sort_values("date_h"), left_on="date_dt", right_on="date_h", by="horse_id",
                      allow_exact_matches=False).set_index("idx").reindex(features.index)
    around = features["around"].astype(int).to_numpy()
    same = np.where(around == 1, 1, 0)
    n_same = np.where(same == 1, m["n_1"], m["n_0"])
    n_other = np.where(same == 1, m["n_0"], m["n_1"])
    rr_same = np.where(same == 1, m["rr_sum_1"], m["rr_sum_0"]) / np.where(n_same > 0, n_same, np.nan)
    rr_other = np.where(same == 1, m["rr_sum_0"], m["rr_sum_1"]) / np.where(n_other > 0, n_other, np.nan)
    straight = around == -1
    out = pd.DataFrame(index=features.index)
    out["same_around_n"] = np.where(straight, np.nan, np.nan_to_num(n_same.astype(float)))
    out["same_around_rank_ratio"] = np.where(straight, np.nan, rr_same)
    out["other_around_rank_ratio"] = np.where(straight, np.nan, rr_other)
    out["around_gap"] = out["same_around_rank_ratio"] - out["other_around_rank_ratio"]
    course_len = features["course_len"].astype(float)
    out["top3_dist_mean"] = m["dist_top3_sum"] / m["n_top3"].where(m["n_top3"] > 0)
    out["top3_dist_gap"] = course_len - out["top3_dist_mean"]
    out["best_dist_gap"] = course_len - m["best_dist"]
    out["abs_distance_change"] = (course_len - m["last_dist"]).abs()
    return out


def add_tag(features: pd.DataFrame) -> pd.DataFrame:
    """
    馬の強さ = 近3走の賞金とタイム指数の最大値の、レース内の順位（1が一番強い）の平均。今回より前の情報だけで作る
    """
    race = features["race_id"]
    pct = pd.concat([
        features.groupby(race)[c].rank(pct=True, ascending=True) for c in ["prize_3races", "speed_index_max5races"]
    ], axis=1).mean(axis=1).fillna(0)
    features["horse_power"] = pct
    features["horse_power_rank"] = pct.groupby(race).rank(ascending=False, method="min")
    features["tag_score"] = features["jk_top3_365"] * pct
    features["tag_score_race_rank"] = features["tag_score"].groupby(race).rank(ascending=False, method="min")
    features["is_tag"] = ((features["jk_top3_365"] >= TOP_JOCKEY_TOP3) & (features["horse_power_rank"] <= TOP_HORSE_RANK)).astype(int)
    return features


def load_runs() -> pd.DataFrame:
    usecols = ["horse_id", "日付", "開催", "距離", "着順", "頭数", "馬番", "着差", "レース名"]
    h = pd.read_csv(RAWDF_DIR / "horse_json_results.csv", sep="\t", dtype={"horse_id": str}, usecols=usecols)
    h["date_h"] = pd.to_datetime(h["日付"])
    h["rank_h"] = pd.to_numeric(h["着順"], errors="coerce")
    h["n_h"] = pd.to_numeric(h["頭数"], errors="coerce")
    h["umaban_h"] = pd.to_numeric(h["馬番"], errors="coerce")
    h["smargin"] = pd.to_numeric(h["着差"], errors="coerce").clip(-3, 5)
    h["surface_h"] = h["距離"].astype(str).str[0]
    h["dist_h"] = pd.to_numeric(h["距離"].astype(str).str[1:], errors="coerce")
    h["place_h"] = h["開催"].astype(str).str.extract("(札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉)")[0]
    h["class_h"] = preprocessig.extract_race_class(h["レース名"])
    # 地方・海外のクラスは比べられないので使わない。ただし重賞（G3以上。交流の Jpn も含む）は比べてよいとして使う（2026-12-08 から。
    # それまでは交流G1・海外G1を走っても「上のクラスを走った数」が0だった）
    h["class_h"] = h["class_h"].where(h["place_h"].notna() | (h["class_h"] >= 6))
    h = h.dropna(subset=["rank_h", "n_h"]).drop_duplicates(["horse_id", "date_h"])
    h["rr"] = (h["rank_h"] - 1) / (h["n_h"] - 1).clip(lower=1)
    h["gate_pct"] = (h["umaban_h"] - 1) / (h["n_h"] - 1).clip(lower=1)
    h["bucket"] = np.minimum((h["gate_pct"] * GATE_BUCKETS).fillna(-1).astype(int), GATE_BUCKETS - 1)
    return h


def gate_table(h: pd.DataFrame):
    old = h[(h["date_h"] < TABLE_END) & h["place_h"].notna() & (h["bucket"] >= 0)]
    fine = old.groupby(["place_h", "surface_h", "dist_h", "bucket"])["rr"].agg(["mean", "size"])
    fine = fine[fine["size"] >= MIN_TABLE_RUNS]["mean"].rename("exp_fine")
    coarse = old.groupby(["surface_h", "bucket"])["rr"].mean().rename("exp_coarse")
    print(f"枠の表: 細かい {len(fine)}通り（{old['date_h'].min().date()}〜{old['date_h'].max().date()}、{len(old)}走）", flush=True)
    return fine, coarse


def expected_rr(df: pd.DataFrame, fine, coarse, place, surface, dist, bucket) -> pd.Series:
    key = pd.DataFrame({"place_h": df[place], "surface_h": df[surface], "dist_h": df[dist], "bucket": df[bucket]})
    out = key.merge(fine.reset_index(), on=["place_h", "surface_h", "dist_h", "bucket"], how="left")
    out = out.merge(coarse.reset_index(), on=["surface_h", "bucket"], how="left")
    return pd.Series(out["exp_fine"].fillna(out["exp_coarse"]).to_numpy(), index=df.index)


def build_form(features: pd.DataFrame) -> pd.DataFrame:
    h = load_runs()
    fine, coarse = gate_table(h)
    h["exp_rr"] = expected_rr(h, fine, coarse, "place_h", "surface_h", "dist_h", "bucket")
    h["gate_resid"] = h["rr"] - h["exp_rr"]  # マイナスなら、その枠にしては良かった

    place_names = {v: k for k, v in json.loads((MAPPING_DIR / "place.json").read_text(encoding="utf-8")).items()}
    type_names = {v: k for k, v in json.loads((MAPPING_DIR / "race_type.json").read_text(encoding="utf-8")).items()}
    keys = pd.DataFrame({
        "race_id": features["race_id"].astype(str), "horse_id": features["horse_id"].astype(str),
        "date": pd.to_datetime(features["date"]), "course_len": features["course_len"].astype(float),
        "surface": features["race_type"].astype(int).map(type_names), "cls": features["race_class"].astype(int),
        "place_name": features["place"].astype(int).map(place_names),
        "umaban": pd.to_numeric(features["umaban"], errors="coerce"),
    })
    n = keys.groupby("race_id")["horse_id"].transform("size")
    keys["bucket"] = np.minimum(((keys["umaban"] - 1) / (n - 1).clip(lower=1) * GATE_BUCKETS).fillna(-1).astype(int), GATE_BUCKETS - 1)
    keys["dist_key"] = keys["course_len"]
    keys["gate_exp_now"] = expected_rr(keys, fine, coarse, "place_name", "surface", "dist_key", "bucket")

    cols = ["horse_id", "date_h", "rr", "smargin", "surface_h", "dist_h", "class_h", "gate_resid", "exp_rr"]
    past = keys[["race_id", "horse_id", "date", "course_len", "surface", "cls"]].merge(h[cols], on="horse_id")
    past = past[past["date_h"] < past["date"]].sort_values(["race_id", "horse_id", "date_h"])
    g = past.groupby(["race_id", "horse_id"], sort=False)
    past["k"] = g.cumcount(ascending=False)  # 0 が前走
    idx = ["race_id", "horse_id"]

    def agg(mask, col, how):
        return past[mask].groupby(idx)[col].agg(how)

    out = keys[idx + ["gate_exp_now"]].set_index(idx)
    last, l3, l5 = past["k"] == 0, past["k"] < 3, past["k"] < 5
    out["last_smargin"] = agg(last, "smargin", "first")
    out["mean3_smargin"] = agg(l3, "smargin", "mean")
    out["best5_smargin"] = agg(l5, "smargin", "min")
    past["big_win"] = (past["smargin"] <= -BIG_WIN).astype(int)
    out["n_big_win5"] = agg(l5, "big_win", "sum")
    sim = (past["surface_h"] == past["surface"]) & ((past["dist_h"] - past["course_len"]).abs() <= NEAR_DIST)
    out["sim_best_smargin"] = agg(sim, "smargin", "min")
    out["sim_n"] = agg(sim, "smargin", "size")

    prev12 = (past["k"] >= 1) & (past["k"] <= 2)
    out["rr_trend3"] = agg(prev12, "rr", "mean") - agg(last, "rr", "first")  # プラスなら前走で着順が良くなった
    out["margin_trend3"] = agg(prev12, "smargin", "mean") - agg(last, "smargin", "first")
    same = (past["class_h"] == past["cls"]) & (past["cls"] >= 0)
    out["same_class_n"] = agg(same, "rr", "size")
    sc = past[same].groupby(idx)["rr"]
    improve = sc.first() - sc.last()  # 古い順に並んでいるので、最初 - 最後。プラスなら良くなった
    out["same_class_improve"] = improve.where(sc.size() >= 2)
    out["same_class_smargin"] = agg(same, "smargin", "mean")
    out["above_class_n"] = agg((past["class_h"] >= past["cls"]) & (past["cls"] >= 0), "rr", "size")

    out["gate_resid_last"] = agg(last, "gate_resid", "first")
    out["gate_resid_mean5"] = agg(l5, "gate_resid", "mean")
    # 枠の有利不利をならした着順の割合（0.5 が平均）
    adj = past["rr"] - past["exp_rr"] + 0.5
    out["gate_adj_rr_mean5"] = adj[l5].groupby([past.loc[l5, "race_id"], past.loc[l5, "horse_id"]]).mean()
    for c in ["sim_n", "same_class_n", "above_class_n", "n_big_win5"]:
        out[c] = out[c].fillna(0)
    return out.reset_index()


def add_extra(target: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    target に特徴量を加える。予測のときは history に過去のレース（HISTORY_COLS の列）を渡す
    （騎手の成績を数えるため。target より前の日の分だけを使う）。行の順番は変えない
    """
    target = target.reset_index(drop=True)
    target["race_id"], target["horse_id"] = target["race_id"].astype(str), target["horse_id"].astype(str)
    if history is None:
        jockey = add_jockey(target)
    else:
        history = history[history["date"].astype(str) < target["date"].astype(str).min()]
        part = target.assign(rank=np.nan)[HISTORY_COLS]
        both = pd.concat([history[HISTORY_COLS], part], ignore_index=True)
        # 騎手IDは、整数でも小数でも同じ人になるようにそろえる
        both["jockey_id"] = pd.to_numeric(both["jockey_id"].astype(str), errors="coerce").astype("Int64").astype(str)
        both["horse_id"], both["race_id"] = both["horse_id"].astype(str), both["race_id"].astype(str)
        both["race_class"] = both["race_class"].astype(int)
        jockey = add_jockey(both).tail(len(target)).reset_index(drop=True)
    out = add_tag(pd.concat([target, jockey, add_course(target)], axis=1))
    form = build_form(out)
    merged = out.merge(form, on=["race_id", "horse_id"], how="left")
    assert len(merged) == len(target)
    return merged
