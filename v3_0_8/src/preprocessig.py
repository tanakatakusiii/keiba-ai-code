import pandas as pd
from pathlib import Path
import json
import unicodedata

COMMON_DATA_DIR = Path("..","..","common","data")
INPUT_DIR = COMMON_DATA_DIR/"rawdf"
MAPPING_DIR = COMMON_DATA_DIR / "mapping"
OUTPUT_DIR = Path("..", "data", "01_prerocessed")
OUTPUT_DIR.mkdir(exist_ok=True, parents=True)


#カテゴリ変数を数値に変換するためのマッピング
with open(MAPPING_DIR / "sex.json", "r", encoding="utf-8") as f:
    sex_mapping = json.load(f)

with open(MAPPING_DIR / "race_type.json", "r", encoding="utf-8") as f:
    race_type_mapping = json.load(f)

with open(MAPPING_DIR / "around.json", "r", encoding="utf-8") as f:
    around_mapping = json.load(f)

with open(MAPPING_DIR / "weather.json", "r", encoding="utf-8") as f:
    weather_mapping = json.load(f)

with open(MAPPING_DIR / "ground_state.json", "r", encoding="utf-8") as f:
    ground_state_mapping = json.load(f)

with open(MAPPING_DIR / "race_class.json", "r", encoding="utf-8") as f:
    race_class_mapping = json.load(f)   

with open(MAPPING_DIR / "place.json", "r", encoding="utf-8") as f:
    place_mapping = json.load(f)

with open(MAPPING_DIR / "running_style.json", "r", encoding="utf-8") as f:
    running_style_mapping = json.load(f)

def normalize_race_class_text(names: pd.Series) -> pd.Series:
    """
    レース名のクラス表記を、race_class.json のキーの表記にそろえる関数
    例: 「京都大賞典(GII)」→ G2、「白秋ステークス(3勝)」→ 3勝クラス、「すばるステークス(L)」→ オープン
    （GIIIがGIに先にマッチしないよう、長い表記から置き換える）
    """
    return (
        names.astype(str)
        # 地方の交流重賞（帝王賞(JpnI) など）も G1〜G3 とみなす。2026-12-08 まではクラス不明（1,473走）になっていた
        .str.replace("JpnIII", "G3", regex=False)
        .str.replace("JpnII", "G2", regex=False)
        .str.replace("JpnI", "G1", regex=False)
        .str.replace("GIII", "G3", regex=False)
        .str.replace("GII", "G2", regex=False)
        .str.replace("GI", "G1", regex=False)
        .str.replace(r"\((\d)勝\)", r"(\g<1>勝クラス)", regex=True)
        .str.replace("(L)", "(オープン)", regex=False)
    )



def extract_race_class(names: pd.Series, mapping: dict = race_class_mapping) -> pd.Series:
    """
    レース名からクラスの番号を読み取る関数（読めなければNaN）
    「大倉山特別(2勝)」が「特別」に先に一致してオープン扱いにならないよう、「特別」は使わず、長い表記から順に探す
    （v3_0_7 までは特別戦の1勝・2勝クラスと、地方の特別戦がオープンになっていた）
    「葵S(重賞)」のように格付けのない重賞は G3 とみなす
    """
    keys = sorted((k for k in mapping if k != "特別"), key=len, reverse=True)
    text = normalize_race_class_text(names)
    result = text.str.extract(f"({'|'.join(keys)})")[0].map(mapping)
    return result.mask(result.isna() & text.str.contains("(重賞)", regex=False), mapping["G3"])


def process_results(
        input_dir: Path = INPUT_DIR,
        output_dir : Path = OUTPUT_DIR,
        save_filename : str = "results.csv",
        sex_mapping : dict = sex_mapping,
) -> pd.DataFrame:
    """
    レース結果テーブルのrawデータファイルをinput_dirから読み込んで、加工し
    output_dirに保存する関数。
    """
    
    df = pd.read_csv(input_dir/save_filename,sep="\t")
    df["rank"]=pd.to_numeric(df["着順"], errors="coerce")
    df.dropna(subset=["rank"],inplace=True)
    df["rank"] = df["rank"].astype(int)
    df = _convert_entry_columns(df, sex_mapping)
    #使用する列を選択
    df = df[
        [
            "race_id",
            "horse_id",
            "jockey_id",
            "trainer_id",
            "owner_id",
            "rank",
            "wakuban",
            "umaban",
            "sex",
            "age",
            "weight",
            "weight_diff",
            "tansho_odds",
            "popularity",
            "impost"]
    ]

    # 加工済みデータを保存
    df.to_csv(output_dir / save_filename, index=False, sep="\t")

    return df


def process_shutuba(
        input_dir: Path = INPUT_DIR,
        output_dir : Path = OUTPUT_DIR,
        save_filename : str = "shutuba.csv",
        sex_mapping : dict = sex_mapping,
) -> pd.DataFrame:
    """
    まだ結果の出ていないレースの出馬表（shutuba.csv）を、process_resultsと同じ列に加工して
    output_dirに保存する関数。着順の列はなく、オッズ・人気・馬体重は発表前ならNaNになる
    """
    df = pd.read_csv(input_dir/save_filename,sep="\t")
    df = _convert_entry_columns(df, sex_mapping)
    df = df[
        [
            "race_id",
            "horse_id",
            "jockey_id",
            "trainer_id",
            "wakuban",
            "umaban",
            "sex",
            "age",
            "weight",
            "weight_diff",
            "tansho_odds",
            "popularity",
            "impost"]
    ]

    # 加工済みデータを保存
    df.to_csv(output_dir / save_filename, index=False, sep="\t")

    return df


def _convert_entry_columns(df: pd.DataFrame, sex_mapping: dict) -> pd.DataFrame:
    """
    レース結果・出馬表に共通する列（性齢・馬体重・オッズ・斤量・枠番・馬番）を数値に変換する関数
    """
    df["sex"] = df["性齢"].str[0].map(sex_mapping)
    df["age"] =df["性齢"].str[1:].astype(int)
    # 「計不」など数値が取れない馬体重はNaNになる
    df["weight"] = pd.to_numeric(df["馬体重"].astype(str).str.extract(r"(\d+)", expand=False), errors="coerce")
    df["weight_diff"] = pd.to_numeric(df["馬体重"].astype(str).str.extract(r"\((.+)\)", expand=False), errors="coerce")
    # オッズ発表前や取消の馬はNaNになる
    df["tansho_odds"] = pd.to_numeric(df["単勝"], errors="coerce")
    df["popularity"] = pd.to_numeric(df["人気"], errors="coerce")
    # 出馬表の確定前は斤量が「未定」、枠番・馬番が空欄なのでNaNにする
    df["impost"] = pd.to_numeric(df["斤量"], errors="coerce")
    df["wakuban"] = pd.to_numeric(df["枠番"], errors="coerce")
    df["umaban"] = pd.to_numeric(df["馬番"], errors="coerce")
    #データが着順にならんでいることによるリークを防ぐため、各レースを馬番順にソートする
    return df.sort_values(["race_id", "umaban"])

def time_to_seconds(t_str):
        if pd.isna(t_str) or ":" not in str(t_str):
            return None
        parts = str(t_str).split(":")
        return (float(parts[0]) * 60) + float(parts[1])

def parse_corner_positions(passing_str) -> list[int]:
    """
    「通過」列（例: "2-2-3-4"）を各コーナーの通過順位のリストに変換する関数
    データがない場合（"**"やNaN）は空リストを返す
    """
    if pd.isna(passing_str):
        return []
    s = str(passing_str).strip()
    if s in ("", "**", "-"):
        return []
    positions = []
    for token in s.split("-"):
        try:
            positions.append(int(float(token)))
        except ValueError:
            continue
    return positions


def classify_running_style(first_corner_pos, n_horses) -> str:
    """
    最初のコーナー通過順位と頭数から脚質（逃げ・先行・差し・追込）を判定する関数
    """
    if pd.isna(first_corner_pos) or pd.isna(n_horses) or n_horses <= 0:
        return None
    if first_corner_pos == 1:
        return "逃げ"
    ratio = first_corner_pos / n_horses
    if ratio <= 0.3:
        return "先行"
    elif ratio <= 0.6:
        return "差し"
    else:
        return "追込"


NAR_TRACKS = ["門別", "盛岡", "水沢", "浦和", "船橋", "大井", "川崎", "金沢", "笠松", "名古屋", "園田", "姫路", "高知", "佐賀"]


def process_horse_results(
        input_dir : Path = INPUT_DIR,
        output_dir : Path = OUTPUT_DIR,
        save_filename: str = "horse_json_results.csv",
        race_type_mapping: dict = race_type_mapping,
        weather_mapping: dict = weather_mapping,
        ground_state_mapping: dict = ground_state_mapping,
        race_class_mapping: dict = race_class_mapping,
        running_style_mapping: dict = running_style_mapping,
        place_mapping: dict = place_mapping,
) -> pd.DataFrame:
    #'nan'で帰ってきたデータは-1で表現している
    df = pd.read_csv(input_dir/save_filename,sep="\t")
    df["rank"]=pd.to_numeric(df["着順"], errors="coerce")
    df.dropna(subset=["rank"],inplace=True)
    df["rank"] = df["rank"].astype(int)
    df["date"] = pd.to_datetime(df["日付"])
    df["weather"] = df["天気"].str.strip().map(weather_mapping)
    df["weather"] = df["weather"].fillna(-1).astype(int)
    df["race_type"] = df["距離"].str[0].map(race_type_mapping)
    df["course_len"] = df["距離"].str.extract(r"(\d+)").astype(int)
    df["total_seconds"] = df["タイム"].apply(time_to_seconds)
    # 距離(course_len) と 計算した秒数(total_seconds) から時速を算出
    df["speed_kmh"] = (df["course_len"] / df["total_seconds"]) * 3.6
    df["speed_kmh"] = df["speed_kmh"].fillna(-1).round(2) # 小数点第2位までに丸める
    df["ground_state"] = df["馬場"].map(ground_state_mapping).fillna(-1).astype(int)
    # 1着馬は2着馬との差がマイナスで入っているので0にする（小数の着差は切り捨てない）
    df["rank_diff"] = pd.to_numeric(df["着差"], errors="coerce").clip(lower=0).fillna(-1)
    df["prize"] = pd.to_numeric(df["賞金"], errors="coerce")
    df["race_class"] = extract_race_class(df["レース名"], race_class_mapping).fillna(-1).astype(int)
    # 海外のレースは賞金が空（0円扱いで、海外G1の勝ち馬が「賞金0の馬」に見えていた）。2026-12-08 から
    # JRA の同じクラス・同じ着順の賞金の中央値で補う（5着まで。クラスが読めないものは補わない）
    kaisai = df["開催"].astype(str).str.strip()
    is_jra = kaisai.str.match(r"^\d+\D+\d+$")
    abroad = ~is_jra & ~kaisai.isin(NAR_TRACKS) & df["prize"].isna() & (df["race_class"] >= 0) & (df["rank"] <= 5)
    med = df[is_jra & (df["prize"] > 0)].groupby(["race_class", "rank"])["prize"].median()
    fill = pd.Series(list(zip(df["race_class"], df["rank"])), index=df.index).map(med)
    df.loc[abroad, "prize"] = fill[abroad]
    df["prize"] = df["prize"].fillna(0)
    # 開催（例: "5中山8"）から競馬場を取り出す。地方・海外の競馬場は-1
    regex_place = "|".join(place_mapping.keys())
    df["place"] = (
        df["開催"].str.extract(rf"({regex_place})")[0].map(place_mapping).fillna(-1).astype(int)
    )
    # タイム指数用の競馬場（2026-12-08 追加）: JRA は place と同じ、地方は 100〜、海外は -1
    # place は「0以上なら JRA」として各所で使っているので変えず、別の列にする
    nar = df["開催"].astype(str).str.strip().map({t: 100 + i for i, t in enumerate(NAR_TRACKS)})
    df["track"] = df["place"].where(df["place"] >= 0, nar).fillna(-1).astype(int)

    # 脚質（逃げ・先行・差し・追込）を「通過」列の最初のコーナー通過順位から判定する
    df["first_corner_pos"] = df["通過"].apply(parse_corner_positions).apply(
        lambda positions: positions[0] if positions else None
    )
    df["corner_position_ratio"] = (df["first_corner_pos"] / df["頭数"]).round(2)
    df["corner_position_ratio"] = df["corner_position_ratio"].fillna(-1)
    df["running_style"] = df.apply(
        lambda row: classify_running_style(row["first_corner_pos"], row["頭数"]), axis=1
    )
    df["running_style"] = df["running_style"].map(running_style_mapping).fillna(-1).astype(int)

    # 上がり3F（ラストスパートの脚力）をタイムから時速に変換する
    df["agari_seconds"] = pd.to_numeric(df["上り"], errors="coerce")
    df["agari_speed"] = ((600 / df["agari_seconds"]) * 3.6).round(2)
    df["agari_speed"] = df["agari_speed"].fillna(-1)

    # 先頭を切ったにもかかわらず、直線で失速して着順を落としたレースかどうか
    df["is_faded_leader"] = (
        (df["running_style"] == running_style_mapping["逃げ"])
        & (df["rank"] > df["頭数"] / 2)
    ).astype(int)

    df["umaban"] = pd.to_numeric(df["馬番"], errors="coerce")
    df.rename(columns={"頭数": "n_horses"}, inplace = True)
    df = df.sort_values("date", ascending=True)

    try:
        # 馬の過去成績には race_id が無いので、レース結果（race_id, horse_id）と
        # レース情報（race_id, date）から (horse_id, date) -> race_id の対応表を作って紐付ける
        df_results = pd.read_csv(input_dir / "results.csv", sep="\t", usecols=["race_id", "horse_id"])
        df_info = pd.read_csv(input_dir / "race_info.csv", sep="\t", usecols=["race_id", "info2"])
        df_info["date"] = pd.to_datetime(
            df_info["info2"].str.extract(r"(\d{4}年\d{2}月\d{2}日)", expand=False),
            format="%Y年%m月%d日",
        )
        race_keys = df_results.merge(df_info[["race_id", "date"]], on="race_id", how="inner")

        df_merged = pd.merge(
            race_keys,
            df[["horse_id", "date", "speed_kmh"]],
            on=["horse_id", "date"],
            how="inner"
        )
        df_merged = df_merged.drop_duplicates(subset=["race_id", "horse_id"])

        # Unityの変数名（race_id, id, speed）に合わせてリネーム
        df_json = df_merged[["race_id", "horse_id", "speed_kmh"]].rename(
            columns={"horse_id": "id", "speed_kmh": "speed"}
        )
        # 配列形式のJSONに変換して保存
        json_output = df_json.to_json(orient="records", force_ascii=False, indent=2)

        json_save_path = output_dir / "race_data.json"
        with open(json_save_path, "w", encoding="utf-8") as f:
            f.write(json_output)

        print(f"【成功】race_idを紐付けたJSONを保存しました: {json_save_path}（{len(df_json)}件）")

    except Exception as e:
        print(f" JSON保存中にエラーが発生しました: {e}")

    df = df[
        [
            "horse_id",
            "date",
            "rank",
            "race_type",
            "speed_kmh",
            "course_len",
            "weather",
            "rank_diff",
            "ground_state",
            "race_class",
            "place",
            "umaban",
            "n_horses",
            "prize",
            "corner_position_ratio",
            "running_style",
            "agari_speed",
            "is_faded_leader",
            "track"]
    ]

    # 加工済みデータを保存
    df.to_csv(output_dir / save_filename, index=False, sep="\t")
    

    return df

def process_info_results(
    input_dir: Path = INPUT_DIR,
    output_dir: Path = OUTPUT_DIR,
    save_filename: str = "race_info.csv",
    race_type_mapping: dict = race_type_mapping,
    weather_mapping: dict = weather_mapping,
    ground_state_mapping: dict = ground_state_mapping,
    race_class_mapping: dict = race_class_mapping,
    around_mapping: dict = around_mapping, 
    place_mapping: dict = place_mapping
) -> pd.DataFrame: 


    #'nan'で帰ってきたデータは-1で表現している
    df = pd.read_csv(input_dir/save_filename, sep="\t")
    df['date'] = df['info2'].str.extract(r"(\d{4}年\d{2}月\d{2}日)", expand=False)
    df['date'] = pd.to_datetime(df['date'], format='%Y年%m月%d日').dt.strftime('%Y-%m-%d')

    # 文字列の正規化（全角半角のブレ防止）
    df['info1_clean'] = df['info1'].astype(str).str.normalize('NFKC')


    df["weather"] = df["info1_clean"].str.extract(r"天候:([^',\]]+)", expand=False)
    df["weather"] = df["weather"].map(weather_mapping).fillna(-1).astype(int)
    df['around'] = df['info1_clean'].str.extract(r"([左右])", expand=False)
    df['around'] = df['around'].map(around_mapping).fillna(-1).astype(int)
    df["race_type"] = df["info1_clean"].str.extract(r"([芝ダ障])", expand=False)
    df["race_type"] = df["race_type"].map(race_type_mapping).fillna(-1).astype(int)
    # 「芝右外1600m」「芝直線1000m」「障芝外 / 内2890m」のように、回りと距離の間に文字が入ることがあるので、
    # 最初に出てくる「数字m」を距離とする（v3_0_7 までは外回り・直線・障害の距離が -1 になっていた）
    df["course_len"] = df["info1_clean"].str.extract(r"(\d+)m", expand=False).fillna(-1).astype(int)
    df["ground_state"] = df["info1_clean"].str.extract(r"(?:芝|ダート|馬場):([^',\]]+)", expand=False)
    df["ground_state"] = df["ground_state"].map(ground_state_mapping).fillna(-1).astype(int)
    df["race_class"] = extract_race_class(df["title"], race_class_mapping).fillna(-1).astype(int)
    df['place'] = df['info2'].str.extract(r"(札幌|函館|福島|新潟|東京|中山|京都|阪神|中京|小倉)", expand=False)
    df["place"] = df["place"].map(place_mapping).fillna(-1).astype(int)


    #使用する列を選択
    df = df[
        [
            "race_id",
            "date",
            "race_type",
            "around",
            "course_len",
            "weather",
            "ground_state",
            "race_class",
            "place"]
    ]

    # 加工済みデータを保存
    df.to_csv(output_dir / save_filename, index=False, sep="\t")
    
    return df

    
    
def process_leading(
    save_filename: str,
    id_col: str,
    input_dir: Path = INPUT_DIR,
    output_dir: Path = OUTPUT_DIR,
) -> pd.DataFrame:
    """
    騎手・調教師の年度別成績（jockey_leading.csv / trainer_leading.csv）を加工し、
    output_dirに保存する関数
    """
    df = pd.read_csv(input_dir / save_filename, sep="\t", dtype={id_col: str})
    # 「通算」の行は年度がないので落とす
    df["year"] = pd.to_numeric(df["年度"], errors="coerce")
    df = df.dropna(subset=["year"])
    df["year"] = df["year"].astype(int)
    df[id_col] = df[id_col].astype(int)

    df["n_races"] = df[["1着", "2着", "3着", "着外"]].sum(axis=1)
    df["win_rate"] = df["勝率"].str.rstrip("%").astype(float) / 100
    df["top3_rate"] = df["複勝率"].str.rstrip("%").astype(float) / 100
    df["turf_win_rate"] = df["芝_勝利"] / df["芝_出走"]
    df["dirt_win_rate"] = df["ダート_勝利"] / df["ダート_出走"]
    df["prize"] = pd.to_numeric(df["収得賞金(万円)"], errors="coerce")

    df = df[
        [
            id_col,
            "year",
            "n_races",
            "win_rate",
            "top3_rate",
            "turf_win_rate",
            "dirt_win_rate",
            "prize"]
    ]

    # 加工済みデータを保存
    df.to_csv(output_dir / save_filename, index=False, sep="\t")

    return df

def process_peds(
    input_dir: Path = INPUT_DIR,
    output_dir: Path = OUTPUT_DIR,
    save_filename: str = "peds.csv",
) -> pd.DataFrame:
    """
    5代血統表（peds.csv）から父（ped_0）と母父（ped_32）を取り出して、output_dirに保存する関数
    種牡馬のidは英数字（例: 000a000355）なので文字列のまま扱う
    """
    df = pd.read_csv(input_dir / save_filename, sep="\t", dtype=str)
    df["horse_id"] = df["horse_id"].astype(int)
    df = df.rename(
        columns={
            "ped_0": "sire_id",
            "ped_0_name": "sire_name",
            "ped_32": "damsire_id",
            "ped_32_name": "damsire_name",
        }
    )
    df = df[["horse_id", "sire_id", "sire_name", "damsire_id", "damsire_name"]]

    # 加工済みデータを保存
    df.to_csv(output_dir / save_filename, index=False, sep="\t")

    return df
