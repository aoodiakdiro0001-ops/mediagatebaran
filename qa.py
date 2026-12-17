# -*- coding: utf-8 -*-
"""Measure a rendered video: audio level, freezes, black frames."""
import json
import re
import subprocess

MEAN = re.compile(r"mean_volume:\s*(-?[\d.]+) dB")
MAX = re.compile(r"max_volume:\s*(-?[\d.]+) dB")
FREEZE_START = re.compile(r"freeze_start:\s*([\d.]+)")
FREEZE_DURATION = re.compile(r"freeze_duration:\s*([\d.]+)")
BLACK = re.compile(r"black_start:([\d.]+)\s+black_end:([\d.]+)")


def parse_filters(text):
    """Pull the volumedetect / freezedetect / blackdetect numbers out of stderr."""
    text = text or ""
    mean = MEAN.search(text)
    maximum = MAX.search(text)
    starts = [float(value) for value in FREEZE_START.findall(text)]
    durations = [float(value) for value in FREEZE_DURATION.findall(text)]
    freezes = [{"start": start, "duration": durations[index]
                if index < len(durations) else 0.0}
               for index, start in enumerate(starts)]
    return {
        "mean_volume": float(mean.group(1)) if mean else None,
        "max_volume": float(maximum.group(1)) if maximum else None,
        "freezes": freezes,
        "black": [{"start": float(start), "end": float(end)}
                  for start, end in BLACK.findall(text)],
    }


def probe_video(path, runner=None):
    """Container duration and which stream kinds exist."""
    run = runner or subprocess.run
    proc = run(["ffprobe", "-v", "error", "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height",
                "-of", "json", path], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("ffprobe failed: " + (proc.stderr or "")[:200])
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    return {
        "duration": float((data.get("format") or {}).get("duration") or 0),
        "video": any(stream.get("codec_type") == "video" for stream in streams),
        "audio": any(stream.get("codec_type") == "audio" for stream in streams),
        "streams": streams,
    }


def run_filters(path, runner=None, max_freeze=2.0):
    """blackdetect + freezedetect + volumedetect in one ffmpeg pass."""
    run = runner or subprocess.run
    filters = ("blackdetect=d=0.1:pix_th=0.10,"
               "freezedetect=n=0.003:d=%.3f" % max_freeze)
    proc = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path,
                "-vf", filters, "-af", "volumedetect", "-f", "null", "-"],
               capture_output=True, text=True)
    return parse_filters((proc.stderr or "") + (proc.stdout or ""))


def qa(path, min_rms=-45.0, max_freeze=2.0, runner=None):
    """The 3-stage check: streams, audio level, freezes, black frames."""
    info = probe_video(path, runner)
    metrics = run_filters(path, runner, max_freeze)
    findings = []
    if not info["video"]:
        findings.append({"check": "video-stream", "status": "ERROR",
                         "detail": "no video stream"})
    if not info["audio"]:
        findings.append({"check": "audio-stream", "status": "ERROR",
                         "detail": "no audio stream"})
    if info["duration"] <= 0:
        findings.append({"check": "duration", "status": "ERROR", "detail": "zero duration"})
    if info["audio"] and metrics["mean_volume"] is not None \
            and metrics["mean_volume"] < min_rms:
        findings.append({"check": "audio-level", "status": "ERROR",
                         "detail": "mean %.1f dB is below %.1f dB"
                         % (metrics["mean_volume"], min_rms)})
    for freeze in metrics["freezes"]:
        if freeze["duration"] <= 0 and info["duration"]:
            # ffmpeg logs freeze_duration only when the freeze ends; a freeze
            # that lasts until EOF has a start but no duration.
            freeze["duration"] = max(0.0, info["duration"] - freeze["start"])
        if freeze["duration"] > max_freeze:
            findings.append({"check": "freeze", "status": "ERROR",
                             "detail": "frozen %.1fs at %.1fs"
                             % (freeze["duration"], freeze["start"])})
    for segment in metrics["black"]:
        findings.append({"check": "black", "status": "WARN",
                         "detail": "black %.1f-%.1fs" % (segment["start"], segment["end"])})
    if not any(item["status"] == "ERROR" for item in findings):
        findings.append({"check": "summary", "status": "OK",
                         "detail": "%d stream(s), %.2fs"
                         % (len(info["streams"]), info["duration"])})
    return {"findings": findings, "metrics": metrics,
            "info": {key: info[key] for key in ("duration", "video", "audio")}}
