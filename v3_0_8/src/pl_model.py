r"""
3着以内を当てるモデル（Plackett-Luce）と、1着のモデルを学習するスクリプト（v3_0_8/src で実行）

    py -3.14 pl_model.py --version v308b   v308b という名前で学習して評価し、予測用に全期間でも学習する
    py -3.14 pl_model.py --use v308b       予想に使うモデルを v308b に切り替える
    py -3.14 pl_model.py --check    特徴量が検証スクリプト（exp）と一致するかだけを確かめる

3着内率: Plackett-Luce（1〜3着を 1:1:1）。1レースの合計は3になる
勝率:    v3_0_7 と同じ形（二値分類と softmax を幾何平均）を、v3_0_8 の特徴量で学習したもの
モデルは2種類
    eval: 2025年までで学習（2026年1〜6月で止める）。2026年7月以降のレースは学習に入っていない
    full: 全期間で学習。これからのレースの予想に使う
"""
import argparse
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import foreign_fill
import odds_features
import train as T
import track_features
from pl_features import EXTRA_COLS, GATE_COLS, HISTORY_COLS, add_extra

MODEL_DIR = Path("..", "data", "03train")
CURRENT_PATH = MODEL_DIR / "current.json"  # 予想に使うモデルの名前
CURRENT = json.loads(CURRENT_PATH.read_text(encoding="utf-8")) if CURRENT_PATH.is_file() else {"version": "v308"}
VERSION = CURRENT["version"]
ODDS_VERSION = CURRENT.get("odds_version")  # オッズがあるレースに使うモデル（なければ使わない）
EVAL_PATH = MODEL_DIR / "evaluation.csv"
N_SEEDS = 5
KINDS = ["pl", "softmax", "plain"]
GAP = "gap"  # 市場との差の勝率モデル（v308i から。オッズのモデルだけ）。市場の勝つ確率を出発点に、どれだけずらすかを学ぶ
GAP_PARAMS = {"learning_rate": 0.02, "num_leaves": 15, "min_data_in_leaf": 300, "feature_fraction": 0.5,
              "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 10.0}
ROUND_SCALE = 1.1


def feature_columns(odds: bool = False) -> list[str]:
    cols = list(T.FEATURE_COLS) + EXTRA_COLS + track_features.TRACK_COLS
    return cols + odds_features.ODDS_COLS if odds else cols


def columns_path(version: str) -> Path:
    return MODEL_DIR / ("pl_columns.json" if version == "v308" else f"pl_columns_{version}.json")


def add_track(df: pd.DataFrame) -> pd.DataFrame:
    out = df.merge(track_features.build(df), on=["race_id", "horse_id"], how="left")
    assert len(out) == len(df)
    return out


def plackett_luce(ranks: np.ndarray, codes: np.ndarray):
    """
    1着を全頭から、2着を残りから、3着をさらに残りから選ぶ尤度の勾配（どの段も同じ重み）
    """
    def objective(score, dataset):
        grad, hess = np.zeros(len(score)), np.zeros(len(score))
        for stage in (1, 2, 3):
            chosen = ranks == stage
            has = np.bincount(codes[chosen], minlength=codes.max() + 1) > 0
            use = (ranks >= stage) & has[codes]
            p = np.zeros(len(score))
            p[use] = T.softmax_probs(score[use], pd.factorize(codes[use])[0])
            grad += p
            grad[chosen] -= 1
            hess += p * (1 - p)
        return grad, np.maximum(hess, 1e-6)
    return objective


def pl_loss(score: np.ndarray, ranks: np.ndarray, codes: np.ndarray) -> float:
    total = 0.0
    for stage in (1, 2, 3):
        chosen = ranks == stage
        has = np.bincount(codes[chosen], minlength=codes.max() + 1) > 0
        use = (ranks >= stage) & has[codes]
        p = T.softmax_probs(score[use], pd.factorize(codes[use])[0])
        total -= np.log(np.clip(p[chosen[use]], 1e-9, 1)).sum()
    return total / (codes.max() + 1)


def top3_prob(score: np.ndarray, codes: np.ndarray) -> np.ndarray:
    """
    Plackett-Luce で、1着・2着・3着のどれかに入る確率（レース内の合計は3）
    """
    out = np.zeros(len(score))
    order = np.argsort(codes, kind="stable")
    for idx in np.split(order, np.flatnonzero(np.diff(codes[order])) + 1):
        if len(idx) <= 3:
            out[idx] = 1.0
            continue
        w = np.exp(score[idx] - score[idx].max())
        total_w = w.sum()
        p1 = w / total_w
        rest1 = total_w - w
        p2 = w * ((p1 / rest1).sum() - p1 / rest1)
        pair = p1[:, None] * w[None, :] / rest1[:, None]
        np.fill_diagonal(pair, 0.0)
        ratio = pair / np.maximum(total_w - w[:, None] - w[None, :], 1e-12)
        p3 = w * (ratio.sum() - ratio.sum(axis=1) - ratio.sum(axis=0))
        out[idx] = np.clip(p1 + p2 + p3, 0, 1)
    return out


def params_of(kind: str) -> dict:
    # 3着以内（pl）は exp/exp_tune.py で調整した設定があればそれを使う
    tuned = MODEL_DIR / "best_params_pl.json"
    path = T.BEST_PARAMS_PATH if kind == "plain" else tuned if kind == "pl" and tuned.is_file() else T.SOFTMAX_PARAMS_PATH
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fit(kind: str, train: pd.DataFrame, cols: list[str], seed: int, valid: pd.DataFrame | None = None, rounds: int | None = None) -> lgb.Booster:
    """
    valid を渡すと、その期間の成績で止める。渡さなければ rounds 回学習する
    """
    def ranks_codes(df):
        return pd.to_numeric(df["rank"], errors="coerce").fillna(99).to_numpy(), pd.factorize(df["race_id"])[0]

    if kind == GAP:
        return fit_gap(train, cols, seed, valid, rounds)
    params = {"verbosity": -1, **params_of(kind), "random_state": seed, "seed": seed}
    data = lgb.Dataset(train[cols], train["target"], free_raw_data=False)
    ranks, codes = ranks_codes(train)
    feval = None
    if kind == "plain":
        params.update(objective="binary", metric="binary_logloss")
    else:
        params.update(objective=plackett_luce(ranks, codes) if kind == "pl" else T.softmax_objective(codes), metric="None")
    if valid is None:
        return lgb.train(params, data, num_boost_round=rounds)
    v_ranks, v_codes = ranks_codes(valid)
    if kind == "pl":
        def feval(score, dataset):
            return "pl", pl_loss(score, v_ranks, v_codes), False
    elif kind == "softmax":
        def feval(score, dataset):
            p = T.softmax_probs(score, v_codes)
            return "race_ll", float(-np.log(np.clip(p[v_ranks == 1], 1e-6, 1)).mean()), False
    return lgb.train(params, data, num_boost_round=10000, feval=feval,
                     valid_sets=[lgb.Dataset(valid[cols], valid["target"], reference=data, free_raw_data=False)],
                     callbacks=[lgb.early_stopping(50, verbose=False)])


def fit_gap(train: pd.DataFrame, cols: list[str], seed: int, valid: pd.DataFrame | None, rounds: int | None) -> lgb.Booster:
    """市場の勝つ確率の log（odds_logp）を init_score にした softmax。オッズがそろったレースだけで学習する（exp/exp_market_gap.py）"""
    train = train[odds_features.has_odds(train)].reset_index(drop=True)
    codes, y = pd.factorize(train["race_id"])[0], train["target"].to_numpy()

    def obj(score, dataset):
        p = T.softmax_probs(score, codes)
        return p - y, np.maximum(p * (1 - p), 1e-6)
    params = {"verbosity": -1, **GAP_PARAMS, "objective": obj, "metric": "None", "random_state": seed, "seed": seed}
    data = lgb.Dataset(train[cols], y, init_score=train["odds_logp"].to_numpy(), free_raw_data=False)
    if valid is None:
        return lgb.train(params, data, num_boost_round=rounds)
    valid = valid[odds_features.has_odds(valid)].reset_index(drop=True)
    vcodes, vy = pd.factorize(valid["race_id"])[0], valid["target"].to_numpy()

    def feval(score, dataset):
        return "win", float(-np.log(np.clip(T.softmax_probs(score, vcodes)[vy == 1], 1e-12, 1)).mean()), False
    return lgb.train(params, data, num_boost_round=5000, feval=feval,
                     valid_sets=[lgb.Dataset(valid[cols], vy, init_score=valid["odds_logp"].to_numpy(), reference=data, free_raw_data=False)],
                     callbacks=[lgb.early_stopping(100, verbose=False)])


def kinds_of(version: str) -> list[str]:
    return KINDS + ([GAP] if path_of("eval", GAP, 0, version).is_file() else [])


def path_of(which: str, kind: str, seed: int, version: str) -> Path:
    return MODEL_DIR / f"{version}_{which}_{kind}_seed{seed}.txt"


def load_models(which: str, version: str = VERSION) -> dict[str, list[lgb.Booster]]:
    return {k: [lgb.Booster(model_file=str(path_of(which, k, s, version))) for s in range(N_SEEDS)] for k in kinds_of(version)}


def predict(models: dict[str, list[lgb.Booster]], df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """
    top3_prob（3着内率）、win_prob（勝率）、win_pl（参考: Plackett-Luce の勝率）を返す。df の行の順番のまま
    """
    codes = pd.factorize(df["race_id"])[0]
    x = df[cols]
    scores = [m.predict(x, raw_score=True) for m in models["pl"]]
    norm = lambda p: p / np.bincount(codes, p)[codes]
    top3 = np.mean([top3_prob(s, codes) for s in scores], axis=0)
    win_pl = norm(np.mean([T.softmax_probs(s, codes) for s in scores], axis=0))
    soft = norm(np.exp(np.mean([np.log(np.clip(T.softmax_probs(m.predict(x, raw_score=True), codes), 1e-9, 1)) for m in models["softmax"]], axis=0)))
    plain = norm(np.mean([m.predict(x) for m in models["plain"]], axis=0))
    win = norm(np.sqrt(soft * plain))
    if GAP in models:  # 市場との差のモデルがあれば、勝率はそちら
        raw = np.mean([m.predict(x, raw_score=True) for m in models[GAP]], axis=0) + df["odds_logp"].to_numpy()
        win = T.softmax_probs(raw, codes)
    return pd.DataFrame({"win_prob": win, "top3_prob": top3, "win_pl": win_pl}, index=df.index)


def load_data(fill_foreign: bool = True) -> pd.DataFrame:
    data = odds_features.add_odds(add_track(add_extra(T.load_training_features())))
    return foreign_fill.fill(data) if fill_foreign else data


def add_for_prediction(pred: pd.DataFrame) -> pd.DataFrame:
    """
    予測するレースの特徴量に、v3_0_8 の特徴量を加える（学習時と同じカテゴリの型にそろえる）
    枠順の確定前は、枠の列を欠損にする
    """
    history = pd.read_csv(T.INPUT_DIR / "features.csv", sep="\t", usecols=HISTORY_COLS, dtype={"race_id": str, "horse_id": str})
    out = add_extra(pred, history)
    out.loc[out["umaban"].isna(), [GATE_COLS[-1]]] = np.nan
    out = odds_features.add_odds(add_track(out))
    if foreign_fill.is_foreign(out).any():  # 外国馬がいるときだけ、似た日本馬を過去の表から探す
        out = foreign_fill.fill(out, load_data(fill_foreign=False))
    return out


def report(name: str, d: pd.DataFrame) -> None:
    p = np.clip(d["top3_prob"], 1e-6, 1 - 1e-6)
    ll = -(d["y"] * np.log(p) + (1 - d["y"]) * np.log(1 - p)).groupby(d["race_id"]).mean().mean()
    win = d[d["rank"] == 1]
    lw = {c: round(float(-np.log(win.groupby("race_id")[c].max().clip(lower=1e-6)).mean()), 4) for c in ["win_prob", "win_pl"]}
    t3 = d.loc[d.groupby("race_id")["top3_prob"].idxmax(), "y"].mean()
    tw = d.loc[d.groupby("race_id")["win_prob"].idxmax()]
    print(f"{name}: {d['race_id'].nunique()}R 3着内の誤差 {ll:.4f} AUC {roc_auc_score(d['y'], d['top3_prob']):.4f} 3着内率1位の3着内率 {t3:.4f}"
          f" / 1着の誤差 {lw} 勝率1位の勝率 {(tw['rank'] == 1).mean():.4f}", flush=True)


def check() -> None:
    """
    exp の検証スクリプトが作った特徴量と、値が一致するか
    """
    base = Path("..", "data")
    old = pd.read_csv(base / "exp2_cls" / "new_features.csv", sep="\t", dtype={"race_id": str, "horse_id": str}).merge(
        pd.read_csv(base / "top3_v3_0_8_cls" / "form_features.csv", sep="\t", dtype={"race_id": str, "horse_id": str}), on=["race_id", "horse_id"])
    data = load_data()
    m = data[["race_id", "horse_id", *EXTRA_COLS]].merge(old, on=["race_id", "horse_id"], suffixes=("", "_old"))
    bad = {}
    for c in EXTRA_COLS:
        if f"{c}_old" in m:
            same = np.isclose(m[c].astype(float), m[f"{c}_old"].astype(float), atol=1e-6, equal_nan=True)
            if not same.all():
                bad[c] = int((~same).sum())
    print("全期間:", len(m), "行", "一致しない列", bad, flush=True)
    # 予測のときの作り方（過去の表を別に渡す）でも同じになるか
    day = data[data["date"] == data["date"].max()]
    pred = add_for_prediction(T.load_training_features().query("date == @data['date'].max()").drop(columns=["rank"]))
    k = day[["race_id", "horse_id", *EXTRA_COLS]].merge(pred[["race_id", "horse_id", *EXTRA_COLS]], on=["race_id", "horse_id"], suffixes=("", "_p"))
    bad = {c: int((~np.isclose(k[c].astype(float), k[f"{c}_p"].astype(float), atol=1e-6, equal_nan=True)).sum()) for c in EXTRA_COLS}
    trk = pd.read_csv(base / "top3_v3_0_8_cls" / "track_features.csv", sep="\t", dtype={"race_id": str, "horse_id": str})
    tm = data[["race_id", "horse_id", *track_features.TRACK_COLS]].merge(trk, on=["race_id", "horse_id"], suffixes=("", "_old"))
    tb = {c: int((~np.isclose(tm[c].astype(float), tm[f"{c}_old"].astype(float), atol=1e-6, equal_nan=True)).sum()) for c in track_features.TRACK_COLS}
    tp = day[["race_id", "horse_id", *track_features.TRACK_COLS]].merge(pred[["race_id", "horse_id", *track_features.TRACK_COLS]], on=["race_id", "horse_id"], suffixes=("", "_p"))
    tq = {c: int((~np.isclose(tp[c].astype(float), tp[f"{c}_p"].astype(float), atol=1e-6, equal_nan=True)).sum()) for c in track_features.TRACK_COLS}
    print("馬場の指数:", len(tm), "行", "一致しない列", {c: n for c, n in tb.items() if n}, "予測の作り方", {c: n for c, n in tq.items() if n}, flush=True)
    print("予測の作り方:", len(k), "行", "一致しない列", {c: n for c, n in bad.items() if n}, flush=True)


def main(version: str, reuse: str | None = None, odds: bool = False, gap: bool = False) -> None:
    """
    reuse を渡すと、勝率用のモデル（softmax・plain）はその名前のものを写し、3着以内のモデルだけ学習する
    odds=True ならオッズの列も使う（オッズがあるレース用のモデル）
    gap=True なら reuse のモデルを全部写し、市場との差のモデル（gap）だけ学習する（odds も必要）
    """
    assert not gap or odds, "--gap は --odds と一緒に使う（--reuse なしなら全部学習する）"
    assert version not in (VERSION, ODDS_VERSION), "使用中のモデルは上書きしない。別の名前で学習する"
    cols = feature_columns(odds)
    data = load_data()
    columns_path(version).write_text(json.dumps(cols, indent=1), encoding="utf-8")
    train, valid, test = T.split_train_valid_test(data)
    print(f"{len(cols)}列 train {len(train)} valid {len(valid)} test {len(test)}（{data['date'].max()}まで）", flush=True)
    for kind in KINDS + ([GAP] if gap else []):
        if reuse and (kind != "pl" or gap) and kind != GAP:
            for which in ("eval", "full"):
                for seed in range(N_SEEDS):
                    path_of(which, kind, seed, version).write_bytes(path_of(which, kind, seed, reuse).read_bytes())
            continue
        rounds = []
        for seed in range(N_SEEDS):
            m = fit(kind, train, cols, seed, valid=valid)
            m.save_model(str(path_of("eval", kind, seed, version)))
            rounds.append(m.best_iteration)
        print(kind, "eval の回数", rounds, flush=True)
        for seed in range(N_SEEDS):
            fit(kind, data, cols, seed, rounds=int(rounds[seed] * ROUND_SCALE)).save_model(str(path_of("full", kind, seed, version)))
        print(kind, "full 完了", flush=True)
    d = pd.concat([test[["race_id", "horse_id", "date", "umaban", "target", "rank", "tansho_odds", "popularity"]],
                   predict(load_models("eval", version), test, cols)], axis=1)
    d["pred"] = d["win_prob"]
    d["pred_rank"] = d.groupby("race_id")["win_prob"].rank(ascending=False, method="first").astype(int)
    d["top3_rank"] = d.groupby("race_id")["top3_prob"].rank(ascending=False, method="first").astype(int)
    d.drop(columns="date").to_csv(MODEL_DIR / f"evaluation_{version}.csv", sep="\t", index=False)
    d["y"] = (d["rank"] <= 3).astype(int)
    report("2026年7月〜11月8日", d[d["date"] <= "2026-11-08"])
    report("11月14・15日", d[d["date"] > "2026-11-08"])
    print("完了", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--version")
    ap.add_argument("--reuse", help="勝率用のモデルを写す元の名前")
    ap.add_argument("--use")
    ap.add_argument("--odds", action="store_true", help="--version と: オッズの列も使って学習する / --use と: オッズがあるレース用に切り替える")
    ap.add_argument("--gap", action="store_true", help="--version --odds --reuse と: 市場との差の勝率モデルだけ学習する")
    ap.add_argument("--no-odds", action="store_true", help="オッズのモデルを使うのをやめる")
    a = ap.parse_args()
    if a.check:
        check()
    elif a.version:
        main(a.version, a.reuse, a.odds, a.gap)
    elif a.no_odds:
        CURRENT_PATH.write_text(json.dumps({"version": VERSION}), encoding="utf-8")
        print("予想に使うモデル:", VERSION, "（オッズのモデルは使わない）")
    elif a.use:
        n = sum(path_of(w, k, s, a.use).is_file() for w in ("eval", "full") for k in KINDS for s in range(N_SEEDS))
        assert n == 2 * len(KINDS) * N_SEEDS, f"モデルがそろっていない（{n}本）"
        cur = dict(CURRENT)
        if a.odds:
            cur["odds_version"] = a.use
        else:
            EVAL_PATH.write_bytes((MODEL_DIR / f"evaluation_{a.use}.csv").read_bytes())
            cur["version"] = a.use
        CURRENT_PATH.write_text(json.dumps(cur), encoding="utf-8")
        print("予想に使うモデル:", cur)
