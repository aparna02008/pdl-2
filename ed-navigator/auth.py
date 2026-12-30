"""Login, roles, lockout and audit log (standard library only)."""
import csv, hashlib, hmac, json, os, re, secrets, time
from datetime import datetime

DATA_DIR = "data"
USERS_FILE = os.path.join(DATA_DIR, "users.json")
AUDIT_FILE = os.path.join(DATA_DIR, "audit_log.csv")
MAX_ATTEMPTS = 5
LOCK_SECONDS = 300
ROLES = ("admin", "care_manager", "viewer")


def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000).hex()


def load_users():
    if not os.path.exists(USERS_FILE):
        return {}
    with open(USERS_FILE) as f:
        return json.load(f)


def save_users(users):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=2)


def add_user(username, password, role, name):
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,20}", username):
        raise ValueError("Username: 3-20 letters, numbers or underscore.")
    if role not in ROLES:
        raise ValueError(f"Role must be one of {ROLES}.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    users = load_users()
    if username in users:
        raise ValueError("Username already exists.")
    salt = secrets.token_hex(16)
    users[username] = {"name": name.strip() or username, "role": role, "salt": salt,
                       "hash": _hash(password, salt), "failed": 0, "locked_until": 0}
    save_users(users)


def authenticate(username, password):
    """Returns (user_dict or None, message)."""
    username = username.strip().lower()
    users = load_users()
    u = users.get(username)
    if not u:
        _hash(password, "00" * 16)   # keep timing similar
        return None, "Invalid username or password."
    if u.get("locked_until", 0) > time.time():
        mins = int((u["locked_until"] - time.time()) // 60) + 1
        return None, f"Account locked. Try again in about {mins} minute(s)."
    if hmac.compare_digest(_hash(password, u["salt"]), u["hash"]):
        u["failed"], u["locked_until"] = 0, 0
        save_users(users)
        return {"username": username, "name": u["name"], "role": u["role"]}, ""
    u["failed"] = u.get("failed", 0) + 1
    if u["failed"] >= MAX_ATTEMPTS:
        u["locked_until"] = time.time() + LOCK_SECONDS
        u["failed"] = 0
    save_users(users)
    return None, "Invalid username or password."


def log_event(username, action, detail=""):
    os.makedirs(DATA_DIR, exist_ok=True)
    new = not os.path.exists(AUDIT_FILE)
    with open(AUDIT_FILE, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "user", "action", "detail"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), username, action, detail])
