# -*- coding: utf-8 -*-
"""Is the local media toolchain ready to render?"""
import os
import shutil

TOOLS = ("ffmpeg", "ffprobe")


def check_runtime(output_dir=None, which=shutil.which):
    """Every dependency with an explicit OK / WARN / ERROR status."""
    findings = []
    for tool in TOOLS:
        path = which(tool)
        findings.append({"check": tool, "status": "OK" if path else "ERROR",
                         "detail": path or "not found on PATH"})
    node = which("node")
    findings.append({"check": "node", "status": "OK" if node else "WARN",
                     "detail": node or "not found (needed for Chromium/Remotion rendering)"})
    if output_dir:
        writable = os.path.isdir(output_dir) and os.access(output_dir, os.W_OK)
        findings.append({"check": "output-dir", "status": "OK" if writable else "ERROR",
                         "detail": output_dir})
    return findings
