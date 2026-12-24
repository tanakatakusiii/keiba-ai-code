"""
予想サイトを作るスクリプト。データを集めて web/ のページに埋め込み、out/index.html を書き出す

使い方（keiba/keiba/site で実行）:
    py -3.14 build_site.py                      # 既定の日（v3_0_8 の予想がある日。終わった日は直近1か月）
    py -3.14 build_site.py --dates 20261107 20261108
    py -3.14 build_site.py --page               # web/ の画面だけ直したとき（データは前のまま。数秒）

中身は2つのフォルダに分かれている（どこに何があるかは README.md）
    parts/  データを作る Python（1つのファイルが1つの役割）
    web/    画面（css・pages・js）。順番にそのままつながれて1枚のページになる

入力（どれも読むだけ。場所は parts/paths.py）
    common/data/html/race/*.bin         レース結果ページ（着順・タイム・コーナー通過順・ペース）
    common/data/html/result_page/*.bin  db に載っていないレースの結果ページ（fetch_provisional.py で取得）
    common/data/html/shutuba/*.bin      これからのレースの出馬表（rawdf/shutuba.csv・shutuba_info.csv）
    common/data/rawdf/race_info.csv     コース・距離・馬場・日付
    common/data/rawdf/horse_json_results.csv  過去の通過順（脚質の推定に使う）
    v3_0_8/data/05predict/pred_*.csv    予想（勝率・3着内率）と、いつ・どのモデルで作ったか（meta.json）
    v3_0_8/data/03train/evaluation.csv  test期間（2026-07-01〜）の予想。学習に使っていない期間
"""
import argparse
import json
import sys

import pandas as pd

from parts import horse_stats, jockey_stats
from parts.bias import day_bias, fit_bias
from parts.calib import make_calib
from parts.course_stats import general_stats, passing_by_race
from parts.days import finished_day
from parts.margin import attach_margin_history
from parts.page import assemble
from parts.paths import EVAL_CSV, MODEL, OUT, PAST_DAYS, PLACE, PRED_DIR, RAWDF, ROOT
from parts.races import load_race_info, load_races, provisional_info, race_frame
from parts.replay import export_unity_replay
from parts.style import attach_style, load_history
from parts.upcoming import upcoming_day

PROVISIONAL = ROOT / "common" / "data" / "provisional"


def choose_dates(meta: dict, asked: list[str] | None) -> list[str]:
    """載せる日（指定がなければ、直近 PAST_DAYS 日とこれからの日）"""
    today = pd.Timestamp.now().normalize()
    return asked or sorted(d for d in meta if pd.Timestamp(d) >= today - pd.Timedelta(days=PAST_DAYS))


def fix_umaban(preds: dict, done: list[str]) -> None:
    """枠順が決まる前に作った予想は、馬番が仮の番号（出馬表の並び）になっている。
    終わった日は、結果の表（results.csv）の馬番に horse_id で付け直す（馬番でつなぐと別の馬と結び付いてしまう）"""
    res = pd.read_csv(ROOT / "common" / "data" / "rawdf" / "results.csv", sep="\t", dtype=str, usecols=["race_id", "horse_id", "馬番"])
    for d in done:
        p = preds[d]
        m = p[["race_id", "horse_id"]].merge(res, on=["race_id", "horse_id"], how="left")["馬番"]
        real = pd.to_numeric(m, errors="coerce").to_numpy()
        changed = int((~pd.isna(real) & (real != p["umaban"].to_numpy())).sum())
        if changed:
            p["umaban"] = pd.Series(real, index=p.index).fillna(p["umaban"]).astype(int)
            # 取消などで結果に無い馬が仮の番号のまま残り、本当の馬番とぶつかる場合は、その馬を外す
            p.drop(p.index[pd.isna(real) & p.duplicated(["race_id", "umaban"], keep=False)], inplace=True)
            print(f"{d}: 仮の馬番を付け直した {changed}頭")


def load_frames(ri: pd.DataFrame, ev: pd.DataFrame, preds: dict, done: list[str]):
    """解析するレース: test期間＋表示する日（バイアスは同じ日の他のレースも要る）"""
    day_keys = set(ri.loc[ri.index.isin(ev["race_id"]), "daykey"])
    for d in done:
        day_keys |= set(ri.loc[ri.index.isin(preds[d]["race_id"]), "daykey"])
    rids = sorted(ri.index[ri["daykey"].isin(day_keys)])
    print(f"races to parse: {len(rids)}")
    races = load_races(rids)
    return races, {r: race_frame(r, races[r]) for r in races}


def prepare_test(ev: pd.DataFrame, ri: pd.DataFrame, frames: dict, hist: pd.DataFrame) -> pd.DataFrame:
    """test期間の予想に、枠・脚質・その日の前のレースまでのバイアスを付ける"""
    ev = ev.merge(ri[["date"]], left_on="race_id", right_index=True, how="left")
    ev = ev[ev["race_id"].isin(frames) & ev["date"].notna()]
    gates = pd.concat([frames[r][["race_id", "umaban", "gate_ratio"]] for r in ev["race_id"].unique()])
    ev = ev.merge(gates, on=["race_id", "umaban"], how="left")
    ev = attach_style(ev, hist)
    bmap = {r: day_bias(frames, ri, r) for r in ev["race_id"].unique()}
    ev["gb"] = ev["race_id"].map(lambda r: bmap[r][0])
    ev["pb"] = ev["race_id"].map(lambda r: bmap[r][1])
    ev["gb_n"] = ev["race_id"].map(lambda r: bmap[r][2])
    return ev


def attach_jockey_ids(days: list[dict]) -> None:
    """出走表の騎手名から騎手ページへ飛べるよう、騎手の番号を付ける"""
    jid = jockey_stats.ids_by_horse(RAWDF, PROVISIONAL)
    for d in days:
        for r in d["races"]:
            for x in r["horses"]:
                x["jid"] = jid.get((r["id"], x["hid"]))


# 海外の厩舎の馬（馬の番号の5・6けた目が「19」。調教師が [外] の馬とぴったり一致する）
FOREIGN_MEMO = "海外の厩舎の馬。日本で走った例が少ないので、確率は参考程度に"


ABROAD_MEMO = "海外の重賞で好走歴あり。このタイプはAIが低く見がち"
NAR_TRACKS = {"門別", "盛岡", "水沢", "浦和", "船橋", "大井", "川崎", "金沢", "笠松", "名古屋", "園田", "姫路", "高知", "佐賀"}


def mark_abroad(data: dict) -> None:
    """
    直近2年に海外の重賞（G1〜G3）で3着以内がある馬に、注意のメモを付ける（2026-12-08）
    検証（v3_0_8/exp/nar_top.py）: 海外の G1・G2 級で好走した馬は、AIの見積もり 21.8% に対して実際 29.4%。
    特徴量にしても例が少なく学習で使われなかった（exp_abroad.py）ので、確率は変えずに印だけ付ける。
    公開版は1行目（ABROAD_MEMO）だけ。どのレースで何着かは結果のデータなので Web版だけ（2行目）
    """
    r = pd.read_csv(RAWDF / "horse_json_results.csv", sep="\t", dtype=str, encoding="utf-8-sig",
                    usecols=["horse_id", "日付", "開催", "レース名", "着順"])
    k = r["開催"].astype(str).str.strip()
    r = r[~k.str.match(r"^\d+\D+\d+$") & ~k.isin(NAR_TRACKS)].copy()
    r["d"] = pd.to_datetime(r["日付"], format="%Y/%m/%d", errors="coerce")
    r["rk"] = pd.to_numeric(r["着順"], errors="coerce")
    r = r[r["レース名"].astype(str).str.contains(r"\(G(?:I|II|III)\)") & (r["rk"] <= 3)]
    by = {h: g.sort_values("d", ascending=False) for h, g in r.groupby("horse_id")}
    for d in data.get("days", []):
        day = pd.Timestamp(d["date"])
        for race in d.get("races", []):
            for h in race.get("horses", []):
                g = by.get(str(h.get("hid") or ""))
                if g is None:
                    continue
                g = g[(g["d"] < day) & (g["d"] >= day - pd.Timedelta(days=730))]
                if g.empty or any(t == ABROAD_MEMO for _, t in h.get("memo") or []):
                    continue
                detail = "、".join(f'{x["レース名"]} {int(x["rk"])}着（{x["d"]:%Y/%m}）' for _, x in g.head(3).iterrows())
                h["memo"] = [["+", ABROAD_MEMO], ["・", f"海外での好走: {detail}"], *(h.get("memo") or [])]


def mark_foreign(data: dict) -> None:
    """馬に fx（海外の厩舎）と注意のメモを、レースに fx（その馬の頭数）を付ける"""
    for d in data.get("days", []):
        for r in d.get("races", []):
            n = 0
            for h in r.get("horses", []):
                if str(h.get("hid") or "")[4:6] == "19":
                    h["fx"] = True
                    if not any(t == FOREIGN_MEMO for _, t in h.get("memo") or []):
                        h["memo"] = [["・", FOREIGN_MEMO], *(h.get("memo") or [])]
                    n += 1
            if n:
                r["fx"] = n


def _harville_tensor(s):
    """T[i,j,k] = i が1着・j が2着・k が3着の確率（ハーヴィル法、強さ s）"""
    import numpy as np
    s = s / s.sum()
    T = s[:, None, None] * (s[None, :, None] / (1 - s[:, None, None])) * (s[None, None, :] / (1 - s[:, None, None] - s[None, :, None]))
    i = np.arange(len(s))
    T[i, i, :] = 0; T[i, :, i] = 0; T[:, i, i] = 0
    return T


def add_combos(data: dict) -> None:
    """AIの上4頭（3着内率の順）どうしのワイド6組・3連複4組の当たる確率を r["combos"] に入れる
    ハーヴィル法で出した「3着以内の確率」が AI の3着内率と同じになるよう馬の強さを合わせてから計算する。
    v3_0_8/exp/combo_calib2.py で、勝率から出す方法（補正あり）より実際とよく合うことを確かめた（2026年7〜9月・10月〜とも）
    w: [[馬番, 馬番, 確率], ...]  t: [[馬番, 馬番, 馬番, 確率], ...]。必要なオッズ（期待値1.2）は 1.2 ÷ 確率"""
    from itertools import combinations
    import numpy as np
    for d in data.get("days", []):
        for r in d.get("races", []):
            hs = [h for h in r.get("horses", []) if h.get("p3") is not None]
            if len(hs) < 5:
                r.pop("combos", None)
                continue
            p3 = np.array([h["p3"] for h in hs], dtype=float)
            s = np.clip(p3, 1e-4, None) ** 2
            for _ in range(60):  # 3着以内の確率が p3 に合うまで強さを直す
                T = _harville_tensor(s)
                m = T.sum((1, 2)) + T.sum((0, 2)) + T.sum((0, 1))
                s = s * (np.clip(p3, 1e-6, 1) / np.clip(m, 1e-6, 1)) ** 0.7
            T = _harville_tensor(s)
            S = T + T.transpose(0, 2, 1) + T.transpose(1, 0, 2) + T.transpose(1, 2, 0) + T.transpose(2, 0, 1) + T.transpose(2, 1, 0)
            top = sorted(range(len(hs)), key=lambda i: -hs[i]["p3"])[:4]
            wide = {c: float(S[c[0], c[1], :].sum()) for c in combinations(sorted(top), 2)}
            trio = {c: float(S[c]) for c in combinations(sorted(top), 3)}
            u = lambda i: hs[i]["u"]
            r["combos"] = {"w": sorted([[u(a), u(b), round(q, 4)] for (a, b), q in wide.items()], key=lambda x: -x[2]),
                           "t": sorted([[u(a), u(b), u(c), round(q, 4)] for (a, b, c), q in trio.items()], key=lambda x: -x[3])}


def add_odds(data: dict) -> None:
    """終わったレースの馬に確定した単勝オッズ（odds）を付ける。Web版のワイド・3連複の予想オッズの欄に最初から入れるため。
    正式な結果（results.csv の 単勝）と、db に載る前の仮の結果（common/data/provisional/results_*.csv）から取る。
    予想には使わない（オッズは予想に入れない方針）。公開版（public_site.py）は odds を出さない"""
    raw = ROOT / "common" / "data"
    want = {r["id"] for d in data.get("days", []) if not d.get("upcoming") for r in d.get("races", [])}
    if not want:
        return
    parts = [pd.read_csv(raw / "rawdf" / "results.csv", sep="\t", dtype=str, usecols=["race_id", "horse_id", "単勝"])]
    parts += [pd.read_csv(f, sep="\t", dtype=str, usecols=["race_id", "horse_id", "単勝"]) for f in sorted((raw / "provisional").glob("results_*.csv"))]
    o = pd.concat(parts)
    o = o[o["race_id"].isin(want)].drop_duplicates(["race_id", "horse_id"], keep="first")
    odds = {(r.race_id, r.horse_id): float(r.単勝) for r in o.itertuples() if pd.notna(pd.to_numeric(r.単勝, errors="coerce"))}
    for d in data.get("days", []):
        for r in d.get("races", []):
            for h in r.get("horses", []):
                v = odds.get((r["id"], str(h.get("hid") or "")))
                if v:
                    h["odds"] = v
                else:
                    h.pop("odds", None)


def write_site(data: dict) -> None:
    OUT.mkdir(exist_ok=True)
    mark_abroad(data)
    mark_foreign(data)
    add_combos(data)
    add_odds(data)
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=lambda o: None if o is None else str(o))
    (OUT / "data.json").write_text(js, encoding="utf-8")
    write_page(js)


def write_page(js: str) -> None:
    (OUT / "index.html").write_text(assemble().replace("/*__DATA__*/null", js), encoding="utf-8")
    print(f"wrote {OUT / 'index.html'}  data {len(js) / 1024:.0f} KB")


def main():
    for stream in (sys.stdout, sys.stderr):  # ターミナルで日本語が文字化けしないように
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dates", nargs="*", default=None)
    ap.add_argument("--page", action="store_true", help="画面だけ作り直す（out/data.json をそのまま使う）")
    args = ap.parse_args()
    if args.page:
        data = json.loads((OUT / "data.json").read_text(encoding="utf-8"))
        mark_abroad(data)
        mark_foreign(data)  # 印の付け方を変えたときも、画面だけの作り直しで反映できるように
        add_combos(data)
        add_odds(data)
        js = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        (OUT / "data.json").write_text(js, encoding="utf-8")
        write_page(js)
        return

    # ---- 読み込み
    meta = json.loads((PRED_DIR / "meta.json").read_text(encoding="utf-8"))
    dates = choose_dates(meta, args.dates)
    ri = load_race_info()
    ri = pd.concat([ri, provisional_info(set(ri["race_id"]))], ignore_index=True).set_index("race_id")
    ev = pd.read_csv(EVAL_CSV, sep="\t", dtype={"race_id": str, "horse_id": str})
    preds = {d: pd.read_csv(PRED_DIR / f"pred_{d}.csv", sep="\t", dtype={"race_id": str, "horse_id": str}) for d in dates}
    done = [d for d in dates if preds[d]["race_id"].isin(ri.index).any()]
    ahead = [d for d in dates if d not in done]
    fix_umaban(preds, done)
    races, frames = load_frames(ri, ev, preds, done)
    hist = load_history()

    # ---- test期間でバイアスの効き具合を決めて確かめる
    ev = prepare_test(ev, ri, frames, hist)
    bias_fit = fit_bias(ev)

    # ---- 表示する日
    days = [finished_day(d, preds[d], meta[d], ri, races, frames, hist, bias_fit) for d in done]
    shown = [upcoming_day(d, preds[d], meta[d], hist) for d in ahead]
    # 「公開してからの答え合わせ」は、レースの前に作った予想だけ（レース後に作った事後の予想は入れない）
    before = [d for d in done if str(meta.get(d, {}).get("made", ""))[:10].replace("-", "") < d]
    calib = make_calib(ev, ri, preds, before, frames)
    export_unity_replay(days)
    days += [d for d in shown if d["races"]]
    attach_margin_history(days)
    attach_jockey_ids(days)

    # ---- 書き出し
    videos = sorted(p.stem for p in (OUT / "videos").glob("*.mp4")) if (OUT / "videos").exists() else []
    write_site({
        "generated": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"), "model": MODEL,
        "bias_fit": bias_fit, "days": days, "calib": calib, "stats": general_stats(ri, ev),
        "horses": horse_stats.build(RAWDF, ROOT, PROVISIONAL, days),
        "jockeys": jockey_stats.build(RAWDF, ri, passing_by_race(ri), ev, PLACE), "videos": videos,
    })


if __name__ == "__main__":
    main()
