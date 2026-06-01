#!/usr/bin/env python
"""
民法でるトコ音声ブック バッチ音声生成
全rawファイルをサブセクション単位でMP3化する
"""
import re, json, time, wave, struct, io
import requests, lameenc
from pathlib import Path

VOICEVOX_URL = "http://localhost:50021"
SPEAKERS     = [3, 126]   # 交互使用: ずんだもん / 里石ユカ つぼみ
SENTENCE_GAP = 0.5        # 。の後
CLAUSE_GAP   = 0.3        # 、の後
BASE_DIR     = Path("C:/Users/RIKU/でるとこ音声ブック_民法/v3_data")
OUTPUT_DIR   = BASE_DIR / "audio"
OUTPUT_DIR.mkdir(exist_ok=True)

RAW_FILES = [
    "minpou_raw.txt",
]


# ── テキスト処理 ──────────────────────────────────────────

def strip_citations(text):
    text = re.sub(r'[（(][^）)]*[）)]', '', text)
    text = re.sub(r'。{2,}', '。', text)
    return text.strip()

def add_natural_pauses(text, interval=20):
    BREAK_AFTER = frozenset('はがをにでもとか')
    RETRO_CAP   = interval - 5
    result, since, need_break, last_pos = [], 0, False, None
    for ch in text:
        if ch in '、。':
            if need_break and last_pos is not None:
                result.insert(last_pos, '、')
            result.append(ch)
            since, need_break, last_pos = 0, False, None
        else:
            result.append(ch)
            since += 1
            if ch in BREAK_AFTER:
                if need_break or since >= interval:
                    result.append('、')
                    since, need_break, last_pos = 0, False, None
                elif since <= RETRO_CAP:
                    last_pos = len(result)
            elif since >= interval:
                need_break = True
    return ''.join(result)


# ── rawファイルのパース（サブセクション分割） ─────────────

def parse_raw(path):
    """rawファイルを解析してサブセクションごとのチャンクリストを返す"""
    lines = [l.strip() for l in Path(path).read_text(encoding='utf-8').splitlines()]

    chunks = []
    cur = dict(chapter_num=None, chapter=None,
               section_num=None, section=None,
               subsection_num=None, subsection=None,
               qa_pairs=[], onepoints=[])
    cur_q = cur_correct = cur_q_num = None
    in_onepoint = False
    cur_op_title = None
    cur_op_body = []

    def flush_onepoint():
        nonlocal in_onepoint, cur_op_title, cur_op_body
        if in_onepoint and cur_op_title:
            cur['onepoints'].append((len(cur['qa_pairs']), cur_op_title, cur_op_body[:]))
        in_onepoint = False
        cur_op_title = None
        cur_op_body = []

    def new_subsection(num, name):
        nonlocal cur
        flush_onepoint()
        if cur['qa_pairs']:
            chunks.append(cur)
        cur = dict(chapter_num=cur['chapter_num'], chapter=cur['chapter'],
                   section_num=cur['section_num'], section=cur['section'],
                   subsection_num=num, subsection=name,
                   qa_pairs=[], onepoints=[])

    for line in lines:
        if not line:
            continue
        m = re.match(r'^Chapter(\d+)\s+(.+)', line)
        if m:
            cur['chapter_num'], cur['chapter'] = int(m.group(1)), m.group(2); continue
        m = re.match(r'^Section(\d+)\s+(.+)', line)
        if m:
            cur['section_num'], cur['section'] = int(m.group(1)), m.group(2); continue
        m = re.match(r'^Q(\d+)\s*[　\s]?\s*(.+)', line)
        if m:
            flush_onepoint()
            cur_q_num = int(m.group(1))
            cur_q = m.group(2); continue
        if line in ('正しい', '誤り'):
            cur_correct = line; continue
        m = re.match(r'^A(\d+)\s*[　\s]?\s*(.+)', line)
        if m:
            if cur_q is not None:
                cur['qa_pairs'].append((cur_q_num, cur_q, cur_correct, m.group(2)))
            cur_q = cur_correct = cur_q_num = None; continue
        m = re.match(r'^One Point\s+(.+)', line)
        if m:
            flush_onepoint()
            in_onepoint = True
            cur_op_title = m.group(1)
            cur_op_body = []
            continue
        m = re.match(r'^(\d+) (.+)', line)
        if m and not re.match(r'^A\d+', line):
            new_subsection(int(m.group(1)), m.group(2))
            continue
        if in_onepoint:
            cur_op_body.append(line); continue

    flush_onepoint()
    if cur['qa_pairs']:
        chunks.append(cur)

    return chunks


def build_segments(data):
    segs = []
    if data['subsection_num'] == 1 and data['chapter_num']:
        segs.append(("header_chapter",    f"Chapter{data['chapter_num']}。{data['chapter']}。", 0.5))
    if data['subsection_num'] == 1 and data['section_num']:
        segs.append(("header_section",    f"Section{data['section_num']}。{data['section']}。", 0.5))
    if data['subsection_num'] and data['subsection']:
        segs.append(("header_subsection", f"{data['subsection_num']}。{data['subsection']}。", 1.0))

    op_by_idx = {}
    for after_idx, title, body_lines in data.get('onepoints', []):
        op_by_idx.setdefault(after_idx, []).append((title, body_lines))

    for title, body_lines in op_by_idx.get(0, []):
        body_text = '。'.join(l.rstrip('。') for l in body_lines if l.strip()) + '。'
        segs.append(("op0_title", f"ワンポイント。{title}。", 0.8))
        segs.append(("op0_body",  body_text,                  1.5))

    for i, (q_num, q, correct, a) in enumerate(data['qa_pairs'], 1):
        segs.append((f"q{i}_question", f"Q{q_num}。{q}",                                3.0))
        segs.append((f"q{i}_correct",  "正しい。" if correct == "正しい" else "誤り。", 0.5))
        segs.append((f"q{i}_answer",   a,                                               1.5))
        for j, (title, body_lines) in enumerate(op_by_idx.get(i, [])):
            body_text = '。'.join(l.rstrip('。') for l in body_lines if l.strip()) + '。'
            segs.append((f"q{i}_op{j}_title", f"ワンポイント。{title}。", 0.8))
            segs.append((f"q{i}_op{j}_body",  body_text,                  1.5))

    return segs


# ── 音声生成 ──────────────────────────────────────────────

SPEAKER_PARAMS = {
    3:   {"speedScale": 1.15, "intonationScale": 1.2,  "pitchScale": 0.0,
          "prePhonemeLength": 0.05, "postPhonemeLength": 0.05},  # ずんだもん
    126: {"speedScale": 1.1,  "intonationScale": 1.15, "pitchScale": 0.0,
          "prePhonemeLength": 0.05, "postPhonemeLength": 0.05},  # 里石ユカ
}

def text_to_wav_bytes(text, speaker_id=3):
    r = requests.post(f"{VOICEVOX_URL}/audio_query",
                      params={"text": text, "speaker": speaker_id})
    r.raise_for_status()
    query = r.json()
    for k, v in SPEAKER_PARAMS.get(speaker_id, SPEAKER_PARAMS[3]).items():
        query[k] = v
    r2 = requests.post(f"{VOICEVOX_URL}/synthesis",
                       params={"speaker": speaker_id},
                       data=json.dumps(query),
                       headers={"Content-Type": "application/json"})
    r2.raise_for_status()
    return r2.content

def make_silence(seconds, params):
    n   = int(params.framerate * seconds)
    fmt = '<' + ('h' if params.sampwidth == 2 else 'b') * n * params.nchannels
    return struct.pack(fmt, *([0] * n * params.nchannels))

def add_wav(wav_bytes, frames, params_ref):
    with wave.open(io.BytesIO(wav_bytes), 'rb') as w:
        if params_ref[0] is None:
            params_ref[0] = w.getparams()
        frames.append(w.readframes(w.getnframes()))

def generate(segments, out_mp3, speaker_id=3):
    params_ref, frames = [None], []
    for name, text, pause_sec in segments:
        clean = strip_citations(text)
        if name.endswith("_question"):
            clean = add_natural_pauses(clean)
            add_wav(text_to_wav_bytes(clean, speaker_id), frames, params_ref)
        elif name.endswith("_answer") or name.endswith("_body"):
            clean = add_natural_pauses(clean)
            parts_raw = re.split(r'(、|。)', clean)
            clauses, i = [], 0
            while i < len(parts_raw):
                part = parts_raw[i]
                if i + 1 < len(parts_raw) and parts_raw[i+1] in '、。':
                    part += parts_raw[i+1]; i += 2
                else:
                    i += 1
                if part.strip():
                    clauses.append(part)
            for j, clause in enumerate(clauses):
                add_wav(text_to_wav_bytes(clause, speaker_id), frames, params_ref)
                if j < len(clauses) - 1:
                    gap = SENTENCE_GAP if clause.endswith('。') else CLAUSE_GAP
                    frames.append(make_silence(gap, params_ref[0]))
                time.sleep(0.2)
        else:
            add_wav(text_to_wav_bytes(clean, speaker_id), frames, params_ref)
        frames.append(make_silence(pause_sec, params_ref[0]))
        time.sleep(0.3)

    out_wav = out_mp3.with_suffix('.wav')
    with wave.open(str(out_wav), 'wb') as out:
        out.setparams(params_ref[0])
        for f in frames:
            out.writeframes(f)
    with wave.open(str(out_wav), 'rb') as w:
        p, raw = w.getparams(), w.readframes(w.getnframes())
    enc = lameenc.Encoder()
    enc.set_bit_rate(128)
    enc.set_in_sample_rate(p.framerate)
    enc.set_channels(p.nchannels)
    enc.set_quality(2)
    out_mp3.write_bytes(enc.encode(raw) + enc.flush())
    out_wav.unlink()
    print(f"完了: {out_mp3.name} ({out_mp3.stat().st_size // 1024}KB)")


# ── メイン ────────────────────────────────────────────────

def safe_name(s):
    return re.sub(r'[\\/:*?"<>|]', '_', s) if s else 'unknown'

if __name__ == "__main__":
    current_section = None
    section_idx     = 0

    for fname in RAW_FILES:
        fpath = BASE_DIR / fname
        stem  = fpath.stem
        print(f"\n=== {fname} を処理中 ===")
        chunks = parse_raw(fpath)
        print(f"  サブセクション数: {len(chunks)}")
        for i, chunk in enumerate(chunks):
            sec_key = (chunk.get('chapter_num'), chunk.get('section_num'))
            if sec_key != current_section:
                if current_section is not None:
                    section_idx += 1
                current_section = sec_key

            spk      = SPEAKERS[section_idx % len(SPEAKERS)]
            spk_name = "ずんだもん" if spk == 3 else "里石ユカ"
            q_count  = len(chunk['qa_pairs'])
            sub_label = f"{chunk['subsection_num']}_{safe_name(chunk['subsection'])}" \
                        if chunk['subsection_num'] else f"cont{i}"
            out_name = f"{stem}_{i:03d}_{sub_label}.mp3"
            out_mp3  = OUTPUT_DIR / out_name

            if out_mp3.exists():
                print(f"  スキップ（既存）: {out_name}")
                continue

            print(f"  [{i+1}/{len(chunks)}] {out_name} ({q_count}問) [{spk_name}]")
            segs = build_segments(chunk)
            if not segs:
                print(f"  セグメントなし、スキップ")
                continue
            try:
                generate(segs, out_mp3, speaker_id=spk)
            except Exception as e:
                print(f"  エラー: {e}")
                continue

    print("\n民法でるトコ音声生成 完了！")
