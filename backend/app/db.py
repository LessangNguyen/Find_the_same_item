"""Truy cập SQLite."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT,
    gender TEXT,
    master_category TEXT,
    sub_category TEXT,
    category TEXT,            -- sub_category sau khi gộp nhóm nhỏ vào Others
    article_type TEXT,
    colour TEXT,
    season TEXT,
    year INTEGER,
    usage TEXT,
    image_path TEXT NOT NULL, -- tương đối so với DATA_DIR
    thumb_path TEXT NOT NULL,
    hash TEXT UNIQUE,
    source TEXT,
    phash TEXT                -- dHash 64 bit (hex) để nhận diện bản gần trùng
);
CREATE TABLE IF NOT EXISTS removed (id TEXT, reason TEXT, kept_id INTEGER);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
"""

COLUMNS = ["id", "name", "gender", "master_category", "sub_category", "category",
           "article_type", "colour", "season", "year", "usage", "image_path",
           "thumb_path", "hash", "source", "phash"]


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["image_url"] = "/media/images/" + Path(d["image_path"]).name
    d["thumb_url"] = "/media/thumbs/" + Path(d["thumb_path"]).name
    return d


def recompute_categories(conn: sqlite3.Connection, min_size: int) -> dict[str, int]:
    """Gộp subCategory có < min_size ảnh vào 'Others'."""
    conn.execute("UPDATE products SET category = sub_category")
    small = [r[0] for r in conn.execute(
        "SELECT sub_category FROM products GROUP BY sub_category HAVING COUNT(*) < ?", (min_size,))]
    for s in small:
        conn.execute("UPDATE products SET category='Others' WHERE sub_category=?", (s,))
    conn.commit()
    return {r[0]: r[1] for r in conn.execute(
        "SELECT category, COUNT(*) FROM products GROUP BY category ORDER BY 2 DESC")}
