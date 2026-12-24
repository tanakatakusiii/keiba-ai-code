"""
その日の馬場の傾向（内外・前後の有利不利）（build_site.py から使う）
"""
import math

import numpy as np
import pandas as pd

BIAS_SHRINK = 2.0      # 前のレースが少ないうちはバイアスを0に寄せる（レース数+2で割る）


def race_bias(df: pd.DataFrame):
    """1レースの「上位3頭の内外・前後」が全体の平均からどれだけずれたか（負=内／前が有利）"""
    top = df[df["rank"].between(1, 3)]
    if len(top) < 3 or df["pos_ratio"].isna().all():
        return None
    return (top["gate_ratio"].mean() - df["gate_ratio"].mean(),
            top["pos_ratio"].mean() - df["pos_ratio"].mean())


def day_bias(frames: dict, ri: pd.DataFrame, rid: str, before_only=True):
    """同じ日・同じ競馬場・同じ芝/ダートの、前のレース（before_only=False なら他の全レース）から推定"""
    me = ri.loc[rid]
    same = ri[(ri["daykey"] == me["daykey"]) & (ri["surface"] == me["surface"]) & (ri.index != rid)]
    if before_only:
        same = same[same["rnum"] < me["rnum"]]
    vals = [b for r in same.index if r in frames and (b := race_bias(frames[r])) is not None]
    k = len(vals)
    if k == 0:
        return 0.0, 0.0, 0
    g = sum(v[0] for v in vals) / (k + BIAS_SHRINK)
    p = sum(v[1] for v in vals) / (k + BIAS_SHRINK)
    return g, p, k


def apply_bias(p, gate_ratio, exp_late, gb, pb, beta):
    """勝率に、内外・前後のバイアスとの相性を掛けて、レース内で合計1に戻す"""
    x = beta[0] * gb * (gate_ratio - 0.5) + beta[1] * pb * (exp_late - 0.5)
    s = np.log(np.clip(p, 1e-6, 1)) + x
    e = np.exp(s - s.max())
    return e / e.sum()


def fit_bias(ev: pd.DataFrame):
    """
    test期間の前半（7〜8月）でバイアスの効き具合 beta を決め、後半（9月〜）で良くなるか確かめる。
    後半で logloss が下がらなければ、予想には反映しない（表示だけにする）
    """
    races = [g for _, g in ev.groupby("race_id") if g["target"].sum() == 1 and g["gb_n"].iloc[0] > 0]
    def ll(rs, beta):
        tot = 0.0
        for g in rs:
            q = apply_bias(g["win_prob"].values, g["gate_ratio"].values, g["exp_late"].values,
                           g["gb"].iloc[0], g["pb"].iloc[0], beta)
            tot -= math.log(max(q[g["target"].values == 1][0], 1e-9))
        return tot / max(len(rs), 1)
    fit = [g for g in races if g["date"].iloc[0] < pd.Timestamp("2026-09-01")]
    test = [g for g in races if g["date"].iloc[0] >= pd.Timestamp("2026-09-01")]
    grid = [0, 2, 4, 6, 8, 12, 16]
    best = min(((a, b) for a in grid for b in grid), key=lambda bt: ll(fit, bt))
    base_t, new_t = ll(test, (0, 0)), ll(test, best)
    base_f, new_f = ll(fit, (0, 0)), ll(fit, best)
    use = new_t < base_t - 0.001
    print(f"bias fit: beta={best} fit {base_f:.4f}->{new_f:.4f}  test {base_t:.4f}->{new_t:.4f}  use={use}")
    return {"beta": list(best) if use else [0, 0], "beta_fit": list(best), "used": bool(use),
            "fit_races": len(fit), "test_races": len(test),
            "fit_ll": [round(base_f, 4), round(new_f, 4)], "test_ll": [round(base_t, 4), round(new_t, 4)]}


def bias_label(gb, pb, k):
    if k == 0:
        return "まだ判定できない（前のレースなし）"
    parts = []
    if abs(gb) >= 0.06:
        parts.append(("内" if gb < 0 else "外") + ("が有利" if abs(gb) >= 0.12 else "がやや有利"))
    if abs(pb) >= 0.06:
        parts.append(("前" if pb < 0 else "後ろ") + ("が有利" if abs(pb) >= 0.12 else "がやや有利"))
    return "、".join(parts) if parts else "目立った偏りなし"
