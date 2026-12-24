"""
負けて強かった馬（build_site.py から使う）
"""
import numpy as np
import pandas as pd


def strong_losers(df: pd.DataFrame, race: dict, gb, pb, k):
    """
    4着以下で、勝ち馬から1.0秒以内、かつ不利な条件を背負っていた馬を拾う。
    映像やコメント（出遅れ・挟まれ）は持っていないので、通過順・枠・ペースで分かるものだけ
    """
    out = []
    pace = race.get("pace")
    pdiff = pace[0] - pace[1] if pace else None  # 前半3F − 後半3F（マイナス=前半が速い）
    for _, h in df.iterrows():
        if not h["rank"] or h["rank"] < 4 or pd.isna(h["gap"]) or h["gap"] > 1.0 or pd.isna(h["pos_ratio"]):
            continue
        reasons, pts = [], 0.0
        if k >= 2 and abs(pb) >= 0.06 and (h["pos_ratio"] - 0.5) * np.sign(pb) <= -0.2:
            reasons.append(f"{'前' if pb < 0 else '後ろ'}有利の馬場で{'後方' if pb < 0 else '前方'}から")
            pts += abs(pb) * 10
        if k >= 2 and abs(gb) >= 0.06 and (h["gate_ratio"] - 0.5) * np.sign(gb) <= -0.2:
            reasons.append(f"{'内' if gb < 0 else '外'}有利の馬場で{'外' if gb < 0 else '内'}枠（{h['umaban']}番）")
            pts += abs(gb) * 10
        if pdiff is not None and pdiff <= -1.0 and h["pos_ratio"] <= 0.3:
            reasons.append(f"前半が速い流れ（{pace[0]}-{pace[1]}）を前で受けた")
            pts += min(-pdiff, 3) * 0.8
        if pdiff is not None and pdiff >= 1.0 and h["pos_ratio"] >= 0.6:
            reasons.append(f"前半が遅い流れ（{pace[0]}-{pace[1]}）を後方から")
            pts += min(pdiff, 3) * 0.8
        if not pd.isna(h["c4_lane"]) and h["c4_lane"] >= 3:
            reasons.append(f"最後のコーナーで外を回った（横に{int(h['c4_lane']) + 1}頭目）")
            pts += 0.5 * (h["c4_lane"] - 2)
        gain = (h["c4_rank"] - h["rank"]) if not pd.isna(h["c4_rank"]) else 0
        if gain >= 5:
            reasons.append(f"最後のコーナー{int(h['c4_rank'])}番手から{int(gain)}頭抜いた")
            pts += 0.25 * gain
        if not reasons:
            continue
        score = pts - 2.0 * h["gap"]
        out.append({"race_id": h["race_id"], "umaban": int(h["umaban"]), "name": h["name"],
                    "rank": int(h["rank"]), "gap": round(float(h["gap"]), 1), "reasons": reasons,
                    "score": round(float(score), 2)})
    return out
