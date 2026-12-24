"""
馬ごとの着差の推移（build_site.py から使う）
"""
import pandas as pd

from parts.paths import RAWDF

MARGIN_RUNS = 10


def attach_margin_history(days):
    """
    表示する日の出走馬それぞれに、その日より前の直近10走の着差(秒)を付ける。
    着差は勝ち馬とのタイム差で、勝ったレースは2着との差をマイナスで持つ(元データの表記どおり)。
    当日の分は結果ページのタイムから計算して、最後の点として付ける
    """
    h = pd.read_csv(RAWDF / "horse_json_results.csv", sep="\t", dtype=str,
                    usecols=["horse_id", "日付", "開催", "レース名", "着順", "着差", "距離"])
    h["date"] = pd.to_datetime(h["日付"], errors="coerce")
    h["margin"] = pd.to_numeric(h["着差"], errors="coerce")
    h["rank"] = pd.to_numeric(h["着順"], errors="coerce")
    h = h.dropna(subset=["date", "margin"]).drop_duplicates(["horse_id", "date"]).sort_values("date")
    by_horse = {k: g for k, g in h.groupby("horse_id")}
    for d in days:
        day = pd.Timestamp(d["date"])
        for r in d["races"]:
            times = sorted(x["time"] for x in r["horses"] if x["time"])
            win_margin = round(times[0] - times[1], 1) if len(times) > 1 else 0.0
            for x in r["horses"]:
                g = by_horse.get(x["hid"])
                past = [] if g is None else g[g["date"] < day].tail(MARGIN_RUNS)
                hist = [[row.date.strftime("%y%m%d"), round(float(row.margin), 1),
                         None if pd.isna(row.rank) else int(row.rank),
                         str(row.レース名)[:14], str(row.開催), str(row.距離)]
                        for row in (past.itertuples() if len(past) else [])]
                if x["rank"] is not None and x["gap"] is not None:
                    m = win_margin if x["rank"] == 1 else x["gap"]
                    hist.append([d["date"][2:], round(float(m), 1), x["rank"], r["title"][:14],
                                 r["place"], f"{'芝' if r['surface'] == '芝' else 'ダ'}{r['dist']}"])
                x["hist"] = hist
                x.pop("time", None)
