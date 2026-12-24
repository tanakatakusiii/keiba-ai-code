import argparse
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd
from sklearn.metrics import log_loss, roc_auc_score

from feature_engineering import RACE_RELATIVE_COLS
from oikiri_features import HIST_COLS, RANK_COLS, add_oikiri_features, load_oikiri

DATA_DIR = Path("..", "data")
INPUT_DIR = DATA_DIR / "02features"
OUTPUT_DIR = DATA_DIR / "03train"
OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
BEST_PARAMS_PATH = OUTPUT_DIR / "best_params.json"
BET_STRATEGY_PATH = OUTPUT_DIR / "bet_strategy.json"
TOP3_BEST_PARAMS_PATH = OUTPUT_DIR / "best_params_top3.json"
SOFTMAX_PARAMS_PATH = OUTPUT_DIR / "best_params_softmax.json"
# モデルはseedを変えたN_SEEDS本のアンサンブルで、{名前}_seed0.txt, … として保存する
N_SEEDS = 5
MODEL_NAME = "model"  # 1着モデル（trainで学習。validで買い方を決めるのに使う）
FULL_MODEL_NAME = "model_full"  # 1着モデル（全期間で学習。予測に使う）
# 3着以内に入るかを予測するモデル（複勝・ワイドなどの買い目に使う）
TOP3_MODEL_NAME = "model_top3"
TOP3_FULL_MODEL_NAME = "model_top3_full"
# 1レースの中のsoftmaxで学習した1着モデル。通常の1着モデルと混ぜて使う
SOFTMAX_MODEL_NAME = "model_softmax"
SOFTMAX_FULL_MODEL_NAME = "model_softmax_full"

# オッズ・人気はモデルに入れない（入れると予測が市場の写しになり、控除率の分だけ負ける）
# オッズは買い目を決めるとき（期待値の計算）にだけ使う
# horse_idは馬ごとの結果を丸暗記して過学習しやすいので外す
# 馬体重（weight, weight_diff）はレース当日の発表なので、前日に予測できるよう外す
BASE_FEATURE_COLS = [
    "jockey_id",
    "trainer_id",
    "wakuban",
    "umaban",
    "sex",
    "age",
    "impost",
    "race_type",
    "around",
    "course_len",
    "weather",
    "ground_state",
    "race_class",
    "place",
    "rank_3races",
    "prize_3races",
    "rank_5races",
    "prize_5races",
    "rank_10races",
    "prize_10races",
    "rank_1000races",
    "prize_1000races",
    "corner_position_ratio_3races",
    "agari_speed_3races",
    "nige_rate_3races",
    "fade_rate_3races",
    "corner_position_ratio_5races",
    "agari_speed_5races",
    "nige_rate_5races",
    "fade_rate_5races",
    "corner_position_ratio_10races",
    "agari_speed_10races",
    "nige_rate_10races",
    "fade_rate_10races",
    "corner_position_ratio_1000races",
    "agari_speed_1000races",
    "nige_rate_1000races",
    "fade_rate_1000races",
    # 馬の条件適性（今回と同じ条件の過去レースでの成績）
    "same_surface_n_races",
    "same_surface_rank_mean",
    "same_surface_top3_rate",
    "same_distance_n_races",
    "same_distance_rank_mean",
    "same_distance_top3_rate",
    "same_place_n_races",
    "same_place_rank_mean",
    "same_place_top3_rate",
    "same_ground_n_races",
    "same_ground_rank_mean",
    "same_ground_top3_rate",
    "same_gate_n_races",
    "same_gate_rank_mean",
    "same_gate_top3_rate",
    "same_season_n_races",
    "same_season_rank_mean",
    "same_season_top3_rate",
    "same_weather_n_races",
    "same_weather_rank_mean",
    "same_weather_top3_rate",
    # 血統（父・母父）と、父・母父の産駒の条件別成績
    "sire_id",
    "damsire_id",
    "sire_surface_n_races",
    "sire_surface_top3_rate",
    "sire_distance_n_races",
    "sire_distance_top3_rate",
    "damsire_surface_n_races",
    "damsire_surface_top3_rate",
    # 騎手・調教師の前年の年度別成績
    "jockey_n_races_prev",
    "jockey_win_rate_prev",
    "jockey_top3_rate_prev",
    "jockey_surface_win_rate_prev",
    "jockey_prize_prev",
    "trainer_n_races_prev",
    "trainer_win_rate_prev",
    "trainer_top3_rate_prev",
    "trainer_surface_win_rate_prev",
    "trainer_prize_prev",
    # タイム指数（過去レースの速さを、同じ条件のレースの平均と比べた値）・着順率・着差
    *[
        f"{col}_{n}races"
        for col in ["speed_index", "agari_index", "rank_ratio", "rank_diff"]
        for n in [1, 3, 5]
    ],
    "speed_index_max5races",
    # 前走からの変化
    "interval_days",
    "distance_change",
    "class_change",
    "n_career_races",
    # 展開（ペース）の予想: いつもの位置取りと、同じレースの逃げ・先行馬の頭数
    "usual_position",
    "usual_nige_rate",
    "usual_front_rate",
    "race_n_nige",
    "race_n_front",
    "race_front_mean",
    "expected_position",
    "nige_rivals",
    "is_sole_nige",
    # 同じレースの馬どうしで比べた値（レース内の順位・平均との差）
    *[f"{col}_race_{kind}" for col in RACE_RELATIVE_COLS for kind in ["rank", "diff"]],
]

# IDは過去の勝ち負けの丸暗記になり、将来のレースの予測が悪くなるので外す（accuracy_exp3.py で検証）
DROPPED_ID_COLS = ["jockey_id", "trainer_id", "sire_id", "damsire_id"]
# 追い切り評価（A〜D）とその履歴を足した、本番で使う特徴量
FEATURE_COLS = [c for c in BASE_FEATURE_COLS if c not in DROPPED_ID_COLS] + RANK_COLS + HIST_COLS

# LightGBMにカテゴリ変数として扱わせる列（IDや区分値で、大小に意味がないもの）
CATEGORICAL_COLS = [
    "jockey_id",
    "trainer_id",
    "sire_id",
    "damsire_id",
    "sex",
    "race_type",
    "around",
    "weather",
    "ground_state",
    "race_class",
    "place",
]


def load_features(
    input_dir: Path = INPUT_DIR,
    filename: str = "features.csv",
) -> pd.DataFrame:
    """
    特徴量テーブルを読み込み、目的変数を付与する関数
    ・target: 1着かどうか
    ・target_top3: 3着以内かどうか
    """
    features = pd.read_csv(input_dir / filename, sep="\t")
    features["target"] = (features["rank"] == 1).astype(int)
    features["target_top3"] = (features["rank"] <= 3).astype(int)
    for col in CATEGORICAL_COLS:
        features[col] = features[col].astype("category")
    return features


def load_training_features(input_dir: Path = INPUT_DIR, filename: str = "features.csv") -> pd.DataFrame:
    """
    特徴量テーブルに追い切り評価を加えて読み込む関数（学習で使う）
    """
    return add_oikiri_features(load_features(input_dir, filename), load_oikiri())


def split_train_valid_test(
    features: pd.DataFrame,
    valid_start_date: str = "2026-01-01",
    test_start_date: str = "2026-07-01",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    日付でtrain/valid/testに分割する関数
    未来のレースのデータが学習に混ざらないよう、日付順に分割する
    ・valid: early stopping とハイパーパラメータ調整に使う
    ・test: 最終評価にだけ使う
    """
    train_df = features.query("date < @valid_start_date")
    valid_df = features.query("@valid_start_date <= date < @test_start_date")
    test_df = features.query("date >= @test_start_date")
    return train_df, valid_df, test_df


def train_model(
    train_df: pd.DataFrame,
    valid_df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
    params: dict | None = None,
    log_period: int = 50,
    target_col: str = "target",
) -> lgb.Booster:
    """
    LightGBMで二値分類モデルを学習する関数
    target_col="target" なら「1着になるか」、"target_top3" なら「3着以内に入るか」を学習する
    """
    lgb_train = lgb.Dataset(train_df[feature_cols], train_df[target_col])
    lgb_valid = lgb.Dataset(valid_df[feature_cols], valid_df[target_col], reference=lgb_train)

    default_params = {
        "objective": "binary",
        "metric": "binary_logloss",
        "random_state": 100,
        "verbosity": -1,
    }
    if params:
        default_params.update(params)

    model = lgb.train(
        params=default_params,
        train_set=lgb_train,
        # 既定の100回だと打ち切られるので上限を大きくし、止めるのはearly stoppingに任せる
        num_boost_round=10000,
        valid_sets=[lgb_train, lgb_valid],
        callbacks=[
            lgb.log_evaluation(period=log_period),
            lgb.early_stopping(stopping_rounds=50, verbose=log_period > 0),
        ],
    )
    return model


def tune_params(
    train_df: pd.DataFrame,
    valid_df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
    n_trials: int = 50,
    target_col: str = "target",
) -> dict:
    """
    Optunaでハイパーパラメータを探索し、validのloglossが最小になるパラメータを返す関数
    回収率はレース数が少なく偶然に左右されやすいので、最適化の指標にはloglossを使う
    """
    def objective(trial: optuna.Trial) -> float:
        params = {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 8, 128),
            "max_depth": trial.suggest_int("max_depth", 3, 12),
            "min_child_samples": trial.suggest_int("min_child_samples", 20, 300),
            "feature_fraction": trial.suggest_float("feature_fraction", 0.5, 1.0),
            "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0),
            "bagging_freq": 1,
            "lambda_l1": trial.suggest_float("lambda_l1", 1e-3, 10.0, log=True),
            "lambda_l2": trial.suggest_float("lambda_l2", 1e-3, 10.0, log=True),
        }
        model = train_model(train_df, valid_df, feature_cols, params, log_period=0, target_col=target_col)
        return model.best_score["valid_1"]["binary_logloss"]

    study = optuna.create_study(
        direction="minimize", sampler=optuna.samplers.TPESampler(seed=100)
    )
    study.optimize(objective, n_trials=n_trials)
    print(f"best valid logloss: {study.best_value:.4f}")
    # bagging_freqは探索していないので、学習時に使えるよう明示的に含める
    return {**study.best_params, "bagging_freq": 1}


def evaluate(
    model: lgb.Booster,
    test_df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
    strategy: dict | None = None,
) -> pd.DataFrame:
    """
    テストデータでモデルを評価し、レースごとの予測結果を返す関数
    ・AUC / logloss で予測精度を評価
    ・各レースの1着予想馬に単勝で賭けた場合の的中率・回収率をシミュレーション
    ・strategy（validで決めた期待値の買い方）で賭けた場合の的中率・回収率をシミュレーション
    """
    evaluation_df = predict_win_prob(model, test_df, feature_cols)

    auc = roc_auc_score(evaluation_df["target"], evaluation_df["pred"])
    logloss = log_loss(evaluation_df["target"], evaluation_df["pred"])
    print(f"AUC: {auc:.4f}")
    print(f"logloss: {logloss:.4f}")

    top1 = simulate_bets(evaluation_df.query("pred_rank == 1"), ev_threshold=None)
    print(f"単勝1点予想: {top1['n_bets']}点 的中率 {top1['hit_rate']:.4f} 回収率 {top1['return_rate']:.4f}")
    if strategy:
        result = simulate_bets(evaluation_df, **strategy)
        print(
            f"期待値で購入 {strategy}: {result['n_bets']}点 "
            f"的中率 {result['hit_rate']:.4f} 回収率 {result['return_rate']:.4f}"
        )

    return evaluation_df


def predict_win_prob(
    model: lgb.Booster,
    df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
) -> pd.DataFrame:
    """
    予測値から、レース内の勝率（win_prob）・予測順位（pred_rank）・期待値（ev）を計算する関数
    ev = win_prob × 単勝オッズ で、1を超えるとモデル上は買い得
    """
    # 予測用のデータ（まだ結果の出ていないレース）には target・rank がないので、ある列だけを使う
    base_cols = ["race_id", "horse_id", "umaban", "target", "rank", "tansho_odds", "popularity"]
    pred_df = df[[col for col in base_cols if col in df.columns]].copy()
    if isinstance(model, BlendModel):
        pred_df["pred"] = model.predict_races(df, feature_cols)
    else:
        pred_df["pred"] = model.predict(df[feature_cols])
    # レース内で合計1になるように割り、そのレースで勝つ確率とみなす
    pred_df["win_prob"] = pred_df["pred"] / pred_df.groupby("race_id")["pred"].transform("sum")
    pred_df["pred_rank"] = (
        pred_df.groupby("race_id")["pred"].rank(ascending=False, method="first").astype(int)
    )
    pred_df["ev"] = pred_df["win_prob"] * pred_df["tansho_odds"]
    return pred_df


def simulate_bets(
    pred_df: pd.DataFrame,
    ev_threshold: float | None = 1.0,
    max_odds: float | None = None,
) -> dict:
    """
    期待値がev_thresholdを超え、オッズがmax_odds以下の馬の単勝を100円ずつ買った場合の
    点数・的中率・回収率を返す関数（Noneの条件は使わない）
    """
    bet_df = pred_df
    if ev_threshold is not None:
        bet_df = bet_df.query("ev > @ev_threshold")
    if max_odds is not None:
        bet_df = bet_df.query("tansho_odds <= @max_odds")
    hit = bet_df["target"] == 1
    n_bets = len(bet_df)
    return {
        "n_bets": n_bets,
        "hit_rate": hit.mean() if n_bets else 0.0,
        "return_rate": (hit * bet_df["tansho_odds"]).sum() / n_bets if n_bets else 0.0,
    }


def select_bet_strategy(
    valid_pred_df: pd.DataFrame,
    ev_thresholds: list[float] = [0.8, 1.0, 1.2, 1.5, 2.0],
    max_odds_list: list[float | None] = [10, 20, 50, None],
    min_bets: int = 100,
) -> dict:
    """
    validで期待値のしきい値とオッズ上限を総当たりし、回収率が最も高い買い方を返す関数
    点数が少ない条件は偶然で回収率が跳ねやすいので、min_bets点以上の条件だけから選ぶ
    """
    results = []
    for ev_threshold in ev_thresholds:
        for max_odds in max_odds_list:
            result = simulate_bets(valid_pred_df, ev_threshold, max_odds)
            results.append({"ev_threshold": ev_threshold, "max_odds": max_odds, **result})
    results_df = pd.DataFrame(results)
    print("validでの買い方ごとの成績:")
    print(results_df.to_string(index=False))

    candidates = results_df.query("n_bets >= @min_bets")
    best = candidates.sort_values("return_rate", ascending=False).iloc[0]
    max_odds = None if pd.isna(best["max_odds"]) else float(best["max_odds"])
    return {"ev_threshold": float(best["ev_threshold"]), "max_odds": max_odds}


class EnsembleModel:
    """
    乱数の種（seed）だけを変えて学習した複数のLightGBMモデルの予測を平均するモデル
    1本だけだと学習のたびに予測と回収率がぶれるので、平均してぶれを小さくする
    lgb.Booster と同じように predict() で使える
    """

    def __init__(self, models: list[lgb.Booster]):
        self.models = models

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.mean([model.predict(X) for model in self.models], axis=0)

    @property
    def best_iteration(self) -> int:
        return int(np.mean([model.best_iteration for model in self.models]))

    def feature_name(self) -> list[str]:
        return self.models[0].feature_name()

    def feature_importance(self, importance_type: str = "gain") -> np.ndarray:
        return np.mean([m.feature_importance(importance_type=importance_type) for m in self.models], axis=0)

    def save(self, name: str, output_dir: Path = OUTPUT_DIR) -> None:
        """
        {name}_seed0.txt, {name}_seed1.txt, … としてoutput_dirに保存する
        """
        for old in output_dir.glob(f"{name}_seed*.txt"):
            old.unlink()
        for i, model in enumerate(self.models):
            model.save_model(str(output_dir / f"{name}_seed{i}.txt"))

    @classmethod
    def load(cls, name: str, output_dir: Path = OUTPUT_DIR) -> "EnsembleModel":
        paths = sorted(output_dir.glob(f"{name}_seed*.txt"))
        if not paths:
            raise FileNotFoundError(f"{output_dir / name}_seed*.txt が見つかりません")
        return cls([lgb.Booster(model_file=str(path)) for path in paths])


def train_ensemble(
    train_df: pd.DataFrame,
    valid_df: pd.DataFrame,
    params: dict | None,
    n_seeds: int = N_SEEDS,
    target_col: str = "target",
) -> EnsembleModel:
    """
    seedだけを変えてn_seeds本のモデルを学習する関数（それぞれvalidでearly stoppingする）
    """
    models = []
    for seed in range(n_seeds):
        seed_params = {**(params or {}), "random_state": seed, "seed": seed}
        models.append(train_model(train_df, valid_df, params=seed_params, log_period=0, target_col=target_col))
    return EnsembleModel(models)


def train_full_ensemble(
    features: pd.DataFrame,
    params: dict | None,
    ensemble: EnsembleModel,
    target_col: str = "target",
) -> EnsembleModel:
    """
    予測用に、train・valid・testの全期間で学習し直す関数（直近のレースも学習に使うため）
    止めるためのデータがないので、回数はそれぞれのseedでearly stoppingした回数の1.1倍にする
    """
    models = []
    for seed, model in enumerate(ensemble.models):
        seed_params = {**(params or {}), "random_state": seed, "seed": seed}
        models.append(train_full_model(
            features, params=seed_params, num_boost_round=int(model.best_iteration * 1.1), target_col=target_col
        ))
    return EnsembleModel(models)


def softmax_probs(score: np.ndarray, race_codes: np.ndarray) -> np.ndarray:
    """
    スコアから、レースごとに合計1になる確率を計算する関数
    """
    top = np.full(race_codes.max() + 1, -np.inf)
    np.maximum.at(top, race_codes, score)
    exp = np.exp(score - top[race_codes])
    return exp / np.bincount(race_codes, exp)[race_codes]


def softmax_objective(race_codes: np.ndarray):
    """
    1レースの中のsoftmaxの目的関数を返す関数（勝ち馬の確率を直接高くする）
    """
    def objective(score, dataset):
        p = softmax_probs(score, race_codes)
        return p - dataset.get_label(), np.maximum(p * (1 - p), 1e-6)
    return objective


def train_softmax_ensemble(
    train_df: pd.DataFrame, valid_df: pd.DataFrame, params: dict | None, n_seeds: int = N_SEEDS
) -> EnsembleModel:
    """
    softmaxの1着モデルをn_seeds本学習する関数（レース単位のloglossでearly stoppingする）
    """
    train_codes = pd.factorize(train_df["race_id"])[0]
    valid_codes = pd.factorize(valid_df["race_id"])[0]

    def race_metric(score, dataset):
        p = softmax_probs(score, valid_codes)
        return "race_ll", float(-np.log(np.clip(p[dataset.get_label() == 1], 1e-6, 1)).mean()), False

    lgb_train = lgb.Dataset(train_df[FEATURE_COLS], train_df["target"], free_raw_data=False)
    lgb_valid = lgb.Dataset(valid_df[FEATURE_COLS], valid_df["target"], reference=lgb_train, free_raw_data=False)
    models = []
    for seed in range(n_seeds):
        seed_params = {
            "verbosity": -1, **(params or {}), "objective": softmax_objective(train_codes),
            "metric": "None", "random_state": seed, "seed": seed,
        }
        models.append(lgb.train(
            seed_params, lgb_train, num_boost_round=10000, valid_sets=[lgb_valid], feval=race_metric,
            callbacks=[lgb.early_stopping(stopping_rounds=50, verbose=False)],
        ))
    return EnsembleModel(models)


def train_full_softmax(features: pd.DataFrame, params: dict | None, ensemble: EnsembleModel) -> EnsembleModel:
    """
    予測用に、softmaxのモデルを全期間で学習し直す関数（回数はearly stoppingした回数の1.1倍）
    """
    race_codes = pd.factorize(features["race_id"])[0]
    lgb_train = lgb.Dataset(features[FEATURE_COLS], features["target"], free_raw_data=False)
    models = []
    for seed, model in enumerate(ensemble.models):
        seed_params = {
            "verbosity": -1, **(params or {}), "objective": softmax_objective(race_codes),
            "metric": "None", "random_state": seed, "seed": seed,
        }
        models.append(lgb.train(seed_params, lgb_train, num_boost_round=int(model.best_iteration * 1.1)))
    return EnsembleModel(models)


class BlendModel:
    """
    通常の1着モデルとsoftmaxの1着モデルを、レース内の確率の幾何平均で混ぜるモデル
    """

    def __init__(self, plain: EnsembleModel, softmax: EnsembleModel):
        self.plain = plain
        self.softmax = softmax

    def predict_races(self, df: pd.DataFrame, feature_cols: list[str] = FEATURE_COLS) -> np.ndarray:
        race = df["race_id"]
        codes = pd.factorize(race)[0]
        X = df[feature_cols]
        plain = pd.Series(self.plain.predict(X), index=df.index)
        plain = plain / plain.groupby(race).transform("sum")
        log_softmax = np.mean(
            [np.log(np.clip(softmax_probs(m.predict(X, raw_score=True), codes), 1e-9, 1)) for m in self.softmax.models],
            axis=0,
        )
        softmax = pd.Series(np.exp(log_softmax), index=df.index)
        softmax = softmax / softmax.groupby(race).transform("sum")
        blend = np.sqrt(plain * softmax)
        return (blend / blend.groupby(race).transform("sum")).to_numpy()

    @classmethod
    def load(cls, plain_name: str, softmax_name: str, output_dir: Path = OUTPUT_DIR) -> "BlendModel":
        return cls(EnsembleModel.load(plain_name, output_dir), EnsembleModel.load(softmax_name, output_dir))


def load_params(path: Path, tune: bool, tune_fn) -> dict | None:
    """
    tune=True なら tune_fn() で調整して path に保存し、そうでなければ保存済みのパラメータを読み込む関数
    """
    if tune:
        params = tune_fn()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(params, f, indent=2)
        print(f"最適なパラメータを保存しました: {path}")
    elif path.exists():
        with open(path, "r", encoding="utf-8") as f:
            params = json.load(f)
        print(f"保存済みのパラメータを使います: {path}")
    else:
        params = None
    print(params)
    return params


def main(tune: bool = False, n_trials: int = 50):
    features = load_training_features()
    train_df, valid_df, test_df = split_train_valid_test(features)
    print(f"train: {len(train_df)}件, valid: {len(valid_df)}件, test: {len(test_df)}件")

    params = load_params(
        BEST_PARAMS_PATH, tune, lambda: tune_params(train_df, valid_df, n_trials=n_trials)
    )

    # testはevaluateでだけ使い、early stoppingにはvalidを使う
    model = train_ensemble(train_df, valid_df, params)
    model.save(MODEL_NAME)
    print(f"モデル（{N_SEEDS}本）を保存しました: {OUTPUT_DIR / MODEL_NAME}_seed*.txt")
    with open(SOFTMAX_PARAMS_PATH, encoding="utf-8") as f:
        softmax_params = json.load(f)
    softmax_model = train_softmax_ensemble(train_df, valid_df, softmax_params)
    softmax_model.save(SOFTMAX_MODEL_NAME)
    blend_model = BlendModel(model, softmax_model)

    # 買い方の条件はvalidで決め、testには決めた条件をそのまま当てはめる
    strategy = select_bet_strategy(predict_win_prob(blend_model, valid_df))
    with open(BET_STRATEGY_PATH, "w", encoding="utf-8") as f:
        json.dump(strategy, f, indent=2)
    print(f"validで選んだ買い方を保存しました: {BET_STRATEGY_PATH} {strategy}")

    evaluation_df = evaluate(blend_model, test_df, strategy=strategy)
    winners = evaluation_df[evaluation_df["target"] == 1]
    print(f"レース単位のlogloss: {-np.log(winners.groupby('race_id')['win_prob'].max().clip(lower=1e-6)).mean():.4f}")
    evaluation_path = OUTPUT_DIR / "evaluation.csv"
    evaluation_df.to_csv(evaluation_path, sep="\t", index=False)
    print(f"予測結果を保存しました: {evaluation_path}")

    importance_df = pd.DataFrame(
        {
            "feature": model.feature_name(),
            "importance": model.feature_importance(importance_type="gain"),
        }
    ).sort_values("importance", ascending=False)
    print(importance_df.head(15).to_string(index=False))

    full_model = train_full_ensemble(features, params, model)
    full_model.save(FULL_MODEL_NAME)
    print(f"全期間で学習した予測用モデルを保存しました: {OUTPUT_DIR / FULL_MODEL_NAME}_seed*.txt")
    train_full_softmax(features, softmax_params, softmax_model).save(SOFTMAX_FULL_MODEL_NAME)
    print(f"全期間で学習したsoftmaxモデルを保存しました: {OUTPUT_DIR / SOFTMAX_FULL_MODEL_NAME}_seed*.txt")

    train_top3_models(features, train_df, valid_df, test_df, model, tune, n_trials)

    return model, evaluation_df


def train_top3_models(
    features: pd.DataFrame,
    train_df: pd.DataFrame,
    valid_df: pd.DataFrame,
    test_df: pd.DataFrame,
    win_model: EnsembleModel,
    tune: bool = False,
    n_trials: int = 50,
) -> EnsembleModel:
    """
    「3着以内に入るか」を予測するモデルを学習・評価し、予測用に全期間でも学習し直す関数
    比較のため、1着モデルの予測で3着以内を当てた場合のAUCも表示する
    """
    print("\n===== 3着以内モデル =====")
    params = load_params(
        TOP3_BEST_PARAMS_PATH,
        tune,
        lambda: tune_params(train_df, valid_df, n_trials=n_trials, target_col="target_top3"),
    )

    model = train_ensemble(train_df, valid_df, params, target_col="target_top3")
    model.save(TOP3_MODEL_NAME)
    pred_top3 = model.predict(test_df[FEATURE_COLS])
    pred_win = win_model.predict(test_df[FEATURE_COLS])
    print(f"3着以内のAUC（test）: 3着以内モデル {roc_auc_score(test_df['target_top3'], pred_top3):.4f}"
          f" / 1着モデル {roc_auc_score(test_df['target_top3'], pred_win):.4f}")
    print(f"3着以内のlogloss（test）: {log_loss(test_df['target_top3'], pred_top3):.4f}")

    full_model = train_full_ensemble(features, params, model, target_col="target_top3")
    full_model.save(TOP3_FULL_MODEL_NAME)
    print(f"全期間で学習した3着以内モデルを保存しました: {OUTPUT_DIR / TOP3_FULL_MODEL_NAME}_seed*.txt")
    return model


def train_full_model(
    features: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
    params: dict | None = None,
    num_boost_round: int = 100,
    target_col: str = "target",
) -> lgb.Booster:
    """
    全期間のデータで、決まった回数だけ学習する関数（予測用モデルを作るため）
    """
    default_params = {
        "objective": "binary",
        "metric": "binary_logloss",
        "random_state": 100,
        "verbosity": -1,
    }
    if params:
        default_params.update(params)
    lgb_train = lgb.Dataset(features[feature_cols], features[target_col])
    return lgb.train(params=default_params, train_set=lgb_train, num_boost_round=num_boost_round)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tune", action="store_true", help="Optunaでハイパーパラメータを調整する")
    parser.add_argument("--n_trials", type=int, default=50, help="Optunaの試行回数")
    args = parser.parse_args()
    main(tune=args.tune, n_trials=args.n_trials)
