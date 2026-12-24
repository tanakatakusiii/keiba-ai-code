"""
Unity の再生用ビルドで、G1の「実際の展開」を録画して動画にするスクリプト

前準備:
    1. py -3.14 build_site.py        → site/unity/race_replay.json ができる
    2. Unity で Keiba > 再生用ビルドを作る（または batchmode で ReplayBuild.Build）
使い方（keiba/keiba/site で実行）:
    py -3.14 make_videos.py                  # race_replay.json の全レース
    py -3.14 make_videos.py --race 202605050211
    py -3.14 build_site.py                   # 動画を読み込んでサイトを作り直す
録画中はUnityのウィンドウが開きます（レースの長さ+数秒）。閉じないこと。
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

import imageio_ffmpeg

SITE = Path(__file__).resolve().parent
REPLAY_JSON = SITE / "unity" / "race_replay.json"
PLAYER = SITE.parent.parent.parent / "horse_project" / "Build" / "KeibaReplay" / "KeibaReplay.exe"
FRAMES = SITE / "unity" / "frames"
VIDEOS = SITE / "out" / "videos"
W, H, FPS = 960, 540, 30


def record(race_id: int, mode: str) -> Path:
    out = FRAMES / f"{race_id}_{mode}"
    shutil.rmtree(out, ignore_errors=True)
    cmd = [str(PLAYER), "-replay", str(REPLAY_JSON), "-race", str(race_id), "-mode", mode,
           "-record", str(out), "-fps", str(FPS), "-screen-width", str(W), "-screen-height", str(H),
           "-screen-fullscreen", "0", "-logFile", str(SITE / "unity" / f"player_{race_id}_{mode}.log")]
    print(" ".join(cmd))
    subprocess.run(cmd, check=False, timeout=600)
    n = len(list(out.glob("*.jpg")))
    print(f"  {mode}: {n} frames")
    if n == 0:
        raise RuntimeError(f"録画できませんでした。ログ: player_{race_id}_{mode}.log")
    return out


def encode(race_id: int, act_dir: Path):
    """実際の展開の連番画像を、そのままH.264の動画にする"""
    VIDEOS.mkdir(parents=True, exist_ok=True)
    out = VIDEOS / f"{race_id}.mp4"
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
           "-framerate", str(FPS), "-i", str(act_dir / "f%05d.jpg"),
           "-c:v", "libx264", "-preset", "slow", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           str(out)]
    subprocess.run(cmd, check=True)
    print(f"  -> {out} ({out.stat().st_size / 1e6:.1f} MB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", nargs="*")
    ap.add_argument("--keep-frames", action="store_true")
    args = ap.parse_args()
    if not PLAYER.exists():
        raise SystemExit(f"再生用ビルドがありません: {PLAYER}（Unity の Keiba > 再生用ビルドを作る）")
    races = json.loads(REPLAY_JSON.read_text(encoding="utf-8"))["races"]
    ids = [r["race_id"] for r in races if not args.race or str(r["race_id"]) in args.race]
    for rid in ids:
        print(f"race {rid}")
        a = record(rid, "act")
        encode(rid, a)
        if not args.keep_frames:
            shutil.rmtree(a, ignore_errors=True)


if __name__ == "__main__":
    main()
