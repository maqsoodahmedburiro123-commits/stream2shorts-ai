"""Security module tests: URL whitelist, SSRF, uploads, path traversal, rate limit."""
import pytest

from app.security import (RateLimiter, SecurityError, ff_drawtext, ff_filter_path,
                          safe_filename, safe_join, sniff_video_magic,
                          validate_upload, validate_youtube_url)


class TestYouTubeUrl:
    def test_accepts_watch_url(self):
        assert validate_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_accepts_short_url(self):
        assert validate_youtube_url("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_accepts_shorts_url(self):
        assert validate_youtube_url("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_rejects_other_hosts(self):
        with pytest.raises(SecurityError):
            validate_youtube_url("https://vimeo.com/123456")
        with pytest.raises(SecurityError):
            validate_youtube_url("https://facebook.com/watch?v=dQw4w9WgXcQ")

    def test_rejects_non_http_schemes(self):
        with pytest.raises(SecurityError):
            validate_youtube_url("file:///etc/passwd")
        with pytest.raises(SecurityError):
            validate_youtube_url("ftp://youtube.com/x")

    def test_rejects_ssrf_tricks(self):
        with pytest.raises(SecurityError):
            validate_youtube_url("http://127.0.0.1:8000/watch?v=dQw4w9WgXcQ")
        with pytest.raises(SecurityError):
            validate_youtube_url("http://localhost/watch?v=dQw4w9WgXcQ")

    def test_rejects_bad_ids(self):
        with pytest.raises(SecurityError):
            validate_youtube_url("https://www.youtube.com/watch?v=short")
        with pytest.raises(SecurityError):
            validate_youtube_url("https://www.youtube.com/watch?v=../../etc")


class TestUploads:
    def test_valid_mp4_magic(self):
        head = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
        assert validate_upload("clip.mp4", 1024, head) == ".mp4"

    def test_rejects_wrong_extension(self):
        with pytest.raises(SecurityError):
            validate_upload("evil.exe", 1024, b"\x00\x00\x00\x18ftypmp42")

    def test_rejects_fake_video(self):
        with pytest.raises(SecurityError):
            validate_upload("clip.mp4", 1024, b"MZ\x90\x00" + b"\x00" * 64)

    def test_rejects_oversize(self):
        head = b"\x00\x00\x00\x18ftypmp42"
        with pytest.raises(SecurityError):
            validate_upload("clip.mp4", 100 * 1024 * 1024, head)

    def test_rejects_empty(self):
        with pytest.raises(SecurityError):
            validate_upload("clip.mp4", 0, b"\x00\x00\x00\x18ftypmp42")

    def test_sniff_matroska(self):
        assert sniff_video_magic(b"\x1a\x45\xdf\xa3" + b"\x00" * 20) in ("webm", "mkv")


class TestPaths:
    def test_safe_join_blocks_traversal(self, tmp_path):
        with pytest.raises(SecurityError):
            safe_join(tmp_path, "../etc/passwd")
        with pytest.raises(SecurityError):
            safe_join(tmp_path, "a/../../etc")
        with pytest.raises(SecurityError):
            safe_join(tmp_path, "/absolute/path")

    def test_safe_join_ok(self, tmp_path):
        p = safe_join(tmp_path, "prj_1/clip.mp4")
        assert str(p).startswith(str(tmp_path.resolve()))

    def test_safe_filename(self):
        assert safe_filename("my clip.mp4") == "my_clip.mp4"
        # basename normalization strips directory components entirely
        assert safe_filename("../evil.mp4") == "evil.mp4"
        with pytest.raises(SecurityError):
            safe_filename("")
        with pytest.raises(SecurityError):
            safe_filename("bad*name")


class TestEscapes:
    def test_filter_path(self):
        assert ff_filter_path("/tmp/a'b:c.mp4").endswith("/tmp/a\\'b\\:c.mp4")

    def test_drawtext(self):
        out = ff_drawtext("it's 50% done: now")
        assert "'" not in out.replace("\\'", "")
        assert "\\:" in out


class TestRateLimiter:
    def test_blocks_after_limit(self):
        rl = RateLimiter(per_minute=3)
        assert all(rl.allow("ip1") for _ in range(3))
        assert rl.allow("ip1") is False
        assert rl.allow("ip2") is True  # independent buckets
