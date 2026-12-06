import json
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "autochat.db"


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            INSERT OR IGNORE INTO campaigns (id, name) VALUES (1, 'Kampanye Default');

            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER NOT NULL DEFAULT 1,
                phone TEXT NOT NULL,
                name TEXT DEFAULT '',
                variables_json TEXT DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'pending',
                error_message TEXT DEFAULT '',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS campaign_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                active_campaign_id INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'idle',
                device_serial TEXT DEFAULT '',
                wa_package TEXT NOT NULL DEFAULT 'com.whatsapp',
                template TEXT DEFAULT '',
                templates_json TEXT DEFAULT '[]',
                dry_run INTEGER NOT NULL DEFAULT 0,
                delay_min_sec INTEGER NOT NULL DEFAULT 5,
                delay_max_sec INTEGER NOT NULL DEFAULT 10,
                batch_size INTEGER NOT NULL DEFAULT 20,
                batch_pause_min INTEGER NOT NULL DEFAULT 3,
                sent_in_batch INTEGER NOT NULL DEFAULT 0,
                last_message TEXT DEFAULT ''
            );

            INSERT OR IGNORE INTO campaign_state (id, status) VALUES (1, 'idle');
            """
        )
        state_cols = {r["name"] for r in conn.execute("PRAGMA table_info(campaign_state)").fetchall()}
        if "templates_json" not in state_cols:
            conn.execute("ALTER TABLE campaign_state ADD COLUMN templates_json TEXT DEFAULT '[]'")
        if "active_campaign_id" not in state_cols:
            conn.execute("ALTER TABLE campaign_state ADD COLUMN active_campaign_id INTEGER NOT NULL DEFAULT 1")
        if "dry_run" not in state_cols:
            conn.execute("ALTER TABLE campaign_state ADD COLUMN dry_run INTEGER NOT NULL DEFAULT 0")

        contact_cols = {r["name"] for r in conn.execute("PRAGMA table_info(contacts)").fetchall()}
        if "campaign_id" not in contact_cols:
            conn.execute("ALTER TABLE contacts ADD COLUMN campaign_id INTEGER NOT NULL DEFAULT 1")


def get_active_campaign_id(db_path: Path = DEFAULT_DB_PATH) -> int:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT active_campaign_id FROM campaign_state WHERE id = 1").fetchone()
        return int(row["active_campaign_id"]) if row else 1


def create_campaign(name: str, db_path: Path = DEFAULT_DB_PATH) -> int:
    clean_name = name.strip() or "Kampanye Baru"
    with get_connection(db_path) as conn:
        cur = conn.execute("INSERT INTO campaigns (name) VALUES (?)", (clean_name,))
        cid = int(cur.lastrowid)
        conn.execute("UPDATE campaign_state SET active_campaign_id = ? WHERE id = 1", (cid,))
        return cid


def select_campaign(campaign_id: int, db_path: Path = DEFAULT_DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT id FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
        if not row:
            return False
        conn.execute("UPDATE campaign_state SET active_campaign_id = ? WHERE id = 1", (campaign_id,))
        return True


def list_campaigns(db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.name, c.created_at,
                   COUNT(ct.id) AS total,
                   SUM(CASE WHEN ct.status = 'sent' THEN 1 ELSE 0 END) AS sent,
                   SUM(CASE WHEN ct.status = 'failed' THEN 1 ELSE 0 END) AS failed,
                   SUM(CASE WHEN ct.status = 'pending' THEN 1 ELSE 0 END) AS pending
            FROM campaigns c
            LEFT JOIN contacts ct ON ct.campaign_id = c.id
            GROUP BY c.id
            ORDER BY c.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def add_contacts(
    items: list[dict[str, Any]],
    db_path: Path = DEFAULT_DB_PATH,
    deduplicate: bool = True,
    campaign_id: int | None = None,
) -> tuple[int, int]:
    """Insert contacts and return (added_count, skipped_duplicates)."""
    if not items:
        return (0, 0)
    cid = campaign_id if campaign_id is not None else get_active_campaign_id(db_path)
    with get_connection(db_path) as conn:
        existing_phones: set[str] = set()
        if deduplicate:
            existing_phones = {
                r["phone"]
                for r in conn.execute(
                    "SELECT phone FROM contacts WHERE campaign_id = ?", (cid,)
                ).fetchall()
            }

        to_insert: list[tuple[int, str, str, str]] = []
        skipped = 0
        for item in items:
            phone = item["phone"]
            if deduplicate and phone in existing_phones:
                skipped += 1
                continue
            if deduplicate:
                existing_phones.add(phone)
            to_insert.append(
                (
                    cid,
                    phone,
                    item.get("name", ""),
                    json.dumps(item.get("variables", {}), ensure_ascii=False),
                )
            )

        if to_insert:
            conn.executemany(
                """
                INSERT INTO contacts (campaign_id, phone, name, variables_json, status)
                VALUES (?, ?, ?, ?, 'pending')
                """,
                to_insert,
            )
        return (len(to_insert), skipped)


def list_headers(db_path: Path = DEFAULT_DB_PATH, campaign_id: int | None = None) -> list[str]:
    """Collect unique variable/header keys across stored contacts in active campaign."""
    cid = campaign_id if campaign_id is not None else get_active_campaign_id(db_path)
    headers: list[str] = []
    seen: set[str] = set()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT variables_json FROM contacts WHERE campaign_id = ?", (cid,)
        ).fetchall()
    for r in rows:
        try:
            data = json.loads(r["variables_json"] or "{}")
        except json.JSONDecodeError:
            continue
        for k in data.keys():
            if k not in seen:
                seen.add(k)
                headers.append(k)
    return headers


def list_contacts(db_path: Path = DEFAULT_DB_PATH, campaign_id: int | None = None) -> list[dict[str, Any]]:
    cid = campaign_id if campaign_id is not None else get_active_campaign_id(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, campaign_id, phone, name, variables_json, status, error_message, updated_at
            FROM contacts
            WHERE campaign_id = ?
            ORDER BY id ASC
            """,
            (cid,),
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        try:
            d["variables"] = json.loads(d.pop("variables_json") or "{}")
        except json.JSONDecodeError:
            d["variables"] = {}
        result.append(d)
    return result


def get_pending_contacts(db_path: Path = DEFAULT_DB_PATH, campaign_id: int | None = None) -> list[dict[str, Any]]:
    cid = campaign_id if campaign_id is not None else get_active_campaign_id(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, campaign_id, phone, name, variables_json, status
            FROM contacts
            WHERE campaign_id = ? AND status = 'pending'
            ORDER BY id ASC
            """,
            (cid,),
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        try:
            d["variables"] = json.loads(d.pop("variables_json") or "{}")
        except json.JSONDecodeError:
            d["variables"] = {}
        result.append(d)
    return result


def update_contact_status(
    contact_id: int,
    status: str,
    error_message: str = "",
    db_path: Path = DEFAULT_DB_PATH,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE contacts
            SET status = ?, error_message = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, error_message, contact_id),
        )


def clear_contacts(db_path: Path = DEFAULT_DB_PATH, campaign_id: int | None = None) -> None:
    cid = campaign_id if campaign_id is not None else get_active_campaign_id(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM contacts WHERE campaign_id = ?", (cid,))


def reset_failed_to_pending(db_path: Path = DEFAULT_DB_PATH, campaign_id: int | None = None) -> int:
    cid = campaign_id if campaign_id is not None else get_active_campaign_id(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE contacts SET status = 'pending', error_message = '' WHERE campaign_id = ? AND status = 'failed'",
            (cid,),
        )
        return cur.rowcount


def get_campaign_state(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM campaign_state WHERE id = 1").fetchone()
        return dict(row) if row else {}


def update_campaign_state(
    db_path: Path = DEFAULT_DB_PATH, **fields: Any
) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    vals = list(fields.values())
    with get_connection(db_path) as conn:
        conn.execute(f"UPDATE campaign_state SET {cols} WHERE id = 1", vals)
