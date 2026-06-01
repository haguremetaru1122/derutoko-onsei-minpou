#!/usr/bin/env python
"""
verify_verdicts_minpou.py - 民法でるトコ 正誤判定 照合スクリプト

使い方:
  python verify_verdicts_minpou.py              # 全画像(15〜532)チェック
  python verify_verdicts_minpou.py 15 100       # 画像15〜100のみ
  python verify_verdicts_minpou.py --resume     # 前回の中断地点から再開
"""

import sys, re, subprocess, json, time, argparse
from pathlib import Path
import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

IMAGE_DIR   = Path("G:/マイドライブ/民法でるトコ/画像")
CLAUDE_CMD  = r"C:\Users\RIKU\AppData\Roaming\npm\claude.cmd"
ADD_DIR     = r"G:\マイドライブ\民法でるトコ\画像"
DATA_DIR    = Path("C:/Users/RIKU/でるとこ音声ブック_民法/v3_data")
CACHE_FILE  = Path("C:/Users/RIKU/でるとこ音声ブック_民法/verify_cache_minpou.json")
REPORT_FILE = Path("C:/Users/RIKU/でるとこ音声ブック_民法/verify_report_minpou.txt")

VERIFY_PROMPT = """\
以下の画像ファイルを読み取れ。

{paths}

【出力ルール（必ず守れ）】
- 各問について「Q数字 正しい」または「Q数字 誤り」を1問1行で出力する
- 問題文・解説・章タイトル・見出しは一切出力しない
- ○ → 正しい、× → 誤り
- Part扉ページ・空白ページはスキップ（出力なし）
- 出力例:
  Q1 正しい
  Q2 誤り
  Q3 正しい
"""

RETRY_WAIT_MIN = 32
MAX_RETRIES    = 30


def recheck_pair(n: int) -> tuple:
    paths_str = "\n".join(
        str(IMAGE_DIR / f"民法でるトコ - {i}.jpg")
        for i in [n, n + 1]
    )
    prompt = VERIFY_PROMPT.format(paths=paths_str)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            result = subprocess.run(
                [CLAUDE_CMD, "-p",
                 "--add-dir", ADD_DIR,
                 "--allowedTools", "Read"],
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=180,
            )
        except subprocess.TimeoutExpired:
            print(f"\n  タイムアウト（試行{attempt}/{MAX_RETRIES}）→ 30秒後にリトライ")
            time.sleep(30)
            continue

        stdout = result.stdout.strip()
        stderr = result.stderr.strip()

        if "You've hit your limit" in stdout or "You've hit your limit" in stderr:
            resume_at = datetime.datetime.now() + datetime.timedelta(minutes=RETRY_WAIT_MIN)
            print(f"\n  レートリミット（試行{attempt}/{MAX_RETRIES}）"
                  f" → {RETRY_WAIT_MIN}分待機... 再開予定: {resume_at.strftime('%H:%M')}")
            time.sleep(RETRY_WAIT_MIN * 60)
            continue

        verdicts = []
        for line in stdout.splitlines():
            line = line.strip()
            m = re.match(r'^Q(\d+)\s+(正しい|誤り)', line)
            if m:
                verdicts.append((int(m.group(1)), m.group(2)))

        return verdicts, result.returncode, stdout

    return [], 1, ""


def parse_existing_verdicts(start: int = 15, end: int = 532) -> list:
    all_files = [
        ("minpou_raw.txt", 15, 532),
    ]
    files = [(f, s, e) for f, s, e in all_files if s <= end and e >= start]
    all_verdicts = []
    for fname, _s, _e in files:
        fp = DATA_DIR / fname
        if not fp.exists():
            print(f"  ⚠ ファイルが見つかりません: {fp}")
            continue
        lines = fp.read_text(encoding="utf-8").splitlines()
        count_before = len(all_verdicts)
        for i, line in enumerate(lines):
            if line.startswith("===") or line.startswith("⚠") or line.startswith("✅"):
                break
            m = re.match(r'^Q(\d+)\s', line)
            if m:
                q_num = int(m.group(1))
                j = i + 1
                while j < len(lines) and lines[j].strip() == '':
                    j += 1
                if j < len(lines) and lines[j].strip() in ('正しい', '誤り'):
                    all_verdicts.append((q_num, lines[j].strip(), fname))
        added = len(all_verdicts) - count_before
        print(f"  {fname}: {added}問")
    return all_verdicts


def main():
    parser = argparse.ArgumentParser(description="民法でるトコ 正誤判定 照合スクリプト")
    parser.add_argument("start",   nargs="?", type=int, default=15)
    parser.add_argument("end",     nargs="?", type=int, default=532)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--sleep",  type=float, default=5.0)
    args = parser.parse_args()

    start = args.start
    end   = args.end
    # extractと同じペアリング（奇数スタート）に合わせる
    if start % 2 == 0:
        start -= 1

    print(f"=== 民法でるトコ 正誤判定 照合スクリプト ===")
    print(f"対象画像: {start}〜{end} ({(end - start + 2) // 2} ペア)")

    cache: dict = {}
    if CACHE_FILE.exists():
        try:
            cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            if args.resume:
                print(f"キャッシュから {len(cache)} ペア分を読み込みました")
        except Exception:
            cache = {}

    print("【既存テキスト解析】")
    existing = parse_existing_verdicts(start, end)
    print(f"  合計: {len(existing)}問\n")

    pairs       = list(range(start, end, 2))
    total_pairs = len(pairs)

    print("【再確認 実行】")
    all_rechecked: list = []
    errors_on_recheck   = []

    for idx, n in enumerate(pairs):
        key = str(n)
        if args.resume and key in cache:
            pair_verdicts = [(int(q), v) for q, v in cache[key]]
            print(f"  [{idx+1}/{total_pairs}] 画像{n}-{n+1}: キャッシュ ({len(pair_verdicts)}問)")
        else:
            print(f"  [{idx+1}/{total_pairs}] 画像{n}-{n+1} 確認中...", end="", flush=True)
            pair_verdicts, exitcode, raw = recheck_pair(n)
            if exitcode not in (0, 255):
                errors_on_recheck.append(f"画像{n}-{n+1}: exit={exitcode}")
            if not pair_verdicts:
                errors_on_recheck.append(f"画像{n}-{n+1}: 出力ゼロ (raw={raw[:100]!r})")
            print(f" {len(pair_verdicts)}問" + (" ⚠" if not pair_verdicts else ""))

            cache[key] = pair_verdicts
            CACHE_FILE.write_text(
                json.dumps(cache, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            if idx < total_pairs - 1:
                time.sleep(args.sleep)

        for q_num, verdict in pair_verdicts:
            all_rechecked.append((q_num, verdict, n))

    print(f"\n  再確認完了: {len(all_rechecked)}問\n")

    print("【照合】")
    existing_slice = existing[:]
    min_len        = min(len(existing_slice), len(all_rechecked))
    mismatches     = []
    count_match    = 0

    if len(existing_slice) != len(all_rechecked):
        print(f"  ⚠ 問題数が異なります: 既存={len(existing_slice)}, 再確認={len(all_rechecked)}")
        print(f"    （照合は {min_len} 問分だけ行います）")

    for pos in range(min_len):
        eq, ev, efile = existing_slice[pos]
        rq, rv, rimg  = all_rechecked[pos]
        if ev == rv:
            count_match += 1
        else:
            mismatches.append({
                "position":         pos + 1,
                "image_pair":       f"{rimg}-{rimg+1}",
                "q_num_existing":   eq,
                "q_num_recheck":    rq,
                "existing_verdict": ev,
                "recheck_verdict":  rv,
                "file":             efile,
            })

    print(f"  一致: {count_match}問 / 不一致: {len(mismatches)}問")

    if mismatches:
        print(f"\n❌ {len(mismatches)} 件の不一致:")
        for m in mismatches:
            print(f"  位置{m['position']:>4}: 画像{m['image_pair']:>8}  "
                  f"Q{m['q_num_recheck']:>3}  "
                  f"既存: {m['existing_verdict']}  →  再確認: {m['recheck_verdict']}"
                  f"  ({m['file']})")
    else:
        print(f"\n✅ 全 {count_match} 問の正誤判定が一致！")

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write(f"民法でるトコ 正誤判定 照合レポート\n")
        f.write(f"実行日時: {now}\n")
        f.write(f"対象画像: {start}〜{end}\n")
        f.write(f"一致: {count_match}問  不一致: {len(mismatches)}問\n\n")
        if mismatches:
            f.write("=" * 50 + "\n")
            for m in mismatches:
                f.write(f"位置 {m['position']}\n")
                f.write(f"  画像ペア : {m['image_pair']}\n")
                f.write(f"  既存     : Q{m['q_num_existing']} → {m['existing_verdict']}\n")
                f.write(f"  再確認   : Q{m['q_num_recheck']} → {m['recheck_verdict']}\n\n")
        else:
            f.write("✅ 全問一致。正誤判定に誤りは検出されませんでした。\n")

    print(f"\n結果保存: {REPORT_FILE}")


if __name__ == "__main__":
    main()
