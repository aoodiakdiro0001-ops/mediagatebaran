# -*- coding: utf-8 -*-
"""Verify every asset a deck references before rendering."""
import json
import os

PATH_KEYS = ("audio", "image", "video", "file", "src", "path", "font", "music",
             "voice", "thumbnail", "background", "poster", "subtitle", "sfx")
MEDIA_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus",
             ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg",
             ".mp4", ".webm", ".mov", ".mkv",
             ".ttf", ".otf", ".woff", ".woff2", ".vtt", ".srt")


def walk_paths(value, key=None, found=None):
    """Every media-looking string in a nested deck, with the key that held it."""
    found = found if found is not None else []
    if isinstance(value, dict):
        for child_key, child in value.items():
            walk_paths(child, child_key, found)
    elif isinstance(value, list):
        for child in value:
            walk_paths(child, key, found)
    elif isinstance(value, str):
        looks_media = value.lower().split("?")[0].endswith(MEDIA_EXT)
        if looks_media or (key and key.lower() in PATH_KEYS):
            found.append((key or "", value))
    return found


def check_asset(root, reference):
    """(status, detail) for one referenced file."""
    path = reference if os.path.isabs(reference) else os.path.join(root, reference)
    if not os.path.exists(path):
        return "ERROR", "missing: " + path
    if os.path.isdir(path):
        return "ERROR", "is a directory: " + path
    try:
        size = os.path.getsize(path)
    except OSError as error:
        return "ERROR", str(error)
    if size == 0:
        return "ERROR", "empty file: " + path
    return "OK", "%d bytes" % size


def doctor(deck_path, assets_dir=None):
    """All asset and duration problems of one deck."""
    findings = []
    try:
        with open(deck_path, "r", encoding="utf-8") as fh:
            deck = json.load(fh)
    except (OSError, ValueError) as error:
        return [{"check": "deck", "status": "ERROR", "detail": str(error)}]

    root = assets_dir or os.path.dirname(os.path.abspath(deck_path))
    slides = deck.get("slides") if isinstance(deck, dict) else deck
    if not isinstance(slides, list) or not slides:
        return [{"check": "deck", "status": "ERROR", "detail": "no slides"}]

    for index, slide in enumerate(slides, 1):
        if not isinstance(slide, dict):
            continue
        if "duration" in slide:
            try:
                duration = float(slide["duration"])
            except (TypeError, ValueError):
                duration = 0.0
            if duration <= 0:
                findings.append({"check": "slide-%d-duration" % index,
                                 "status": "ERROR", "detail": "duration must be > 0"})

    seen = set()
    for key, reference in walk_paths(deck):
        if reference in seen:
            continue
        seen.add(reference)
        status, detail = check_asset(root, reference)
        findings.append({"check": key or "asset", "status": status,
                         "detail": "%s (%s)" % (reference, detail)})
    return findings
