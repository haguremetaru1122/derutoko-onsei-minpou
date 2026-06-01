#!/usr/bin/env python
"""
民法でるトコ 画像→テキスト変換スクリプト（自動リトライ版）
使い方: python extract_minpou.py <開始番号> <終了番号> <出力txtパス>
例:    python extract_minpou.py 15 532 v3_data/minpou_raw.txt

- レートリミットに当たったら32分待ってリトライ
- バッチごとにファイルへ書き出し（中断しても途中から再開可能）
- 再実行すると自動で続きから再開
"""
import sys, re, subprocess, time
from pathlib import Path
from datetime import datetime, timedelta

IMAGE_DIR    = Path("G:/マイドライブ/民法でるトコ/画像")
CLAUDE_CMD   = r"C:\Users\RIKU\AppData\Roaming\npm\claude.cmd"
ADD_DIR      = r"G:\マイドライブ\民法でるトコ\画像"
WAIT_MINUTES = 32
MAX_RETRIES  = 30

SYSTEM_PROMPT = (
    "あなたはテキスト抽出専用AIです。"
    "指定された画像ファイルのテキストをそのまま出力するだけです。"
    "説明・コメント・キャラクター口調は一切不要。テキストのみ出力してください。"
)

EXTRACT_PROMPT_TEMPLATE = """\
以下の画像ファイルを読み取れ。左ページ（偶数）に問題、右ページ（奇数）に解答がある。

{paths}

【出力フォーマット（厳守）】
各問題をQ番号順に並べ、必ずこの順番で1問ずつ出力すること：

Chapter見出し    → Chapter{{番号}} {{タイトル}}
Section見出し    → Section{{番号}} {{タイトル}}
サブセクション見出し → {{番号}} {{タイトル}}
問題             → Q{{番号}} {{問題文（そのまま）}}
正誤（単独1行）  → ○なら「正しい」、×なら「誤り」
解説             → A{{番号}} {{解説文（そのまま、○×記号は除く）}}
One Pointボックス → One Point {{タイトル}}
                   本文1行目
                   本文2行目

【重要】
- Q1→正しい/誤り→A1、Q2→正しい/誤り→A2 の順で交互に出力
- 解説の先頭にある○や×の記号は除く（別行に「正しい」「誤り」で出力済みのため）
- 文字は一切変えず、そのまま書き写す
- 法令番号（民法99条1項 等）はそのまま残す
- One Pointボックスの内容も全部含める
- 読み取りに自信がない箇所には行末に【要確認】を付ける
- ページのヘッダー・フッター・ページ番号は出力しない
- Part扉ページ（「Part N タイトル」のみのページ）はスキップする
- 各問の間は空行を1行入れる
- テキストのみ出力。説明・コメント不要。
"""


def log(msg: str):
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


def extract_batch_with_retry(image_nums: list) -> str:
    paths_str = "\n".join(
        str(IMAGE_DIR / f"民法でるトコ - {n}.jpg")
        for n in image_nums
    )
    prompt = EXTRACT_PROMPT_TEMPLATE.format(paths=paths_str)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            result = subprocess.run(
                [CLAUDE_CMD, "-p",
                 "--add-dir", ADD_DIR,
                 "--allowedTools", "Read",
                 "--append-system-prompt", SYSTEM_PROMPT],
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=180,
            )
        except subprocess.TimeoutExpired:
            log(f"  タイムアウト（試行{attempt}）。10分待って再試行...")
            time.sleep(600)
            continue

        stdout = result.stdout.strip()
        stderr = result.stderr.strip()

        if "You've hit your limit" in stdout or "You've hit your limit" in stderr:
            resume_at = datetime.now() + timedelta(minutes=WAIT_MINUTES)
            log(f"  レートリミット到達（試行{attempt}/{MAX_RETRIES}）")
            log(f"  {WAIT_MINUTES}分待機... 再開予定: {resume_at.strftime('%H:%M')}")
            time.sleep(WAIT_MINUTES * 60)
            continue

        if result.returncode not in (0, 255):
            log(f"  警告: exit={result.returncode}")

        return stdout

    log(f"  [エラー] {MAX_RETRIES}回リトライしても失敗。スキップします。")
    return ""


def normalize_format(text: str) -> str:
    lines  = text.splitlines()
    result = []
    i      = 0
    while i < len(lines):
        line = lines[i]
        result.append(line)
        if re.match(r'^Q\d+\s', line):
            j = i + 1
            while j < len(lines) and lines[j].strip() == '':
                j += 1
            if j < len(lines) and lines[j].strip() in ('正しい', '誤り'):
                result.append(lines[j])
                i = j + 1
                while i < len(lines) and lines[i].strip() == '':
                    i += 1
                continue
        i += 1
    return "\n".join(result)


def quality_check(text: str):
    lines    = text.splitlines()
    warnings = []
    q_nums   = []
    a_nums   = []
    for i, line in enumerate(lines):
        m = re.match(r'^Q(\d+)\s', line)
        if m:
            q_nums.append(int(m.group(1)))
        m = re.match(r'^A(\d+)\s', line)
        if m:
            a_nums.append(int(m.group(1)))
        if re.match(r'^Q\d+\s', line):
            j = i + 1
            while j < len(lines) and lines[j].strip() == '':
                j += 1
            if j < len(lines) and lines[j].strip() not in ('正しい', '誤り'):
                warnings.append(
                    f"Q{q_nums[-1]}の次に「正しい/誤り」がない → 「{lines[j].strip()[:40]}」"
                )
        if '【要確認】' in line:
            warnings.append(f"行{i+1}: AIが自信なし → {line.strip()[:60]}")
    if q_nums != a_nums:
        warnings.append(f"Q番号とA番号が不一致: Q={q_nums[:10]}... / A={a_nums[:10]}...")
    for nums, label in [(q_nums, 'Q'), (a_nums, 'A')]:
        for j in range(1, len(nums)):
            if nums[j] != nums[j - 1] + 1:
                warnings.append(f"{label}番号が飛んでいる: {nums[j-1]} → {nums[j]}")
    return warnings


def main():
    if len(sys.argv) < 4:
        print("使い方: python extract_minpou.py <開始番号> <終了番号> <出力txtパス>")
        print("例:    python extract_minpou.py 15 532 v3_data/minpou_raw.txt")
        sys.exit(1)

    start    = int(sys.argv[1])
    end      = int(sys.argv[2])
    out_path = Path(sys.argv[3])
    progress_path = Path(str(out_path) + ".progress")

    out_path.parent.mkdir(exist_ok=True)

    last_done = start - 1
    if progress_path.exists():
        try:
            last_done = int(progress_path.read_text().strip())
            log(f"前回の続きから再開: 画像{last_done + 1}〜{end}")
        except Exception:
            pass
    else:
        log(f"画像 {start}〜{end} ({end - start + 1}枚) を処理開始")

    PAIR_SIZE   = 2
    all_nums    = list(range(start, end + 1))
    total_pairs = -(-len(all_nums) // PAIR_SIZE)
    file_mode   = "a" if last_done >= start else "w"

    for i in range(0, len(all_nums), PAIR_SIZE):
        batch    = all_nums[i:i + PAIR_SIZE]
        pair_num = i // PAIR_SIZE + 1

        if batch[-1] <= last_done:
            continue

        log(f"[{pair_num}/{total_pairs}] 画像 {batch[0]}〜{batch[-1]} 処理中...")
        text = extract_batch_with_retry(batch)

        if text:
            normalized = normalize_format(text)
            with open(out_path, file_mode, encoding="utf-8") as f:
                if file_mode == "a":
                    f.write("\n\n")
                f.write(normalized)
            file_mode = "a"
            log(f"  → {len(text)}文字 取得・保存済み")
        else:
            log(f"  警告: 出力が空でした（スキップ）")

        progress_path.write_text(str(batch[-1]))
        last_done = batch[-1]

    log("全バッチ完了。品質チェック中...")
    full_text = out_path.read_text(encoding="utf-8")
    warnings  = quality_check(full_text)

    separator = "\n\n" + "=" * 50 + "\n"
    if warnings:
        footer  = separator
        footer += "⚠️  要確認箇所（ここだけ原本の画像と照合してください）\n"
        footer += "=" * 50 + "\n"
        for w in warnings:
            footer += f"  • {w}\n"
    else:
        footer  = separator
        footer += "✅  自動チェック: 問題なし\n"
        footer += "=" * 50 + "\n"

    with open(out_path, "a", encoding="utf-8") as f:
        f.write(footer)

    log(f"[完了] 保存: {out_path}")
    if warnings:
        log(f"[警告] 要確認箇所が {len(warnings)} 件あります（ファイル末尾に記載）")
        progress_path.unlink(missing_ok=True)
    else:
        log("[OK] 自動チェック: 問題なし")
        progress_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
