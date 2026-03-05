"""
.github/scripts/maintenance.py
Runs daily via GitHub Actions to generate DB stats and clean up orphaned data.
"""

import os
import json
import base64
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

TOKEN = os.environ["GITHUB_TOKEN"]
REPO = os.environ["GITHUB_REPO"]
BRANCH = "main"
BASE_URL = f"https://api.github.com/repos/{REPO}/contents"
HEADERS = {
    "Authorization": f"token {TOKEN}",
    "Accept": "application/vnd.github.v3+json",
}


def list_dir(path):
    r = requests.get(f"{BASE_URL}/{path}?ref={BRANCH}", headers=HEADERS)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    return [item for item in r.json() if item["type"] == "file"]


def get_file(path):
    r = requests.get(f"{BASE_URL}/{path}?ref={BRANCH}", headers=HEADERS)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json()
    return {"data": json.loads(base64.b64decode(d["content"])), "sha": d["sha"]}


def put_file(path, content, sha=None, message="stats update"):
    encoded = base64.b64encode(json.dumps(content, indent=2).encode()).decode()
    payload = {"message": message, "content": encoded, "branch": BRANCH}
    if sha:
        payload["sha"] = sha
    r = requests.put(f"{BASE_URL}/{path}", headers=HEADERS, json=payload)
    r.raise_for_status()


def generate_stats():
    print("Generating stats...")
    users = list_dir("users")
    posts = list_dir("posts")
    follows = list_dir("follows")

    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)

    recent_posts = 0
    total_likes = 0
    for item in posts:
        result = get_file(f"posts/{item['name']}")
        if not result:
            continue
        post = result["data"]
        total_likes += len(post.get("likes", []))
        created = datetime.fromisoformat(post["created_at"])
        if created > week_ago:
            recent_posts += 1

    stats = {
        "generated_at": now.isoformat(),
        "total_users": len(users),
        "total_posts": len(posts),
        "posts_last_7_days": recent_posts,
        "total_likes": total_likes,
        "total_follow_relationships": len(follows),
    }

    # Save to stats/summary.json
    existing = get_file("stats/summary.json")
    put_file(
        "stats/summary.json",
        stats,
        sha=existing["sha"] if existing else None,
        message="chore: update daily stats",
    )
    print(f"Stats: {json.dumps(stats, indent=2)}")
    return stats


def cleanup_orphaned_posts():
    """Remove posts whose author no longer exists."""
    print("Checking for orphaned posts...")
    user_files = {item["name"] for item in list_dir("users")}
    removed = 0
    for item in list_dir("posts"):
        result = get_file(f"posts/{item['name']}")
        if not result:
            continue
        author = result["data"]["username"] + ".json"
        if author not in user_files:
            r = requests.delete(
                f"{BASE_URL}/posts/{item['name']}",
                headers=HEADERS,
                json={
                    "message": f"cleanup: orphaned post {item['name']}",
                    "sha": result["sha"],
                    "branch": BRANCH,
                },
            )
            if r.ok:
                removed += 1
                print(f"  Removed orphaned post: {item['name']}")
    print(f"Cleanup done. Removed {removed} orphaned posts.")


if __name__ == "__main__":
    generate_stats()
    cleanup_orphaned_posts()
    print("Maintenance complete.")
