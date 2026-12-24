"""
まだ結果の出ていないレースを予測するスクリプト（v3_0_8/src で実行）

使い方:
    python predict.py 20261031                 # 10/31の全レースを予測する
    python predict.py 20261031 20261101 --weather 曇 --ground 稍重
    python predict.py 20261017 20261018 --check # 終わったレースで答え合わせをする（練習用）

処理の流れ:
    1. 開催日のrace_idを取得し、出馬表と単勝オッズを取得する
    2. 出走馬の過去成績を取得し直し、新しい騎手・調教師の成績を取得する
    3. 追い切り評価を取得し、前処理・特徴量作成をして、全期間で学習したモデルで予測する
    4. 勝率・期待値と、bet_strategy.json の条件に当てはまる買い目を表示・保存する
"""
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

COMMON_DIR = Path("..", "..", "common")
sys.path.append(str(COMMON_DIR / "src"))
import creat_rawdf  # noqa: E402
import fetch_oikiri  # noqa: E402
import scraping  # noqa: E402

import preprocessig  # noqa: E402
from feature_engineering import FeatureCreator  # noqa: E402
from oikiri_features import OIKIRI_PRED_PATH, add_oikiri_features_for_pred  # noqa: E402
from train import (  # noqa: E402
    BET_STRATEGY_PATH,
    CATEGORICAL_COLS,
    FEATURE_COLS,
    FULL_MODEL_NAME,
    SOFTMAX_FULL_MODEL_NAME,
    TOP3_FULL_MODEL_NAME,
    BlendModel,
    EnsembleModel,
    predict_win_prob,
)
from betting import (  # noqa: E402
    BET_PLAN_PATH,
    RANK_BASES,
    add_top3_prob,
    load_returns,
    make_tickets,
    simulate_plan,
)

# common/src の関数は保存先の初期値がcommon/srcからの相対パスなので、ここから明示的に渡す
COMMON_HTML_DIR = COMMON_DIR / "data" / "html"
COMMON_RAWDF_DIR = COMMON_DIR / "data" / "rawdf"
PREPROCESSED_DIR = Path("..", "data", "01_prerocessed")
FEATURES_DIR = Path("..", "data", "02features")
OUTPUT_DIR = Path("..", "data", "05predict")
OUTPUT_DIR.mkdir(exist_ok=True, parents=True)


def scrape_entries(kaisai_dates: list[str], weather: str | None, ground: str | None, refresh_horses: bool) -> list[str]:
    """
    出馬表・オッズ・出走馬の過去成績・騎手/調教師の成績を取得し、rawdfに保存する関数
    """
    race_ids = scraping.scrap_race_id_list_sub(kaisai_dates)
    print(f"race_id: {len(race_ids)}件")

    html_paths = scraping.scrap_html_shutuba(race_ids, save_dir=COMMON_HTML_DIR / "shutuba")
    odds_paths = scraping.scrap_odds(race_ids, save_dir=COMMON_HTML_DIR / "odds")
    shutuba, _ = creat_rawdf.create_shutuba(
        html_paths, odds_paths, weather=weather, ground=ground, save_dir=COMMON_RAWDF_DIR
    )

    # 出走馬の過去成績を取得し直し（前走の結果を反映するため）、rawdfの該当馬を置き換える
    horse_ids = shutuba["horse_id"].dropna().astype(str).unique()
    json_paths = scraping.scrap_json_horse(
        horse_ids, save_dir=COMMON_HTML_DIR / "horse_json", skip=not refresh_horses
    )
    new = creat_rawdf.create_horse_results(
        json_paths, save_dir=COMMON_RAWDF_DIR, save_filename="horse_json_results_pred.csv"
    ).reset_index()
    horse_results = pd.read_csv(
        COMMON_RAWDF_DIR / "horse_json_results.csv", sep="\t", dtype={"horse_id": str}
    )
    horse_results = pd.concat(
        [horse_results[~horse_results["horse_id"].isin(new["horse_id"])], new], ignore_index=True
    )
    horse_results.to_csv(
        COMMON_RAWDF_DIR / "horse_json_results.csv", sep="\t", index=False, encoding="utf-8-sig"
    )

    # 初めて出てきた騎手・調教師の成績を取得する（取得済みはスキップ）
    jockey_dir, trainer_dir = COMMON_HTML_DIR / "jockey", COMMON_HTML_DIR / "trainer"
    scraping.scrap_html_jockey(shutuba["jockey_id"].dropna().unique(), save_dir=jockey_dir)
    scraping.scrap_html_trainer(shutuba["trainer_id"].dropna().unique(), save_dir=trainer_dir)
    creat_rawdf.create_jockey_leading(sorted(jockey_dir.glob("*.bin")), save_dir=COMMON_RAWDF_DIR)
    creat_rawdf.create_trainer_leading(sorted(trainer_dir.glob("*.bin")), save_dir=COMMON_RAWDF_DIR)
    return race_ids


def scrape_oikiri(race_ids: list[str]) -> None:
    """
    予測するレースの追い切り評価を取得して保存する関数
    評価は変わることがあるので毎回取り直し、取得時点のページも残す（あとで過去の評価と比べられるように）
    """
    save_dir = COMMON_HTML_DIR / "oikiri_pred"
    save_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for race_id in race_ids:
        html = fetch_oikiri.download(race_id)
        time.sleep(scraping.SLEEP_SEC)
        (save_dir / f"{race_id}.bin").write_bytes(html)
        rows.extend(fetch_oikiri.parse_oikiri(html, race_id))
    oikiri = pd.DataFrame(rows, columns=["race_id", "horse_id", "oikiri_rank", "oikiri_comment"])
    oikiri.to_csv(OIKIRI_PRED_PATH, sep="\t", index=False)
    print(f"追い切り評価: {oikiri['race_id'].nunique()}/{len(race_ids)}レース {oikiri['oikiri_rank'].notna().sum()}頭")


def create_pred_features() -> pd.DataFrame:
    """
    出馬表を前処理し、学習のときと同じ方法で特徴量（features_pred.csv）を作る関数
    """
    preprocessig.process_shutuba()
    preprocessig.process_info_results(save_filename="shutuba_info.csv")
    preprocessig.process_horse_results()
    preprocessig.process_leading("jockey_leading.csv", "jockey_id")
    preprocessig.process_leading("trainer_leading.csv", "trainer_id")
    FeatureCreator(
        results_filepath=PREPROCESSED_DIR / "shutuba.csv",
        race_info_filepath=PREPROCESSED_DIR / "shutuba_info.csv",
        output_filename="features_pred.csv",
    ).create_features()

    features = pd.read_csv(FEATURES_DIR / "features_pred.csv", sep="\t")
    history = pd.read_csv(FEATURES_DIR / "features.csv", sep="\t", usecols=["race_id", "horse_id", "date", "trainer_id"])
    features = add_oikiri_features_for_pred(features, history)
    print(f"追い切り評価が付いた割合: {features['oikiri_score'].notna().mean():.1%}")
    for col in CATEGORICAL_COLS:
        features[col] = features[col].astype("category")
    return features


def predict(features: pd.DataFrame, strategy: dict) -> pd.DataFrame:
    """
    全期間で学習したモデルで予測し、勝率・予測順位・期待値・買い目かどうかを付ける関数
    """
    model = BlendModel.load(FULL_MODEL_NAME, SOFTMAX_FULL_MODEL_NAME)
    pred_df = predict_win_prob(model, features, FEATURE_COLS)
    pred_df = add_top3_prob(EnsembleModel.load(TOP3_FULL_MODEL_NAME), features, pred_df)
    names = pd.read_csv(COMMON_RAWDF_DIR / "shutuba.csv", sep="\t", usecols=["race_id", "horse_id", "馬名"])
    pred_df = pred_df.merge(names, on=["race_id", "horse_id"], how="left")
    pred_df["is_bet"] = pred_df["ev"] > strategy["ev_threshold"]
    if strategy.get("max_odds") is not None:
        pred_df["is_bet"] &= pred_df["tansho_odds"] <= strategy["max_odds"]
    return pred_df.sort_values(["race_id", "pred_rank"])


def check_results(pred_df: pd.DataFrame, race_ids: list[str]) -> None:
    """
    終わったレースの結果を取得し、予測1位の単勝と買い目の的中率・回収率を表示する関数（練習用）
    """
    html_paths = scraping.scrap_html_race(race_ids, save_dir=COMMON_HTML_DIR / "race")
    results = creat_rawdf.create_results(
        html_paths, save_dir=COMMON_RAWDF_DIR, save_filename="results_check.csv"
    )
    results = pd.read_csv(COMMON_RAWDF_DIR / "results_check.csv", sep="\t")
    results["rank"] = pd.to_numeric(results["着順"], errors="coerce")
    results["final_odds"] = pd.to_numeric(results["単勝"], errors="coerce")
    df = pred_df.merge(results[["race_id", "horse_id", "rank", "final_odds"]], on=["race_id", "horse_id"])

    for name, bet in [("予測1位の単勝", df.query("pred_rank == 1")), ("買い目（期待値）", df.query("is_bet"))]:
        hit = bet["rank"] == 1
        n_bets = len(bet)
        return_rate = (hit * bet["final_odds"]).sum() / n_bets if n_bets else 0
        print(f"{name}: {n_bets}点 的中 {hit.sum()}点 的中率 {hit.mean():.3f} 回収率 {return_rate:.3f}")

    # bet_plan.json の買い方（券種と買い目）の答え合わせ
    if BET_PLAN_PATH.is_file():
        creat_rawdf.create_return(html_paths, save_dir=COMMON_RAWDF_DIR, save_filename="return_check.csv")
        returns = load_returns(COMMON_RAWDF_DIR / "return_check.csv")
        plan = load_bet_plan()
        basis = plan.get("basis", "win")
        result = simulate_plan(pred_df, returns, plan["plan"], plan["threshold"], basis)
        print(
            f"買い方「{plan['plan']}」（{describe_condition(plan)}）: "
            f"{result['n_races']}レース {result['n_tickets']}点 的中率 {result['hit_rate']:.3f} "
            f"回収率 {result['return_rate']:.3f}"
        )


def load_bet_plan() -> dict:
    """
    betting.py がvalidで選んだ買い方（bet_plan.json）を読み込む関数
    """
    with open(BET_PLAN_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def describe_condition(plan: dict) -> str:
    """
    買い方の「どのレースを買うか」の条件を文章にする関数
    """
    basis = plan.get("basis", "win")
    label = "勝率" if basis == "win" else "3着以内率"
    model = "1着モデル" if basis == "win" else "3着以内モデル"
    return f"{model}の予測1位の{label}が {plan['threshold']:.0%} 以上のレースだけ買う"


def make_bet_list(pred_df: pd.DataFrame, plan: dict) -> pd.DataFrame:
    """
    買い方 plan で、各レースの買い目（券種・組み合わせ・馬名）の一覧を作る関数
    予測1位の確率（plan["basis"] のモデル）が plan["threshold"] 未満のレースは「見送り」にする
    """
    basis = plan.get("basis", "win")
    rank_col, prob_col, _ = RANK_BASES[basis]
    rows = []
    for race_id, race_pred in pred_df.groupby("race_id"):
        top1 = race_pred.sort_values(rank_col).iloc[0]
        if top1[prob_col] < plan["threshold"]:
            continue
        bet_type, combinations = make_tickets(race_pred, plan["plan"], basis)
        names = race_pred.set_index(race_pred["umaban"].astype(int))["馬名"]
        for combination in combinations:
            horse_names = " - ".join(names.get(int(u), "?") for u in combination.split("-"))
            rows.append({
                "race_id": race_id,
                "bet_type": bet_type,
                "combination": combination,
                "horses": horse_names,
                "top1_prob": round(top1[prob_col], 3),
            })
    return pd.DataFrame(rows, columns=["race_id", "bet_type", "combination", "horses", "top1_prob"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kaisai_dates", nargs="+", help="予測する開催日 yyyymmdd")
    parser.add_argument("--weather", default="晴", help="出馬表に天候がまだ載っていない場合に使う天候")
    parser.add_argument("--ground", default="良", help="出馬表に馬場状態がまだ載っていない場合に使う馬場")
    parser.add_argument("--no-refresh", action="store_true", help="出走馬の過去成績を取得し直さない")
    parser.add_argument("--check", action="store_true", help="レース結果を取得して答え合わせをする")
    args = parser.parse_args()

    race_ids = scrape_entries(args.kaisai_dates, args.weather, args.ground, not args.no_refresh)
    scrape_oikiri(race_ids)
    features = create_pred_features()
    with open(BET_STRATEGY_PATH, "r", encoding="utf-8") as f:
        strategy = json.load(f)
    pred_df = predict(features, strategy)

    output_path = OUTPUT_DIR / f"pred_{'_'.join(args.kaisai_dates)}.csv"
    pred_df.to_csv(output_path, sep="\t", index=False)
    print(f"予測結果を保存しました: {output_path}")

    cols = ["race_id", "umaban", "馬名", "pred_rank", "win_prob", "top3_prob", "tansho_odds", "ev"]
    cols = [c for c in cols if c in pred_df.columns]
    print("\n■ 各レースの予測上位3頭")
    print(pred_df.query("pred_rank <= 3")[cols].round(3).to_string(index=False))
    print(f"\n■ 買い目（期待値 > {strategy['ev_threshold']}、オッズ {strategy.get('max_odds')} 倍以下）")
    print(pred_df.query("is_bet")[cols].round(3).to_string(index=False))

    if pred_df["umaban"].isna().any():
        print("\n■ 馬番が未定の馬がいるため、買い目は作りません（枠順の確定後に実行し直してください）")
    elif BET_PLAN_PATH.is_file():
        plan = load_bet_plan()
        bet_list = make_bet_list(pred_df, plan)
        bet_path = OUTPUT_DIR / f"bets_{'_'.join(args.kaisai_dates)}.csv"
        bet_list.to_csv(bet_path, sep="\t", index=False)
        n_races = pred_df["race_id"].nunique()
        print(
            f"\n■ おすすめの買い方「{plan['plan']}」"
            f"（{describe_condition(plan)}: {bet_list['race_id'].nunique()}/{n_races}レース）"
        )
        print(bet_list.to_string(index=False))
        print(f"買い目を保存しました: {bet_path}")

    if args.check:
        print("\n■ 答え合わせ")
        check_results(pred_df, race_ids)


if __name__ == "__main__":
    main()
