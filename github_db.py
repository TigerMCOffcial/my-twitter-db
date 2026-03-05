"""
github_db.py - Use GitHub as a database for a Twitter-like app.
Stores users, posts, and follows as JSON files in a GitHub repo.
"""

import json
import base64
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Optional
import requests


class GitHubDB:
    """
    Uses a GitHub repository as a JSON flat-file database.
    Each collection (users, posts, follows) is a folder of JSON files.
    """

    def __init__(self, token: str, repo: str, branch: str = "main"):
        """
        Args:
            token: GitHub Personal Access Token (needs repo scope)
            repo:  "owner/repo-name"
            branch: branch to use (default: main)
        """
        self.token = token
        self.repo = repo
        self.branch = branch
        self.base_url = f"https://api.github.com/repos/{repo}/contents"
        self.headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
        }

    # ──────────────────────────────────────────────
    # Low-level GitHub file helpers
    # ──────────────────────────────────────────────

    def _get_file(self, path: str) -> Optional[dict]:
        """Return parsed JSON + sha for a file, or None if missing."""
        url = f"{self.base_url}/{path}?ref={self.branch}"
        r = requests.get(url, headers=self.headers)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()
        content = base64.b64decode(data["content"]).decode()
        return {"data": json.loads(content), "sha": data["sha"]}

    def _put_file(self, path: str, content: dict, sha: Optional[str] = None, message: str = "db update"):
        """Create or update a file in the repo."""
        encoded = base64.b64encode(json.dumps(content, indent=2).encode()).decode()
        payload = {
            "message": message,
            "content": encoded,
            "branch": self.branch,
        }
        if sha:
            payload["sha"] = sha
        url = f"{self.base_url}/{path}"
        r = requests.put(url, headers=self.headers, json=payload)
        r.raise_for_status()
        return r.json()

    def _delete_file(self, path: str, sha: str, message: str = "db delete"):
        url = f"{self.base_url}/{path}"
        r = requests.delete(url, headers=self.headers, json={
            "message": message, "sha": sha, "branch": self.branch
        })
        r.raise_for_status()

    def _list_dir(self, path: str) -> list[str]:
        """Return file names in a directory, or [] if missing."""
        url = f"{self.base_url}/{path}?ref={self.branch}"
        r = requests.get(url, headers=self.headers)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return [item["name"] for item in r.json() if item["type"] == "file"]

    # ──────────────────────────────────────────────
    # Users
    # ──────────────────────────────────────────────

    def create_user(self, username: str, email: str, password: str) -> dict:
        """Register a new user. Raises ValueError if username taken."""
        path = f"users/{username}.json"
        if self._get_file(path):
            raise ValueError(f"Username '{username}' already exists.")

        user = {
            "id": str(uuid.uuid4()),
            "username": username,
            "email": email,
            "password_hash": hashlib.sha256(password.encode()).hexdigest(),
            "bio": "",
            "avatar_url": "",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._put_file(path, user, message=f"create user {username}")
        return {k: v for k, v in user.items() if k != "password_hash"}

    def get_user(self, username: str) -> Optional[dict]:
        """Return user data (without password hash), or None."""
        result = self._get_file(f"users/{username}.json")
        if not result:
            return None
        user = result["data"]
        return {k: v for k, v in user.items() if k != "password_hash"}

    def authenticate(self, username: str, password: str) -> bool:
        """Check username + password. Returns True/False."""
        result = self._get_file(f"users/{username}.json")
        if not result:
            return False
        stored = result["data"]["password_hash"]
        return stored == hashlib.sha256(password.encode()).hexdigest()

    def update_user(self, username: str, updates: dict) -> dict:
        """Update bio or avatar_url for a user."""
        path = f"users/{username}.json"
        result = self._get_file(path)
        if not result:
            raise ValueError(f"User '{username}' not found.")
        user = result["data"]
        allowed = {"bio", "avatar_url", "email"}
        for key, val in updates.items():
            if key in allowed:
                user[key] = val
        self._put_file(path, user, sha=result["sha"], message=f"update user {username}")
        return {k: v for k, v in user.items() if k != "password_hash"}

    # ──────────────────────────────────────────────
    # Posts (tweets)
    # ──────────────────────────────────────────────

    def create_post(self, username: str, text: str, reply_to: Optional[str] = None) -> dict:
        """Create a new post. Returns the post dict."""
        if len(text) > 280:
            raise ValueError("Post exceeds 280 characters.")
        post_id = str(uuid.uuid4())
        post = {
            "id": post_id,
            "username": username,
            "text": text,
            "reply_to": reply_to,
            "likes": [],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._put_file(f"posts/{post_id}.json", post, message=f"post by {username}")
        return post

    def get_post(self, post_id: str) -> Optional[dict]:
        result = self._get_file(f"posts/{post_id}.json")
        return result["data"] if result else None

    def delete_post(self, post_id: str, username: str):
        """Delete a post (only by its owner)."""
        path = f"posts/{post_id}.json"
        result = self._get_file(path)
        if not result:
            raise ValueError("Post not found.")
        if result["data"]["username"] != username:
            raise PermissionError("You can only delete your own posts.")
        self._delete_file(path, result["sha"], message=f"delete post {post_id}")

    def like_post(self, post_id: str, username: str) -> dict:
        """Toggle like on a post."""
        path = f"posts/{post_id}.json"
        result = self._get_file(path)
        if not result:
            raise ValueError("Post not found.")
        post = result["data"]
        if username in post["likes"]:
            post["likes"].remove(username)
        else:
            post["likes"].append(username)
        self._put_file(path, post, sha=result["sha"], message=f"like toggle {post_id}")
        return post

    def get_user_posts(self, username: str) -> list[dict]:
        """Return all posts by a user, newest first."""
        all_files = self._list_dir("posts")
        posts = []
        for fname in all_files:
            result = self._get_file(f"posts/{fname}")
            if result and result["data"]["username"] == username:
                posts.append(result["data"])
        return sorted(posts, key=lambda p: p["created_at"], reverse=True)

    def get_timeline(self, username: str, limit: int = 20) -> list[dict]:
        """Return posts from users that username follows, newest first."""
        following = self.get_following(username)
        following.append(username)  # include own posts
        all_files = self._list_dir("posts")
        posts = []
        for fname in all_files:
            result = self._get_file(f"posts/{fname}")
            if result and result["data"]["username"] in following:
                posts.append(result["data"])
        return sorted(posts, key=lambda p: p["created_at"], reverse=True)[:limit]

    # ──────────────────────────────────────────────
    # Follows
    # ──────────────────────────────────────────────

    def follow(self, follower: str, target: str):
        """follower follows target."""
        if follower == target:
            raise ValueError("Can't follow yourself.")
        path = f"follows/{follower}.json"
        result = self._get_file(path)
        following = result["data"] if result else []
        sha = result["sha"] if result else None
        if target not in following:
            following.append(target)
            self._put_file(path, following, sha=sha, message=f"{follower} follows {target}")

    def unfollow(self, follower: str, target: str):
        path = f"follows/{follower}.json"
        result = self._get_file(path)
        if not result:
            return
        following = result["data"]
        if target in following:
            following.remove(target)
            self._put_file(path, following, sha=result["sha"], message=f"{follower} unfollows {target}")

    def get_following(self, username: str) -> list[str]:
        result = self._get_file(f"follows/{username}.json")
        return result["data"] if result else []

    def get_followers(self, username: str) -> list[str]:
        """Find everyone who follows username (scans all follow files)."""
        followers = []
        for fname in self._list_dir("follows"):
            result = self._get_file(f"follows/{fname}")
            if result and username in result["data"]:
                followers.append(fname.replace(".json", ""))
        return followers
