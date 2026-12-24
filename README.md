# 競馬AI（v3_0_8）

今使っているコードだけを保存したリポジトリです。

| フォルダ | 中身 |
|---|---|
| `v3_0_8/src/` | 前処理・特徴量・学習・予想 |
| `v3_0_8/exp/rebuild.py` | 前処理と特徴量の作り直し |
| `v3_0_8/data/03train/*.json` | 本番の設定（使うモデル、パラメータ、使う列、補正の係数） |
| `common/data/mapping/` | 競馬場・クラスなどの対応表 |
| `site/` | 予想サイト（詳しくは `site/README.md`） |

## 入れていないもの

- データ取得のコード（`common/src/`）
- 取得したデータ、特徴量、学習済みモデル、予想の結果
- 検証用のスクリプト、v3_0_7、Unity

`v3_0_8/src/predict.py` は `common/src/` の `scraping.py`・`creat_rawdf.py`・`fetch_oikiri.py` を読み込みます。
そのため、このリポジトリだけでは予想は動きません。動かすには `common/src/` とデータを元の場所に置いてください。

## 使い方（Python 3.14）

```powershell
# v3_0_8/src で
py -3.14 ..\exp\rebuild.py                     # 特徴量の作り直し
py -3.14 predict_top3.py 20261226 20261227 --refresh   # これからのレースの予想

# site で
.\publish.ps1 -Build                           # サイトを作り直して公開
```
