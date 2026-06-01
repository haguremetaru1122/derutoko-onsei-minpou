"""
verifyキャッシュを使って minpou_raw.txt の正誤判定を修正するスクリプト
verify_cache_minpou.json の正誤判定で既存テキストを上書きする
"""
import re, json
from pathlib import Path

CACHE_FILE  = Path("C:/Users/RIKU/でるとこ音声ブック_民法/verify_cache_minpou.json")
RAW_FILE    = Path("C:/Users/RIKU/でるとこ音声ブック_民法/v3_data/minpou_raw.txt")
OUTPUT_FILE = Path("C:/Users/RIKU/でるとこ音声ブック_民法/v3_data/minpou_raw_fixed.txt")

# verifyキャッシュから正誤判定を順番に並べる（奇数スタート順）
cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
correct_verdicts = []
for pair_start in sorted(int(k) for k in cache.keys()):
    for q_num, verdict in cache[str(pair_start)]:
        correct_verdicts.append(verdict)

print(f"verifyキャッシュ: {len(correct_verdicts)}問")

# minpou_raw.txt を読んで正誤判定行を差し替える
lines = RAW_FILE.read_text(encoding="utf-8").splitlines()

fixed_lines = []
verdict_idx = 0
prev_was_q  = False
fixed_count = 0
error_count = 0

for line in lines:
    stripped = line.strip()

    # フッター（===以降）はそのまま
    if stripped.startswith("===") or stripped.startswith("⚠") or stripped.startswith("✅"):
        fixed_lines.append(line)
        continue

    # Q行を検出
    if re.match(r'^Q\d+\s', stripped):
        prev_was_q = True
        fixed_lines.append(line)
        continue

    # 正誤判定行（Q行の直後）
    if stripped in ("正しい", "誤り") and prev_was_q:
        if verdict_idx < len(correct_verdicts):
            correct = correct_verdicts[verdict_idx]
            if stripped != correct:
                fixed_lines.append(correct)
                fixed_count += 1
            else:
                fixed_lines.append(line)
            verdict_idx += 1
        else:
            fixed_lines.append(line)
            error_count += 1
        prev_was_q = False
        continue

    # それ以外
    if stripped:
        prev_was_q = False
    fixed_lines.append(line)

OUTPUT_FILE.write_text("\n".join(fixed_lines), encoding="utf-8")

print(f"修正した正誤: {fixed_count}件")
print(f"照合済み正誤: {verdict_idx}問")
print(f"範囲外エラー: {error_count}件")
print(f"保存: {OUTPUT_FILE}")
