"""
展開の再現（AIの読みと実際）と、Unity の動画用データ（build_site.py から使う）
"""
import json
import re

import pandas as pd

from parts.paths import SITE
from parts.races import parse_corner


def predicted_corners(df: pd.DataFrame, n_corners: int):
    """過去走の位置取りの平均から、各コーナーの並びを予想する（近い馬は横並びにする）"""
    res = []
    for ci in range(max(n_corners, 1)):
        w = ci / max(n_corners - 1, 1)
        key = (1 - w) * df["exp_early"] + w * df["exp_late"]
        order = df.assign(k=key).sort_values(["k", "umaban"])
        pos, prev, dist, lane = {}, None, 0.0, 0
        for _, r in order.iterrows():
            if prev is not None and r["k"] - prev < 0.04 and lane < 3:
                lane += 1
            elif prev is not None:
                dist += 1.0 + min((r["k"] - prev) * 12, 4)
                lane = 0
            pos[int(r["umaban"])] = [round(dist, 1), lane]
            prev = r["k"]
        res.append(pos)
    return res


def replay_data(df: pd.DataFrame, race: dict):
    actual = []
    for c in race["corners"]:
        actual.append({str(k): [v[0], v[1]] for k, v in parse_corner(c["raw"]).items()})
    fin = {}
    for _, h in df.iterrows():
        if h["rank"] and not pd.isna(h["gap"]):
            fin[str(int(h["umaban"]))] = [round(float(h["gap"]) * 6 + (h["rank"] - 1) * 0.15, 1), 0]
    pred_c = predicted_corners(df, len(race["corners"]))
    pf = df.sort_values("top3_prob", ascending=False) if "top3_prob" in df else df
    pred_fin = {str(int(u)): [round(i * 0.9, 1), 0] for i, u in enumerate(pf["umaban"])}
    return {
        "labels": [c["label"] for c in race["corners"]],
        "actual": actual + [fin],
        "pred": [{str(k): v for k, v in p.items()} for p in pred_c] + [pred_fin],
    }


UNITY_PLACES = {"東京", "京都"}   # Unity にコースのモデルがある競馬場
G1_PATTERN = re.compile(r"\((G1|GI|JpnI)\)")  # 動画にするのはG1だけ（レース名の末尾の格付け）
LENGTH_M = 2.4                     # 1馬身(m)
LANE_M, LANE_BASE_M = 1.4, 0.8     # 横の列1つぶんの幅と、内柵からの最初の列の距離(m)


def _fill(vals):
    """そのコーナーの通過順に出てこない馬(落馬・中止など)は、前後のコーナーの値で埋める"""
    out = list(vals)
    for i in range(len(out)):
        if out[i] is None:
            prev = next((out[j] for j in range(i - 1, -1, -1) if out[j] is not None), None)
            nxt = next((out[j] for j in range(i + 1, len(out)) if out[j] is not None), None)
            out[i] = prev if prev is not None else nxt if nxt is not None else [0.0, 0]
    return out


def export_unity_replay(days):
    """
    展開の再現用データ(予想と実際のコーナーごとの位置)を Unity の再生モード用に書き出す
    → site/unity/race_replay.json。動画は make_videos.py で作る
    """
    races = []
    for d in days:
        for r in d["races"]:
            if r["place"] not in UNITY_PLACES or not G1_PATTERN.search(r["title"]) or not r["dist"]:
                continue
            times = [h["time"] for h in r["horses"] if h["rank"] == 1 and h["time"]]
            if not times:
                continue
            horses = []
            for h in r["horses"]:
                key = str(h["u"])
                rec = {"id": int(h["hid"]) if h["hid"] else h["u"], "name": h["name"], "umaban": h["u"],
                       "wakuban": h["w"], "pred": h["p"] or 0.0, "jockey": h["jk"], "rank": h["rank"] or 0}
                for mode, src in (("pred", r["replay"]["pred"]), ("act", r["replay"]["actual"])):
                    vals = _fill([fr.get(key) for fr in src])
                    if mode == "act" and key not in src[-1]:
                        vals[-1] = [40.0, 0]  # 完走していない馬は大きく離して最後に
                    rec[f"{mode}Behind"] = [round(v[0] * LENGTH_M, 2) for v in vals]
                    rec[f"{mode}Lane"] = [round(LANE_BASE_M + v[1] * LANE_M, 2) for v in vals]
                horses.append(rec)
            races.append({"race_id": int(r["id"]), "place": r["place"], "date": d["date"], "race_num": r["r"],
                          "race_name": r["title"], "race_type": 1 if r["surface"] == "芝" else 0,
                          "course_len": r["dist"], "win_time": min(times), "labels": r["replay"]["labels"],
                          "horses": horses})
    out = SITE / "unity"
    out.mkdir(exist_ok=True)
    text = json.dumps({"races": races}, ensure_ascii=False, indent=1)
    path = out / "race_replay.json"
    if not path.exists() or path.read_text(encoding="utf-8") != text:  # 録画中に書き換えないよう、変わったときだけ書く
        path.write_text(text, encoding="utf-8")
    print(f"unity replay: {len(races)} races -> {out / 'race_replay.json'}")
