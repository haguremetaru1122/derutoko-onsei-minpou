"""
民法でるトコ テキスト論理チェックスクリプト
確認項目：
1. 【要確認】マーク
2. Q/A番号の対応
3. 正しい/誤りがQの直後にあるか
4. A説明文が途中で切れていないか
"""
import re
import sys
import io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

VERDICT_WORDS  = {"正しい", "誤り"}
VALID_ENDINGS  = ("。", "）", ")", "」", "』", "…", "ます", "ません", "でした", "ない",
                  "ある", "です", "できる", "いる", "なる", "する", "よう", "こと",
                  "登記", "情報", "権利", "申請", "有効", "無効", "解除", "取消")

def check_file(filepath):
    path   = Path(filepath)
    lines  = path.read_text(encoding="utf-8").splitlines()
    issues = []
    i      = 0
    q_num  = None

    while i < len(lines):
        line = lines[i].strip()

        if "【要確認】" in line and not line.startswith("✅") and not line.startswith("•") and "修正済み" not in line:
            issues.append(f"  行{i+1}: 【要確認】マーク → {line[:80]}")

        m_q = re.match(r'^Q(\d+)\s', line)
        if m_q:
            q_num = int(m_q.group(1))
            j = i + 1
            while j < len(lines) and lines[j].strip() == "":
                j += 1
            if j < len(lines):
                next_line = lines[j].strip()
                if next_line not in VERDICT_WORDS:
                    issues.append(f"  行{i+1}: Q{q_num} の直後に正しい/誤りがない → 次行=「{next_line[:40]}」")
            i += 1
            continue

        m_a = re.match(r'^A(\d+)\s', line)
        if m_a:
            a_num = int(m_a.group(1))
            if q_num is not None and a_num != q_num:
                issues.append(f"  行{i+1}: Q{q_num}→A{a_num} 番号ズレ")
            block_end = line
            k = i + 1
            while k < len(lines):
                nxt = lines[k].strip()
                if nxt == "" or re.match(r'^Q\d+\s', nxt) or re.match(r'^A\d+\s', nxt) \
                        or nxt.startswith("One Point") or re.match(r'^\d+\s', nxt):
                    break
                block_end = nxt
                k += 1
            if block_end and not any(block_end.endswith(e) for e in VALID_ENDINGS):
                issues.append(f"  行{i+1}: A{a_num} 説明文が途中切れの可能性 → 末尾=「...{block_end[-30:]}」")
            i += 1
            continue

        i += 1

    return issues


def main():
    files = [
        r"C:\Users\RIKU\でるとこ音声ブック_民法\v3_data\minpou_raw_fixed.txt",
    ]
    total_issues = 0
    for f in files:
        print(f"\n{'='*60}")
        print(f"ファイル: {Path(f).name}")
        print('='*60)
        issues = check_file(f)
        total_issues += len(issues)
        if issues:
            print(f"⚠️  問題 {len(issues)} 件：")
            for issue in issues:
                print(issue)
        else:
            print("✅ 問題なし")

    print(f"\n合計: {total_issues} 件")

if __name__ == "__main__":
    main()
