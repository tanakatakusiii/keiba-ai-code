"""
脚質（過去の通過順から、いつもの位置取りを出す）（build_site.py から使う）
"""
import pandas as pd

from parts.paths import RAWDF

HIST_RUNS = 5          # 脚質の推定に使う過去走の数


def load_history() -> pd.DataFrame:
    h = pd.read_csv(RAWDF / "horse_json_results.csv", sep="\t", dtype=str,
                    usecols=["horse_id", "日付", "頭数", "通過"])
    h["date"] = pd.to_datetime(h["日付"], errors="coerce")
    h["n"] = pd.to_numeric(h["頭数"], errors="coerce")
    p = h["通過"].str.split("-")
    first = pd.to_numeric(p.str[0], errors="coerce")
    last = pd.to_numeric(p.str[-1], errors="coerce")
    h["early"] = (first - 1) / (h["n"] - 1)
    h["late"] = (last - 1) / (h["n"] - 1)
    h = h.dropna(subset=["date", "early", "late"]).query("n > 1")
    h = h.sort_values(["horse_id", "date"])
    g = h.groupby("horse_id")
    h["exp_early"] = g["early"].transform(lambda s: s.rolling(HIST_RUNS, min_periods=1).mean())
    h["exp_late"] = g["late"].transform(lambda s: s.rolling(HIST_RUNS, min_periods=1).mean())
    h["runs"] = g.cumcount() + 1
    return h[["horse_id", "date", "exp_early", "exp_late", "runs"]]


def attach_style(df: pd.DataFrame, hist: pd.DataFrame) -> pd.DataFrame:
    """レース日より前の過去走だけで、序盤・4角の位置の平均を付ける（当日の結果は使わない）"""
    left = df.sort_values("date").reset_index()
    out = pd.merge_asof(left, hist.sort_values("date"), on="date", by="horse_id",
                        allow_exact_matches=False, direction="backward")
    out = out.set_index("index").sort_index()
    for c in ("exp_early", "exp_late"):
        df[c] = out[c].fillna(0.5).values
    df["runs"] = out["runs"].fillna(0).astype(int).values
    return df
