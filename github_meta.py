import os
import re

import httpx

pattern = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


def parse_github(url):
    match = pattern.fullmatch(url.strip())
    if not match:
        raise ValueError("Use a public GitHub repository URL")
    return match.group(1), match.group(2)


def lookup(url):
    owner, repo = parse_github(url)
    base = os.getenv("GITHUB_API_BASE", "https://api.github.com").rstrip("/")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "ai-fieldbook"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(timeout=10, trust_env=False, headers=headers) as client:
        repo_data = client.get(f"{base}/repos/{owner}/{repo}")
        repo_data.raise_for_status()
        payload = repo_data.json()
        default_branch = payload.get("default_branch") or "main"
        commit = client.get(f"{base}/repos/{owner}/{repo}/commits/{default_branch}")
        commit.raise_for_status()
        sha = commit.json()["sha"]
    license_info = payload.get("license") or {}
    spdx = license_info.get("spdx_id") or "NOASSERTION"
    return {
        "github_url": f"https://github.com/{owner}/{repo}",
        "commit_sha": sha,
        "license": spdx,
        "default_branch": default_branch,
        "private": bool(payload.get("private")),
    }
