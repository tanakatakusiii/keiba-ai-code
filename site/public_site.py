"""
誰でも見られる公開用のページ（GitHub Pages）を作る。out/data.json から、公開してよいものだけを取り出す
見た目は Web版（非公開）に合わせる: 左のメニュー（スマホでは下）でタブを切り替える

タブ（ページ）:
    レース予想      d/YYYYMMDD.html  開催日 → 場所 → レースを選ぶと、そのレースだけ出る
    負けて強かった馬 l/YYYYMMDD.html  数字を外した理由だけ。今週出走する馬には次走を付ける
    騎手            jockeys.html     今週の騎乗と AI の評価（自分の予想から作る。成績は出さない）
    確率の精度      calib.html       自分の予想の答え合わせ（予想した確率と実際の割合）
    コラム          c/index.html     columns/*.md から作る（先頭に title・date・description・draft）
    このサイトについて ホームの下（#about）  content/about.md（自己紹介）と content/data.md（データの出どころ）
  draft: true の文章は公開しない。手元で確かめるときは --drafts を付ける

取得したデータそのものは載せない。載せるのは次だけ:
    レースの基本情報（日付・場所・レース名・距離・発走時刻）と出走馬（枠・馬番・馬名・騎手）
    AIの予想（3着内率・勝率・印）と、自分で計算した確率の精度の集計
    馬のメモのうち、AIの判断と出走表で分かる程度の事実だけ（MEMO_OK に当てはまるもの）
    負けたけど内容がよかった馬（馬名・レースと、数字を外した理由だけ。LOSER_OK で言い換え）
載せないもの: 着順・タイム・着差・通過順・ペース・馬や騎手の成績・展開・馬場の傾向
    メモの「追い切りの評価」、「勝ち馬から0.2秒差」などの着差、「この競馬場で3着内率○%」などの成績

使い方（keiba/keiba/site で実行。先に build_site.py で out/data.json を作っておく）:
    py -3.14 public_site.py --base https://ユーザー名.github.io/keiba-ai/
アップロードまでするときは publish.ps1
"""
import argparse
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

SITE = Path(__file__).resolve().parent
OUT = SITE / "out"
PUB = SITE / "public"
WD = "月火水木金土日"
PLACE_ORDER = ["札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"]
MARKS = ["◎", "○", "▲", "△"]
e = html.escape

# 公開してよいメモ（許可リスト）。ここに無い種類のメモは出さない（新しい種類が増えても勝手に公開されない）
MEMO_OK = [re.compile("^" + x + "$") for x in [
    r"馬場の速さを引いたタイム指数（近\d+走の最高）が\d+位", r"馬場の速さを引いたタイム指数が\d+位と低い",  # 自分で計算した指数の順位
    r"前走で着順が大きく(上向き|落ちた)", r"このクラスで着順が上がってきている（\d+走）",
    r"この回り（右・左）は(得意|苦手)な傾向", r"好走してきた距離より\d+m(長い|短い)",
    r"前走より勝率の(高い|低い)騎手に替わる", r"直近\d+年の\d+着内率が\d+%以上の騎手で、馬の実績もメンバー上位",
    r"逃げるのはこの馬だけの見込み",
    r"\d+日ぶりの休み明け", r"連闘", r"初出走", r"昇級初戦", r"前走より(上|下)のクラス",  # 出走表で分かる程度の事実
    r"前走から\d+m(短縮|延長)", r"この競馬場は初めて", r"前走は僅差で勝ち",
    r"海外の厩舎の馬。日本で走った例が少ないので、確率は参考程度に",  # build_site.py の mark_foreign が付ける
    r"海外の重賞で好走歴あり。このタイプはAIが低く見がち"]]  # build_site.py の mark_abroad が付ける（何着かの2行目は出さない）

# 負けたけど内容がよかった馬の理由: 数字（通過順・ラップ・馬番）を外した言い方に変える。ここに無い理由は出さない
LOSER_OK = [(re.compile(a), b) for a, b in [
    (r"^前有利の馬場で後方から$", "前有利の馬場で後方から"),
    (r"^最後のコーナー\d+番手から\d+頭抜いた$", "最後のコーナーから大きく追い上げた"),
    (r"^前半が遅い流れ（.*）を後方から$", "前半が遅い流れを後方から"),
    (r"^前半が速い流れ（.*）を前で受けた$", "前半が速い流れを前で受けた"),
    (r"^外有利の馬場で内枠（\d+番）$", "外有利の馬場で内枠"),
    (r"^内有利の馬場で外枠（\d+番）$", "内有利の馬場で外枠"),
    (r"^最後のコーナーで外を回った（.*）$", "最後のコーナーで外を回った")]]

TABS = [("home", "ホーム", "ホーム"), ("race", "レース予想", "レース"), ("losers", "負けて強かった馬", "負けて強い"), ("jockeys", "騎手", "騎手"), ("calib", "確率の精度", "精度"), ("column", "コラム", "コラム")]


# ---------------------------------------------------------------- 小さな部品
def jdate(d: str, year=True) -> str:
    t = date(int(d[:4]), int(d[4:6]), int(d[6:]))
    return f"{f'{t.year}年' if year else ''}{t.month}月{t.day}日（{WD[t.weekday()]}）"


def sdate(d: str) -> str:
    return f"{int(d[4:6])}/{int(d[6:])}"


def pct(x, nd=1) -> str:
    return "—" if x is None else f"{x * 100:.{nd}f}%"


def surf(s) -> str:
    return {"芝": "芝", "ダ": "ダート"}.get(s, "") if isinstance(s, str) else ""


def place_key(r: dict):
    return (PLACE_ORDER.index(r["place"]) if r["place"] in PLACE_ORDER else 99, r["r"])


def runners(r: dict) -> list[dict]:
    return [h for h in r["horses"] if h.get("p3") is not None or h.get("p") is not None]


def marks_of(r: dict) -> dict:
    order = sorted(runners(r), key=lambda h: -(h.get("p3") or 0))
    return {h["u"]: MARKS[i] for i, h in enumerate(order[:4])}


def loser_reasons(h: dict) -> list[str]:
    out = []
    for t in h.get("reasons") or []:
        for pat, say in LOSER_OK:
            if pat.match(t) and say not in out:
                out.append(say)
                break
    return out


def memo_html(h: dict, extra: str = "") -> str:
    ms = [(k, t) for k, t in (h.get("memo") or []) if any(p.match(t) for p in MEMO_OK)]
    if not ms and not extra:
        return ""
    cls = {"+": "pl", "-": "mi"}
    return '<ul class="memo">' + extra + "".join(f'<li class="{cls.get(k, "nt")}">{e(t)}</li>' for k, t in ms) + "</ul>"


# ---------------------------------------------------------------- 見た目（Web版に合わせる）
CSS = """
:root{--bg:#f3f5f1;--surface:#fff;--sunk:#e9ede6;--ink:#16201a;--muted:#5a6a60;--line:#d6ddd4;--accent:#1c6b44;--turf:#1c6b44;--dirt:#9c5d22;--s1:#2a78d6;--s2:#eb6834;
  --f-display:"Dela Gothic One","Zen Kaku Gothic New","Hiragino Sans",sans-serif;--f-body:"Zen Kaku Gothic New","Hiragino Sans","Yu Gothic","Meiryo",sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#0f1411;--surface:#171e1a;--sunk:#1e2722;--ink:#e4eae5;--muted:#98a69d;--line:#2b3630;--accent:#62c08f;--turf:#62c08f;--dirt:#d99a5e;--s1:#3987e5;--s2:#d95926;color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.7 var(--f-body)}
a{color:inherit}
.wrap{max-width:1500px;margin:0 auto;padding:0 16px}
header{position:sticky;top:0;z-index:5;background:var(--surface);border-bottom:1px solid var(--line)}
header .wrap{display:flex;align-items:baseline;gap:4px 14px;padding-block:10px;flex-wrap:wrap}
.brand{font:20px/1.2 var(--f-display);margin:0;letter-spacing:.02em}.brand a{text-decoration:none}
.sub{color:var(--muted);font-size:12px}
.layout{display:grid;grid-template-columns:minmax(0,1fr)}
nav{display:flex;gap:4px;overflow-x:auto;padding-block:8px}
nav a{white-space:nowrap;text-decoration:none;color:var(--muted);padding:6px 12px;border-radius:999px;font-weight:500}
nav a[aria-current="page"]{background:var(--ink);color:var(--bg)}
@media (min-width:1100px){
  .layout{grid-template-columns:168px minmax(0,1fr);gap:28px}
  nav{flex-direction:column;overflow:visible;position:sticky;top:56px;align-self:start;padding-block:20px}
  nav a{border-radius:8px;padding:9px 14px}
}
main{padding-block:16px 40px;min-width:0}
h1{font:22px/1.4 var(--f-display);margin:6px 0 6px}h2{font-size:19px;margin:26px 0 10px}
.lead{color:var(--muted);font-size:14px;margin:0 0 14px}
.note{background:var(--sunk);border-radius:8px;padding:12px 14px;font-size:13px;color:var(--muted)}
.sec{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:0 0 14px}
.sec h2{margin:0 0 8px;font-size:17px}
.picker{display:grid;gap:10px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:0 0 16px}
.pk-row{display:flex;gap:10px;align-items:flex-start}
.pk-lab{flex:none;width:52px;font-size:12px;color:var(--muted);padding-top:6px}
.pk-opts{display:flex;flex-wrap:wrap;gap:6px;min-width:0}
.pk-opts>*{font:inherit;font-size:14px;cursor:pointer;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:999px;padding:4px 14px;text-decoration:none}
.pk-opts [aria-pressed="true"],.pk-opts [aria-current]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.pk-races{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px;flex:1;min-width:0}
.pk-races a{display:grid;line-height:1.35;min-width:0;border:1px solid var(--line);border-radius:8px;padding:6px 10px;text-decoration:none;background:var(--surface)}
.pk-races a[hidden]{display:none}
.pk-races b{font-size:15px}.pk-races span{font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.muted{color:var(--muted)}
.pk-races a[aria-pressed="true"]{border:2px solid var(--ink);padding:5px 9px;background:var(--sunk)}
.js-only{display:none}.js .js-only{display:flex}
.race{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:0 0 14px;scroll-margin-top:64px}
.race h3{margin:0;font:18px/1.4 var(--f-display)}.race .meta{color:var(--muted);font-size:13px;margin:2px 0 8px}
.chip{display:inline-block;font-size:12px;padding:0 8px;border-radius:999px;border:1px solid currentColor;margin-right:6px}
.chip.t{color:var(--turf)}.chip.d{color:var(--dirt)}
.tbl{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:6px 8px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}
th{font-size:12px;color:var(--muted);font-weight:500}td.r,th.r{text-align:right}
td.num{font-variant-numeric:tabular-nums}
.memo{list-style:none;margin:3px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:3px 5px;white-space:normal;max-width:30em}
.memo li{font-size:12px;line-height:1.5;padding:0 7px;border-radius:5px;background:var(--sunk);color:var(--muted)}
.memo li.pl{color:var(--accent)}.memo li.pl::before{content:"＋"}.memo li.mi{color:var(--dirt)}.memo li.mi::before{content:"－"}
.memo li.lz{background:none;border:1px solid var(--accent);color:var(--accent)}.memo li.lz a{color:inherit}
.mk{color:var(--accent);font-weight:700;width:2em;text-align:center}
.fx-tag{display:inline-block;margin-left:6px;font-size:11px;line-height:1.5;padding:0 6px;border-radius:999px;border:1px solid var(--muted);color:var(--muted);vertical-align:middle;font-weight:400}
.combos{margin-top:10px;font-size:14px}.combos summary{cursor:pointer;font-weight:600;font-size:14px}.combos .charts{margin-top:8px}
table.cmb td.cnm{white-space:normal}.cx{margin:0 3px;color:var(--muted)}table.cmb .waku{width:20px;height:20px;margin-right:3px}
.fx-note{margin:0 0 8px;font-size:13px;color:var(--muted);background:var(--sunk);border-radius:6px;padding:4px 10px}
.jk-sp{display:none;font-size:12px;color:var(--muted);margin-left:8px;font-weight:400}
.bar{display:inline-block;height:6px;border-radius:3px;background:var(--accent);vertical-align:middle;margin-left:6px}
.waku{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:4px;font-size:12px;font-weight:600;border:1px solid #0003}
.w1{background:#fff;color:#111}.w2{background:#222;color:#fff}.w3{background:#d9282e;color:#fff}.w4{background:#1f5fbf;color:#fff}
.w5{background:#f2c400;color:#111}.w6{background:#1f8f3a;color:#fff}.w7{background:#f08a00;color:#111}.w8{background:#f29bb7;color:#111}
.loser-place h3{font:17px var(--f-display);margin:18px 0 8px}.loser-place h3 small{font:13px var(--f-body);color:var(--muted);margin-left:6px}
.cards{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:8px}
.cards>li{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:8px 12px}
.cards .lr{display:block;font-size:12px}.cards .lr a{color:var(--muted)}
.cards .next{display:inline-block;margin-top:4px;font-size:12px;font-weight:600;color:var(--accent)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:8px 0 12px}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.tile b{display:block;font:22px var(--f-display)}.tile span{font-size:12px;color:var(--muted)}
.go{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;margin:8px 0}
.go a{display:block;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;text-decoration:none}
.go b{font:17px var(--f-display);display:block}.go span{font-size:13px;color:var(--muted)}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.charts svg{width:100%;height:auto;display:block}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;color:var(--muted);margin:4px 0}
.legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:middle}
.jk-m{font-size:13px;white-space:normal;min-width:16em}.jk-m a{display:block;text-decoration:none;line-height:1.6}.jk-m a .num{margin-left:6px;color:var(--muted)}
.jk-m .mk1{color:var(--accent);margin-right:2px}.jk-m details summary{cursor:pointer;color:var(--muted);font-size:12px}
.pk-opts [aria-selected="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.js-grid{display:none}.js .js-grid{display:grid}
.jk-view h2{margin:0 0 4px;font-size:17px}.jk-view .lead{margin-bottom:8px}
.hbar{list-style:none;margin:6px 0 0;padding:0;display:grid;gap:4px}
.hbar li{display:grid;grid-template-columns:7.5em minmax(0,1fr) 7.5em;align-items:center;gap:10px;font-size:14px;padding:2px 4px;border-radius:6px}
.hbar li:hover{background:var(--sunk)}
.hb-n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hb-t{display:flex;gap:2px;height:14px}
.hb-b,.hb-t span{display:block;height:100%;background:var(--accent);border-radius:0 4px 4px 0}
.hb-t.stack span{border-radius:3px;flex:none}
.hb-v{white-space:nowrap}.hb-v small{color:var(--muted);margin-left:3px;font-size:12px}
.mkc0{background:var(--accent)!important}.mkc1{background:color-mix(in oklab,var(--accent) 72%,var(--surface))!important}
.mkc2{background:color-mix(in oklab,var(--accent) 48%,var(--surface))!important}.mkc3{background:color-mix(in oklab,var(--accent) 28%,var(--surface))!important}
th.mkh{color:var(--accent)}
footer{color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-block:18px 30px}
.flinks{margin:0 0 6px}.flinks a{color:var(--ink)}
.hero{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:4px 0 18px}
.hero h1{font-size:26px;margin:0 0 6px}.hero p{margin:0;color:var(--muted)}
.hero .pts{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px;padding:0;list-style:none}
.hero .pts li{font-size:13px;border:1px solid var(--line);border-radius:999px;padding:2px 12px;background:var(--sunk)}
.feat{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px;margin:8px 0}
.feat a{display:block;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;text-decoration:none}
.feat .fd{font-size:12px;color:var(--muted)}.feat b{display:block;font:17px/1.4 var(--f-display);margin:2px 0 6px}
.feat ol{list-style:none;margin:0;padding:0;font-size:14px}.feat ol li{display:flex;gap:8px}.feat ol i{font-style:normal;color:var(--accent);font-weight:700;width:1.2em}
.feat ol span.num{margin-left:auto;color:var(--muted)}
.cols{list-style:none;margin:8px 0;padding:0;display:grid;gap:8px}
.cols a{display:block;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px 14px;text-decoration:none}
.cols b{display:block;font-size:16px}.cols span{font-size:13px;color:var(--muted)}
.more{font-size:14px}
.doc{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:18px 22px;max-width:46em}
.doc h2{font-size:18px;margin:22px 0 8px;padding-top:12px;border-top:1px solid var(--line)}.doc h2:first-child{margin-top:0;padding-top:0;border:0}
.about{scroll-margin-top:64px}.about .doc{max-width:none;margin:0 0 12px}
.doc p,.doc li{line-height:1.9}.doc ul{padding-left:1.3em}.doc .date{color:var(--muted);font-size:13px;margin:0 0 10px}
@media (max-width:640px){
  header .wrap{padding-block:8px}.sub{display:none}
  nav{position:fixed;left:0;right:0;bottom:0;z-index:8;gap:0;padding:4px 4px calc(4px + env(safe-area-inset-bottom,0px));background:var(--surface);border-top:1px solid var(--line)}
  nav a{flex:1 1 0;min-width:0;min-height:46px;display:grid;place-items:center;padding:0 2px;border-radius:8px;font-size:0;text-align:center}
  nav a::after{content:attr(data-short);font-size:12px;line-height:1.2}
  footer{padding-bottom:calc(80px + env(safe-area-inset-bottom,0px))}
  h1{font-size:19px}
  .race,.sec{padding:12px}
  .doc{padding:14px}.hero{padding:14px}.hero h1{font-size:21px}
  nav a::after{font-size:11px}
  .picker{padding:10px 12px;gap:8px;grid-template-columns:minmax(0,1fr)}.pk-row{flex-direction:column;gap:3px;min-width:0}.pk-lab{width:auto;padding-top:0}
  .pk-opts,.pk-races{display:flex;flex-wrap:nowrap;overflow-x:auto;width:100%;padding-bottom:2px;scrollbar-width:none}
  .pk-opts::-webkit-scrollbar,.pk-races::-webkit-scrollbar{display:none}
  .pk-opts>*{flex:none;white-space:nowrap;padding:6px 14px}.pk-races a{flex:none;width:148px}
  .race th:nth-child(4),.race td:nth-child(4){display:none}
  td.nm{white-space:normal;min-width:7em}.jk-sp{display:block;margin:0}
  .bar{display:none}
  .cards{grid-template-columns:minmax(0,1fr)}
  table.jk th:nth-child(n+3):nth-child(-n+6),table.jk td:nth-child(n+3):nth-child(-n+6),table.jk th:nth-child(8),table.jk td:nth-child(8){display:none}
  .hbar li{grid-template-columns:5.5em minmax(0,1fr) 6.2em;gap:6px;font-size:13px}
  table.jk th,table.jk td{padding:6px 4px}.jk-m{min-width:0;font-size:12px}.jk-m a .muted{display:block;line-height:1.3}
  .jk-scope .tiles{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.jk-scope .tile{padding:8px}.jk-scope .tile b{font-size:16px;overflow-wrap:anywhere}.jk-scope .tile span{font-size:11px;line-height:1.4;display:block}
}
"""

# 見た目を変えたらブラウザに古い style.css を使わせないよう、中身から作った印をアドレスに付ける
import hashlib
CSS_VER = hashlib.md5(CSS.encode("utf-8")).hexdigest()[:8]

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Dela+Gothic+One&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap">')


def page(title: str, desc: str, body: str, base: str, path: str, tab: str, links: dict) -> str:
    depth = path.count("/")
    up = "../" * depth
    canon = f'<link rel="canonical" href="{e(base + path)}">' if base else ""
    nav = "".join(f'<a href="{up}{links[k]}" data-short="{s}"{" aria-current=\"page\"" if k == tab else ""}>{n}</a>' for k, n, s in TABS)
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
{canon}
{FONTS}
<link rel="stylesheet" href="{up}style.css?v={CSS_VER}">
<script>document.documentElement.classList.add("js")</script>
</head>
<body>
<header><div class="wrap"><p class="brand"><a href="{up}index.html">競馬AI予想ラボ</a></p><span class="sub">オッズを使わないAIの予想（3着内率・勝率）</span></div></header>
<div class="wrap layout">
<nav aria-label="ページ">{nav}</nav>
<main>
{body}
</main>
</div>
<footer class="wrap"><p class="flinks"><a href="{up}index.html#about">このサイトについて・データの出どころ</a></p>予想はオッズ（市場）を使わずに、AIが過去の成績から出した確率です。参考情報で、馬券の購入を勧めるものではありません。過去の検証では、予想どおりに買い続けて回収率100%を超える買い方は見つかっていません。レースの結果は JRA の公式サイトでご確認ください。</footer>
</body>
</html>
"""


def day_buttons(days: list[dict], cur: str, folder: str, here: str) -> str:
    """開催日のボタン。here は今のページがあるフォルダ（同じなら相対リンクを短くする）"""
    pre = "" if folder == here else f"../{folder}/"
    return "".join(f'<a href="{pre}{x["date"]}.html"{" aria-current=\"page\"" if x["date"] == cur else ""}>{jdate(x["date"], False)}{"・予想" if x.get("upcoming") else ""}</a>'
                   for x in days)


# ---------------------------------------------------------------- レース予想
def race_html(r: dict, lz: dict) -> str:
    hs = runners(r)
    mk = marks_of(r)

    def lz_chip(h):
        x = lz.get(h["name"])
        return f'<li class="lz"><a href="../l/{x[0]}.html">{sdate(x[0])} {e(x[1])}で負けたけど内容がよかった</a></li>' if x else ""

    rows = "".join(
        f'<tr><td>{f"""<span class="waku w{h["w"]}">{h["u"]}</span>""" if h.get("w") else h["u"]}</td>'
        f'<td class="mk">{mk.get(h["u"], "")}</td><td class="nm"><b>{e(h["name"])}</b>{'<span class="fx-tag">海外</span>' if h.get("fx") else ""}{f"""<span class="jk-sp">{e(h["jk"])}</span>""" if h.get("jk") else ""}{memo_html(h, lz_chip(h))}</td><td>{e(h.get("jk") or "")}</td>'
        f'<td class="r num">{pct(h.get("p3"))}<span class="bar" style="width:{round((h.get("p3") or 0) * 60)}px"></span></td>'
        f'<td class="r num">{pct(h.get("p"))}</td></tr>'
        for h in sorted(hs, key=lambda h: h["u"]))
    chip = f'<span class="chip {"t" if r["surface"] == "芝" else "d"}">{surf(r["surface"])}</span>' if surf(r.get("surface")) else ""
    dist = f'{r["dist"]}m' if r.get("dist") else ""
    post = f'・{e(r["post"])}発走' if r.get("post") else ""
    # 天気・馬場（これからのレースは当日の発表前なら「発表前」）
    if r.get("weather") or r.get("going"):
        wg = f'・天気 {e(r.get("weather") or "—")}・馬場 {e(r.get("going") or "—")}'
    else:
        wg = "・天気・馬場は発表前" if "fixed" in r else ""
    return (f'<section class="race" id="r{r["id"]}" data-pl="{e(r["place"])}" data-r="{r["r"]}"><h3>{e(r["place"])} {r["r"]}R {e(r["title"])}</h3>'
            f'<div class="meta">{chip}{dist}{post}・{len(hs)}頭{wg}</div>'
            + (f'<p class="fx-note">海外の厩舎の馬が{r["fx"]}頭います。日本で走った例が少ないので、この馬の確率は参考程度に見てください。</p>' if r.get("fx") else "")
            + f''
            f'<div class="tbl"><table><thead><tr><th>馬番</th><th>印</th><th>馬名</th><th>騎手</th><th class="r">3着内率</th><th class="r">勝率</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>{combos_html(r)}</section>')


def combos_html(r: dict) -> str:
    """ワイド・3連複の、AIの当たる確率と「期待値1.2になるオッズ」（build_site.py の add_combos が計算したもの）"""
    c = r.get("combos")
    if not c:
        return ""
    by = {h["u"]: h for h in r["horses"]}
    fixed = r.get("fixed", True) is not False

    def nm(u):
        h = by.get(u)
        if not h:
            return str(u)
        return (f'<span class="waku w{h["w"]}">{u}</span>' if fixed and h.get("w") else "") + e(h["name"])

    def tbl(title, rows):
        body = "".join(f'<tr><td class="cnm">{"<span class=\"cx\">-</span>".join(nm(u) for u in us)}</td><td class="r num">{pct(q)}</td>'
                       f'<td class="r num"><b>{1.2 / q:.1f}</b>倍</td></tr>' for us, q in rows)
        return (f'<div><b>{title}</b><div class="tbl"><table class="cmb"><thead><tr><th>組み合わせ</th><th class="r">AIの確率</th>'
                f'<th class="r">期待値1.2のオッズ</th></tr></thead><tbody>{body}</tbody></table></div></div>')
    return (f'<details class="combos"><summary>ワイド・3連複：AIの確率と、期待値1.2になるオッズ（AIの上4頭）</summary><div class="charts">'
            + tbl("ワイド", [(x[:2], x[2]) for x in c["w"]]) + tbl("3連複", [(x[:3], x[3]) for x in c["t"]])
            + '</div><p class="lead" style="margin:6px 0 0">オッズがこの数字以上なら、AIの確率で見た期待値が1.2以上という意味です（ワイドはオッズの幅の下限で見ます）。'
              '確率はAIの勝率から計算した参考値で、的中や利益を保証するものではありません。</p></details>')


# 選んだレースだけを出す（JavaScript が無いときは全レースが縦に並ぶ。検索用に全レースは HTML に入れておく）
PICK_JS = """
(()=>{const R=[...document.querySelectorAll(".race")];if(!R.length)return;
const P=[...document.querySelectorAll("[data-place]")],C=[...document.querySelectorAll(".pk-races a")],pk=document.querySelector(".picker");
const dflt=pl=>{const rs=R.filter(r=>r.dataset.pl===pl);return rs.find(r=>r.dataset.r==="11")||rs[rs.length-1]};
function show(id){const t=R.find(r=>r.id===id)||R.find(r=>r.id===pk.dataset.def)||R[0];const pl=t.dataset.pl;
 R.forEach(r=>r.hidden=r!==t);P.forEach(b=>b.setAttribute("aria-pressed",b.dataset.place===pl));
 C.forEach(a=>{a.hidden=a.dataset.pl!==pl;a.setAttribute("aria-pressed",a.getAttribute("href")==="#"+t.id)});
 document.querySelectorAll(".pk-opts,.pk-races").forEach(c=>{const s=c.querySelector('[aria-current],[aria-pressed="true"]');
  if(s&&c.scrollWidth>c.clientWidth)c.scrollLeft+=s.getBoundingClientRect().left-c.getBoundingClientRect().left-12});return t}
function go(id){const t=show(id);history.pushState(null,"","#"+t.id)}
P.forEach(b=>b.addEventListener("click",()=>go(dflt(b.dataset.place).id)));
C.forEach(a=>a.addEventListener("click",e=>{e.preventDefault();go(a.getAttribute("href").slice(1))}));
addEventListener("popstate",()=>show(location.hash.slice(1)));
addEventListener("hashchange",()=>{const t=show(location.hash.slice(1));if(t.id===location.hash.slice(1))t.scrollIntoView({block:"start"})});
show(location.hash.slice(1))})();
"""

# 開催日のボタンだけのページ（負けて強かった馬）でも、選んでいる日が見える位置まで横に動かす
SCROLL_JS = """document.querySelectorAll(".pk-opts").forEach(c=>{const s=c.querySelector("[aria-current]");if(s&&c.scrollWidth>c.clientWidth)c.scrollLeft+=s.getBoundingClientRect().left-c.getBoundingClientRect().left-12})"""


def day_page(d: dict, days: list[dict], lz: dict, has_l: set, base: str, links: dict) -> str:
    races = sorted(d["races"], key=place_key)
    places = list(dict.fromkeys(r["place"] for r in races))
    first = [r for r in races if r["place"] == places[0]]
    def_r = next((r for r in first if r["r"] == 11), first[-1])
    pbtn = "".join(f'<button type="button" data-place="{e(p)}" aria-pressed="{str(p == places[0]).lower()}">{e(p)}</button>' for p in places)
    rbtn = "".join(f'<a href="#r{r["id"]}" data-pl="{e(r["place"])}"><b>{e(r["place"])} {r["r"]}R</b><span>{e(r["title"])}</span>'
                   f'<span class="muted">{surf(r.get("surface"))}{f"{r['dist']}m・" if r.get("dist") else ""}{len(runners(r))}頭</span></a>' for r in races)
    picker = (f'<div class="picker" data-def="r{def_r["id"]}" role="group" aria-label="レースを選ぶ">'
              f'<div class="pk-row"><span class="pk-lab">開催日</span><div class="pk-opts">{day_buttons(days, d["date"], "d", "d")}</div></div>'
              f'<div class="pk-row js-only"><span class="pk-lab">場所</span><div class="pk-opts">{pbtn}</div></div>'
              f'<div class="pk-row"><span class="pk-lab">レース</span><div class="pk-races">{rbtn}</div></div></div>')
    when = "これからのレースの予想です。出走馬が変わったときは、予想も変わることがあります。" if d.get("upcoming") else "レース前に出したAIの予想です（結果は載せていません）。"
    lose = f' <a href="../l/{d["date"]}.html">この日の負けて強かった馬 →</a>' if d["date"] in has_l else ""
    body = (f'<h1>{jdate(d["date"])} {"・".join(places)}のAI予想</h1><p class="lead">{when}印はAIの3着内率の上位4頭（◎○▲△）。馬名の下はAIが見たポイント（＋は好材料、－は不安材料）。{lose}</p>'
            + picker + "".join(race_html(r, lz if d.get("upcoming") else {}) for r in races) + f"<script>{PICK_JS}</script>")
    names = "、".join(r["title"] for r in races if r["r"] == 11)
    return page(f'{jdate(d["date"])} {"・".join(places)}の競馬AI予想 | 競馬AI予想ラボ',
                f'{jdate(d["date"])}の{"・".join(places)}全{len(races)}レースのAI予想（3着内率・勝率・印）。{names}', body, base, f'd/{d["date"]}.html', "race", links)


# ---------------------------------------------------------------- 負けて強かった馬
def losers_of(d: dict) -> list:
    rid = {r["id"]: r for r in d["races"]}
    ls = [(rid[h["race_id"]], h, loser_reasons(h)) for h in d.get("losers") or [] if h.get("race_id") in rid]
    return sorted([x for x in ls if x[2]], key=lambda x: (*place_key(x[0]), x[1].get("umaban", 0)))


def next_runs(days: list[dict]) -> dict:
    """今週出走する馬: 馬名 → (日付, レース)"""
    out = {}
    for d in days:
        if d.get("upcoming"):
            for r in d["races"]:
                for h in runners(r):
                    out.setdefault(h["name"], (d["date"], r))
    return out


def losers_page(d: dict, ldays: list[dict], nxt: dict, base: str, links: dict) -> str:
    ls = losers_of(d)
    places = list(dict.fromkeys(r["place"] for r, _, _ in ls))

    def card(r, h, rs):
        n = nxt.get(h["name"])
        nx = f'<a class="next" href="../d/{n[0]}.html#r{n[1]["id"]}">次走 {sdate(n[0])} {e(n[1]["place"])}{n[1]["r"]}R {e(n[1]["title"])} →</a>' if n else ""
        return (f'<li><b>{e(h["name"])}</b><span class="lr"><a href="../d/{d["date"]}.html#r{r["id"]}">{e(r["place"])} {r["r"]}R {e(r["title"])}</a></span>'
                f'<ul class="memo">{"".join(f"<li>{e(t)}</li>" for t in rs)}</ul>{nx}</li>')

    groups = "".join(f'<div class="loser-place"><h3>{e(p)} <small>{sum(1 for r, _, _ in ls if r["place"] == p)}頭</small></h3><ul class="cards">'
                     + "".join(card(*x) for x in ls if x[0]["place"] == p) + "</ul></div>" for p in places)
    picker = f'<div class="picker"><div class="pk-row"><span class="pk-lab">開催日</span><div class="pk-opts">{day_buttons(ldays, d["date"], "l", "l")}</div></div></div>'
    body = (f'<h1>{jdate(d["date"])}の負けて強かった馬</h1>'
            f'<p class="lead">着順以上に中身があったとAIが見た馬です（1日20頭まで）。今週また走る馬には「次走」を付けています。</p>'
            + picker + groups + f"<script>{SCROLL_JS}</script>")
    return page(f'{jdate(d["date"])}の負けて強かった馬 | 競馬AI予想ラボ',
                f'{jdate(d["date"])}のレースで、負けたけど内容がよかった馬（AIの判断）。' + "、".join(h["name"] for _, h, _ in ls[:8]),
                body, base, f'l/{d["date"]}.html', "losers", links)


# ---------------------------------------------------------------- 騎手（今週の騎乗とAIの評価）
MK_ORDER = ["◎", "○", "▲", "△"]

# 上のタブ（日）と中のタブ（グラフ・表）を切り替える。JavaScript が無いときは全部が縦に並ぶ
JK_JS = """
(()=>{const S=[...document.querySelectorAll(".jk-scope")],V=[...document.querySelectorAll(".jk-view")];if(!S.length)return;
let sc=S[0].dataset.scope,vw="exp";
function draw(){S.forEach(x=>x.hidden=x.dataset.scope!==sc);V.forEach(x=>x.hidden=x.dataset.view!==vw);
 document.querySelectorAll("[data-tab-scope]").forEach(b=>b.setAttribute("aria-selected",b.dataset.tabScope===sc));
 document.querySelectorAll("[data-tab-view]").forEach(b=>b.setAttribute("aria-selected",b.dataset.tabView===vw))}
document.querySelectorAll("[data-tab-scope]").forEach(b=>b.addEventListener("click",()=>{sc=b.dataset.tabScope;draw()}));
document.querySelectorAll("[data-tab-view]").forEach(b=>b.addEventListener("click",()=>{vw=b.dataset.tabView;draw()}));
draw()})();
"""


def jockey_stats(target: list[dict]) -> dict:
    jk = {}
    for d in target:
        for r in sorted(d["races"], key=place_key):
            mk = marks_of(r)
            for h in runners(r):
                if not h.get("jk") or h["jk"] == "未定":
                    continue
                j = jk.setdefault(h["jk"], {"n": 0, "exp": 0.0, "mk": {m: 0 for m in MK_ORDER}, "rides": []})
                m = mk.get(h["u"], "")
                j["n"] += 1
                j["exp"] += h.get("p3") or 0
                if m:
                    j["mk"][m] += 1
                j["rides"].append((h.get("p3") or 0, d, r, h, m))
    return jk


def ride_link(p, d, r, h, m) -> str:
    return (f'<a href="d/{d["date"]}.html#r{r["id"]}"><span class="muted">{sdate(d["date"])} {e(r["place"])}{r["r"]}R</span> '
            f'<b class="mk1">{m}</b>{e(h["name"])}<span class="num">{pct(p, 0)}</span></a>')


def jockey_scope(key: str, label: str, target: list[dict], first: bool) -> str:
    jk = jockey_stats(target)
    if not jk:
        return ""
    order = sorted(jk.items(), key=lambda x: -x[1]["exp"])
    rides = sum(j["n"] for _, j in order)
    top = order[0]
    tiles = [(f"{len(order)}人", "騎乗する騎手"), (f"{rides:,}", "騎乗の数"),
             (e(top[0]), f'見込みがいちばん多い騎手（{top[1]["exp"]:.1f}回）')]
    tiles_h = '<div class="tiles">' + "".join(f'<div class="tile"><b>{v}</b><span>{k}</span></div>' for v, k in tiles) + "</div>"

    # グラフ1: 見込み（AIが見込む3着以内の回数）の上位20人
    t20 = order[:20]
    mx = max(j["exp"] for _, j in t20) or 1
    exp_rows = "".join(
        f'<li title="{e(n)}: {j["n"]}騎乗・見込み {j["exp"]:.1f}回"><span class="hb-n">{e(n)}</span>'
        f'<span class="hb-t"><span class="hb-b" style="width:{j["exp"] / mx * 100:.1f}%"></span></span>'
        f'<span class="hb-v num">{j["exp"]:.1f}<small>／{j["n"]}騎乗</small></span></li>' for n, j in t20)
    exp_h = (f'<div class="jk-view" data-view="exp"><h2>AIが見込む3着以内の回数（上位{len(t20)}人）</h2>'
             '<p class="lead">騎乗する馬の3着内率を足したものです。騎乗が多い騎手ほど大きくなりやすいので、右の騎乗数もあわせて見てください。</p>'
             f'<ol class="hbar">{exp_rows}</ol></div>')

    # グラフ2: 印の内訳（◎○▲△の数）。印が多い順に上位20人
    wsum = lambda j: tuple(j["mk"][m] for m in MK_ORDER)
    mk20 = [x for x in sorted(order, key=lambda x: (-sum(x[1]["mk"].values()), tuple(-v for v in wsum(x[1])))) if sum(x[1]["mk"].values())][:20]
    mmx = max(sum(j["mk"].values()) for _, j in mk20) if mk20 else 1
    legend = '<div class="legend">' + "".join(f'<span><i class="mkc{i}"></i>{m}</span>' for i, m in enumerate(MK_ORDER)) + "<span>印はレースごとのAIの3着内率の上位4頭</span></div>"

    def segs(j):
        # 1騎乗を1つの四角にして、数が目で数えられるようにする
        return "".join(f'<span class="mkc{i}" style="width:calc({100 / mmx:.2f}% - 2px)" title="{m}"></span>'
                       for i, m in enumerate(MK_ORDER) for _ in range(j["mk"][m]))
    mk_rows = "".join(
        f'<li title="{e(n)}: ' + "・".join(f'{m}{j["mk"][m]}' for m in MK_ORDER) + f'（{j["n"]}騎乗）"><span class="hb-n">{e(n)}</span>'
        f'<span class="hb-t stack">{segs(j)}</span><span class="hb-v num">{sum(j["mk"].values())}<small>／{j["n"]}騎乗</small></span></li>' for n, j in mk20)
    mk_h = (f'<div class="jk-view" data-view="mk"><h2>印が付いた騎乗の数（上位{len(mk20)}人）</h2>{legend}'
            f'<ol class="hbar">{mk_rows}</ol></div>')

    # 表: 全員。上位3騎乗を出して、残りは開くと見られる
    rows = []
    for n, j in order:
        rs = sorted(j["rides"], key=lambda x: -x[0])
        more = (f'<details><summary>ほか{len(rs) - 3}騎乗</summary>{"".join(ride_link(*x) for x in rs[3:])}</details>' if len(rs) > 3 else "")
        rows.append(f'<tr><td><b>{e(n)}</b></td><td class="r num">{j["n"]}</td>'
                    + "".join(f'<td class="r num">{j["mk"][m] or ""}</td>' for m in MK_ORDER)
                    + f'<td class="r num">{j["exp"]:.1f}</td><td class="r num">{pct(j["exp"] / j["n"], 0)}</td>'
                    f'<td class="jk-m">{"".join(ride_link(*x) for x in rs[:3])}{more}</td></tr>')
    tbl_h = ('<div class="jk-view" data-view="tbl"><h2>全員の一覧</h2><div class="tbl"><table class="jk"><thead><tr><th>騎手</th><th class="r">騎乗</th>'
             + "".join(f'<th class="r mkh">{m}</th>' for m in MK_ORDER)
             + '<th class="r">見込み</th><th class="r">平均</th><th>AIの評価が高い騎乗</th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table></div><p class="lead" style="margin:8px 0 0">「平均」は1騎乗あたりの3着内率です。</p></div>')
    return f'<div class="jk-scope" data-scope="{key}" aria-label="{e(label)}">{tiles_h}<div class="sec">{exp_h}{mk_h}{tbl_h}</div></div>'


def jockeys_page(days: list[dict], base: str, links: dict) -> str:
    target = [d for d in days if d.get("upcoming")] or days[-2:]
    scopes = ([("all", "全部", target)] if len(target) > 1 else []) + [(d["date"], jdate(d["date"], False), [d]) for d in target]
    stab = "".join(f'<button type="button" role="tab" data-tab-scope="{k}" aria-selected="{str(i == 0).lower()}">{e(lb)}</button>' for i, (k, lb, _) in enumerate(scopes))
    vtab = "".join(f'<button type="button" role="tab" data-tab-view="{k}" aria-selected="{str(i == 0).lower()}">{lb}</button>'
                   for i, (k, lb) in enumerate([("exp", "見込みのグラフ"), ("mk", "印の内訳"), ("tbl", "全員の表")]))
    picker = (f'<div class="picker js-grid"><div class="pk-row"><span class="pk-lab">開催日</span><div class="pk-opts" role="tablist">{stab}</div></div>'
              f'<div class="pk-row"><span class="pk-lab">見かた</span><div class="pk-opts" role="tablist">{vtab}</div></div></div>')
    span = "・".join(jdate(d["date"], False) for d in target)
    body = (f'<h1>騎手の騎乗予定とAIの評価</h1><p class="lead">{e(span)}の騎乗について、AIの予想を騎手ごとにまとめました。'
            '「見込み」は、騎乗する馬の3着内率を足したもので、AIが見込む3着以内の回数です。騎手の過去の成績は載せていません。</p>'
            + picker + "".join(jockey_scope(k, lb, t, i == 0) for i, (k, lb, t) in enumerate(scopes)) + f"<script>{JK_JS}</script>")
    return page("騎手の騎乗予定とAIの評価 | 競馬AI予想ラボ", f"{span}の騎手ごとの騎乗数・印の数・AIが見込む3着以内の回数。", body, base, "jockeys.html", "jockeys", links)


# ---------------------------------------------------------------- 確率の精度
def calib_svg(tables: list, title: str) -> str:
    """予想した確率（横）と実際の割合（縦）。斜めの線に近いほど確率が正しい"""
    W, H, L, B, T, Rm = 360, 340, 46, 40, 14, 12
    tables = [({**t, "table": [x for x in t["table"] if x["n"] >= 30]}, c, lb) for t, c, lb in tables]  # 30頭未満の区切りはぶれが大きいので出さない
    top = max(max(max(x["pred"], x["act"]) for x in t["table"]) for t, _, _ in tables)
    mx = min(1.0, (int(top * 10) + 1) / 10)
    X = lambda v: L + v / mx * (W - L - Rm)
    Y = lambda v: H - B - v / mx * (H - B - T)
    step = 0.1 if mx <= 0.6 else 0.2
    ticks = [round(i * step, 2) for i in range(int(mx / step + 1e-9) + 1)]
    g = "".join(f'<line x1="{L}" x2="{W - Rm}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)"/>'
                f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="11" fill="var(--muted)">{v * 100:.0f}%</text>'
                f'<text x="{X(v):.1f}" y="{H - B + 16}" text-anchor="middle" font-size="11" fill="var(--muted)">{v * 100:.0f}%</text>' for v in ticks)
    g += f'<line x1="{X(0)}" y1="{Y(0)}" x2="{X(mx):.1f}" y2="{Y(mx):.1f}" stroke="var(--muted)" stroke-dasharray="4 4"/>'
    for t, color, label in tables:
        for x in t["table"]:
            g += (f'<line x1="{X(x["pred"]):.1f}" x2="{X(x["pred"]):.1f}" y1="{Y(x["ci"][0]):.1f}" y2="{Y(x["ci"][1]):.1f}" stroke="{color}" stroke-width="2" opacity=".45"/>'
                  f'<circle cx="{X(x["pred"]):.1f}" cy="{Y(x["act"]):.1f}" r="4.5" fill="{color}"><title>{label}: 予想 {pct(x["pred"])} → 実際 {pct(x["act"])}（{x["n"]:,}頭）</title></circle>')
    g += (f'<text x="{(L + W - Rm) / 2}" y="{H - 6}" text-anchor="middle" font-size="12" fill="var(--muted)">AIが出した確率</text>'
          f'<text x="12" y="{(T + H - B) / 2}" text-anchor="middle" font-size="12" fill="var(--muted)" transform="rotate(-90 12 {(T + H - B) / 2})">実際の割合</text>')
    return f'<figure style="margin:0"><figcaption style="font-weight:600;margin-bottom:4px">{e(title)}</figcaption><svg viewBox="0 0 {W} {H}" role="img" aria-label="{e(title)}">{g}</svg></figure>'


def calib_page(data: dict, base: str, links: dict) -> str:
    c = data.get("calib") or {}
    t, lw = c.get("test") or {}, c.get("live_win") or {}
    if not t.get("table"):
        return ""
    tiles = [(pct(t.get("fav_win")), "AIの勝率1位の馬が勝った割合"), (pct(t.get("fav_top3")), "AIの勝率1位の馬が3着以内に来た割合"),
             (f'{t["races"]:,}', f'確かめたレースの数（{t.get("from", "")}〜{t.get("to", "")}）')]
    if lw.get("races"):
        tiles.append((f'{lw["races"]:,}', f'公開してから答え合わせしたレースの数（{sdate(lw["days"][0])}〜{sdate(lw["days"][-1])}）'))
    tiles_h = '<div class="tiles">' + "".join(f'<div class="tile"><b>{v}</b><span>{e(k)}</span></div>' for v, k in tiles) + "</div>"
    s1, s2 = "var(--s1)", "var(--s2)"
    win = [(t, s1, "学習に使っていない期間")] + ([(lw, s2, "公開してからの予想")] if lw.get("table") else [])
    top3 = [(c["test_top3"], s1, "学習に使っていない期間")] if (c.get("test_top3") or {}).get("table") else []
    if (c.get("live_top3") or {}).get("table"):
        top3.append((c["live_top3"], s2, "公開してからの予想"))
    charts = '<div class="charts">' + calib_svg(win, "勝率") + (calib_svg(top3, "3着内率") if top3 else "") + "</div>"
    legend = f'<div class="legend"><span><i style="background:{s1}"></i>学習に使っていない期間</span>' + (f'<span><i style="background:{s2}"></i>公開してからの予想</span>' if lw.get("table") else "") + "<span>縦の線は、ぶれの幅（95%）。30頭未満の区切りは出していません</span></div>"

    def bin_rows(tb):
        return "".join(f'<tr><td>{x["lo"] * 100:.0f}〜{x["hi"] * 100:.0f}%</td><td class="r num">{x["n"]:,}</td><td class="r num">{pct(x["pred"])}</td><td class="r num">{pct(x["act"])}</td></tr>' for x in tb)
    bins = ('<div class="charts">' + "".join(
        f'<div><b>{n}</b><div class="tbl"><table><thead><tr><th>AIの確率</th><th class="r">頭数</th><th class="r">予想の平均</th><th class="r">実際</th></tr></thead><tbody>{bin_rows(tb["table"])}</tbody></table></div></div>'
        for n, tb in [("勝率", t), ("3着内率", c.get("test_top3") or {})] if tb.get("table")) + "</div>")
    bd = c.get("breakdown") or []
    bd_h = ""
    if bd:
        bd_h = ('<div class="sec"><h2>条件ごとの当たりやすさ（学習に使っていない期間）</h2><div class="tbl"><table><thead><tr><th>条件</th><th></th><th class="r">レース数</th>'
                '<th class="r">1位が勝った割合</th><th class="r">1位が3着以内</th><th class="r">1位の予想勝率（平均）</th></tr></thead><tbody>'
                + "".join(f'<tr><td>{e(x["group"])}</td><td>{e(surf(x["value"]) or x["value"])}</td><td class="r num">{x["races"]:,}</td><td class="r num">{pct(x["fav_win"])}</td>'
                          f'<td class="r num">{pct(x["fav_top3"])}</td><td class="r num">{pct(x.get("fav_pred"))}</td></tr>' for x in bd)
                + '</tbody></table></div><p class="lead" style="margin:8px 0 0">「1位」はAIの勝率がいちばん高い馬です。</p></div>')
    body = ('<h1>確率の精度</h1><p class="lead">AIが「勝率20%」と出した馬が、本当に20%くらい勝っているかを確かめています。'
            '点が斜めの点線に近いほど、確率が正しいということです。</p>' + tiles_h
            + f'<div class="sec">{legend}{charts}</div><div class="sec"><h2>確率の区切りごとの数字（学習に使っていない期間）</h2>{bins}</div>' + bd_h)
    return page("確率の精度（AI予想の答え合わせ） | 競馬AI予想ラボ", "AIが出した勝率・3着内率と、実際に勝った・3着以内に来た割合の比べ。", body, base, "calib.html", "calib", links)



# ---------------------------------------------------------------- 文章（コラム・このサイトについて）
def read_md(path: Path) -> dict:
    """先頭の --- で囲んだ部分（title: など）と本文に分ける"""
    t = path.read_text(encoding="utf-8")
    meta, body = {}, t
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", t, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = m.group(2)
    meta["draft"] = meta.get("draft", "").lower() in ("true", "yes", "はい")
    meta["body"] = body
    meta["slug"] = path.stem
    return meta


def md_html(t: str) -> str:
    """見出し（## ###）、箇条書き（-）、段落、**太字**、[文字](URL) だけに対応"""
    def inline(x):
        x = e(x)
        x = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", x)
        return re.sub(r"\[(.+?)\]\((.+?)\)", lambda m: f'<a href="{m.group(2)}"' + (' rel="noopener"' if m.group(2).startswith("http") else "") + f">{m.group(1)}</a>", x)
    out, para, items = [], [], []

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>"); para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>"); items.clear()
    for line in t.splitlines():
        l = line.strip()
        if not l:
            flush()
        elif l.startswith("### "):
            flush(); out.append(f"<h3>{inline(l[4:])}</h3>")
        elif l.startswith("## "):
            flush(); out.append(f"<h2>{inline(l[3:])}</h2>")
        elif l.startswith("- "):
            if para:
                flush()
            items.append(l[2:])
        else:
            if items:
                flush()
            para.append(l)
    flush()
    return "".join(out)


def load_columns(drafts: bool) -> list[dict]:
    d = SITE / "columns"
    cs = [read_md(f) for f in sorted(d.glob("*.md"))] if d.exists() else []
    return sorted([c for c in cs if drafts or not c["draft"]], key=lambda c: c.get("date", ""), reverse=True)


def column_page(c: dict, base: str, links: dict) -> str:
    body = (f'<p class="more"><a href="index.html">← コラムの一覧</a></p><article class="doc"><h1>{e(c["title"])}</h1>'
            f'<p class="date">{e(c.get("date", ""))}</p>{md_html(c["body"])}</article>')
    return page(f'{c["title"]} | 競馬AI予想ラボ', c.get("description", ""), body, base, f'c/{c["slug"]}.html', "column", links)


def columns_index(cs: list[dict], base: str, links: dict) -> str:
    items = "".join(f'<li><a href="{c["slug"]}.html"><b>{e(c["title"])}</b><span>{e(c.get("date", ""))}・{e(c.get("description", ""))}</span></a></li>' for c in cs)
    body = ('<h1>コラム</h1><p class="lead">AIの予想の見方や、作っていて気づいたことを書いています。</p>'
            + (f'<ul class="cols">{items}</ul>' if items else '<p class="note">まだコラムはありません。</p>'))
    return page("コラム | 競馬AI予想ラボ", "競馬AI予想ラボのコラム。AIの予想の見方や、作っていて気づいたこと。", body, base, "c/index.html", "column", links)


def about_page(docs: list[dict], base: str, links: dict) -> str:
    body = '<h1>このサイトについて</h1>' + "".join(f'<article class="doc" style="margin-bottom:16px">{md_html(d["body"])}</article>' for d in docs)
    return page("このサイトについて・データの出どころ | 競馬AI予想ラボ", "競馬AI予想ラボを作った人の自己紹介と、データの出どころ・利用について。", body, base, "about.html", "", links)


def featured(days: list[dict]) -> list:
    """ホームに出す今週の注目レース: 重賞（G1〜G3）を優先、無ければ各場の11R"""
    nx = [d for d in days if d.get("upcoming")] or days[-1:]
    out = []
    for d in nx:
        rs = sorted(d["races"], key=place_key)
        g = [r for r in rs if re.search(r"\(G[123]\)|（G[123]）|\(J?G", r["title"])]
        out += [(d, r) for r in (g or [r for r in rs if r["r"] == 11])]
    out.sort(key=lambda x: (0 if "G1" in x[1]["title"] else 1, x[0]["date"], place_key(x[1])))
    return out[:6]

# ---------------------------------------------------------------- トップ
def index_page(data: dict, days: list[dict], ldays: list[dict], cols: list[dict], docs: list[dict], base: str, links: dict) -> str:
    t = (data.get("calib") or {}).get("test") or {}
    nxt = [d for d in days if d.get("upcoming")]
    latest = nxt[0] if nxt else days[-1]
    hero = ('<div class="hero"><h1>競馬AI予想ラボ</h1><p>JRAのレースについて、AIが「3着以内に入る確率」と「勝つ確率」を出しています。予想にオッズ（人気）は使っていません。</p>'
            '<ul class="pts"><li>オッズを使わない</li><li>答え合わせを公開</li>'
            + (f'<li>AIの勝率1位が勝った割合 {pct(t.get("fav_win"))}</li>' if t.get("fav_win") else "") + '</ul></div>')

    def card(d, r):
        mk = marks_of(r)
        top = sorted([h for h in runners(r) if mk.get(h["u"]) in ("◎", "○", "▲")], key=lambda h: MARKS.index(mk[h["u"]]))
        li = "".join(f'<li><i>{mk[h["u"]]}</i>{e(h["name"])}{"<span class=\"fx-tag\">海外</span>" if h.get("fx") else ""}<span class="num">{pct(h.get("p3"), 0)}</span></li>' for h in top)
        return (f'<a href="d/{d["date"]}.html#r{r["id"]}"><span class="fd">{sdate(d["date"])} {e(r["place"])}{r["r"]}R・{surf(r.get("surface"))}{r.get("dist") or ""}m</span>'
                f'<b>{e(r["title"])}</b><ol>{li}</ol></a>')
    fs = featured(days)
    feat = (f'<h2>{"今週の注目レース" if nxt else "最近のレース"}</h2><div class="feat">' + "".join(card(d, r) for d, r in fs) + "</div>"
            '<p class="lead">右の数字は3着内率。印は3着内率の上位（◎○▲）です。</p>') if fs else ""
    go = [(links["race"], "レース予想", f'{jdate(latest["date"], False)}{"から" if nxt else ""}の全レースのAI予想'),
          (links["losers"], "負けて強かった馬", "着順以上に中身があったとAIが見た馬"),
          (links["jockeys"], "騎手", "今週の騎乗とAIの評価"),
          (links["calib"], "確率の精度", "AIの確率が実際と合っているかの答え合わせ")]
    gos = '<h2>ページ</h2><div class="go">' + "".join(f'<a href="{u}"><b>{n}</b><span>{e(s)}</span></a>' for u, n, s in go) + "</div>"
    colh = ""
    if cols:
        colh = ('<h2>コラム</h2><ul class="cols">' + "".join(f'<li><a href="c/{c["slug"]}.html"><b>{e(c["title"])}</b><span>{e(c.get("date", ""))}・{e(c.get("description", ""))}</span></a></li>' for c in cols[:3])
                + '</ul><p class="more"><a href="c/index.html">コラムの一覧 →</a></p>')
    # このサイトについて（自己紹介・データの出どころ）は、別ページにせずホームにそのまま書く
    ab = ('<section id="about" class="about"><h2>このサイトについて</h2>'
          + "".join(f'<article class="doc">{md_html(x["body"])}</article>' for x in docs) + "</section>") if docs else ""
    body = (hero + feat + gos + colh
            + f'<h2>開催日から選ぶ</h2><div class="picker"><div class="pk-opts">{day_buttons(days[::-1], "", "d", "")}</div></div>' + ab)
    body = body.replace('href="../d/', 'href="d/')
    return page("競馬AI予想ラボ | オッズを使わないAIの競馬予想（3着内率・勝率）",
                "JRAのレースのAI予想。オッズを使わずに、3着以内に入る確率と勝つ確率を出しています。" + "、".join(r["title"] for _, r in fs[:3]),
                body, base, "", "home", links)


# ---------------------------------------------------------------- 書き出し
def full_jockey_names(days: list[dict]) -> None:
    """出馬表の騎手名は「戸崎圭」のように短いので、騎手の番号からフルネームにする。
    名前は過去の成績表（results.csv、タブ区切り）と、終わった日のデータから取る。
    終わった日でも短い名前のことがある（結果ページから取った日）ので、いちばん長い名前を使う"""
    key = lambda x: str(x).strip().lstrip("0")
    names = {}

    def add(jid, nm):
        nm = re.sub(r"^[▲△☆◇★○◎\s]+", "", (nm or "").strip())  # 減量などの印を外す
        if jid and nm and len(nm) > len(names.get(key(jid), "")):
            names[key(jid)] = nm
    import csv
    for fn in ["results.csv", "shutuba.csv"]:  # 出馬表（shutuba.csv）は外国人騎手もフルネーム
        res = SITE.parent / "common" / "data" / "rawdf" / fn
        if res.exists():
            with res.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f, delimiter="\t"):
                    add(row.get("jockey_id"), row.get("騎手"))
    for d in days:
        if not d.get("upcoming"):
            for r in d["races"]:
                for h in runners(r):
                    add(h.get("jid"), h.get("jk"))
    for d in days:
        for r in d["races"]:
            for h in runners(r):
                full = names.get(key(h.get("jid") or ""))
                if full and len(full) >= len(h.get("jk") or ""):
                    h["jk"] = full
                elif re.fullmatch(r"[○〇\s]*", h.get("jk") or ""):  # 「○○」は騎手がまだ決まっていない
                    h["jk"] = "未定"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="", help="公開するURL（例 https://name.github.io/keiba-ai/）。sitemap.xml に使う")
    ap.add_argument("--drafts", action="store_true", help="draft: true の文章も出す（手元で確かめるとき用。公開はしないこと）")
    args = ap.parse_args()
    base = args.base.rstrip("/") + "/" if args.base else ""
    data = json.loads((OUT / "data.json").read_text(encoding="utf-8"))
    days = [d for d in data["days"] if d["races"]]
    full_jockey_names(days)
    ldays = [d for d in days if not d.get("upcoming") and losers_of(d)]
    nxt = next_runs(days)
    # 今週走る馬が、前に「負けて強かった馬」に入っていたら、レース予想にも印を付ける（いちばん新しいもの）
    lz = {}
    for d in ldays:
        for r, h, _ in losers_of(d):
            lz[h["name"]] = (d["date"], f'{r["place"]}{r["r"]}R')
    nx = [d for d in days if d.get("upcoming")]
    links = {"race": f'd/{(nx[0] if nx else days[-1])["date"]}.html', "losers": f'l/{ldays[-1]["date"]}.html' if ldays else "index.html",
             "jockeys": "jockeys.html", "calib": "calib.html", "home": "index.html", "column": "c/index.html"}
    cols = load_columns(args.drafts)
    docs = [read_md(SITE / "content" / f) for f in ["about.md", "data.md"] if (SITE / "content" / f).exists()]
    docs = [x for x in docs if args.drafts or not x["draft"]]
    about = next((x for x in docs if x["slug"] == "about"), None)

    # 前回の中身と更新日を覚えておき、中身が変わったページだけ sitemap の更新日を今日にする
    old_text, old_mod = {}, {}
    if PUB.exists():
        for p in PUB.rglob("*.html"):
            if ".git" not in p.parts:
                old_text[p.relative_to(PUB).as_posix()] = p.read_text(encoding="utf-8")
        sm = PUB / "sitemap.xml"
        if sm.exists():
            old_mod = dict(re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", sm.read_text(encoding="utf-8")))
    if PUB.exists():
        for p in PUB.iterdir():  # .git（公開用の履歴）と Google の確認用ファイルは残して、中身だけ作り直す
            if p.name != ".git" and not (p.name.startswith("google") and p.suffix == ".html"):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    (PUB / "d").mkdir(parents=True, exist_ok=True)
    (PUB / "l").mkdir(parents=True, exist_ok=True)
    (PUB / "style.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    (PUB / ".nojekyll").write_text("", encoding="utf-8")
    pages = {"index.html": index_page(data, days, ldays, cols, docs, base, links), "jockeys.html": jockeys_page(days, base, links)}
    cp = calib_page(data, base, links)
    if cp:
        pages["calib.html"] = cp
    (PUB / "c").mkdir(parents=True, exist_ok=True)
    pages["c/index.html"] = columns_index(cols, base, links)
    for c in cols:
        pages[f'c/{c["slug"]}.html'] = column_page(c, base, links)
    has_l = {d["date"] for d in ldays}
    for d in days:
        pages[f'd/{d["date"]}.html'] = day_page(d, days, lz, has_l, base, links)
    for d in ldays:
        pages[f'l/{d["date"]}.html'] = losers_page(d, ldays, nxt, base, links)
    for path, text in pages.items():
        (PUB / path).write_text(text, encoding="utf-8")
    if base:
        today = date.today().isoformat()
        urls = [(base + ("" if p == "index.html" else p), p) for p in ["index.html"] + [p for p in pages if p != "index.html"]]
        mod = lambda u, p: old_mod.get(u, today) if old_text.get(p) == pages[p] else today
        (PUB / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                         + "".join(f"  <url><loc>{u}</loc><lastmod>{mod(u, p)}</lastmod></url>\n" for u, p in urls) + "</urlset>\n", encoding="utf-8")
        (PUB / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
    size = sum(p.stat().st_size for p in PUB.rglob("*") if p.is_file() and ".git" not in p.parts)
    print(f"wrote {PUB}  レース{len(days)}日分・負けて強かった馬{len(ldays)}日分  {size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
