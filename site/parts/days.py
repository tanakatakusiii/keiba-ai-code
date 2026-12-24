"""
終わった開催日の1日分（全レースの予想と結果、負けて強かった馬）を作る（build_site.py から使う）
"""
import json

import pandas as pd

from parts.bias import apply_bias, bias_label, day_bias
from parts.losers import strong_losers
from parts.replay import replay_data
from parts.style import attach_style


def memo_of(h) -> list:
    return json.loads(h["memo"]) if isinstance(h.get("memo"), str) else []


def raw_p3(h) -> dict:
    """p3r: 癖の補正（v3_0_8/src/calib_fix.py）をかける前の3着内率。Web版の買い方の判定は、検証した時と同じこちらを使う"""
    v = h.get("top3_raw")
    return {} if v is None or pd.isna(v) else {"p3r": round(float(v), 7)}


def horse_record(h) -> dict:
    """出走表の1頭分。キーの意味: u 馬番 / w 枠 / jk 騎手 / p 勝率 / p3 3着内率 / padj バイアス補正後 / hid 馬の番号"""
    return {"u": int(h["umaban"]), "w": int(h["waku"]), "name": h["name"], "jk": h["jockey"],
            "rank": None if pd.isna(h["rank"]) else int(h["rank"]), "gap": None if pd.isna(h["gap"]) else round(float(h["gap"]), 1),
            "p": round(float(h["win_prob"]), 4) if not pd.isna(h["win_prob"]) else None,
            "p3": round(float(h["top3_prob"]), 7) if not pd.isna(h["top3_prob"]) else None,
            **raw_p3(h),
            "padj": round(float(h["win_adj"]), 4), "memo": memo_of(h),
            "style": round(float(h["exp_late"]), 2), "runs": int(h["runs"]),
            "hid": None if pd.isna(h["horse_id"]) else str(h["horse_id"]),
            "time": None if pd.isna(h["time"]) else float(h["time"])}


def finished_race(rid: str, g: pd.DataFrame, ri, races, frames, hist, bias_fit) -> tuple[dict, list]:
    """1レース分のデータと、そのレースの負けて強かった馬"""
    info = ri.loc[rid]
    f = frames[rid].merge(g[["umaban", "horse_id", "win_prob", "top3_prob", *[c for c in ["top3_raw", "memo"] if c in g]]], on="umaban", how="left")
    f = f[~(f["rank"].isna() & f["win_prob"].isna())].reset_index(drop=True)  # 取消・除外など、予想も着順もない馬は出さない
    f["date"] = info["date"]
    f = attach_style(f, hist)
    gb, pb, k = day_bias(frames, ri, rid, before_only=True)
    f["win_adj"] = apply_bias(f["win_prob"].fillna(0).values, f["gate_ratio"].values,
                              f["exp_late"].values, gb, pb, bias_fit["beta_fit"])
    gb_all, pb_all, k_all = day_bias(frames, ri, rid, before_only=False)
    losers = strong_losers(f, races[rid], gb_all, pb_all, k_all)
    race = {
        "id": rid, "place": info["place"], "r": int(info["rnum"]), "title": info["title"],
        "surface": info["surface"], "dist": None if pd.isna(info["distance"]) else int(info["distance"]),
        "turn": info["turn"], "inout": info["inout"], "going": info["going"], "weather": info["weather"],
        "post": info["post"], "pace": races[rid]["pace"],
        "bias": {"g": round(gb, 3), "p": round(pb, 3), "n": k, "label": bias_label(gb, pb, k)},
        "bias_all": {"g": round(gb_all, 3), "p": round(pb_all, 3), "n": k_all},
        "horses": [horse_record(h) for _, h in f.sort_values("umaban").iterrows()], "replay": replay_data(f, races[rid]),
    }
    return race, losers


def finished_day(date: str, pred: pd.DataFrame, meta: dict, ri, races, frames, hist, bias_fit) -> dict:
    day_races, losers = [], []
    for rid, g in pred.groupby("race_id"):
        if rid not in frames:
            continue
        race, found = finished_race(rid, g, ri, races, frames, hist, bias_fit)
        day_races.append(race)
        losers += found
    losers.sort(key=lambda x: -x["score"])
    # 予想をレースの日より前に作ったか（=事前に出した予想か）
    prerace = meta["made"][:10].replace("-", "") < date
    return {"date": date, "prerace": prerace, "made": meta["made"], "races": sorted(day_races, key=lambda x: (x["place"], x["r"])), "losers": losers[:20]}
