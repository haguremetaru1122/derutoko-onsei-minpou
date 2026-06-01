#!/usr/bin/env python
"""
民法でるトコ音声ブック 全MP3結合スクリプト
目次順に全MP3を1ファイルに結合してGoogleドライブへコピー
"""
import sys, shutil
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path

AUDIO_DIR = Path("C:/Users/RIKU/でるとこ音声ブック_民法/v3_data/audio")
OUTPUT    = Path("C:/Users/RIKU/でるとこ音声ブック_民法/v3_data/でるとこ民法_フル.mp3")
DRIVE_DIR = Path("G:/マイドライブ/でるとこ音声ブック")

EXCLUDE = {"test_dual_voice.mp3"}

# 音声生成後にファイル名を確認して更新する（今はminpouプレフィックスのみ）
PREFIX_ORDER = [
    "minpou_raw",
]

def sort_key(p):
    name = p.name
    for i, prefix in enumerate(PREFIX_ORDER):
        if name.startswith(prefix):
            # サブセクション番号（_NNN_）でソート
            return (i, name)
    return (99, name)

mp3_files = sorted(
    [f for f in AUDIO_DIR.glob("*.mp3") if f.name not in EXCLUDE],
    key=sort_key
)

print(f"結合対象: {len(mp3_files)} ファイル")
for f in mp3_files:
    print(f"  {f.name}")

if not mp3_files:
    print("MP3ファイルが見つかりません。音声生成を先に実行してください。")
    sys.exit(1)

print("\n結合中...")
with open(OUTPUT, 'wb') as out:
    for mp3 in mp3_files:
        out.write(mp3.read_bytes())

size_mb = OUTPUT.stat().st_size / (1024 * 1024)
print(f"完了: {OUTPUT.name} ({size_mb:.1f}MB)")

print(f"\nGoogleドライブへコピー中...")
DRIVE_DIR.mkdir(parents=True, exist_ok=True)
dst = DRIVE_DIR / OUTPUT.name
shutil.copy2(OUTPUT, dst)
print(f"コピー完了: {dst}")
