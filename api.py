"""
api.py - FastAPI REST API for the GitHub-backed Twitter-like app.

Run with:
    pip install fastapi uvicorn requests
    GITHUB_TOKEN=xxx GITHUB_REPO=owner/repo uvicorn api:app --reload
"""

import os
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel
from github_db import GitHubDB

app = FastAPI(title="GithubTwitter API", version="1.0.0")

# ── DB instance (reads env vars) ──────────────────────────────────────────────
def get_db() -> GitHubDB:
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPO")  # e.g. "alice/my-twitter-db"
    if not token or not repo:
        raise RuntimeError("Set GITHUB_TOKEN and GITHUB_REPO env vars.")
    return GitHubDB(token=token, repo=repo)

# ── Simple auth: pass username + password in headers ─────────────────────────
def require_auth(
    x_username: str = Header(...),
    x_password: str = Header(...),
    db: GitHubDB = Depends(get_db),
) -> str:
    if not db.authenticate(x_username, x_password):
        raise HTTPException(status_code=401, detail="Invalid credentials.")
    return x_username


# ═══════════════════════════════════════════════════════
# Schemas
# ═══════════════════════════════════════════════════════

class RegisterBody(BaseModel):
    username: str
    email: str
    password: str

class PostBody(BaseModel):
    text: str
    reply_to: Optional[str] = None

class UpdateUserBody(BaseModel):
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    email: Optional[str] = None


# ═══════════════════════════════════════════════════════
# Auth / Users
# ═══════════════════════════════════════════════════════

@app.post("/register", tags=["auth"])
def register(body: RegisterBody, db: GitHubDB = Depends(get_db)):
    """Create a new account."""
    try:
        user = db.create_user(body.username, body.email, body.password)
        return {"ok": True, "user": user}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/login", tags=["auth"])
def login(
    x_username: str = Header(...),
    x_password: str = Header(...),
    db: GitHubDB = Depends(get_db),
):
    """Verify credentials. Returns user profile on success."""
    if not db.authenticate(x_username, x_password):
        raise HTTPException(401, "Invalid credentials.")
    return {"ok": True, "user": db.get_user(x_username)}


@app.get("/users/{username}", tags=["users"])
def get_user(username: str, db: GitHubDB = Depends(get_db)):
    user = db.get_user(username)
    if not user:
        raise HTTPException(404, "User not found.")
    followers = db.get_followers(username)
    following = db.get_following(username)
    return {**user, "followers_count": len(followers), "following_count": len(following)}


@app.patch("/users/me", tags=["users"])
def update_profile(
    body: UpdateUserBody,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    updates = {k: v for k, v in body.dict().items() if v is not None}
    return db.update_user(me, updates)


# ═══════════════════════════════════════════════════════
# Posts
# ═══════════════════════════════════════════════════════

@app.post("/posts", tags=["posts"])
def create_post(
    body: PostBody,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    try:
        post = db.create_post(me, body.text, body.reply_to)
        return post
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/posts/{post_id}", tags=["posts"])
def get_post(post_id: str, db: GitHubDB = Depends(get_db)):
    post = db.get_post(post_id)
    if not post:
        raise HTTPException(404, "Post not found.")
    return post


@app.delete("/posts/{post_id}", tags=["posts"])
def delete_post(
    post_id: str,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    try:
        db.delete_post(post_id, me)
        return {"ok": True}
    except (ValueError, PermissionError) as e:
        raise HTTPException(403, str(e))


@app.post("/posts/{post_id}/like", tags=["posts"])
def like_post(
    post_id: str,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    try:
        return db.like_post(post_id, me)
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get("/users/{username}/posts", tags=["posts"])
def user_posts(username: str, db: GitHubDB = Depends(get_db)):
    return db.get_user_posts(username)


@app.get("/timeline", tags=["posts"])
def timeline(
    limit: int = 20,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    return db.get_timeline(me, limit=limit)


# ═══════════════════════════════════════════════════════
# Follows
# ═══════════════════════════════════════════════════════

@app.post("/users/{username}/follow", tags=["follows"])
def follow(
    username: str,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    try:
        db.follow(me, username)
        return {"ok": True, "following": username}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/users/{username}/follow", tags=["follows"])
def unfollow(
    username: str,
    me: str = Depends(require_auth),
    db: GitHubDB = Depends(get_db),
):
    db.unfollow(me, username)
    return {"ok": True, "unfollowed": username}


@app.get("/users/{username}/following", tags=["follows"])
def following(username: str, db: GitHubDB = Depends(get_db)):
    return db.get_following(username)


@app.get("/users/{username}/followers", tags=["follows"])
def followers(username: str, db: GitHubDB = Depends(get_db)):
    return db.get_followers(username)
