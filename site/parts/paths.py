"""
入力・出力の場所と、全体で使う設定（build_site.py から使う）
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RAWDF = ROOT / "common" / "data" / "rawdf"
RACE_HTML = ROOT / "common" / "data" / "html" / "race"
RESULT_HTML = ROOT / "common" / "data" / "html" / "result_page"
MODEL = "v3_0_8"
PRED_DIR = ROOT / MODEL / "data" / "05predict"
EVAL_CSV = ROOT / MODEL / "data" / "03train" / "evaluation.csv"
PAST_DAYS = 31         # 終わったレースは、直近この日数だけ載せる
SITE = Path(__file__).resolve().parent.parent
CACHE = SITE / "cache"
OUT = SITE / "out"
PLACE = {"01": "札幌", "02": "函館", "03": "福島", "04": "新潟", "05": "東京",
         "06": "中山", "07": "中京", "08": "京都", "09": "阪神", "10": "小倉"}
