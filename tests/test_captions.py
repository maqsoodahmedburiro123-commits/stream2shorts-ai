"""Captions: ASS karaoke, SRT export, clipping, safe line grouping."""
from app.pipeline import captions


WORDS = [
    {"start": 0.0, "end": 0.3, "word": "This"},
    {"start": 0.3, "end": 0.6, "word": "chase"},
    {"start": 0.6, "end": 0.9, "word": "went"},
    {"start": 0.9, "end": 1.4, "word": "completely"},
    {"start": 1.4, "end": 1.8, "word": "insane,"},
    {"start": 1.8, "end": 2.2, "word": "bro!"},
    {"start": 2.4, "end": 2.7, "word": "No"},
    {"start": 2.7, "end": 3.1, "word": "way."},
]


def test_lines_are_grouped():
    lines = captions.words_to_lines(WORDS)
    assert lines
    for ln in lines:
        assert len(ln["words"]) <= 7
        assert ln["end"] >= ln["start"]
        assert ln["text"] == " ".join(w["word"] for w in ln["words"])


def test_ass_karaoke_tags(tmp_path):
    lines = captions.words_to_lines(WORDS)
    path = str(tmp_path / "caps.ass")
    captions.to_ass(lines, 1080, 1920, path, style="karaoke")
    content = open(path, encoding="utf-8").read()
    assert "\\k" in content, "karaoke style must contain \\k word tags"
    assert "PlayResX: 1080" in content
    assert "PlayResY: 1920" in content
    # safe margin above platform buttons
    assert "MarginV" in content
    assert "Dialogue:" in content


def test_ass_clean_style(tmp_path):
    lines = captions.words_to_lines(WORDS)
    path = str(tmp_path / "clean.ass")
    captions.to_ass(lines, 1080, 1920, path, style="clean")
    content = open(path, encoding="utf-8").read()
    assert "\\k" not in content
    assert "\\fade" in content


def test_srt_format():
    lines = captions.words_to_lines(WORDS)
    srt = captions.to_srt(lines)
    blocks = [b for b in srt.strip().split("\n\n")]
    assert len(blocks) == len(lines)
    assert "-->" in blocks[0]
    first_lines = blocks[0].splitlines()
    assert first_lines[0] == "1"


def test_clip_lines_offsets():
    lines = captions.words_to_lines(WORDS)
    clipped = captions.clip_lines(lines, start=1.0, end=2.0)
    assert clipped
    for ln in clipped:
        assert ln["start"] >= 0
        assert ln["end"] <= 1.0 + 0.001


def test_no_invented_words():
    """Captions must contain ONLY transcript words - nothing invented."""
    lines = captions.words_to_lines(WORDS)
    known = {w["word"].lower().strip(".,!?") for w in WORDS}
    text_words = {w.lower().strip(".,!?") for ln in lines for w in ln["text"].split()}
    assert text_words <= known
