"""
確率の精度（build_site.py から使う）
"""
import math

import numpy as np
import pandas as pd


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c - h), min(1, c + h))


BINS = [0, .025, .05, .1, .15, .2, .3, .4, .6, 1.0001]


def calib_table(p: pd.Series, y: pd.Series, bins=BINS):
    cut = pd.cut(p, bins, right=False)
    rows = []
    for iv, g in pd.DataFrame({"p": p, "y": y, "c": cut}).groupby("c", observed=True):
        lo, hi = wilson(int(g["y"].sum()), len(g))
        rows.append({"lo": iv.left, "hi": min(iv.right, 1), "n": len(g), "pred": round(g["p"].mean(), 4),
                     "act": round(g["y"].mean(), 4), "ci": [round(lo, 4), round(hi, 4)]})
    return rows


def summary_metrics(df, pcol, ycol):
    p = df[pcol].clip(1e-6, 1 - 1e-6)
    y = df[ycol]
    ll = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
    brier = float(((p - y) ** 2).mean())
    tab = calib_table(df[pcol], df[ycol])
    ece = sum(r["n"] * abs(r["pred"] - r["act"]) for r in tab) / max(len(df), 1)
    return {"logloss": round(ll, 4), "brier": round(brier, 4), "ece": round(ece, 4), "n": int(len(df))}


def breakdown(ev: pd.DataFrame, ri: pd.DataFrame):
    """条件ごとの本命（勝率1位）の成績と、確率のずれ"""
    e = ev.merge(ri[["surface", "title", "distance"]], left_on="race_id", right_index=True, how="left")
    e["age_cls"] = np.where(e["title"].str.contains("2歳"), "2歳戦", "3歳以上")
    e["field_cls"] = pd.cut(e.groupby("race_id")["horse_id"].transform("size"), [0, 10, 14, 99],
                            labels=["10頭以下", "11〜14頭", "15頭以上"]).astype(str)
    e["dist_cls"] = pd.cut(e["distance"], [0, 1400, 1800, 9999], labels=["〜1400m", "1500〜1800m", "1900m〜"]).astype(str)
    rows = []
    for col, name in [("surface", "芝・ダート"), ("age_cls", "年齢"), ("dist_cls", "距離"), ("field_cls", "頭数")]:
        for v, g in e.groupby(col):
            if v in ("nan", "障") or g["race_id"].nunique() < 30:
                continue
            fav = g[g["pred_rank"] == 1]
            rows.append({"group": name, "value": v, "races": int(g["race_id"].nunique()),
                         "fav_win": round(float((fav["rank"] == 1).mean()), 3),
                         "fav_top3": round(float((fav["rank"] <= 3).mean()), 3),
                         "fav_pred": round(float(fav["win_prob"].mean()), 3),
                         "ece": summary_metrics(g, "win_prob", "target")["ece"]})
    return rows


def make_calib(ev: pd.DataFrame, ri: pd.DataFrame, preds: dict, live_dates: list[str], frames: dict) -> dict:
    """
    「確率の精度」のデータ。test は学習に使っていない期間、live はレースの前に作って載せた予想（build_site.py が選ぶ）
    """
    top3_bins = [0, .1, .2, .3, .4, .5, .6, .8, 1.0001]
    # レース前に作った予想がまだ無いときは、live を空にして test だけ返す
    live = pd.concat([preds[d].assign(day=d) for d in live_dates]) if live_dates else pd.DataFrame(columns=["race_id", "umaban", "win_prob", "top3_prob"])
    if live.empty:
        dates = ev["date"].dropna()
        return {"test": {"from": str(dates.min().date()), "to": str(dates.max().date()), "races": int(ev["race_id"].nunique()),
                         "table": calib_table(ev["win_prob"], ev["target"]), "metrics": summary_metrics(ev, "win_prob", "target"),
                         "fav_win": round(float((ev.loc[ev["pred_rank"] == 1, "rank"] == 1).mean()), 3),
                         "fav_top3": round(float((ev.loc[ev["top3_rank"] == 1, "rank"] <= 3).mean()), 3)},
                "test_top3": {"table": calib_table(ev["top3_prob"], (ev["rank"] <= 3).astype(int), top3_bins),
                              "metrics": summary_metrics(ev.assign(t3=(ev["rank"] <= 3).astype(int)), "top3_prob", "t3")},
                "live_win": {}, "live_top3": {}, "breakdown": breakdown(ev, ri)}
    live = live.merge(pd.concat([frames[r][["race_id", "umaban", "rank"]] for r in live["race_id"].unique() if r in frames]),
                      on=["race_id", "umaban"], how="inner")
    live["win"] = (live["rank"] == 1).astype(int)
    live["top3"] = (live["rank"] <= 3).astype(int)
    dates = ev["date"].dropna()
    return {
        "test": {"from": str(dates.min().date()), "to": str(dates.max().date()),
                 "races": int(ev["race_id"].nunique()), "table": calib_table(ev["win_prob"], ev["target"]),
                 "metrics": summary_metrics(ev, "win_prob", "target"),
                 "fav_win": round(float((ev.loc[ev["pred_rank"] == 1, "rank"] == 1).mean()), 3),
                 "fav_top3": round(float((ev.loc[ev["top3_rank"] == 1, "rank"] <= 3).mean()), 3)},
        "test_top3": {"table": calib_table(ev["top3_prob"], (ev["rank"] <= 3).astype(int), top3_bins),
                      "metrics": summary_metrics(ev.assign(t3=(ev["rank"] <= 3).astype(int)), "top3_prob", "t3")},
        "live_win": {"days": live_dates, "races": int(live["race_id"].nunique()),
                     "table": calib_table(live["win_prob"], live["win"]), "metrics": summary_metrics(live, "win_prob", "win")},
        "live_top3": {"table": calib_table(live["top3_prob"], live["top3"], top3_bins),
                      "metrics": summary_metrics(live, "top3_prob", "top3")},
        "breakdown": breakdown(ev, ri),
    }
