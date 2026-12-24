"""
単勝オッズ・人気の列（v308h から。2026-12-08 にユーザーの判断でオッズを本番に入れることにした）

学習は最終オッズ（結果の表）、予想はそのとき取れたオッズ（出馬表の単勝・人気）を使う。
オッズのないレース（発売前）は、オッズなしのモデル（current.json の version）で予想する。
検証: exp/exp_odds.py（3着内の誤差 0.4426 → 0.4238）
"""
import numpy as np
import pandas as pd

ODDS_COLS = ["odds_logp", "odds_pop", "odds_logp_race_rank"]


def add_odds(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    o = pd.to_numeric(out["tansho_odds"], errors="coerce")
    q = (1 / o).where(o > 0)
    q = q / q.groupby(out["race_id"]).transform("sum")
    out["odds_logp"] = np.log(q)
    out["odds_pop"] = pd.to_numeric(out["popularity"], errors="coerce")
    out["odds_logp_race_rank"] = out.groupby("race_id")["odds_logp"].rank(pct=True)
    return out


def has_odds(df: pd.DataFrame) -> pd.Series:
    """レースの全頭（出走取消を除く）にオッズがあるか。行ごとに返す"""
    ok = pd.to_numeric(df["tansho_odds"], errors="coerce") > 0
    return ok.groupby(df["race_id"]).transform("mean") >= 0.99
