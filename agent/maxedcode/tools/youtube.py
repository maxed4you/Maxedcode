"""The words of a YouTube video: its page is a program without text, the player's own list of subtitles has them."""
import json
import re
from urllib.parse import parse_qs, urlsplit

PLAYER = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false"
# the phone app's client: the web page's addresses of the subtitles answer with nothing
CLIENT = {"clientName": "ANDROID", "clientVersion": "20.10.38"}
AGENT = "com.google.android.youtube/20.10.38 (Linux; U; Android 14)"
LINE = 30          # seconds of speech in one line of the text
ABOUT = 1200       # characters of the description


def video_id(url):
    p = urlsplit(str(url or ""))
    host, parts = (p.hostname or "").lower(), [x for x in p.path.split("/") if x]
    if host == "youtu.be":
        found = parts[0] if parts else ""
    elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "www.youtube-nocookie.com"):
        found = (parse_qs(p.query).get("v") or [""])[0] if parts[:1] == ["watch"] else \
            parts[1] if len(parts) > 1 and parts[0] in ("shorts", "live", "embed", "v") else ""
    else:
        found = ""
    return found if re.fullmatch(r"[\w-]{11}", found) else None


def pick(tracks):
    """The subtitles to read: written by a person in the language spoken, else the recognized speech, else English, else any."""
    spoken = next((t for t in tracks if t.get("kind") == "asr"), None)
    written = [t for t in tracks if t.get("kind") != "asr"]
    base = lambda t: str(t.get("languageCode") or "").split("-")[0]
    return next((t for t in written if spoken and base(t) == base(spoken)), None) or spoken or \
        next((t for t in written if base(t) == "en"), None) or (written[0] if written else None)


def clock(seconds):
    h, rest = divmod(int(seconds), 3600)
    return (f"{h}:{rest // 60:02}" if h else str(rest // 60)) + f":{rest % 60:02}"


def words(subtitles):
    """json3 subtitles -> lines of about LINE seconds, each with its time."""
    lines, start, now = [], None, []
    for event in json.loads(subtitles).get("events") or []:
        said = "".join(str(s.get("utf8") or "") for s in event.get("segs") or []).replace("\n", " ").strip()
        if not said:
            continue
        at = (event.get("tStartMs") or 0) / 1000
        if start is not None and at - start >= LINE:
            lines.append(f"[{clock(start)}] " + " ".join(now))
            start, now = None, []
        start = at if start is None else start
        now.append(said)
    return "\n".join(lines + ([f"[{clock(start)}] " + " ".join(now)] if now else []))


def read(url, get, post):
    """The text of a video's page, or None when it is no video (or YouTube answers in another way: the page is read then).
    get(address), post(address, body, agent) -> text or "Error..."."""
    vid = video_id(url)
    if not vid:
        return None
    try:
        got = json.loads(post(PLAYER, json.dumps({"context": {"client": CLIENT}, "videoId": vid}), AGENT))
        state, about = got.get("playabilityStatus") or {}, got.get("videoDetails") or {}
        if not about.get("title"):
            return f"Error: YouTube does not show this video: {state.get('reason')}." if state.get("reason") else None
        out = [f"[YouTube video \"{about['title']}\" by {about.get('author')}, {clock(about.get('lengthSeconds') or 0)}]",
               str(about.get("shortDescription") or "").strip()[:ABOUT], ""]
        track = pick(((got.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}).get("captionTracks") or [])
        text = ""
        if track:
            raw = get(re.sub(r"&fmt=\w+", "", track["baseUrl"]) + "&fmt=json3")
            text = "" if raw.startswith("Error") else words(raw)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    if not text:
        return "\n".join(out + ["[This video has no subtitles that can be read: what is said in it is not known.]"])
    how = "recognized by YouTube, with mistakes" if track.get("kind") == "asr" else "subtitles"
    return "\n".join(out + [f"--- what is said ({how}, {track.get('languageCode')}) ---", text])
