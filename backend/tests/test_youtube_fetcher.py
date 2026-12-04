"""YoutubeFetcher with a fake yt-dlp: guards the metadata parsing that broke when yt-dlp
stopped putting a top-level "url" in its info dict."""
import pytest
from fastapi import HTTPException

from services.content_service.fetchers import youtube_fetcher
from services.content_service.fetchers.youtube_fetcher import YoutubeFetcher

# Shape of a current yt-dlp info dict (trimmed): no top-level "url".
INFO = {
    "id": "qD0_yWgifDM",
    "title": "The science of spiciness - Rose Eveleth",
    "thumbnail": "https://i.ytimg.com/vi/qD0_yWgifDM/maxresdefault.jpg",
    "duration": 235,
    "webpage_url": "https://www.youtube.com/watch?v=qD0_yWgifDM",
    "audio_channels": 2,
}


def fake_youtube_dl(info=None, error=None):
    class FakeYoutubeDL:
        def __init__(self, _opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def extract_info(self, _url, download):
            assert download is False
            if error:
                raise error
            return info

    return FakeYoutubeDL


def test_parses_current_yt_dlp_metadata(monkeypatch):
    monkeypatch.setattr(youtube_fetcher.yt_dlp, "YoutubeDL", fake_youtube_dl(INFO))

    preview = YoutubeFetcher().get_preview_content("https://youtu.be/qD0_yWgifDM")

    assert preview.id == "qD0_yWgifDM"
    assert preview.title.startswith("The science of spiciness")
    assert preview.duration == 235
    assert preview.thumbnail_url.endswith("maxresdefault.jpg")
    assert preview.url == "https://www.youtube.com/watch?v=qD0_yWgifDM"  # page URL, not a stream URL


def test_missing_optional_fields_are_allowed(monkeypatch):
    info = {k: v for k, v in INFO.items() if k not in ("thumbnail", "duration")}  # e.g. a live stream
    monkeypatch.setattr(youtube_fetcher.yt_dlp, "YoutubeDL", fake_youtube_dl(info))

    preview = YoutubeFetcher().get_preview_content("https://youtu.be/qD0_yWgifDM")

    assert preview.thumbnail_url is None and preview.duration is None


def test_download_error_is_400(monkeypatch):
    error = youtube_fetcher.yt_dlp.utils.DownloadError("Video unavailable")
    monkeypatch.setattr(youtube_fetcher.yt_dlp, "YoutubeDL", fake_youtube_dl(error=error))

    with pytest.raises(HTTPException) as exc:
        YoutubeFetcher().get_preview_content("https://youtu.be/nope")

    assert exc.value.status_code == 400


def test_unexpected_metadata_is_502_not_500(monkeypatch):
    monkeypatch.setattr(youtube_fetcher.yt_dlp, "YoutubeDL", fake_youtube_dl({"id": "x"}))

    with pytest.raises(HTTPException) as exc:
        YoutubeFetcher().get_preview_content("https://youtu.be/x")

    assert exc.value.status_code == 502
