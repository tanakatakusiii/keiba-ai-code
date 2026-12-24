"""
来日した外国馬（horse_id の5〜6桁目が 19）の空の列を、似た成績の日本馬の値で埋める（v308g から。2026-12-08）

外国馬は日本の時計・調教・騎手などの列が空で、モデルは空を「割り引く」方に使うため低く見すぎていた
（2023〜2026 の24頭: 見積もり 14.5% → 実際 25.0%。埋めると 22.9%。検証は exp/exp_foreign_fill.py）。
似た日本馬: そのレースより前の日に、日本の重賞（race_class>=6）に出た日本の馬で、芝・ダートが同じもの。
  比べる列: 賞金（直近3走・10走・通算、log）、着順の割合（直近3走）、重賞勝ち、年齢、距離。標準化して近い順に30頭
空の列はその30頭の中央値で埋め、レース内の差（値−平均）と順位（百分率）を作り直す。
"""
import numpy as np
import pandas as pd

K = 30
# 外国馬で半分以上が空だった列（sire_/damsire_ と、レース内の差・順位は除く）
FILL_COLS = [
    "same_place_rank_mean", "same_place_top3_rate", "same_weather_rank_mean", "same_weather_top3_rate",
    "jockey_n_races_prev", "jockey_win_rate_prev", "jockey_top3_rate_prev", "jockey_surface_win_rate_prev", "jockey_prize_prev",
    "trainer_n_races_prev", "trainer_win_rate_prev", "trainer_top3_rate_prev", "trainer_surface_win_rate_prev", "trainer_prize_prev",
    "speed_index_1races", "speed_index_3races", "speed_index_5races", "agari_index_1races", "agari_index_3races", "agari_index_5races",
    "rank_diff_1races", "rank_diff_3races", "rank_diff_5races", "speed_index_max5races",
    "oikiri_prev_score", "oikiri_score_change", "oikiri_horse_mean3", "oikiri_vs_trainer", "jk_upgrade",
    "same_around_rank_ratio", "other_around_rank_ratio", "around_gap",
    "last_smargin", "mean3_smargin", "best5_smargin", "sim_best_smargin", "margin_trend3", "same_class_smargin",
    "trk_time_day_1", "trk_time_day_3", "trk_time_day_5", "trk_time_day_max5",
    "trk_agari_day_1", "trk_agari_day_3", "trk_agari_day_5", "trk_agari_day_max5",
]


def is_foreign(df: pd.DataFrame) -> pd.Series:
    return df["horse_id"].astype(str).str[4:6] == "19"


def _match(df: pd.DataFrame) -> np.ndarray:
    num = lambda c: pd.to_numeric(df[c].astype(str) if isinstance(df[c].dtype, pd.CategoricalDtype) else df[c], errors="coerce")
    m = pd.DataFrame({
        "lp3": np.log1p(num("prize_3races").clip(lower=0)),
        "lp10": np.log1p(num("prize_10races").clip(lower=0)),
        "lp1000": np.log1p(num("prize_1000races").clip(lower=0)),
        "rr3": num("rank_ratio_3races"),
        "big": num("n_big_win5"),
        "age": num("age"),
        "km": num("course_len") / 1000,
    })
    return m.fillna(0).to_numpy()


def fill(df: pd.DataFrame, pool: pd.DataFrame | None = None, k: int = K) -> pd.DataFrame:
    """
    df の外国馬の行の空を埋めて返す。pool は似た馬を探す表（省略すると df 自身）。どちらもそのレースより前の日だけを使う
    """
    fx = is_foreign(df).to_numpy()
    if not fx.any():
        return df
    pool = df if pool is None else pool
    cols = [c for c in FILL_COLS if c in df and c in pool]
    cls = pd.to_numeric(pool["race_class"].astype(str), errors="coerce").to_numpy()
    ok = (~is_foreign(pool).to_numpy()) & (cls >= 6)
    pool = pool[ok]
    pz, dz = _match(pool), _match(df)
    sd = pz.std(axis=0)
    sd[sd == 0] = 1
    pz, dz = pz / sd, dz / sd
    pdate = pd.to_datetime(pool["date"]).to_numpy()
    prt = pool["race_type"].astype(str).to_numpy()
    pv = np.array(pool[cols].apply(pd.to_numeric, errors="coerce"), dtype=float)
    out = df.copy()
    vals = np.array(out[cols].apply(pd.to_numeric, errors="coerce"), dtype=float, copy=True)
    ddate = pd.to_datetime(out["date"]).to_numpy()
    drt = out["race_type"].astype(str).to_numpy()
    for i in np.where(fx)[0]:
        cand = np.where((pdate < ddate[i]) & (prt == drt[i]))[0]
        if len(cand) < k:
            continue
        nn = cand[np.argsort(((pz[cand] - dz[i]) ** 2).sum(axis=1))[:k]]
        med = np.nanmedian(pv[nn], axis=0)
        hole = np.isnan(vals[i]) & ~np.isnan(med)
        vals[i, hole] = med[hole]
    out[cols] = vals
    g = out.groupby("race_id", observed=True)
    for c in cols:
        if f"{c}_race_diff" in out:
            out[f"{c}_race_diff"] = out[c] - g[c].transform("mean")
        if f"{c}_race_rank" in out:
            out[f"{c}_race_rank"] = g[c].rank(pct=True)
    return out
