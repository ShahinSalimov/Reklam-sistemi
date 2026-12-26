"""Sözləri tapmaq və şəkillərin ekranda görünmə vaxtını hesablamaq (saf funksiyalar)."""
import re
from difflib import SequenceMatcher

import numpy as np

FOLD = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ə": "e", "ə": "e", "ö": "o", "Ö": "o", "ü": "u",
                      "Ü": "u", "ğ": "g", "Ğ": "g", "ş": "s", "Ş": "s", "ç": "c", "Ç": "c", "ё": "е", "Ё": "е"})
LEAD = 0.10  # şəkil sözdən bir az əvvəl görünməyə başlayır


def norm(text):
    return re.sub(r"[^\w]+", "", text.translate(FOLD).lower())


def token_match(word, token):
    """Şəkilçiləri (marketdə, картами) və kiçik tanıma səhvlərini qəbul edir."""
    if word == token:
        return True
    if len(token) < 3:
        return False
    if word.startswith(token):
        return True
    common = 0
    for a, b in zip(word, token):
        if a != b:
            break
        common += 1
    if len(token) >= 5 and common >= len(token) - 2 and abs(len(word) - len(token)) <= 3:
        return True
    return len(token) >= 5 and SequenceMatcher(None, word, token).ratio() >= 0.8


def find(words, phrase):
    """Frazanın bütün təkrarları: [(start, end)]."""
    tokens = [t for t in (norm(p) for p in phrase.split()) if t]
    if not tokens:
        return []
    flat = [(norm(w["w"]), w) for w in words]
    flat = [(n, w) for n, w in flat if n]
    hits, i = [], 0
    while i <= len(flat) - len(tokens):
        if all(token_match(flat[i + j][0], t) for j, t in enumerate(tokens)):
            hits.append((flat[i][1]["s"], flat[i + len(tokens) - 1][1]["e"]))
            i += len(tokens)
        else:
            i += 1
    return hits


def schedule(items, words, duration):
    """items -> (görüntülər siyahısı, tapılmayan item id-ləri)."""
    out, missing = [], []
    for item in items:
        offset = float(item.get("offset", 0))
        if item.get("time") is not None:
            starts = [float(item["time"])]
        else:
            starts = []
            for phrase in item.get("phrases", []):
                starts += [s - LEAD for s, _ in find(words, phrase)]
            starts.sort()
            if not item.get("repeat"):
                starts = starts[:1]
        if not starts:
            missing.append(item["id"])
        last_end = -1.0
        for s in starts:
            start = min(max(s + offset, 0.0), max(duration - 0.3, 0.0))
            if start < last_end:
                continue
            end = min(start + float(item.get("duration", 3.0)), duration)
            last_end = end
            out.append({**item, "start": round(start, 2), "end": round(end, 2)})
    out.sort(key=lambda o: o["start"])
    side = 0
    for o in out:
        if o.get("position", "auto") == "auto":
            o["position"] = "left" if side % 2 == 0 else "right"
            side += 1
    # eyni yerdə iki şəkil üst-üstə düşməsin
    for i, o in enumerate(out):
        for nxt in out[i + 1:]:
            if nxt["position"] == o["position"] and nxt["start"] < o["end"]:
                o["end"] = nxt["start"]
                break
    return [o for o in out if o["end"] - o["start"] >= 0.2], missing


def caption_lines(words, max_words=4, max_gap=0.6, max_chars=28):
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["s"] - cur[-1]["e"] > max_gap
                    or len(" ".join(x["w"] for x in cur) + " " + w["w"]) > max_chars):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def snap_to_speech(words, audio, rate):
    """Tanıma modeli pauzadan sonrakı sözü bəzən tez göstərir: başlanğıcı real səsə çəkir."""
    size = max(int(rate * 0.02), 1)
    n = len(audio) // size
    if not n:
        return words
    level = np.sqrt((audio[: n * size].reshape(n, size).astype(np.float64) ** 2).mean(axis=1))
    voiced = level > max(np.percentile(level, 95) * 0.08, 1e-4)
    out = []
    for w in words:
        i = min(int(w["s"] * rate / size), n - 1)
        if not voiced[i]:
            ahead = np.flatnonzero(voiced[i: i + int(2.0 * rate / size)])
            if ahead.size:
                start = round((i + int(ahead[0])) * size / rate, 2)
                w = {**w, "s": start, "e": round(max(w["e"], start + 0.2), 2)}
        out.append(w)
    return out
