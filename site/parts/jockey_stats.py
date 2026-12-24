"""
騎手ページのデータを作るモジュール（build_site.py から使う）

直近3年の JRA の結果だけから集計する。外部サイトの数字は使わない
1行 = [名前, 騎乗数, 1着, 2着以内, 3着以内, 人気から見込まれる3着以内の数, 単勝回収率, 複勝回収率]
「見込み」は、同じ人気・同じくらいの頭数の馬が、全騎手の平均でどれだけ3着以内に来たか。実際との差が、馬の人気だけでは説明できない部分
"""
import re

import numpy as np
import pandas as pd

YEARS = 3
MIN_RIDES = 30      # 直近3年でこれ未満の騎手は載せない
ACTIVE_DAYS = 120   # この日数のあいだに騎乗がない騎手は載せない
MIN_COURSE = 20     # 得意・苦手のコースに出す最小の騎乗数
SHRINK = 50         # 騎乗の少ない条件の差を0に寄せる
CLASS = ["G1", "G2", "G3", "オープン", "3勝", "2勝", "1勝", "未勝利", "新馬", "障害"]
POP = [(1, 1, "1番人気"), (2, 2, "2番人気"), (3, 3, "3番人気"), (4, 5, "4〜5番人気"), (6, 9, "6〜9番人気"), (10, 99, "10番人気〜")]
DIST = [(0, 1400, "短距離（〜1400m）"), (1401, 1800, "マイル（〜1800m）"), (1801, 2100, "中距離（〜2100m）"), (2101, 9999, "長距離（2101m〜）")]


def _bin(s, bins):
    out = pd.Series("", index=s.index)
    for lo, hi, name in bins:
        out[(s >= lo) & (s <= hi)] = name
    return out


def load(rawdf, ri: pd.DataFrame, passing: pd.DataFrame) -> pd.DataFrame:
    res = pd.read_csv(rawdf / "results.csv", sep="\t", dtype=str)
    res["rank"] = pd.to_numeric(res["着順"], errors="coerce")
    res = res[res["rank"].notna() & res["jockey_id"].notna()].drop_duplicates(["race_id", "horse_id"])
    raw = pd.read_csv(rawdf / "race_info.csv", sep="\t", dtype=str).drop_duplicates("race_id").set_index("race_id")
    grade = raw["title"].str.extract(r"\((?:J)?(G(?:III|II|I)|重賞)\)")[0].map({"GI": "G1", "GII": "G2", "GIII": "G3", "重賞": "G3"})
    cond = raw["info2"].str.extract(r"(新馬|未勝利|[123]勝クラス|オープン)")[0].str.replace("クラス", "")
    raw["cls"] = grade.fillna(cond)
    raw.loc[raw["info1"].str.contains("障"), "cls"] = "障害"
    res = res.merge(ri[["surface", "distance", "place", "going", "date", "inout"]], left_on="race_id", right_index=True, how="inner")
    res = res.merge(raw[["cls", "title"]], left_on="race_id", right_index=True, how="left").merge(passing, on=["race_id", "horse_id"], how="left")
    res = res.sort_values(["date", "race_id"]).reset_index(drop=True)
    res["jid"] = res["jockey_id"].astype(int).astype(str)
    prev = res.groupby("horse_id")["jid"].shift(1)
    before = res.assign(one=1).groupby(["horse_id", "jid"])["one"].cumsum() - 1
    res["ride"] = np.select([prev.isna(), prev == res["jid"], before > 0], ["初出走（記録内）", "継続騎乗", "乗り替わり（騎乗歴あり）"], "乗り替わり（初騎乗）")
    ret = pd.read_csv(rawdf / "return_tables.csv", sep="\t", dtype=str)
    ret = ret[ret["bet_type"] == "複勝"].rename(columns={"combination": "馬番", "payout": "fuku"})[["race_id", "馬番", "fuku"]].drop_duplicates(["race_id", "馬番"])
    res = res.merge(ret, on=["race_id", "馬番"], how="left")
    has = res.groupby("race_id")["fuku"].transform("count") > 0
    res["fuku"] = pd.to_numeric(res["fuku"], errors="coerce").fillna(0).where(has)
    res["tan"] = (pd.to_numeric(res["単勝"], errors="coerce") * 100).where(res["rank"] == 1, 0.0)
    end = res["date"].max()
    res = res[res["date"] > end - pd.DateOffset(years=YEARS)].copy()
    res["pop"] = pd.to_numeric(res["人気"], errors="coerce")
    res["n_h"] = res.groupby("race_id")["rank"].transform("size")
    res["t1"], res["t2"], res["t3"] = (res["rank"] == 1).astype(int), (res["rank"] <= 2).astype(int), (res["rank"] <= 3).astype(int)
    res["nb"] = pd.cut(res["n_h"], [0, 9, 12, 15, 99], labels=False)
    res["exp"] = res.groupby(["pop", "nb"])["t3"].transform("mean")
    res["popb"], res["distb"] = _bin(res["pop"], POP), _bin(res["distance"], DIST)
    res["year"] = res["date"].dt.year.astype(str) + "年"
    res["sf"] = res["surface"].map({"芝": "芝", "ダ": "ダート", "障": "障害"})
    g = res["going"].astype(str).str[:1].map({"良": "良", "稍": "稍重", "重": "重", "不": "不良"})
    res["gd"] = (res["sf"] + "・" + g).where(res["surface"] != "障")
    res["course"] = (res["place"] + " " + res["sf"] + res["distance"].fillna(0).astype(int).astype(str) + "m" + res["inout"].map(lambda x: f"（{x}）" if x else "")).where(res["surface"] != "障")
    res["wk"] = res["枠番"] + "枠"
    res["trn"] = res["調教師"].astype(str).str.replace(r"^\s*\[.\]\s*", "", regex=True).str.strip()
    return res


def row(name, g):
    n = len(g)
    return [name, n, int(g["t1"].sum()), int(g["t2"].sum()), int(g["t3"].sum()), round(float(g["exp"].sum()), 1),
            round(float(g["tan"].mean()) / 100, 3), round(float(g["fuku"].mean()) / 100, 3) if g["fuku"].notna().any() else None]


def rows(d, col, order=None, top=None, min_n=1):
    out = [row(k, g) for k, g in d[d[col].notna() & (d[col] != "")].groupby(col) if len(g) >= min_n]
    out.sort(key=(lambda r: order.index(r[0]) if r[0] in order else 99) if order else (lambda r: -r[1]))
    return out[:top] if top else out


def build(rawdf, ri, passing, ev, places) -> dict:
    res = load(rawdf, ri, passing)
    end = res["date"].max()
    e = ev[["race_id", "horse_id", "top3_prob", "rank"]].merge(res[["race_id", "horse_id", "jid"]], on=["race_id", "horse_id"])
    e["y"] = (e["rank"] <= 3).astype(int)
    ai = e.groupby("jid").agg(n=("y", "size"), act=("y", "sum"), pred=("top3_prob", "sum"))
    lead = res[res["date"].dt.year == end.year].groupby("jid")["t1"].sum().sort_values(ascending=False)
    order = {j: i + 1 for i, j in enumerate(lead.index)}
    out = []
    for jid, d in res.groupby("jid"):
        if len(d) < MIN_RIDES or d["date"].max() < end - pd.Timedelta(days=ACTIVE_DAYS):
            continue
        name = re.sub(r"[▲△☆★◇\s　]", "", d["騎手"].iloc[-1])
        courses = [r for r in rows(d, "course", min_n=MIN_COURSE)]
        score = lambda r: (r[4] - r[5]) / (r[1] + SHRINK)
        wins = d[(d["t1"] == 1) & d["cls"].isin(["G1", "G2", "G3"])].sort_values("date", ascending=False)
        out.append({
            "id": jid, "name": name, "lead": order.get(jid), "wins": int(lead.get(jid, 0)), "all": row("全体", d),
            "ai": [int(ai.loc[jid, "n"]), int(ai.loc[jid, "act"]), round(float(ai.loc[jid, "pred"]), 1)] if jid in ai.index else None,
            "graded": [[str(r.date.date()), re.sub(r"^第\d+回", "", r.title), r.馬名, r.course or "", None if pd.isna(r.pop) else int(r.pop)] for r in wins.head(20).itertuples()],
            "gn": [int((wins["cls"] == c).sum()) for c in ["G1", "G2", "G3"]],
            "good": sorted([r for r in courses if r[4] > r[5]], key=score, reverse=True)[:5],
            "bad": sorted([r for r in courses if r[4] < r[5]], key=score)[:5],
            "t": {
                "年度": rows(d, "year", sorted(d["year"].unique(), reverse=True)), "クラス": rows(d, "cls", CLASS),
                "人気": rows(d, "popb", [p[2] for p in POP]), "乗り替わり": rows(d, "ride", ["継続騎乗", "乗り替わり（騎乗歴あり）", "乗り替わり（初騎乗）", "初出走（記録内）"]),
                "脚質（実際の位置取り）": rows(d, "style", ["逃げ", "先行", "差し", "追込"]), "枠": rows(d, "wk", [f"{i}枠" for i in range(1, 9)]),
                "距離": rows(d, "distb", [x[2] for x in DIST]), "芝・ダート": rows(d, "sf", ["芝", "ダート", "障害"]),
                "馬場状態": rows(d, "gd", [f"{s}・{x}" for s in ("芝", "ダート") for x in ("良", "稍重", "重", "不良")]),
                "競馬場": rows(d, "place", list(places.values())), "コース（騎乗の多い順）": rows(d, "course", top=15, min_n=10),
                "調教師（騎乗の多い順）": rows(d, "trn", top=10, min_n=10),
            }})
    out.sort(key=lambda j: (-j["wins"], -j["all"][1]))
    print(f"jockeys: {len(out)}  {res['date'].min().date()}〜{end.date()}")
    return {"from": str(res["date"].min().date()), "to": str(end.date()), "year": int(end.year), "min_course": MIN_COURSE, "list": out}


def ids_by_horse(rawdf, provisional) -> dict:
    """(race_id, horse_id) → 騎手の番号。結果・仮の結果・出馬表の順に探す"""
    parts = [pd.read_csv(rawdf / "results.csv", sep="\t", dtype=str, usecols=["race_id", "horse_id", "jockey_id"])]
    parts += [pd.read_csv(p, sep="\t", dtype=str, usecols=["race_id", "horse_id", "jockey_id"]) for p in sorted(provisional.glob("results_*.csv"))]
    parts.append(pd.read_csv(rawdf / "shutuba.csv", sep="\t", dtype=str, usecols=["race_id", "horse_id", "jockey_id"]))
    d = pd.concat(parts).dropna().drop_duplicates(["race_id", "horse_id"])
    return {(r, h): str(int(j)) for r, h, j in zip(d["race_id"], d["horse_id"], d["jockey_id"]) if j.isdigit()}
