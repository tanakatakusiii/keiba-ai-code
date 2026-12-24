"""
レースの情報と結果ページの読み取り（build_site.py から使う）
"""
import ast
import io
import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

from parts.paths import CACHE, PLACE, RACE_HTML, RAWDF, RESULT_HTML


def load_race_info() -> pd.DataFrame:
    ri = pd.read_csv(RAWDF / "race_info.csv", sep="\t", dtype=str).drop_duplicates("race_id")
    i1 = ri["info1"].map(ast.literal_eval)
    i2 = ri["info2"].map(ast.literal_eval)
    course = i1.str[0]
    m = course.str.extract(r"^(障)?(芝|ダ)[^\d]*?(\d+)m?")
    ri["surface"] = np.where(m[0].notna(), "障", m[1])
    ri["distance"] = pd.to_numeric(m[2], errors="coerce")
    ri["turn"] = np.where(course.str.contains("右"), "右", np.where(course.str.contains("左"), "左", "直"))
    ri["inout"] = np.where(course.str.contains("外"), "外", np.where(course.str.contains("内"), "内", ""))
    ri["course"] = course
    ri["weather"] = i1.map(lambda x: next((s.split(":")[1] for s in x if s.startswith("天候")), ""))
    ri["going"] = i1.map(lambda x: next((s.split(":")[1] for s in x if s.startswith(("芝:", "ダート:"))), ""))
    ri["post"] = i1.map(lambda x: next((s.split(":", 1)[1] for s in x if s.startswith("発走")), ""))
    ri["date"] = pd.to_datetime(i2.str[0], format="%Y年%m月%d日", errors="coerce")
    ri["kaisai"] = i2.str[1]
    ri["place"] = ri["race_id"].str[4:6].map(PLACE)
    ri["rnum"] = ri["race_id"].str[10:12].astype(int)
    ri["daykey"] = ri["race_id"].str[:10]
    return ri[["race_id", "title", "surface", "distance", "turn", "inout", "course", "weather",
               "going", "post", "date", "kaisai", "place", "rnum", "daykey"]]


def provisional_info(known: set) -> pd.DataFrame:
    """db にまだ載っていないレースの情報を、結果ページから race_info と同じ列で作る"""
    rows = []
    for path in sorted(RESULT_HTML.glob("*.bin")) if RESULT_HTML.exists() else []:
        rid = path.stem
        if rid in known:
            continue
        soup = BeautifulSoup(path.read_bytes(), "lxml")
        head = unicodedata.normalize("NFKC", soup.title.get_text())
        d = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", head)
        data1 = unicodedata.normalize("NFKC", soup.find(class_="RaceData01").get_text(" ", strip=True))
        c = re.search(r"(芝|ダ|障)\D*?(\d+)m\s*(.{0,12})", data1)
        post = re.search(r"(\d{1,2}:\d{2})発走", data1)
        icon = soup.find(class_="RaceData01").find("span", class_=re.compile("Icon_Weather"))
        going = soup.find(class_="RaceData01").find("span", class_=re.compile("Item03"))
        tail = c.group(3) if c else ""
        rows.append({
            "race_id": rid, "title": head.split(" 結果")[0], "surface": c.group(1) if c else "", "distance": float(c.group(2)) if c else np.nan,
            "turn": "右" if "右" in tail else "左" if "左" in tail else "直",
            "inout": "外" if "外" in tail else "内" if "内" in tail else "", "course": "", "weather": icon.get("title", "") if icon else "",
            "going": going.get_text(strip=True) if going else "", "post": post.group(1) if post else "",
            "date": pd.Timestamp(*map(int, d.groups())), "kaisai": "", "place": PLACE[rid[4:6]], "rnum": int(rid[10:12]), "daykey": rid[:10]})
    return pd.DataFrame(rows)


def time_to_sec(s):
    m = re.match(r"(\d+):(\d+\.\d)", str(s))
    return int(m.group(1)) * 60 + float(m.group(2)) if m else None


def parse_corner(s: str):
    """
    「2,6,14(1,3)(5,12)-(4,17)=7」のようなコーナー通過順を、
    馬番ごとの (前からの距離[馬身], 内からの列) にする。
    カッコは横に並んだ馬、カンマは約1馬身、「-」は約3馬身、「=」は約6馬身の差とみなす
    （元データの表記からの近似。細かい差は分からない）
    """
    out, dist, i, first = {}, 0.0, 0, True
    s = str(s).replace("*", "").replace(" ", "")
    pending = 0.0
    while i < len(s):
        c = s[i]
        if c == "-":
            pending = max(pending, 3.0); i += 1
        elif c == "=":
            pending = max(pending, 6.0); i += 1
        elif c == ",":
            i += 1
        elif c == "(":
            j = s.index(")", i)
            nums = [int(x) for x in re.findall(r"\d+", s[i:j])]
            if not first:
                dist += max(1.0, pending)
            for lane, n in enumerate(nums):
                out[n] = (dist, lane)
            first, pending, i = False, 0.0, j + 1
        elif c.isdigit():
            m = re.match(r"\d+", s[i:])
            if not first:
                dist += max(1.0, pending)
            out[int(m.group())] = (dist, 0)
            first, pending, i = False, 0.0, i + len(m.group())
        else:
            i += 1
    return out


def parse_race_html(path: Path):
    html = path.read_bytes()
    try:
        tables = pd.read_html(io.BytesIO(html))
    except ValueError:
        return None
    res = tables[0]
    res.columns = [str(c).replace(" ", "") for c in res.columns]
    if "馬番" not in res.columns:
        return None
    corners, pace = [], None
    for t in tables[1:]:
        if t.shape[1] != 2:
            continue
        for _, row in t.iterrows():
            k, v = str(row[0]), str(row[1])
            if "コーナー" in k and v and v != "nan":
                corners.append({"label": k.replace("コーナー", "角"), "raw": v})
            if k == "ペース":
                m = re.search(r"\((\d+\.\d)-(\d+\.\d)\)", v)
                if m:
                    pace = [float(m.group(1)), float(m.group(2))]
    horses = []
    for _, r in res.iterrows():
        rank = pd.to_numeric(re.sub(r"\D.*", "", str(r["着順"])), errors="coerce")
        horses.append({
            "umaban": int(r["馬番"]), "waku": int(r["枠番"]), "name": str(r["馬名"]),
            "jockey": str(r.get("騎手", "")), "rank": None if pd.isna(rank) else int(rank),
            "time": time_to_sec(r.get("タイム")), "pop": None if pd.isna(r.get("人気")) else int(r["人気"]),
        })
    return {"horses": horses, "corners": corners, "pace": pace}


def parse_result_page(path: Path):
    """レース当日の結果ページを、parse_race_html と同じ形にする"""
    soup = BeautifulSoup(path.read_bytes(), "lxml")
    table = soup.find("table", id="All_Result_Table")
    if table is None:
        return None
    heads = [th.get_text(strip=True) for th in table.find_all("th")]
    horses = []
    for tr in table.find_all("tr", class_="HorseList"):
        v = dict(zip(heads, [td.get_text(" ", strip=True) for td in tr.find_all("td")]))
        if not v.get("馬番", "").isdigit():
            continue
        horses.append({"umaban": int(v["馬番"]), "waku": int(v["枠"]), "name": v["馬名"], "jockey": v["騎手"],
                       "rank": int(v["着順"]) if v["着順"].isdigit() else None, "time": time_to_sec(v["タイム"]),
                       "pop": int(v["人気"]) if v.get("人気", "").isdigit() else None})
    corners = []
    ct = soup.find("table", class_="Corner_Num")
    for tr in ct.find_all("tr") if ct else []:
        raw = tr.find("td").get_text("", strip=True)
        if raw:
            corners.append({"label": tr.find("th").get_text("", strip=True).replace("コーナー", "角"), "raw": raw})
    pace = None
    ht = soup.find("table", class_="Race_HaronTime")
    if ht:
        trs = [[c.get_text(strip=True) for c in tr.find_all(["th", "td"])] for tr in ht.find_all("tr")]
        marks = [int(x[:-1]) for x in trs[0] if x.endswith("m")]
        laps = [float(x) for x in trs[-1] if re.fullmatch(r"\d+\.\d", x)]
        if len(marks) == len(laps) >= 6 and marks[0] == 200:  # 最初が100mの距離は前半3Fが出せない
            pace = [round(sum(laps[:3]), 1), round(sum(laps[-3:]), 1)]
    return {"horses": horses, "corners": corners, "pace": pace}


def load_races(race_ids) -> dict:
    """結果ページの解析は時間がかかるので cache/races.json に貯めて使い回す"""
    CACHE.mkdir(exist_ok=True)
    cpath = CACHE / "races.json"
    cache = json.loads(cpath.read_text(encoding="utf-8")) if cpath.exists() else {}
    todo = [r for r in race_ids if r not in cache and (RACE_HTML / f"{r}.bin").exists()]
    for k, rid in enumerate(todo):
        cache[rid] = parse_race_html(RACE_HTML / f"{rid}.bin")
        if k % 200 == 0:
            print(f"  parse {k}/{len(todo)}")
    if todo:
        cpath.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    out = {r: cache[r] for r in race_ids if cache.get(r)}
    for r in race_ids:  # db に無いものは結果ページから（あとで db に載ったら差し替わるよう、キャッシュしない）
        if r not in out and (RESULT_HTML / f"{r}.bin").exists():
            race = parse_result_page(RESULT_HTML / f"{r}.bin")
            if race:
                out[r] = race
    return out


def race_frame(rid: str, race: dict) -> pd.DataFrame:
    """1レースを馬ごとの表にする（枠の内外・4角の位置・横の列・勝ち馬とのタイム差）"""
    df = pd.DataFrame(race["horses"])
    n = len(df)
    df["race_id"] = rid
    df["gate_ratio"] = (df["umaban"] - 1) / max(n - 1, 1)
    last = parse_corner(race["corners"][-1]["raw"]) if race["corners"] else {}
    if last:
        d = pd.Series({k: v[0] for k, v in last.items()})
        order = d.rank(method="min")
        df["pos_ratio"] = df["umaban"].map((order - 1) / max(len(d) - 1, 1))
        df["c4_rank"] = df["umaban"].map(order)
        df["c4_lane"] = df["umaban"].map({k: v[1] for k, v in last.items()})
    else:
        df["pos_ratio"] = np.nan; df["c4_rank"] = np.nan; df["c4_lane"] = np.nan
    wt = df.loc[df["rank"] == 1, "time"]
    df["gap"] = df["time"] - (wt.iloc[0] if len(wt) and wt.iloc[0] else np.nan)
    df["field"] = n
    return df
