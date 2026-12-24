"""
v3_0_8 の前処理と特徴量を、common の生データから作り直すスクリプト（v3_0_8/src で実行）
    py -3.14 ..\exp\rebuild.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import pandas as pd  # noqa: E402

import preprocessig  # noqa: E402
from feature_engineering import FeatureCreator  # noqa: E402

preprocessig.process_results()
preprocessig.process_horse_results()
preprocessig.process_info_results()
preprocessig.process_leading("jockey_leading.csv", "jockey_id")
preprocessig.process_leading("trainer_leading.csv", "trainer_id")
FeatureCreator().create_features()
f = pd.read_csv(Path("..", "data", "02features", "features.csv"), sep="\t", usecols=["race_id", "date", "course_len"])
print(f"features: {f['race_id'].nunique()}レース {len(f)}頭 最後 {f['date'].max()} 距離が-1の割合 {(f['course_len'] == -1).mean():.4f}", flush=True)
