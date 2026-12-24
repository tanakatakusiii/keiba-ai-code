"""
これからのレース（結果のない開催日）（build_site.py から使う）
"""
import ast
import json
import re
import unicodedata

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

from parts.paths import PLACE, RACE_HTML, RAWDF
from parts.days import raw_p3
from parts.style import attach_style


def upcoming_day(date: str, pr: pd.DataFrame, meta: dict, hist: pd.DataFrame):
    """出馬表と予想から、結果のない開催日を作る。枠順が決まっていない馬は w=0、u は仮の番号"""
    sh = pd.read_csv(RAWDF / "shutuba.csv", sep="\t", dtype=str)
    si = pd.read_csv(RAWDF / "shutuba_info.csv", sep="\t", dtype=str).set_index("race_id")
    races = []
    for rid, g in pr.groupby("race_id"):
        if rid not in si.index:
            continue
        info = si.loc[rid]
        i1 = ast.literal_eval(info["info1"])
        m = re.match(r"(障|芝|ダ)?(右|左)?(\d+)m", i1[0])
        page = RACE_HTML.parent / "shutuba" / f"{rid}.bin"
        data1 = unicodedata.normalize("NFKC", BeautifulSoup(page.read_bytes(), "lxml").find(class_="RaceData01").get_text(" ", strip=True)) if page.exists() else ""
        after = re.search(r"\d+m\s*(.{0,12})", data1)
        post = re.search(r"(\d{1,2}:\d{2})発走", data1)
        weather = re.search(r"天候\s*:\s*(\S+?)(?:\s|/|$)", data1)
        going = re.search(r"馬場\s*:\s*(\S+?)(?:\s|/|$)", data1)
        ent = sh[sh["race_id"] == rid][["horse_id", "枠番", "馬番", "騎手"]].drop_duplicates("horse_id")
        f = g.merge(ent, on="horse_id", how="left")
        f["date"] = pd.Timestamp(date)
        fixed = pd.to_numeric(f["馬番"], errors="coerce").notna().all()
        f["umaban"] = pd.to_numeric(f["馬番"], errors="coerce") if fixed else np.arange(1, len(f) + 1)
        f["umaban"] = f["umaban"].astype(int)
        f = attach_style(f.reset_index(drop=True), hist)
        horses = [{"u": int(h["umaban"]), "w": int(h["枠番"]) if fixed else 0, "name": h["馬名"], "jk": h["騎手"] if isinstance(h["騎手"], str) else "",
                   "rank": None, "gap": None, "p": round(float(h["win_prob"]), 4), "p3": round(float(h["top3_prob"]), 7),
                   **raw_p3(h), "padj": round(float(h["win_prob"]), 4),
                   "memo": json.loads(h["memo"]) if isinstance(h.get("memo"), str) else [], "style": round(float(h["exp_late"]), 2), "runs": int(h["runs"]),
                   "hid": str(h["horse_id"]), "time": None} for _, h in f.sort_values("umaban").iterrows()]
        tail = after.group(1) if after else ""
        races.append({"id": rid, "place": PLACE[rid[4:6]], "r": int(rid[10:12]), "title": info["title"],
                      "surface": (m.group(1) or "芝") if m else "", "dist": int(m.group(3)) if m else None,
                      "turn": "右" if "右" in tail else "左" if "左" in tail else "直", "inout": "外" if "外" in tail else "内" if "内" in tail else "",
                      # 天候・馬場は当日の発表後だけ出馬表に載る（無ければ空＝発表前）
                      "going": going.group(1) if going else "", "weather": weather.group(1) if weather else "", "post": post.group(1) if post else "", "pace": None, "fixed": bool(fixed),
                      "bias": {"g": 0, "p": 0, "n": 0, "label": ""}, "bias_all": {"g": 0, "p": 0, "n": 0},
                      "horses": horses, "replay": None})
    return {"date": date, "prerace": True, "upcoming": True, "made": meta.get("made", ""), "races": sorted(races, key=lambda x: (x["place"], x["r"])), "losers": []}
