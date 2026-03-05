# 🐦 GitHub as a Twitter-like Database

Use a **GitHub repository** as a backend database for a Twitter-like app.
No external DB needed — data lives as JSON files in your repo.

---

## 📁 Repo Structure (your DB repo)

```
users/
  alice.json          ← user profile
  bob.json
posts/
  <uuid>.json         ← each post/tweet
follows/
  alice.json          ← list of who alice follows
stats/
  summary.json        ← auto-generated daily stats
.github/
  workflows/
    db_maintenance.yml
  scripts/
    maintenance.py
```

---

## 🚀 Setup

### 1. Create a GitHub repo for your database
```
https://github.com/new  →  name it "my-twitter-db"
```

### 2. Create a Personal Access Token (PAT)
```
GitHub → Settings → Developer Settings → Personal Access Tokens → Fine-grained
Permissions needed: Contents (read + write)
```

### 3. Set environment variables
```bash
export GITHUB_TOKEN=ghp_your_token_here
export GITHUB_REPO=yourusername/my-twitter-db
```

### 4. Install dependencies
```bash
pip install fastapi uvicorn requests
```

### 5. Run the API
```bash
uvicorn api:app --reload
```

Visit `http://localhost:8000/docs` for the interactive Swagger UI.

---

## 📡 API Endpoints

### Auth & Users
| Method | Path | Description |
|--------|------|-------------|
| POST | `/register` | Create account |
| POST | `/login` | Verify credentials |
| GET | `/users/{username}` | Get profile |
| PATCH | `/users/me` | Update bio/avatar |

**Auth:** Pass `x-username` and `x-password` headers on protected routes.

### Posts
| Method | Path | Description |
|--------|------|-------------|
| POST | `/posts` | Create a post (max 280 chars) |
| GET | `/posts/{id}` | Get a post |
| DELETE | `/posts/{id}` | Delete your post |
| POST | `/posts/{id}/like` | Toggle like |
| GET | `/users/{username}/posts` | All posts by user |
| GET | `/timeline` | Your feed (people you follow) |

### Follows
| Method | Path | Description |
|--------|------|-------------|
| POST | `/users/{username}/follow` | Follow someone |
| DELETE | `/users/{username}/follow` | Unfollow |
| GET | `/users/{username}/following` | Who they follow |
| GET | `/users/{username}/followers` | Their followers |

---

## 🤖 GitHub Actions (Automated Maintenance)

The workflow in `.github/workflows/db_maintenance.yml` runs **daily at 2 AM UTC** and:
- Generates usage stats → saved to `stats/summary.json`
- Removes orphaned posts (from deleted users)
- Can also be triggered manually from the Actions tab

---

## ⚠️ Limitations to Know

- **Speed:** Each read/write = 1 GitHub API call. Good for small/medium apps.
- **Rate limits:** GitHub allows 5,000 API calls/hour per token.
- **No transactions:** Concurrent writes can conflict. Add locking if needed.
- **Not for production scale:** Ideal for side projects, demos, and learning.

---

## 💡 Usage Example

```python
from github_db import GitHubDB

db = GitHubDB(token="ghp_...", repo="alice/my-twitter-db")

# Register
db.create_user("alice", "alice@example.com", "secret123")

# Post
db.create_post("alice", "Hello GitHub world! 🐦")

# Follow & timeline
db.follow("bob", "alice")
feed = db.get_timeline("bob")
```
