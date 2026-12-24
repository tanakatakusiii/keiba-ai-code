"""
AIの3着内率に、振り返りで見つかった癖の補正をかける（2026-12-08、検証は exp/exp_calib_fix.py）

癖: 本命を高く見すぎ（約3ポイント）、半年以上の休み明け・前走の馬体重 440kg未満・芝の外枠を高く見すぎ
補正: logit(新) = a・logit(元) + b + Σ 係数・目印 → レースごとに合計を元と同じにそろえる
係数は data/03train/calib_fix.json（無ければ補正しない）。補正前の値は top3_raw に残す
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import train as T

COEF_PATH = Path(__file__).resolve().parents[1] / "data" / "03train" / "calib_fix.json"
FLAGS = ["top1", "top2", "layoff_long", "layoff_mid", "small", "dirt_out"]
TERMS = ["logit"] + FLAGS + [f"{f}_x_top1" for f in FLAGS[2:]]


def _logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def prev_weight(df: pd.DataFrame) -> pd.Series:
    """今回より前の、いちばん近いJRAのレースの馬体重（features.csv から）"""
    h = pd.read_csv(T.INPUT_DIR / "features.csv", sep="\t", usecols=["horse_id", "date", "weight"], dtype={"horse_id": str})
    h = h.dropna(subset=["weight"])
    h["d"] = pd.to_datetime(h["date"])
    k = pd.DataFrame({"horse_id": df["horse_id"].astype(str).to_numpy(), "d": pd.to_datetime(df["date"]).to_numpy() - pd.Timedelta(days=1),
                      "i": np.arange(len(df))}).sort_values("d")
    m = pd.merge_asof(k, h[["horse_id", "d", "weight"]].sort_values("d"), on="d", by="horse_id", direction="backward")
    return pd.Series(m.sort_values("i")["weight"].to_numpy(), index=df.index)


def flags(df: pd.DataFrame, p: pd.Series) -> pd.DataFrame:
    n = df.groupby("race_id")["race_id"].transform("size")
    r = p.groupby(df["race_id"]).rank(ascending=False, method="first")
    iv = pd.to_numeric(df["interval_days"], errors="coerce")
    x = pd.DataFrame(index=df.index)
    x["logit"] = _logit(p.to_numpy())
    x["top1"] = (r == 1).astype(int)
    x["top2"] = (r == 2).astype(int)
    x["layoff_long"] = (iv >= 180).astype(int)
    x["layoff_mid"] = ((iv >= 120) & (iv < 180)).astype(int)
    x["small"] = (pd.to_numeric(prev_weight(df), errors="coerce") < 440).astype(int)
    # 種類（category）型でも数値でも 0ダート 1芝 2障害（common/data/mapping/race_type.json）
    # 名前は dirt_out のままだが、中身は「芝の外枠」（係数もこの定義で決めてある。2026-12-08 に名前の取り違えに気づいた）
    rt = pd.to_numeric(df["race_type"].astype(str), errors="coerce")
    x["dirt_out"] = ((rt == 1) & (pd.to_numeric(df["umaban"], errors="coerce") / n > 2 / 3)).astype(int)
    for f in FLAGS[2:]:
        x[f"{f}_x_top1"] = x[f] * x["top1"]
    return x


def apply(df: pd.DataFrame, p: pd.Series) -> pd.Series:
    if not COEF_PATH.is_file():
        return p
    coef = json.loads(COEF_PATH.read_text(encoding="utf-8"))
    x = flags(df, p)
    z = coef["intercept"] + sum(coef[t] * x[t].to_numpy() for t in TERMS)
    codes = pd.factorize(df["race_id"])[0]
    target = np.bincount(codes, p.to_numpy())
    c = np.zeros(codes.max() + 1)
    for _ in range(30):
        q = 1 / (1 + np.exp(-(z + c[codes])))
        c -= (np.bincount(codes, q) - target) / np.maximum(np.bincount(codes, q * (1 - q)), 1e-9)
    return pd.Series(1 / (1 + np.exp(-(z + c[codes]))), index=df.index)
