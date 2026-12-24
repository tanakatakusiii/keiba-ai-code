"""
買い方（券種と買い目の組み合わせ）を、実際の払戻金で検証して選ぶスクリプト（v3_0_8/src で実行）

使い方:
    python betting.py

処理の流れ:
    1. model_seed*.txt（trainで学習したアンサンブル）で valid・test のレースを予測する
    2. 予測順位をもとにした買い方（BET_PLANS）ごとに、実際の払戻金で回収率を計算する
       モデルの自信（予測1位の勝率）が低いレースは買わない、という条件も組み合わせる
    3. validで回収率が一番高かった買い方を bet_plan.json に保存し、testでの成績も表示する
predict.py は bet_plan.json の買い方で、各レースの買い目を出す
"""
import json
from itertools import permutations
from pathlib import Path

import lightgbm as lgb
import pandas as pd

from train import (
    FEATURE_COLS,
    MODEL_NAME,
    OUTPUT_DIR,
    SOFTMAX_MODEL_NAME,
    TOP3_MODEL_NAME,
    BlendModel,
    EnsembleModel,
    load_training_features,
    predict_win_prob,
    split_train_valid_test,
)

RETURN_TABLES_PATH = Path("..", "..", "common", "data", "rawdf", "return_tables.csv")
BET_PLAN_PATH = OUTPUT_DIR / "bet_plan.json"

# 買い方の一覧。h1, h2, … は予測順位1位, 2位, … の馬番
# tickets(h) はそのレースで買う組み合わせのリストを返す（1点100円）
BET_PLANS = {
    "単勝 1位": ("単勝", lambda h: [(h[0],)]),
    "複勝 1位": ("複勝", lambda h: [(h[0],)]),
    "ワイド 1-2位": ("ワイド", lambda h: [(h[0], h[1])]),
    "ワイド 1位から2・3位へ（2点）": ("ワイド", lambda h: [(h[0], h[1]), (h[0], h[2])]),
    "馬連 1-2位": ("馬連", lambda h: [(h[0], h[1])]),
    "馬連 1位から2〜4位へ（3点）": ("馬連", lambda h: [(h[0], x) for x in h[1:4]]),
    "馬単 1→2位": ("馬単", lambda h: [(h[0], h[1])]),
    "馬単 1位→2・3位（2点）": ("馬単", lambda h: [(h[0], h[1]), (h[0], h[2])]),
    "三連複 1-2-3位": ("三連複", lambda h: [(h[0], h[1], h[2])]),
    "三連複 1位軸で2〜5位へ流し（6点）": (
        "三連複", lambda h: [(h[0], a, b) for i, a in enumerate(h[1:5]) for b in h[i + 2:5]]
    ),
    "三連単 1→2→3位": ("三連単", lambda h: [(h[0], h[1], h[2])]),
    "三連単 1位→2・3位→2〜4位（4点）": (
        "三連単", lambda h: [(h[0], a, b) for a in h[1:3] for b in h[1:4] if a != b]
    ),
    "三連単 1〜3位ボックス（6点）": ("三連単", lambda h: list(permutations(h[:3]))),
    "三連単 1位→2〜4位→2〜4位（6点）": (
        "三連単", lambda h: [(h[0], a, b) for a, b in permutations(h[1:4], 2)]
    ),
    "三連単 1位→2〜5位→2〜5位（12点）": (
        "三連単", lambda h: [(h[0], a, b) for a, b in permutations(h[1:5], 2)]
    ),
    "三連単 1・2位→1〜3位→1〜4位（8点）": (
        "三連単",
        lambda h: [(a, b, c) for a in h[:2] for b in h[:3] for c in h[:4] if len({a, b, c}) == 3],
    ),
    "三連単 1〜4位ボックス（24点）": ("三連単", lambda h: list(permutations(h[:4], 3))),
    # 確率上位K点: 勝率からハーヴィルの式で各並びの確率を計算し、確率の高い順にK点買う
    "三連単 確率上位3点": ("三連単", None),
    "三連単 確率上位6点": ("三連単", None),
    "三連単 確率上位10点": ("三連単", None),
}
# 「確率上位K点」の買い方の点数
HARVILLE_TOP_K = {"三連単 確率上位3点": 3, "三連単 確率上位6点": 6, "三連単 確率上位10点": 10}
# 着順を問わない券種は、組み合わせを馬番の小さい順にそろえて払戻表と照合する
UNORDERED_BET_TYPES = {"ワイド", "馬連", "三連複"}
# 馬の順位付けに使うモデル: (順位の列, 確率の列, 自信の条件の候補)
# ・win: 1着モデル。予測1位の勝率がしきい値以上のレースだけ買う
# ・top3: 3着以内モデル。予測1位の3着以内率がしきい値以上のレースだけ買う
RANK_BASES = {
    "win": ("pred_rank", "win_prob", [0.0, 0.2, 0.3, 0.4]),
    "top3": ("top3_rank", "top3_prob", [0.0, 0.5, 0.6, 0.7]),
}


def add_top3_prob(model: lgb.Booster, df: pd.DataFrame, pred_df: pd.DataFrame) -> pd.DataFrame:
    """
    3着以内モデルの予測を pred_df に加える関数
    ・top3_prob: レース内の合計が3（頭数が3未満なら頭数）になるように割り直した3着以内率
    ・top3_rank: レース内での3着以内率の順位
    """
    pred_df = pred_df.copy()
    raw = pd.Series(model.predict(df[FEATURE_COLS]), index=pred_df.index)
    race = pred_df["race_id"]
    n_places = race.map(race.value_counts()).clip(upper=3)
    pred_df["top3_prob"] = (raw / raw.groupby(race).transform("sum") * n_places).clip(upper=1)
    pred_df["top3_rank"] = raw.groupby(race).rank(ascending=False, method="first").astype(int)
    return pred_df


def load_returns(path: Path = RETURN_TABLES_PATH) -> dict:
    """
    払戻金の表を {(race_id, 券種, 組み合わせ): 100円あたりの払戻金} の辞書にする関数
    """
    df = pd.read_csv(path, sep="\t", dtype={"combination": str})
    return {
        (int(r.race_id), r.bet_type, r.combination): r.payout
        for r in df.itertuples(index=False)
    }


def harville_trifecta(race_pred: pd.DataFrame, top_k: int, n_candidates: int = 8) -> list[tuple]:
    """
    ハーヴィルの式で三連単の各並び (i, j, k) の確率を計算し、確率の高い順に top_k 点を返す関数
    P(i→j→k) = p_i × p_j / (1 - p_i) × p_k / (1 - p_i - p_j)   （p は1着になる確率）
    計算を軽くするため、勝率の上位 n_candidates 頭だけで組み合わせを作る
    """
    top = race_pred.nlargest(n_candidates, "win_prob")
    probs = dict(zip(top["umaban"].astype(int), top["win_prob"]))
    scored = []
    for i, j, k in permutations(probs, 3):
        p_i, p_j, p_k = probs[i], probs[j], probs[k]
        scored.append((p_i * p_j / (1 - p_i) * p_k / (1 - p_i - p_j), (i, j, k)))
    scored.sort(reverse=True)
    return [ticket for _, ticket in scored[:top_k]]


def make_tickets(race_pred: pd.DataFrame, plan_name: str, basis: str = "win") -> tuple[str, list[str]]:
    """
    1レース分の予測から、買い方 plan_name の買い目を作る関数
    basis="win" なら1着モデルの順位、"top3" なら3着以内モデルの順位で馬を並べる
    （「確率上位K点」の買い方は、basisによらず1着モデルの勝率を使う）
    戻り値: (券種, ["2-3", "2-8", …])
    """
    bet_type, tickets = BET_PLANS[plan_name]
    rank_col = RANK_BASES[basis][0]
    horses = race_pred.sort_values(rank_col)["umaban"].astype(int).tolist()
    if len(horses) < 5:
        return bet_type, []
    if plan_name in HARVILLE_TOP_K:
        ticket_list = harville_trifecta(race_pred, HARVILLE_TOP_K[plan_name])
    else:
        ticket_list = tickets(horses)
    combinations = []
    for ticket in ticket_list:
        if bet_type in UNORDERED_BET_TYPES:
            ticket = tuple(sorted(ticket))
        combinations.append("-".join(str(x) for x in ticket))
    return bet_type, combinations


def simulate_plan(
    pred_df: pd.DataFrame, returns: dict, plan_name: str, threshold: float, basis: str = "win"
) -> dict:
    """
    pred_df の全レースで、買い方 plan_name（自信がthreshold以上のレースだけ）を買った場合の成績を返す関数
    """
    prob_col = RANK_BASES[basis][1]
    n_races = 0
    ticket_payouts = []
    for race_id, race_pred in pred_df.groupby("race_id"):
        if race_pred[prob_col].max() < threshold:
            continue
        bet_type, combinations = make_tickets(race_pred, plan_name, basis)
        if not combinations:
            continue
        n_races += 1
        ticket_payouts += [returns.get((int(race_id), bet_type, c), 0) / 100 for c in combinations]
    payouts = pd.Series(ticket_payouts, dtype=float)
    n_tickets = len(payouts)
    return_rate = payouts.mean() if n_tickets else 0.0
    # 回収率のぶれ（標準誤差）。三連単のように配当の差が大きい券種ほど大きくなる
    std_err = payouts.std() / n_tickets ** 0.5 if n_tickets > 1 else 0.0
    return {
        "plan": plan_name,
        "basis": basis,
        "threshold": threshold,
        "n_races": n_races,
        "n_tickets": n_tickets,
        "hit_rate": (payouts > 0).mean() if n_tickets else 0.0,
        "return_rate": return_rate,
        "std_err": std_err,
        # 回収率からぶれを引いた値。偶然の高配当で回収率が高く見えるだけの買い方を選ばないために使う
        "return_lower": return_rate - std_err,
    }


def evaluate_plans(pred_df: pd.DataFrame, returns: dict) -> pd.DataFrame:
    """
    すべての買い方 × 自信の条件の成績を表にする関数
    """
    rows = [
        simulate_plan(pred_df, returns, plan_name, threshold, basis)
        for basis, (_, prob_col, thresholds) in RANK_BASES.items()
        if prob_col in pred_df.columns
        for plan_name in BET_PLANS
        for threshold in thresholds
    ]
    return pd.DataFrame(rows)


def main(min_races: int = 200, bet_type: str | None = None):
    features = load_training_features()
    _, valid_df, test_df = split_train_valid_test(features)
    model = BlendModel.load(MODEL_NAME, SOFTMAX_MODEL_NAME)
    returns = load_returns()

    valid_pred = predict_win_prob(model, valid_df)
    test_pred = predict_win_prob(model, test_df)
    top3_model = EnsembleModel.load(TOP3_MODEL_NAME)
    valid_pred = add_top3_prob(top3_model, valid_df, valid_pred)
    test_pred = add_top3_prob(top3_model, test_df, test_pred)
    valid_result = evaluate_plans(valid_pred, returns)
    test_result = evaluate_plans(test_pred, returns)

    # validで、買うレースがmin_races以上ある条件の中から、「回収率 - ぶれ」が一番高い買い方を選ぶ
    candidates = valid_result.query("n_races >= @min_races")
    if bet_type:
        # 券種を指定した場合は、その券種の買い方の中から選ぶ
        candidates = candidates[candidates["plan"].map(lambda name: BET_PLANS[name][0]) == bet_type]
    best = candidates.sort_values("return_lower", ascending=False).iloc[0]
    plan = {"plan": best["plan"], "basis": best["basis"], "threshold": float(best["threshold"])}
    with open(BET_PLAN_PATH, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    result = valid_result.merge(
        test_result, on=["plan", "basis", "threshold"], suffixes=("_valid", "_test")
    )
    cols = [
        "plan", "basis", "threshold",
        "n_races_valid", "hit_rate_valid", "return_rate_valid", "std_err_valid",
        "n_races_test", "hit_rate_test", "return_rate_test",
    ]
    pd.set_option("display.width", 200)
    shown = result if not bet_type else result[result["plan"].map(lambda name: BET_PLANS[name][0]) == bet_type]
    print(shown.sort_values("return_lower_valid", ascending=False)[cols].head(20).round(3).to_string(index=False))
    print(f"\nvalidで選んだ買い方を保存しました: {BET_PLAN_PATH} {plan}")
    chosen = result.query(
        "plan == @plan['plan'] and basis == @plan['basis'] and threshold == @plan['threshold']"
    ).iloc[0]
    print(
        f"この買い方のtestでの成績: {int(chosen['n_races_test'])}レース "
        f"的中率 {chosen['hit_rate_test']:.3f} 回収率 {chosen['return_rate_test']:.3f}"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--bet-type", default=None, help="この券種（例: 三連単）の買い方の中から選ぶ")
    parser.add_argument("--min-races", type=int, default=200, help="validで買うレースがこの数以上の買い方だけを候補にする")
    args = parser.parse_args()
    main(min_races=args.min_races, bet_type=args.bet_type)
