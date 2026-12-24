"""
馬のメモ（出走表に載せる短い文）を、v3_0_8 の特徴量から作るモジュール

レース前に分かる事実だけを書く。オッズは使わない。AIの予想の理由そのものではない
1つのメモは [種類, 文]。種類は + 良い材料 / - 気になる材料 / ・ 変化や条件
"""
import pandas as pd

MAX_MEMOS = 4


def _memos(r, n_field: int) -> list[list[str]]:
    out = []

    def has(c):
        return c in r and pd.notna(r[c])

    def add(kind, text):
        out.append([kind, text])

    # 騎乗の少ない騎手（短期免許など）は、勝率を平均に寄せてあるので騎手どうしを比べない
    enough = has("jk_n365") and r["jk_n365"] >= 150
    if not has("n_career_races") or r["n_career_races"] == 0:
        add("・", "初出走")
    if has("_trk_rank") and r["_trk_rank"] <= 3:
        add("+", f"馬場の速さを引いたタイム指数（近5走の最高）が{int(r['_trk_rank'])}位")
    elif has("_trk_rank") and n_field >= 10 and r["_trk_rank"] > n_field * 0.8:
        add("-", f"馬場の速さを引いたタイム指数が{int(r['_trk_rank'])}位と低い")
    if has("last_smargin"):
        m = r["last_smargin"]
        if m <= -0.3:
            add("+", f"前走は{-m:.1f}秒差をつけて勝ち")
        elif m <= 0:
            add("+", "前走は僅差で勝ち")
        elif m <= 0.3:
            add("+", f"前走は勝ち馬から{m:.1f}秒差")
        elif m >= 2:
            add("-", f"前走は勝ち馬から{m:.1f}秒負け")
    if has("is_tag") and r["is_tag"] == 1:
        add("+", "直近1年の3着内率が35%以上の騎手で、馬の実績もメンバー上位")
    elif enough and has("jk_upgrade") and r["jk_upgrade"] >= 0.05:
        add("+", "前走より勝率の高い騎手に替わる")
    elif enough and has("jk_upgrade") and r["jk_upgrade"] <= -0.05:
        add("-", "前走より勝率の低い騎手に替わる")
    if has("oikiri_score") and r["oikiri_score"] == 4:
        add("+", "追い切りの評価がA")
    elif has("oikiri_score") and r["oikiri_score"] == 1:
        add("-", "追い切りの評価がD")
    if has("class_change") and r["class_change"] > 0:
        add("・", "昇級初戦" if has("same_class_n") and r["same_class_n"] == 0 else "前走より上のクラス")
    elif has("class_change") and r["class_change"] < 0:
        add("+", "前走より下のクラス")
    if has("same_class_improve") and r.get("same_class_n", 0) >= 3 and r["same_class_improve"] >= 0.2:
        add("+", f"このクラスで着順が上がってきている（{int(r['same_class_n'])}走）")
    if has("rr_trend3") and r["rr_trend3"] >= 0.3:
        add("+", "前走で着順が大きく上向き")
    elif has("rr_trend3") and r["rr_trend3"] <= -0.35:
        add("-", "前走で着順が大きく落ちた")
    if has("top3_dist_gap") and abs(r["top3_dist_gap"]) >= 400:
        add("-", f"好走してきた距離より{abs(r['top3_dist_gap']):.0f}m{'長い' if r['top3_dist_gap'] > 0 else '短い'}")
    elif has("distance_change") and abs(r["distance_change"]) >= 200:
        add("・", f"前走から{abs(r['distance_change']):.0f}m{'延長' if r['distance_change'] > 0 else '短縮'}")
    if has("interval_days") and r["interval_days"] >= 60:
        add("・", f"{int(r['interval_days'])}日ぶりの休み明け")
    elif has("interval_days") and r["interval_days"] <= 8:
        add("・", "連闘")
    if has("same_place_top3_rate") and r.get("same_place_n_races", 0) >= 3 and r["same_place_top3_rate"] >= 0.5:
        add("+", f"この競馬場で3着内率{r['same_place_top3_rate']:.0%}（{int(r['same_place_n_races'])}走）")
    elif r.get("n_career_races", 0) >= 3 and r.get("same_place_n_races", 1) == 0:
        add("・", "この競馬場は初めて")
    if has("around_gap") and r.get("same_around_n", 0) >= 4 and abs(r["around_gap"]) >= 0.2:
        add("+" if r["around_gap"] < 0 else "-", f"この回り（右・左）は{'得意' if r['around_gap'] < 0 else '苦手'}な傾向")
    if has("is_sole_nige") and r["is_sole_nige"] == 1:
        add("+", "逃げるのはこの馬だけの見込み")
    # 良い・悪いを先に、変化や条件はあとに（同じ種類の中は書いた順）
    first = [m for m in out if m[0] != "・"][: MAX_MEMOS - 1]
    rest = [m for m in out if m not in first]
    rest.sort(key=lambda m: m[0] != "・")
    return (first + rest)[:MAX_MEMOS]


def build(df: pd.DataFrame) -> list[list[list[str]]]:
    d = df.copy()
    if "trk_time_day_max5" in d:
        d["_trk_rank"] = d.groupby("race_id")["trk_time_day_max5"].rank(ascending=False, method="min")
    field = d.groupby("race_id")["horse_id"].transform("size")
    return [_memos(r, int(n)) for r, n in zip(d.to_dict("records"), field)]
