"""
当日の馬場の速さを引いたタイム指数を作るモジュール（exp/exp_track.py で検証。過去の走だけから作る）

過去の各走の速さを、同じ競馬場・芝ダ・距離の「その日より前の平均」と比べ、
さらにその日のほかのレースの、クラスのわりの速さのずれ（＝当日の馬場の速さ）を引く
"""
from pathlib import Path

import numpy as np
import pandas as pd

import preprocessig

RAWDF_DIR = Path("..", "..", "common", "data", "rawdf")
PLACES = "札幌|函館|福島|新潟|東京|中山|中京|京都|阪神|小倉"
START = pd.Timestamp("2022-01-01")  # これより前は、後まで走り続けた馬しか残っていないので使わない
MEET_DAYS = 28
SHRINK_CLASS, SHRINK_DAY, SHRINK_MEET = 20, 2, 5
KINDS = ["hist", "day", "meet"]
INCLUDE_NAR = False  # 地方の走りも指数にするか（exp/exp_trk_nar.py で検証中）
TRACK_COLS = [f"trk_{n}_day_{k}" for n in ("time", "agari") for k in ("1", "3", "5", "max5")] + [
    f"{c}_race_{k}" for c in ("trk_time_day_3", "trk_time_day_max5", "trk_agari_day_3") for k in ("rank", "diff")
]


def load_runs() -> pd.DataFrame:
    cols = ["horse_id", "日付", "開催", "R", "レース名", "距離", "着順", "タイム", "上り"]
    h = pd.read_csv(RAWDF_DIR / "horse_json_results.csv", sep="\t", dtype=str, usecols=cols)
    h["place"] = h["開催"].str.extract(f"({PLACES})")[0]
    if INCLUDE_NAR:
        # 地方の競馬場も、競馬場ごとに同じ計算をする（2026-12-08。交流重賞ばかり走る馬の指数が空にならないように）
        nar = h["開催"].astype(str).str.strip()
        h["place"] = h["place"].fillna(nar.where(nar.isin(preprocessig.NAR_TRACKS)))
    h["date"] = pd.to_datetime(h["日付"])
    h = h[h["place"].notna() & (h["date"] >= START)].drop_duplicates(["horse_id", "date"]).copy()
    h["surface"] = h["距離"].str[0]
    h["dist"] = pd.to_numeric(h["距離"].str[1:], errors="coerce")
    h["rank"] = pd.to_numeric(h["着順"], errors="coerce")
    h["cls"] = preprocessig.extract_race_class(h["レース名"]).fillna(-1).astype(int)
    parts = h["タイム"].str.extract(r"(?:(\d+):)?(\d+\.\d+)")
    sec = pd.to_numeric(parts[0]).fillna(0) * 60 + pd.to_numeric(parts[1])
    h["time_v"] = 100 * np.log(h["dist"] / sec)  # 1 = およそ1%速い
    agari = pd.to_numeric(h["上り"], errors="coerce")
    h["agari_v"] = 100 * np.log(600 / agari.where(agari > 25))
    h["rkey"] = h["日付"] + h["place"] + h["R"].astype(str)
    return h[h["rank"].notna() & h["time_v"].notna() & (h["surface"] != "障")].reset_index(drop=True)


def past_mean(df: pd.DataFrame, keys: list[str], value: str) -> tuple[np.ndarray, np.ndarray]:
    """
    keys が同じ、その日より前の走（レース）の value の合計と数
    """
    d = df.groupby([*keys, "date"])[value].agg(["sum", "count"]).reset_index().sort_values("date")
    g = d.groupby(keys)[["sum", "count"]]
    d[["csum", "cn"]] = (g.cumsum() - d[["sum", "count"]]).to_numpy()
    m = df[[*keys, "date"]].merge(d[[*keys, "date", "csum", "cn"]], on=[*keys, "date"], how="left")
    return m["csum"].to_numpy(), m["cn"].to_numpy()


def variants(h: pd.DataFrame, v: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    レースごとの速さ（5着以内の平均）から、当日と直近28日の馬場の速さを作る。戻り値: レースの表、日ごとの表
    """
    top = h[h["rank"] <= 5]
    races = top.groupby("rkey").agg(date=("date", "first"), place=("place", "first"), surface=("surface", "first"),
                                    dist=("dist", "first"), cls=("cls", "first"), v=(v, "mean")).reset_index()
    races = races[races["v"].notna()].reset_index(drop=True)
    s, n = past_mean(races, ["place", "surface", "dist"], "v")
    base = s / np.where(n > 0, n, np.nan)
    sc, nc = past_mean(races, ["place", "surface", "dist", "cls"], "v")
    # クラスごとの差は、競馬場をまたいだ「クラスのずれ」（同じ日より前）を初期値にして、条件内の実績へ寄せる
    races["dev"] = races["v"] - base
    sd, nd = past_mean(races[races["dev"].notna()].reset_index(drop=True), ["surface", "cls"], "dev")
    prior = pd.Series(np.nan, index=races.index)
    prior[races["dev"].notna()] = sd / np.where(nd > 0, nd, np.nan)
    prior = prior.fillna(0)
    expected = (np.nan_to_num(sc) + SHRINK_CLASS * (base + prior)) / (nc + SHRINK_CLASS)
    races["res"] = (races["v"] - expected).where(n >= 10)
    ok = races[races["res"].notna()].copy()
    day = ok.groupby(["place", "surface", "date"])["res"].agg(["sum", "count"]).reset_index()
    roll = (day.set_index("date").sort_index().groupby(["place", "surface"])[["sum", "count"]]
            .rolling(f"{MEET_DAYS}D").sum().reset_index().rename(columns={"sum": "msum", "count": "mn"}))
    day = day.merge(roll, on=["place", "surface", "date"])
    races = races.merge(day, on=["place", "surface", "date"], how="left")
    own = races["res"].fillna(0)
    has = races["res"].notna().astype(int)
    races["day_v"] = (races["sum"].fillna(0) - own) / ((races["count"].fillna(0) - has) + SHRINK_DAY)
    races["meet_v"] = (races["msum"].fillna(0) - own) / ((races["mn"].fillna(0) - has) + SHRINK_MEET)
    return races[["rkey", "day_v", "meet_v"]], day


def build(features: pd.DataFrame) -> pd.DataFrame:
    h = load_runs()
    out_runs = h[["horse_id", "date"]].copy()
    for v, name in [("time_v", "time"), ("agari_v", "agari")]:
        x = h[h[v].notna()].copy().reset_index(drop=True)
        s, n = past_mean(x, ["place", "surface", "dist"], v)
        x["hist"] = (x[v] - s / np.where(n > 0, n, np.nan)).where(n >= 100)
        races, _ = variants(h, v)
        x = x.merge(races, on="rkey", how="left")
        x["day"], x["meet"] = x["hist"] - x["day_v"].fillna(0), x["hist"] - x["meet_v"].fillna(0)
        x = x.rename(columns={k: f"{name}_{k}" for k in KINDS})
        out_runs = out_runs.merge(x[["horse_id", "date", *[f"{name}_{k}" for k in KINDS]]], on=["horse_id", "date"], how="left")
    idx = ["race_id", "horse_id"]
    keys = features[idx].astype(str).assign(d=pd.to_datetime(features["date"]).to_numpy())
    past = keys.merge(out_runs, on="horse_id")
    past = past[past["date"] < past["d"]].sort_values([*idx, "date"])
    past["k"] = past.groupby(idx, sort=False).cumcount(ascending=False)
    out = keys[idx].set_index(idx)
    for name in ["time", "agari"]:
        for kind in ["day"]:
            c = f"{name}_{kind}"
            out[f"trk_{c}_1"] = past[past["k"] == 0].groupby(idx)[c].first()
            out[f"trk_{c}_3"] = past[past["k"] < 3].groupby(idx)[c].mean()
            out[f"trk_{c}_5"] = past[past["k"] < 5].groupby(idx)[c].mean()
            out[f"trk_{c}_max5"] = past[past["k"] < 5].groupby(idx)[c].max()
    out = out.reset_index()
    for kind in ["day"]:
        for c in [f"trk_time_{kind}_3", f"trk_time_{kind}_max5", f"trk_agari_{kind}_3"]:
            g = out.groupby("race_id")[c]
            out[f"{c}_race_rank"] = g.rank(pct=True)
            out[f"{c}_race_diff"] = out[c] - g.transform("mean")
    return out[["race_id", "horse_id", *TRACK_COLS]]
