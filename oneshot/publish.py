"""YouTube publish module for oneshot-ai."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    _HAS_GOOGLE = True
except ImportError:
    _HAS_GOOGLE = False

from .config import YouTubeConfig

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


class YouTubePublisher:
    def __init__(self, config: YouTubeConfig, project_root: str) -> None:
        if not _HAS_GOOGLE:
            raise ImportError(
                "Google API libraries are not installed. "
                "Run: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client"
            )
        self.config = config
        self.published_file = f"{project_root}/published.json"
        self.client_secrets = os.path.expanduser(config.client_secrets)
        self.token_file = os.path.expanduser(config.token_file)

    def get_credentials(self) -> "Credentials":
        creds = None
        if os.path.exists(self.token_file):
            creds = Credentials.from_authorized_user_file(self.token_file, SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(self.client_secrets, SCOPES)
                creds = flow.run_local_server(port=8090, open_browser=True)
            # Write with 0o600 so the OAuth refresh token is not world-readable
            fd = os.open(self.token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                fh.write(creds.to_json())
        return creds

    def upload(
        self,
        video_path: str,
        title: str,
        description: str,
        tags: list[str],
        privacy: str = "public",
        slug: str | None = None,
        publish_at: str | None = None,
    ) -> str:
        creds = self.get_credentials()
        youtube = build("youtube", "v3", credentials=creds)

        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": self.config.category_id,
                "defaultLanguage": "en",
                "defaultAudioLanguage": "en",
            },
            "status": {
                "privacyStatus": "private" if publish_at else privacy,
                "madeForKids": False,
                **({"publishAt": publish_at} if publish_at else {}),
            },
        }

        media = MediaFileUpload(video_path, chunksize=1024 * 1024, resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

        print(f"Uploading {video_path}...")
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"  {int(status.progress() * 100)}%")

        video_id = response["id"]

        data = self._load_published()
        data["videos"].append({
            "slug": slug or "",
            "video_id": video_id,
            "title": title,
            "series": self.config.series,
            "published_at": datetime.now(timezone.utc).isoformat(),
        })
        self._save_published(data)

        print(f"Upload complete: https://youtube.com/shorts/{video_id}")
        return video_id

    def post_publish(
        self,
        video_id: str,
        slug: str | None = None,
        skip_comment: bool = False,
        skip_playlist: bool = False,
    ) -> None:
        creds = self.get_credentials()
        youtube = build("youtube", "v3", credentials=creds)
        data = self._load_published()

        if self.config.series and not skip_playlist:
            playlist_id = self._ensure_playlist(youtube, data)
            self._add_to_playlist(youtube, playlist_id, video_id)
            self._save_published(data)

        if not skip_comment:
            comment = self._build_comment(slug)
            self._post_comment(youtube, video_id, comment)

        print("Post-publish complete.")

    def _build_comment(self, slug: str | None) -> str:
        engagement = "What should I cover next?"
        if self.config.repo_link and slug:
            return f"Code: {self.config.repo_link}/{slug}\n{engagement}"
        return engagement

    def _ensure_playlist(self, youtube, data: dict) -> str:
        series = self.config.series
        if series in data.get("playlists", {}):
            return data["playlists"][series]

        response = youtube.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": series.title(),
                    "description": f"Videos in the {series} series.",
                },
                "status": {"privacyStatus": "public"},
            },
        ).execute()

        playlist_id = response["id"]
        data.setdefault("playlists", {})[series] = playlist_id
        print(f'Created playlist "{series.title()}" \u2192 {playlist_id}')
        return playlist_id

    def _add_to_playlist(self, youtube, playlist_id: str, video_id: str) -> None:
        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()
        print(f"Added {video_id} to playlist {playlist_id}")

    def _post_comment(self, youtube, video_id: str, text: str) -> None:
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {"textOriginal": text}
                    },
                }
            },
        ).execute()
        print(f"Posted comment on {video_id}")

    def _load_published(self) -> dict:
        if os.path.exists(self.published_file):
            with open(self.published_file) as fh:
                return json.load(fh)
        return {"videos": [], "playlists": {}}

    def _save_published(self, data: dict) -> None:
        with open(self.published_file, "w") as fh:
            json.dump(data, fh, indent=2)
