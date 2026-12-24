# 予想サイトのコード

`py -3.14 build_site.py` で `out/index.html`（1枚のページ）ができます。**`web/` の画面だけ直したときは `py -3.14 build_site.py --page`（数秒。データは前のまま）** で足ります。`parts/` を直したときや予想を作り直したときは、`--page` なしで作り直してください（2〜3分）。保存しただけでは反映されません。

**`out/` の中は自動で作られるので、直接直さないでください。**

## 直したいとき、どこを見るか

| 直したいもの | 画面 | データ |
|---|---|---|
| メニュー・全体の枠 | `web/index.html` | |
| 色・文字・横幅 | `web/css/1_base.css` | |
| 開催日・場所・レースの選択 | `web/css/2_picker.css`、`web/js/02_select.js` | |
| レース（出走表・印・メモ） | `web/pages/1_race.html`、`web/js/03_race.js`、`web/css/3_race.css` | `parts/days.py`（終わった日）、`parts/upcoming.py`（今週） |
| 着差の推移 | `web/js/04_margin.js` | `parts/margin.py` |
| 展開の再現 | `web/js/05_replay.js` | `parts/replay.py` |
| 馬場の傾向・コースのグラフ | `web/js/06_race_extra.js` | `parts/bias.py`、`parts/course_stats.py` |
| 負けて強かった馬 | `web/pages/2_losers.html`、`web/js/06_race_extra.js` | `parts/losers.py` |
| 確率の精度 | `web/pages/3_calib.html`、`web/js/07_calib.js` | `parts/calib.py` |
| 馬の分析 | `web/pages/4_horses.html`、`web/js/10_horses.js` | `parts/horse_stats.py` |
| 騎手 | `web/pages/5_jockeys.html`、`web/js/09_jockeys.js` | `parts/jockey_stats.py` |
| 全体のデータ | `web/pages/6_stats.html`、`web/js/08_stats.js` | `parts/course_stats.py` |
| スマホ版（幅640px以下） | `web/css/6_phone.css`、`web/js/13_phone.js` | |
| 印の付け方 | `web/js/01_common.js` の `marks` | |
| 馬のメモの文 | | `v3_0_8/src/horse_memo.py` |
| 読むファイルの場所・載せる日数 | | `parts/paths.py` |
| 結果ページの読み取り・脚質 | | `parts/races.py`、`parts/style.py` |

## 決まりごと

- `web/` の css・pages・js は、**ファイル名の番号順にそのままつながれます**（`parts/page.py`）。番号を変えると順番が変わります。
- JavaScript は全部で1つのスクリプトです。前の番号のファイルで決めた名前を、後ろのファイルで使えます。
- データは `01_common.js` の `DATA` に入ります。出走表の1頭の項目の意味は `parts/days.py` の `horse_record` にあります。

`old/` は v3_0_7 のころのコードの控えです。`make_videos.py` は G1 の動画を作るスクリプトです。
