"""
全体のデータ（コース・馬場・上がり・馬体重・騎手と調教師）（build_site.py から使う）
"""
import re

import numpy as np
import pandas as pd

from parts.paths import PLACE, RAWDF

STYLES = ["逃げ", "先行", "差し", "追込"]
POP_BINS = [(1, 1, "1番人気"), (2, 2, "2番人気"), (3, 3, "3番人気"), (4, 5, "4〜5番人気"),
            (6, 9, "6〜9番人気"), (10, 99, "10番人気以下")]
WEIGHT_BINS = [(-99, -10, "−10kg以上減"), (-8, -4, "−4〜−8kg"), (-2, 2, "±2kg以内"),
               (4, 8, "+4〜+8kg"), (10, 99, "+10kg以上増")]


def course_key(place, surface, dist, inout):
    return f"{place}|{surface}|{int(dist)}|{inout}"


def passing_by_race(ri: pd.DataFrame) -> pd.DataFrame:
    """馬の過去成績（開催・R）から race_id を作り、各馬の脚質（そのレースでの位置取り）と上がりの順位を付ける"""
    h = pd.read_csv(RAWDF / "horse_json_results.csv", sep="\t", dtype=str,
                    usecols=["horse_id", "日付", "開催", "R", "頭数", "通過", "上り"])
    code = {v: k for k, v in PLACE.items()}
    m = h["開催"].str.extract(r"^(\d+)(\D+?)(\d+)$")
    h = h[m[1].isin(code)].copy()
    m = m.loc[h.index]
    h["race_id"] = (h["日付"].str[:4] + m[1].map(code) + m[0].astype(int).map("{:02d}".format)
                    + m[2].astype(int).map("{:02d}".format)
                    + pd.to_numeric(h["R"], errors="coerce").fillna(0).astype(int).map("{:02d}".format))
    n = pd.to_numeric(h["頭数"], errors="coerce")
    p = h["通過"].str.split("-")
    first = pd.to_numeric(p.str[0], errors="coerce")
    last = pd.to_numeric(p.str[-1], errors="coerce")
    ratio = (last - 1) / (n - 1)
    h["style"] = np.select([first == 1, ratio <= 1 / 3, ratio <= 2 / 3, ratio > 2 / 3], STYLES, default="")
    h["agari"] = pd.to_numeric(h["上り"], errors="coerce")
    h = h.drop_duplicates(["race_id", "horse_id"])
    h["agari_rank"] = h.groupby("race_id")["agari"].rank(method="min")
    return h[["race_id", "horse_id", "style", "agari_rank"]]


def rate_rows(df, col, order):
    out = []
    for key in order:
        g = df[df[col] == key]
        out.append({"k": key, "n": int(len(g)), "win": int((g["rank"] == 1).sum()), "top3": int((g["rank"] <= 3).sum())})
    return out


def bucket(series, bins):
    res = pd.Series("", index=series.index)
    for lo, hi, name in bins:
        res[(series >= lo) & (series <= hi)] = name
    return res


def general_stats(ri: pd.DataFrame, ev: pd.DataFrame):
    res = pd.read_csv(RAWDF / "results.csv", sep="\t", dtype={"race_id": str, "horse_id": str, "jockey_id": str, "trainer_id": str})
    res["rank"] = pd.to_numeric(res["着順"], errors="coerce")
    res = res.dropna(subset=["rank"])
    res = res.merge(ri[["surface", "distance", "place", "going", "date", "inout"]], left_on="race_id", right_index=True, how="inner")
    res = res[res["surface"].isin(["芝", "ダ"]) & res["distance"].notna()]
    res["pop"] = pd.to_numeric(res["人気"], errors="coerce")
    res["pop_b"] = bucket(res["pop"], POP_BINS)
    wd = pd.to_numeric(res["馬体重"].astype(str).str.extract(r"\(([-+]?\d+)\)")[0], errors="coerce")
    res["wd_b"] = bucket(wd, WEIGHT_BINS)
    pas = passing_by_race(ri)
    res = res.merge(pas, on=["race_id", "horse_id"], how="left")
    res["style"] = res["style"].fillna("")
    res["going"] = res["going"].str[:1].replace({"稍": "稍重", "不": "不良", "良": "良", "重": "重"})
    cover = float((res["style"] != "").mean())
    print(f"stats: {len(res)} rows, {res['race_id'].nunique()} races, passing coverage {cover:.1%}")

    courses = []
    for (pl, sf, d, io_), g in res.groupby(["place", "surface", "distance", "inout"]):
        nr = g["race_id"].nunique()
        if nr < 20:
            continue
        courses.append({"key": course_key(pl, sf, d, io_), "place": pl, "surface": sf, "dist": int(d), "inout": io_,
                        "races": int(nr), "waku": rate_rows(g, "枠番", list(range(1, 9))),
                        "style": rate_rows(g[g["style"] != ""], "style", STYLES),
                        "pop": rate_rows(g, "pop_b", [b[2] for b in POP_BINS])})
    order = {k: i for i, k in enumerate(PLACE.values())}
    courses.sort(key=lambda c: (order.get(c["place"], 99), c["surface"], c["dist"], c["inout"]))

    going = []
    for sf in ["芝", "ダ"]:
        for gname in ["良", "稍重", "重", "不良"]:
            g = res[(res["surface"] == sf) & (res["going"] == gname) & (res["style"] != "")]
            if g["race_id"].nunique() >= 20:
                going.append({"surface": sf, "going": gname, "races": int(g["race_id"].nunique()),
                              "style": rate_rows(g, "style", STYLES)})

    agari = []
    for sf in ["芝", "ダ"]:
        g = res[(res["surface"] == sf) & res["agari_rank"].notna()]
        g = g.assign(ab=np.select([g["agari_rank"] == 1, g["agari_rank"] <= 3, g["agari_rank"] <= 5], ["1位", "2〜3位", "4〜5位"], "6位以下"))
        agari.append({"surface": sf, "rows": rate_rows(g, "ab", ["1位", "2〜3位", "4〜5位", "6位以下"])})

    weight = rate_rows(res[res["wd_b"] != ""], "wd_b", [b[2] for b in WEIGHT_BINS])

    # 騎手・調教師（直近1年）。騎手はtest期間の「AIの予想した勝ち数」との差も出す
    end = res["date"].max()
    last = res[res["date"] > end - pd.Timedelta(days=365)]
    evj = ev.merge(res[["race_id", "馬番", "騎手", "調教師"]], left_on=["race_id", "umaban"], right_on=["race_id", "馬番"], how="left")
    def people(col, min_n, top):
        g = last.groupby(col).agg(n=("rank", "size"), win=("rank", lambda s: int((s == 1).sum())),
                                  top3=("rank", lambda s: int((s <= 3).sum())))
        g = g[g["n"] >= min_n].sort_values("win", ascending=False).head(top)
        e = evj.groupby(col).agg(en=("target", "size"), ewin=("target", "sum"), epred=("win_prob", "sum"))
        g = g.join(e, how="left")
        return [{"name": re.sub(r"^\s*\[.\]\s*", "", str(k)).strip(),
                 "n": int(r["n"]), "win": int(r["win"]), "top3": int(r["top3"]),
                 "en": int(r["en"]) if not pd.isna(r["en"]) else 0,
                 "ewin": int(r["ewin"]) if not pd.isna(r["ewin"]) else 0,
                 "epred": round(float(r["epred"]), 1) if not pd.isna(r["epred"]) else None}
                for k, r in g.iterrows()]
    return {
        "period": [str(res["date"].min().date()), str(end.date())], "races": int(res["race_id"].nunique()),
        "rows": int(len(res)), "passing_cover": round(cover, 3),
        "last_from": str((end - pd.Timedelta(days=365)).date()),
        "courses": courses, "going": going, "agari": agari, "weight": weight,
        "jockeys": people("騎手", 150, 30), "trainers": people("調教師", 80, 30),
    }
