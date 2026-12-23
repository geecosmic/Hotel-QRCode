# =========================FOR LIVE DB==========================================
# import sqlite3
# from datetime import datetime
# from pathlib import Path

# PROJECT_DIR = Path("/home/<your-username>/hotel_supabaseDB")   # ← change to your PythonAnywhere path
# DB_PATH = PROJECT_DIR / "db.sqlite3"
# BACKUP_DIR = PROJECT_DIR / "backups"
# KEEP_DAYS = 14

# BACKUP_DIR.mkdir(exist_ok=True)

# today = datetime.now().strftime("%Y-%m-%d")
# backup_path = BACKUP_DIR / f"db-{today}.sqlite3"

# # Safe online backup (works even while the app is writing / WAL mode)
# src = sqlite3.connect(str(DB_PATH))
# dst = sqlite3.connect(str(backup_path))
# src.backup(dst)
# dst.close()
# src.close()

# print(f"Backup created: {backup_path} ({backup_path.stat().st_size // 1024} KB)")

# # Prune old backups
# cutoff = datetime.now().timestamp() - KEEP_DAYS * 86400
# for f in BACKUP_DIR.glob("db-*.sqlite3"):
#     if f.stat().st_mtime < cutoff:
#         f.unlink()
#         print(f"Removed old backup: {f.name}")

# ============================================================================================== 


import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(r"C:\Users\User\Desktop\hotel_concierge")   # ← your local project folder
DB_PATH = PROJECT_DIR / "db.sqlite3"
BACKUP_DIR = PROJECT_DIR / "backups"
KEEP_DAYS = 14

BACKUP_DIR.mkdir(exist_ok=True)

today = datetime.now().strftime("%Y-%m-%d")
backup_path = BACKUP_DIR / f"db-{today}.sqlite3"

src = sqlite3.connect(str(DB_PATH))
dst = sqlite3.connect(str(backup_path))
src.backup(dst)
dst.close()
src.close()

print(f"Backup created: {backup_path} ({backup_path.stat().st_size // 1024} KB)")

cutoff = datetime.now().timestamp() - KEEP_DAYS * 86400
for f in BACKUP_DIR.glob("db-*.sqlite3"):
    if f.stat().st_mtime < cutoff:
        f.unlink()
        print(f"Removed old backup: {f.name}")