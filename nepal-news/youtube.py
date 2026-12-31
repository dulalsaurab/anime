"""Optional YouTube handoff. Every upload is private. Publishing stays a human decision."""

import json
import re

from desk import check, read, save, validate
from local_settings import home, put, secret, settings
from voices import sha

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


DESCRIPTION_BYTES = 5000


def describe_edition(e, track, links):
    rows = [
        "बिहानका मुख्य खबर | " + e["date"],
        "एआई वाचन र साङ्केतिक चित्रसहितको समाचार। स्रोत र समय तल दिइएका छन्।",
        "",
    ]
    for item, s, urls in zip(track, e["stories"], links):
        t = int(item["start"])
        rows.append(f"{t // 60:02}:{t % 60:02}  " + s["title"].replace("\n", " "))
        rows.extend(
            x["name"] + (" — " + link if link else "")
            for x, link in zip(s["sources"], urls)
            if link is not None
        )
        rows.append("")
    return "\n".join(rows)


def metadata(e, track):
    validate(e)
    check(
        e["sample"] is False and len(track) == len(e["stories"]),
        "Only full editions have upload metadata.",
    )
    links = [[x["url"] for x in s["sources"]] for s in e["stories"]]
    description = describe_edition(e, track, links)
    # Over the limit, drop the longest links first and keep the source names.
    while len(description.encode()) > DESCRIPTION_BYTES and any(map(any, links)):
        row = max(links, key=lambda urls: max(map(len, urls)))
        row[row.index(max(row, key=len))] = ""
        description = describe_edition(e, track, links)
    if len(description.encode()) > DESCRIPTION_BYTES:
        # Unusually long names. Two sources per story always fit.
        links = [["", ""] + [None] * (len(urls) - 2) for urls in links]
        description = describe_edition(e, track, links)
    check(
        len(description.encode()) <= DESCRIPTION_BYTES
        and not re.search("[<>]", description),
        "Source description exceeds YouTube limits. Review source links.",
    )
    return {
        "snippet": {
            "title": "बिहानका मुख्य खबर | " + e["date"],
            "description": description,
            "categoryId": "25",
            "defaultLanguage": "ne",
            "defaultAudioLanguage": "ne",
        },
        "status": {"privacyStatus": "private", "containsSyntheticMedia": True},
    }


def check_channel(api, expected):
    check(
        re.fullmatch("UC[A-Za-z0-9_-]{22}", expected),
        "Enter the channel ID in Settings.",
    )
    items = api.channels().list(part="id,snippet", mine=True).execute().get("items", [])
    check(
        len(items) == 1 and items[0]["id"] == expected,
        "The signed-in YouTube channel differs from the configured ID. Connect the right channel.",
    )
    return items[0]["snippet"]["title"]


def service(cred):
    from googleapiclient.discovery import build

    return build(
        "youtube", "v3", credentials=cred, cache_discovery=False, static_discovery=True
    )


def connect():
    from google_auth_oauthlib.flow import InstalledAppFlow

    cfg = settings()
    check(
        cfg["channel"] and secret("youtube-client"),
        "Save a channel ID and Desktop app JSON first.",
    )
    flow = InstalledAppFlow.from_client_config(
        json.loads(secret("youtube-client")), SCOPES, autogenerate_code_verifier=True
    )
    cred = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        timeout_seconds=240,
        authorization_prompt_message=None,
        access_type="offline",
        prompt="select_account consent",
        success_message="Return to Bihani to check the channel connection.",
    )
    check(
        cred.refresh_token,
        "Google did not issue offline credentials. Reconnect your channel.",
    )
    title = check_channel(service(cred), cfg["channel"])
    put("youtube-token", cred.to_json())
    return title


def current_api():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    data = secret("youtube-token")
    check(data, "Connect Google in Settings to upload.")
    cred = Credentials.from_authorized_user_info(json.loads(data), scopes=SCOPES)
    if not cred.valid:
        try:
            cred.refresh(Request())
        except Exception:
            raise ValueError(
                "Google session expired. Reconnect your channel in Settings."
            ) from None
        put("youtube-token", cred.to_json())
    return service(cred)


def receipt(day, channel):
    check(
        re.fullmatch(r"\d{4}-\d\d-\d\d", day) and re.fullmatch(r"UC[\w-]{22}", channel),
        "Invalid upload destination",
    )
    return home() / "receipts" / f"{day}-{channel}.json"


def upload(folder, day, expected_digest, expected_channel, progress):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    from httplib2 import HttpLib2Error

    from pipeline import edition_day
    from render import verify
    from run import reviewed

    channel = settings()["channel"]
    check(
        channel and channel == expected_channel,
        "The selected channel changed. Review your destination again.",
    )
    check(
        day == edition_day() and folder.parent.name == day,
        "Only the current morning edition can be uploaded.",
    )
    e = reviewed(folder.parent, day)
    check(
        e == read(folder / "edition.json") and not e["sample"],
        "Review the current edition.",
    )
    check(
        expected_digest == sha(folder / "manifest.json"),
        "Review this new version before sending.",
    )
    verify(folder)
    payload = metadata(e, read(folder / "timeline.json"))
    check(
        payload == read(folder / "youtube.json"),
        "The YouTube metadata changed. Review again.",
    )
    record = receipt(day, channel)
    record.parent.mkdir(exist_ok=True)
    check(
        not record.exists(),
        "An upload was already attempted. Check YouTube Studio before doing anything else.",
    )
    client = current_api()
    check_channel(client, channel)
    progress("Uploading a private video to the verified channel")
    media = MediaFileUpload(
        str(folder / "bulletin.mp4"),
        mimetype="video/mp4",
        resumable=True,
        chunksize=8388608,
    )
    request = client.videos().insert(
        part="snippet,status", body=payload, notifySubscribers=False, media_body=media
    )
    entry = {"state": "started", "channel": channel, "manifest": expected_digest}
    with record.open("x") as f:
        json.dump(entry, f)
    result = None
    try:
        while result is None:
            status, result = request.next_chunk(num_retries=3)
            if status:
                progress(f"Uploading privately · {round(status.progress() * 100)}%")
    except (HttpError, HttpLib2Error, OSError):
        if not getattr(request, "resumable_uri", None):
            # No upload session was opened, so no video can exist. Safe to retry.
            record.unlink(missing_ok=True)
            raise ValueError(
                "Google did not start the upload. Check the connection, channel, API access and quota."
            ) from None
        raise ValueError(
            "Unconfirmed upload. Check YouTube Studio before retrying."
        ) from None
    entry.update(
        id=result["id"],
        state="received",
        visibility=result.get("status", {}).get("privacyStatus"),
    )
    save(record, entry)
    check(
        entry["visibility"] == "private",
        "Google returned an unexpected visibility. Check YouTube Studio.",
    )
    return entry["id"]
