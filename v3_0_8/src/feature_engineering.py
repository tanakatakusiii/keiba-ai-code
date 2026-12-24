from pathlib import Path

import pandas as pd

DATA_DIR = Path("..", "data")
INPUT_DIR = DATA_DIR / "01_prerocessed"
OUTPUT_DIR = DATA_DIR / "02features"
OUTPUT_DIR.mkdir(exist_ok= True,parents= True)

# 同じレースの馬どうしで比べる（レース内の順位・平均との差を作る）特徴量
RACE_RELATIVE_COLS = [
    "rank_3races",
    "rank_5races",
    "rank_1000races",
    "prize_3races",
    "same_surface_rank_mean",
    "same_distance_rank_mean",
    "speed_index_3races",
    "speed_index_max5races",
    "agari_index_3races",
    "rank_ratio_3races",
    "jockey_win_rate_prev",
    "trainer_win_rate_prev",
    "impost",
    "age",
]

class FeatureCreator:
    def __init__(
            self,
            results_filepath: Path = INPUT_DIR / "results.csv",
            race_info_filepath: Path = INPUT_DIR / "race_info.csv",
            horse_results_filepath: Path = INPUT_DIR / "horse_json_results.csv",
            jockey_leading_filepath: Path = INPUT_DIR / "jockey_leading.csv",
            trainer_leading_filepath: Path = INPUT_DIR / "trainer_leading.csv",
            peds_filepath: Path = INPUT_DIR / "peds.csv",
            output_dir: Path = OUTPUT_DIR,
            output_filename: str = "features.csv",
            use_nar_index: bool = True,
                 ):

        self.results = pd.read_csv(results_filepath, sep="\t")
        self.race_info = pd.read_csv(race_info_filepath, sep="\t")
        self.horse_results = pd.read_csv(horse_results_filepath, sep="\t")
        self.jockey_leading = pd.read_csv(jockey_leading_filepath, sep="\t")
        self.trainer_leading = pd.read_csv(trainer_leading_filepath, sep="\t")
        self.peds = pd.read_csv(
            peds_filepath, sep="\t", dtype={"sire_id": str, "damsire_id": str}
        )
        self.output_dir = output_dir
        self.output_filename = output_filename
        self.use_nar_index = use_nar_index  # 地方のレースでもタイム指数を出すか（2026-12-08 採用、v308e から。検証は exp/exp_jpn.py features_nar.csv）

        self.population = self.results[["race_id", "horse_id"]].merge(
            self.race_info[["race_id", "date"]], on = "race_id"
        )

    def agg_horse_n_races(self, n_races: list[int] = [3, 5, 10, 1000]):
        """
        直近nレースの着順と賞金の平均を集計する関数
        """
        grouped_df = (
            self.population.merge(
                self.horse_results, on=["horse_id"], suffixes = ("", "_horse")
        )
        .query("date > date_horse")
        .sort_values("date_horse", ascending=False)
        .groupby(["race_id", "horse_id"])
        )
        merge_df = self.population.copy()
        for n_race in n_races:
            df = (
                grouped_df.head(n_race)
                .groupby(["race_id", "horse_id"])[["rank", "prize"]]
                .mean()
            ).add_suffix(f"_{n_race}races")
            merge_df = merge_df.merge(
                df,
                on = ["race_id", "horse_id"],
                how = "left"
            )
        self.agg_horse_n_races_df=merge_df

    def agg_horse_running_style(self, n_races: list[int] = [3, 5, 10, 1000]):
        """
        直近nレースの脚質（通過順の位置取り・逃げ比率・失速率）と
        上がり3F（瞬発力）の傾向を集計する関数
        """
        grouped_df = (
            self.population.merge(
                self.horse_results, on=["horse_id"], suffixes=("", "_horse")
            )
            .query("date > date_horse")
            .sort_values("date_horse", ascending=False)
            .groupby(["race_id", "horse_id"])
        )
        merge_df = self.population.copy()
        for n_race in n_races:
            df = grouped_df.head(n_race).copy()
            df["is_nige"] = (df["running_style"] == 0).astype(int)
            agg_df = (
                df.groupby(["race_id", "horse_id"])
                .agg(
                    corner_position_ratio=("corner_position_ratio", "mean"),
                    agari_speed=("agari_speed", "mean"),
                    nige_rate=("is_nige", "mean"),
                    fade_rate=("is_faded_leader", "mean"),
                )
            ).add_suffix(f"_{n_race}races")
            merge_df = merge_df.merge(
                agg_df,
                on=["race_id", "horse_id"],
                how="left",
            )
        self.agg_horse_running_style_df = merge_df

    def agg_horse_aptitude(self, distance_range: int = 200):
        """
        馬の過去レースのうち、今回のレースと同じ条件だったものだけで成績を集計し、
        条件ごとの得意・不得意（適性）を表す特徴量を作る関数
        ・same_surface: 芝/ダート/障害が同じ
        ・same_distance: 芝ダが同じで、距離の差がdistance_range以内
        ・same_place: 競馬場が同じ（地方・海外のレースは対象外）
        ・same_ground: 馬場状態（良/稍重/重/不良）が同じ
        ・same_gate: 出走位置（内枠/中枠/外枠）が同じ
        ・same_season: 季節（春/夏/秋/冬）が同じ
        ・same_weather: 天候（晴/曇/雨/小雨/雪/小雪）が同じ
        """
        condition_cols = [
            "race_type", "course_len", "place", "ground_state", "weather", "umaban", "n_horses"
        ]
        # 今回のレースの馬番と頭数（出走取消などで着順のない馬は除かれている）
        current = self.results[["race_id", "horse_id", "umaban"]].copy()
        current["n_horses"] = current.groupby("race_id")["race_id"].transform("size")
        df = (
            self.population.merge(current, on=["race_id", "horse_id"])
            .merge(
                self.race_info[["race_id", "race_type", "course_len", "place", "ground_state", "weather"]],
                on="race_id",
            )
            .merge(
                self.horse_results[["horse_id", "date", "rank"] + condition_cols],
                on="horse_id",
                suffixes=("", "_horse"),
            )
            .query("date > date_horse")
        )
        df["is_top3"] = (df["rank"] <= 3).astype(int)
        for suffix in ["", "_horse"]:
            df[f"gate{suffix}"] = self._gate_band(df[f"umaban{suffix}"], df[f"n_horses{suffix}"])
            df[f"season{suffix}"] = self._season(df[f"date{suffix}"])

        same_surface = df["race_type"] == df["race_type_horse"]
        conditions = {
            "same_surface": same_surface,
            "same_distance": same_surface
            & ((df["course_len"] - df["course_len_horse"]).abs() <= distance_range),
            "same_place": df["place"] == df["place_horse"],
            "same_ground": df["ground_state"] == df["ground_state_horse"],
            "same_gate": (df["gate"] == df["gate_horse"]) & (df["gate"] >= 0),
            "same_season": df["season"] == df["season_horse"],
            "same_weather": (df["weather"] == df["weather_horse"]) & (df["weather"] >= 0),
        }

        merge_df = self.population.copy()
        for name, mask in conditions.items():
            agg_df = (
                df[mask]
                .groupby(["race_id", "horse_id"])
                .agg(
                    n_races=("rank", "size"),
                    rank_mean=("rank", "mean"),
                    top3_rate=("is_top3", "mean"),
                )
            ).add_prefix(f"{name}_")
            merge_df = merge_df.merge(agg_df, on=["race_id", "horse_id"], how="left")
            # その条件で走ったことがない馬は出走数0（着順・複勝率は不明なのでNaNのまま）
            merge_df[f"{name}_n_races"] = merge_df[f"{name}_n_races"].fillna(0).astype(int)
        self.agg_horse_aptitude_df = merge_df

    @staticmethod
    def _gate_band(umaban: pd.Series, n_horses: pd.Series) -> pd.Series:
        """
        馬番を頭数で割った位置から、内枠=0（前1/3）・中枠=1・外枠=2 に分ける関数
        馬番・頭数が不明な場合は-1
        """
        ratio = umaban / n_horses
        return pd.cut(ratio, [0, 1 / 3, 2 / 3, 1.0], labels=False).fillna(-1).astype(int)

    @staticmethod
    def _season(date: pd.Series) -> pd.Series:
        """
        日付から季節を 春(3〜5月)=0, 夏(6〜8月)=1, 秋(9〜11月)=2, 冬(12〜2月)=3 に分ける関数
        """
        return (pd.to_datetime(date).dt.month % 12 // 3 + 3) % 4

    def agg_pedigree(self):
        """
        血統（父・母父）と、父・母父の産駒の条件別成績（血統の適性）を集計する関数
        ・sire_surface: 父の産駒の、今回と同じ芝/ダート/障害での成績
        ・sire_distance: 父の産駒の、今回と同じ芝ダ・同じ距離帯での成績
        ・damsire_surface: 母父の産駒の、今回と同じ芝/ダート/障害での成績
        リークを防ぐため、今回のレースの日より前の産駒のレースだけを集計する
        """
        peds = self.peds[["horse_id", "sire_id", "damsire_id"]]

        # 産駒の過去レース（日ごとに累積した出走数・3着内数を作る）
        offspring = self.horse_results[
            ["horse_id", "date", "rank", "race_type", "course_len"]
        ].merge(peds, on="horse_id")
        offspring["date"] = pd.to_datetime(offspring["date"])
        offspring["distance_band"] = self._distance_band(offspring["course_len"])
        offspring["is_top3"] = (offspring["rank"] <= 3).astype(int)

        target = (
            self.population.merge(
                self.race_info[["race_id", "race_type", "course_len"]], on="race_id"
            )
            .merge(peds, on="horse_id", how="left")
        )
        target["date"] = pd.to_datetime(target["date"])
        target["distance_band"] = self._distance_band(target["course_len"])

        merge_df = target[["race_id", "date", "horse_id", "sire_id", "damsire_id"]].copy()
        for name, keys in [
            ("sire_surface", ["sire_id", "race_type"]),
            ("sire_distance", ["sire_id", "race_type", "distance_band"]),
            ("damsire_surface", ["damsire_id", "race_type"]),
        ]:
            cumulative = (
                offspring.groupby(keys + ["date"])
                .agg(n_races=("rank", "size"), n_top3=("is_top3", "sum"))
                .groupby(level=keys)
                .cumsum()
                .reset_index()
                .sort_values("date")
            )
            # 今回のレースの日より前で、一番新しい累積値を取る（当日は含めない）
            stats = pd.merge_asof(
                target.dropna(subset=[keys[0]]).sort_values("date")[
                    ["race_id", "horse_id", "date"] + keys
                ],
                cumulative,
                on="date",
                by=keys,
                allow_exact_matches=False,
            )
            stats[f"{name}_n_races"] = stats["n_races"].fillna(0).astype(int)
            stats[f"{name}_top3_rate"] = stats["n_top3"] / stats["n_races"]
            merge_df = merge_df.merge(
                stats[["race_id", "horse_id", f"{name}_n_races", f"{name}_top3_rate"]],
                on=["race_id", "horse_id"],
                how="left",
            )
        merge_df["date"] = merge_df["date"].dt.strftime("%Y-%m-%d")
        self.agg_pedigree_df = merge_df

    @staticmethod
    def _distance_band(course_len: pd.Series) -> pd.Series:
        """
        距離を 短距離(〜1400m)=0, マイル(〜1800m)=1, 中距離(〜2200m)=2, 長距離=3 に分ける関数
        """
        # 距離が不明（-1）の場合は-1にする
        return (
            pd.cut(course_len, [0, 1400, 1800, 2200, 10000], labels=False)
            .fillna(-1)
            .astype(int)
        )

    def agg_jockey_trainer_leading(self):
        """
        騎手・調教師の「前の年」の年度別成績を結合する関数
        その年の成績はレース時点では確定していないので、リークを防ぐため前年の成績を使う
        芝のレースなら芝の勝率、ダートならダートの勝率を surface_win_rate とする
        """
        merge_df = self.population.merge(
            self.results[["race_id", "horse_id", "jockey_id", "trainer_id"]],
            on=["race_id", "horse_id"],
        ).merge(self.race_info[["race_id", "race_type"]], on="race_id")
        merge_df["prev_year"] = pd.to_datetime(merge_df["date"]).dt.year - 1

        for id_col, prefix, leading in [
            ("jockey_id", "jockey", self.jockey_leading),
            ("trainer_id", "trainer", self.trainer_leading),
        ]:
            df = merge_df[["race_id", "horse_id", id_col, "prev_year", "race_type"]].merge(
                leading.rename(columns={"year": "prev_year"}),
                on=[id_col, "prev_year"],
                how="left",
            )
            # race_type: ダ=0, 芝=1（障害は芝・ダートどちらでもないのでNaN）
            df["surface_win_rate"] = df["turf_win_rate"].where(
                df["race_type"] == 1, df["dirt_win_rate"].where(df["race_type"] == 0)
            )
            df = df[
                ["race_id", "horse_id", "n_races", "win_rate", "top3_rate", "surface_win_rate", "prize"]
            ].set_index(["race_id", "horse_id"])
            df.columns = [f"{prefix}_{col}_prev" for col in df.columns]
            merge_df = merge_df.merge(df, left_on=["race_id", "horse_id"], right_index=True, how="left")

        self.agg_jockey_trainer_leading_df = merge_df.drop(
            columns=["jockey_id", "trainer_id", "race_type", "prev_year"]
        )

    def _past_races(self) -> pd.DataFrame:
        """
        今回のレース（population）と、その馬の今回より前の過去レースを結合したテーブルを返す関数
        過去レースは新しい順に並べる。過去レースの列には _horse が付く
        """
        return (
            self.population.merge(self.horse_results, on="horse_id", suffixes=("", "_horse"))
            .query("date > date_horse")
            .sort_values("date_horse", ascending=False)
        )

    def agg_speed_index(self, n_races: list[int] = [1, 3, 5], min_group_size: int = 30):
        """
        過去レースの走破速度・上がりの速さを、同じ条件のレースの平均と比べた指数（タイム指数）を集計する関数
        ・speed_index: (走破速度 - 同条件の平均) / 同条件の標準偏差
          同条件 = 競馬場・芝ダ障・距離・馬場状態が同じ（JRAのレースのみ。地方はNaN）
        ・agari_index: 上がり3Fの速さで同じように計算したもの
        ・rank_ratio: 着順 ÷ 頭数（頭数が違うレースの着順を比べやすくする）
        ・rank_diff: 勝ち馬との着差（秒）
        """
        hr = self.horse_results.copy()
        keys = ["place", "race_type", "course_len", "ground_state"]
        jra = hr["place"] >= 0
        if self.use_nar_index and "track" in hr:
            # 地方の競馬場も区別して指数を出す（track: JRA は place と同じ、地方は 100〜。海外は -1 で対象外）
            keys = ["track", "race_type", "course_len", "ground_state"]
            jra = hr["track"] >= 0
        for col, index_col in [("speed_kmh", "speed_index"), ("agari_speed", "agari_index")]:
            valid = jra & (hr[col] > 0)
            stats = hr[valid].groupby(keys)[col].agg(["mean", "std", "size"])
            stats = stats[stats["size"] >= min_group_size]
            merged = hr[keys].merge(stats, left_on=keys, right_index=True, how="left")
            hr[index_col] = ((hr[col] - merged["mean"]) / merged["std"]).where(valid)
        hr["rank_ratio"] = hr["rank"] / hr["n_horses"]
        hr["rank_diff"] = hr["rank_diff"].where(hr["rank_diff"] >= 0)

        past = (
            self.population.merge(
                hr[["horse_id", "date", "speed_index", "agari_index", "rank_ratio", "rank_diff"]],
                on="horse_id",
                suffixes=("", "_horse"),
            )
            .query("date > date_horse")
            .sort_values("date_horse", ascending=False)
        )
        grouped = past.groupby(["race_id", "horse_id"])
        merge_df = self.population.copy()
        for n_race in n_races:
            agg_df = (
                grouped.head(n_race)
                .groupby(["race_id", "horse_id"])[["speed_index", "agari_index", "rank_ratio", "rank_diff"]]
                .mean()
            ).add_suffix(f"_{n_race}races")
            merge_df = merge_df.merge(agg_df, on=["race_id", "horse_id"], how="left")
        # 直近5走で一番良かったタイム指数（能力の上限の目安）
        best_df = (
            grouped.head(5).groupby(["race_id", "horse_id"])[["speed_index"]].max()
        ).add_suffix("_max5races")
        merge_df = merge_df.merge(best_df, on=["race_id", "horse_id"], how="left")
        self.agg_speed_index_df = merge_df

    def agg_last_race_change(self):
        """
        前走から今回への変化を表す特徴量を作る関数
        ・interval_days: 前走からの日数（休み明けかどうか）
        ・distance_change: 今回の距離 - 前走の距離
        ・class_change: 今回のクラス - 前走のクラス（プラスなら昇級。どちらかが不明ならNaN）
        ・n_career_races: これまでの出走数
        """
        current = self.race_info[["race_id", "course_len", "race_class"]]
        past = self._past_races()
        # 過去レースの列で今回と名前がかぶるもの（距離・クラス）は、_horse を付けてから今回の値と結合する
        last = (
            past.groupby(["race_id", "horse_id"])
            .head(1)
            .rename(columns={"course_len": "course_len_horse", "race_class": "race_class_horse"})
            .merge(current, on="race_id")
        )
        last["interval_days"] = (pd.to_datetime(last["date"]) - pd.to_datetime(last["date_horse"])).dt.days
        last["distance_change"] = last["course_len"] - last["course_len_horse"]
        known_class = (last["race_class"] >= 0) & (last["race_class_horse"] >= 0)
        last["class_change"] = (last["race_class"] - last["race_class_horse"]).where(known_class)
        n_career = past.groupby(["race_id", "horse_id"]).size().rename("n_career_races")

        merge_df = (
            self.population.merge(
                last[["race_id", "horse_id", "interval_days", "distance_change", "class_change"]],
                on=["race_id", "horse_id"],
                how="left",
            )
            .merge(n_career, on=["race_id", "horse_id"], how="left")
        )
        merge_df["n_career_races"] = merge_df["n_career_races"].fillna(0).astype(int)
        self.agg_last_race_change_df = merge_df

    def agg_pace_profile(self, n_races: int = 5):
        """
        展開予想のために、各馬の「いつもの位置取り」を直近n_racesレースから集計する関数
        ・usual_position: 最初のコーナーの通過順位 ÷ 頭数 の平均（小さいほど前に行く馬）
        ・usual_nige_rate: 逃げた割合
        ・usual_front_rate: 逃げ・先行だった割合
        通過順位が記録されていないレース（-1）は集計から除く
        """
        hr = self.horse_results[["horse_id", "date", "corner_position_ratio", "running_style"]].copy()
        hr = hr[hr["corner_position_ratio"] >= 0]
        hr["is_nige"] = (hr["running_style"] == 0).astype(int)
        hr["is_front"] = hr["running_style"].isin([0, 1]).astype(int)
        past = (
            self.population.merge(hr, on="horse_id", suffixes=("", "_horse"))
            .query("date > date_horse")
            .sort_values("date_horse", ascending=False)
        )
        agg_df = (
            past.groupby(["race_id", "horse_id"])
            .head(n_races)
            .groupby(["race_id", "horse_id"])
            .agg(
                usual_position=("corner_position_ratio", "mean"),
                usual_nige_rate=("is_nige", "mean"),
                usual_front_rate=("is_front", "mean"),
            )
        )
        self.agg_pace_profile_df = self.population.merge(agg_df, on=["race_id", "horse_id"], how="left")

    @staticmethod
    def add_pace_features(features: pd.DataFrame) -> pd.DataFrame:
        """
        同じレースに出る馬の位置取りの組み合わせから、展開（ペース）を予想する特徴量を加える関数
        ・race_n_nige: 逃げ候補（逃げた割合が3割以上）の頭数。多いとハイペースになりやすい
        ・race_n_front: 先行候補（いつもの位置が前3割）の頭数
        ・race_front_mean: 出走馬のいつもの位置の平均（小さいほど前に行きたい馬が多い）
        ・expected_position: レース内でのいつもの位置の順位（0〜1。小さいほど前）
        ・nige_rivals: 自分以外の逃げ候補の頭数（逃げ馬にとってのライバル）
        ・is_sole_nige: 自分だけが逃げ候補（単騎逃げしやすい）
        """
        grouped = features.groupby("race_id")
        is_nige = (features["usual_nige_rate"] >= 0.3).astype(int)
        is_front = (features["usual_position"] <= 0.3).astype(int)
        pace = pd.DataFrame(index=features.index)
        pace["race_n_nige"] = is_nige.groupby(features["race_id"]).transform("sum")
        pace["race_n_front"] = is_front.groupby(features["race_id"]).transform("sum")
        pace["race_front_mean"] = grouped["usual_position"].transform("mean")
        pace["expected_position"] = grouped["usual_position"].rank(pct=True)
        pace["nige_rivals"] = pace["race_n_nige"] - is_nige
        pace["is_sole_nige"] = ((is_nige == 1) & (pace["race_n_nige"] == 1)).astype(int)
        return pd.concat([features, pace], axis=1)

    @staticmethod
    def add_race_relative(features: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
        """
        同じレースに出る馬どうしで比べた特徴量を加える関数
        ・{col}_race_rank: レース内での順位を0〜1にしたもの（小さいほど値が小さい）
        ・{col}_race_diff: レース内の平均との差
        """
        grouped = features.groupby("race_id")
        relative = {}
        for col in cols:
            relative[f"{col}_race_rank"] = grouped[col].rank(pct=True)
            relative[f"{col}_race_diff"] = features[col] - grouped[col].transform("mean")
        # 列を1つずつ足すと遅くなるので、まとめて結合する
        return pd.concat([features, pd.DataFrame(relative)], axis=1)

    def create_features(self):
        """
        特徴量作成処理を実行し、populationテーブルにすべての特徴量を結合する
        """
        self.agg_horse_n_races()
        self.agg_horse_running_style()
        self.agg_horse_aptitude()
        self.agg_pedigree()
        self.agg_jockey_trainer_leading()
        self.agg_speed_index()
        self.agg_last_race_change()
        self.agg_pace_profile()
        features =(
            self.population.merge(self.results, on=["race_id", "horse_id"])
            .merge(self.race_info, on=["race_id", "date"])
            .merge(
                self.agg_horse_n_races_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_horse_running_style_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_horse_aptitude_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_pedigree_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_jockey_trainer_leading_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_speed_index_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_last_race_change_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
            .merge(
                self.agg_pace_profile_df,
                on=["race_id", "date", "horse_id"],
                how="left",
            )
        )
        features = self.add_race_relative(features, RACE_RELATIVE_COLS)
        features = self.add_pace_features(features)
        features.to_csv(self.output_dir / self.output_filename, sep="\t", index=None)
        return features