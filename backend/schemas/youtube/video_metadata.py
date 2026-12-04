from pydantic import BaseModel, Field


class YoutubeVideoMetadata(BaseModel):
    """The fields we use from yt-dlp's info dict."""

    id: str
    title: str
    thumbnail_url: str | None = Field(default=None, alias="thumbnail")
    duration: int | None = None
    # The video's page URL. Not yt-dlp's top-level "url": that is a media stream URL, and it
    # is missing entirely in newer yt-dlp versions.
    url: str = Field(alias="webpage_url")
