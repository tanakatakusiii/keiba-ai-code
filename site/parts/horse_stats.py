"""
馬の分析ページのデータを作るモジュール（build_site.py から使う）

サイトに出ている馬（直近1か月と今週）だけ。馬の過去成績（地方・海外を含む）から集計する
条件別の1行 = [名前, 出走, 1着, 2着以内, 3着以内]
近走の1行 = [日付, コース, レース, 頭数, 人気, 着順, 騎手, 馬場, 着差(秒), 通過, 上り, 馬場を引いたタイム指数]
指数は v3_0_8 のモデルが使うものと同じ計算（src/track_features.py）。プラスほど、その日の馬場のわりに速い（%）
"""
import os
import sys

import numpy as np
import pandas as pd

RUNS = 8
JRA = "札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉"
LEFT = {"東京", "新潟", "中京"}
DIST = [(0, 1400, "〜1400m"), (1401, 1800, "1401〜1800m"), (1801, 2200, "1801〜2200m"), (2201, 9999, "2201m〜")]
REST = [(0, 13, "中1週以内"), (14, 34, "中2〜4週"), (35, 69, "中5〜9週"), (70, 9999, "10週以上")]


def run_index(root) -> pd.DataFrame:
    """馬×日付ごとの、当日の馬場の速さを引いたタイム指数"""
    src = root / "v3_0_8" / "src"
    here = os.getcwd()
    sys.path.insert(0, str(src))
    os.chdir(src)  # 前処理のモジュールが src からの相対パスで対応表を読むため
    try:
        import track_features as t
        h = t.load_runs()
        s, n = t.past_mean(h, ["place", "surface", "dist"], "time_v")
        h["base"] = (h["time_v"] - s / np.where(n > 0, n, np.nan)).where(n >= 100)
        races, _ = t.variants(h, "time_v")
        h = h.merge(races, on="rkey", how="left")
        h["idx"] = h["base"] - h["day_v"].fillna(0)
        return h[["horse_id", "date", "idx"]]
    finally:
        os.chdir(here)
        sys.path.remove(str(src))


def load(rawdf, root, ids: set, days) -> pd.DataFrame:
    cols = ["horse_id", "日付", "開催", "レース名", "頭数", "人気", "着順", "騎手", "距離", "馬場", "着差", "通過", "上り"]
    h = pd.read_csv(rawdf / "horse_json_results.csv", sep="\t", dtype=str, usecols=cols)
    h = h[h["horse_id"].isin(ids)].copy()
    h["date"] = pd.to_datetime(h["日付"], errors="coerce")
    h = h.dropna(subset=["date"]).drop_duplicates(["horse_id", "date"])
    # 馬の過去成績にまだ載っていないレース（db 未反映の日）は、サイトの結果から足す
    have = set(zip(h["horse_id"], h["date"].dt.strftime("%Y%m%d")))
    extra = []
    for d in days:
        for r in d["races"]:
            for x in r["horses"]:
                if x["rank"] is None or not x["hid"] or (x["hid"], d["date"]) in have:
                    continue
                extra.append({"horse_id": x["hid"], "date": pd.Timestamp(d["date"]), "開催": r["place"], "レース名": r["title"], "頭数": str(len(r["horses"])),
                              "人気": None, "着順": str(x["rank"]), "騎手": x["jk"], "距離": f"{r['surface']}{r['dist']}", "馬場": (r["going"] or "")[:1],
                              "着差": str(x["gap"]) if x["rank"] != 1 and x["gap"] is not None else None, "通過": None, "上り": None})
    if extra:
        h = pd.concat([h, pd.DataFrame(extra)], ignore_index=True)
    h = h.merge(run_index(root), on=["horse_id", "date"], how="left")
    h["rank"] = pd.to_numeric(h["着順"], errors="coerce")
    h["n"] = pd.to_numeric(h["頭数"], errors="coerce")
    h["sf"] = h["距離"].str[0].map({"芝": "芝", "ダ": "ダート", "障": "障害"})
    h["len"] = pd.to_numeric(h["距離"].str.extract(r"(\d+)")[0], errors="coerce")
    h["pl"] = h["開催"].astype(str).str.extract(f"({JRA})")[0]
    h["place"] = h["pl"].fillna("地方・海外")
    h["turn"] = h["pl"].map(lambda p: None if pd.isna(p) else "左回り" if p in LEFT else "右回り")
    h["gd"] = h["馬場"].astype(str).str[:1].map({"良": "良", "稍": "稍重", "重": "重", "不": "不良"})
    h["gd"] = (h["sf"] + "・" + h["gd"]).where(h["sf"].isin(["芝", "ダート"]))
    h["dist"] = None
    for lo, hi, name in DIST:
        h.loc[h["len"].between(lo, hi), "dist"] = name
    p = h["通過"].astype(str).str.split("-")
    first, last = pd.to_numeric(p.str[0], errors="coerce"), pd.to_numeric(p.str[-1], errors="coerce")
    ratio = (last - 1) / (h["n"] - 1)
    h["style"] = np.select([first == 1, ratio <= 1 / 3, ratio <= 2 / 3, ratio > 2 / 3], ["逃げ", "先行", "差し", "追込"], default="")
    h = h.sort_values(["horse_id", "date"])
    gap = h.groupby("horse_id")["date"].diff().dt.days
    h["rest"] = ""
    for lo, hi, name in REST:
        h.loc[gap.between(lo, hi), "rest"] = name
    h["graded"] = h["レース名"].astype(str).str.contains(r"\((?:GI|GII|GIII|G1|G2|G3)\)").map({True: "重賞", False: ""})
    return h


def rows(g, col, order=None):
    out = []
    for k, x in g[g[col].notna() & (g[col] != "")].groupby(col):
        out.append([k, len(x), int((x["rank"] == 1).sum()), int((x["rank"] <= 2).sum()), int((x["rank"] <= 3).sum())])
    out.sort(key=lambda r: order.index(r[0]) if order and r[0] in order else -r[1])
    return out


def num(v, d=1):
    return None if pd.isna(v) else round(float(v), d)


def people(rawdf, provisional) -> dict:
    """馬の性齢と調教師（新しいもの）"""
    parts = [pd.read_csv(rawdf / "results.csv", sep="\t", dtype=str, usecols=["race_id", "horse_id", "性齢", "調教師"]),
             pd.read_csv(rawdf / "shutuba.csv", sep="\t", dtype=str, usecols=["race_id", "horse_id", "性齢", "調教師"])]
    d = pd.concat(parts).dropna(subset=["horse_id"]).drop_duplicates("horse_id", keep="last")
    return {h: [s if isinstance(s, str) else "", (t if isinstance(t, str) else "").replace("[東] ", "美浦 ").replace("[西] ", "栗東 ")] for h, s, t in zip(d["horse_id"], d["性齢"], d["調教師"])}


def build(rawdf, root, provisional, days) -> dict:
    names = {x["hid"]: x["name"] for d in days for r in d["races"] for x in r["horses"] if x["hid"]}
    h = load(rawdf, root, set(names), days)
    who = people(rawdf, provisional)
    out = {}
    for hid, g in h.groupby("horse_id"):
        f = g[g["rank"].notna()]
        s = {"芝・ダート": rows(f, "sf"), "距離": rows(f, "dist", [x[2] for x in DIST]), "競馬場": rows(f, "place"), "馬場状態": rows(f, "gd"),
             "回り": rows(f, "turn", ["右回り", "左回り"]), "脚質（実際）": rows(f, "style", ["逃げ", "先行", "差し", "追込"]),
             "間隔": rows(f, "rest", [x[2] for x in REST]), "騎手": rows(f, "騎手")[:5], "重賞": rows(f, "graded")}
        runs = [[r.date.strftime("%y%m%d"), f"{r.place if pd.notna(r.pl) else str(r.開催)[:5]}{r.距離 if isinstance(r.距離, str) else ''}", str(r.レース名)[:16],
                 None if pd.isna(r.n) else int(r.n), num(r.人気, 0) if isinstance(r.人気, str) and r.人気.replace('.', '', 1).isdigit() else None,
                 int(r.rank) if pd.notna(r.rank) else str(r.着順)[:2], str(r.騎手)[:5] if isinstance(r.騎手, str) else "",
                 r.馬場[:1] if isinstance(r.馬場, str) else "", num(pd.to_numeric(r.着差, errors="coerce")), r.通過 if isinstance(r.通過, str) else "",
                 num(pd.to_numeric(r.上り, errors="coerce")), num(r.idx, 2)] for r in g.tail(RUNS).itertuples()]
        out[hid] = {"a": [len(f), int((f["rank"] == 1).sum()), int((f["rank"] <= 2).sum()), int((f["rank"] <= 3).sum())],
                    "w": who.get(hid, ["", ""]), "s": {k: v for k, v in s.items() if v}, "r": runs}
    for hid in names:  # 初出走の馬
        out.setdefault(hid, {"a": [0, 0, 0, 0], "w": who.get(hid, ["", ""]), "s": {}, "r": []})
    print(f"horses: {len(out)}  指数のある走 {h['idx'].notna().mean():.0%}")
    return out
