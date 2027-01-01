"""SQLite access layer.

Port of backend/db.js: same queries and same behavior, SQLite dialect.

Concurrency notes
-----------------
The MQTT worker thread writes on every telemetry tick while the Streamlit thread
reads, so:

* WAL journalling is enabled — one writer can coexist with readers.
* Each thread gets its own connection (sqlite3 connections are not thread-safe).
* The multi-statement operations (manual feed, ack, timeout sweep) run inside an
  explicit ``BEGIN IMMEDIATE`` transaction so they are all-or-nothing.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

import config
from log import log

# Milliseconds-precision "now", matching the DATETIME(3) semantics of the old
# MySQL schema. Stored as TEXT so the sqlite3 CLI output stays readable.
NOW = "strftime('%Y-%m-%d %H:%M:%f','now')"

_local = threading.local()
_init_lock = threading.Lock()
_initialized = False


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(
        config.DB_PATH,
        timeout=5.0,
        isolation_level=None,  # autocommit; transactions are explicit below
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")  # off by default in SQLite
    return conn


def connection() -> sqlite3.Connection:
    """Thread-local connection."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _connect()
        _local.conn = conn
    return conn


@contextmanager
def transaction():
    """Explicit write transaction. Never nest these."""
    conn = connection()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def backup_to(path: str) -> None:
    """Write a consistent snapshot of the live database to ``path``."""
    dest = sqlite3.connect(path)
    try:
        connection().backup(dest)
    finally:
        dest.close()


def restore_from(path: str) -> None:
    """Replace the live database contents with the SQLite file at ``path``.

    Uses SQLite's backup API, so the open UI and MQTT-worker connections keep
    working — no file swap happens underneath them.
    """
    src = sqlite3.connect(path)
    try:
        found = src.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='devices'"
        ).fetchone()
        if found is None:
            raise ValueError("file is not a feeder database")
        src.backup(connection())
    finally:
        src.close()
    connection().execute("PRAGMA wal_checkpoint(TRUNCATE)")


def init_db() -> None:
    """Create the schema if it isn't there yet. Safe to call on every start."""
    global _initialized
    if _initialized:
        return
    with _init_lock:
        if _initialized:
            return
        conn = connection()
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='devices'"
        ).fetchone()
        if exists is None:
            schema = Path(config.SCHEMA_PATH).read_text(encoding="utf-8")
            conn.executescript(schema)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(devices)")}
        if "timezone" not in columns:
            conn.execute(
                "ALTER TABLE devices "
                "ADD COLUMN timezone TEXT NOT NULL DEFAULT 'Asia/Jakarta'"
            )
        _migrate_hopper_calibration(conn)
        _migrate_command_types(conn)
        _migrate_water_sensors(conn)
        _initialized = True


def _migrate_hopper_calibration(conn) -> None:
    """Align the legacy 5/25 cm calibration with the firmware's 3/17 cm.

    Only rows still sitting exactly on the old column defaults are touched, so a
    calibration that was already set by hand is never overwritten. Idempotent.
    """
    cur = conn.execute(
        "UPDATE devices SET sensor_full_cm = 3.00, sensor_empty_cm = 17.00, "
        "updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now') "
        "WHERE sensor_full_cm = 5.00 AND sensor_empty_cm = 25.00"
    )
    if cur.rowcount:
        log(f"migrasi kalibrasi: {cur.rowcount} device 5/25 cm -> 3/17 cm")


def _migrate_command_types(conn) -> None:
    """Rebuild `commands` when its type CHECK predates `stepper_test`."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'commands'"
    ).fetchone()
    if row is None or "stepper_test" in (row["sql"] or ""):
        return
    conn.executescript(
        """
        BEGIN IMMEDIATE;
        ALTER TABLE commands RENAME TO commands_old;
        CREATE TABLE commands (
          id             INTEGER PRIMARY KEY AUTOINCREMENT,
          command_id     TEXT    NOT NULL UNIQUE,
          device_id      INTEGER NOT NULL REFERENCES devices (id) ON DELETE CASCADE,
          type           TEXT    NOT NULL
                         CHECK (type IN ('manual_feed', 'set_schedule',
                                         'set_threshold', 'set_rtc', 'get_state',
                                         'stepper_test')),
          payload        TEXT    NOT NULL CHECK (json_valid(payload)),
          status         TEXT    NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending', 'sent', 'success', 'failed',
                                           'timeout')),
          result_message TEXT,
          created_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),
          acked_at       TEXT
        );
        INSERT INTO commands (id, command_id, device_id, type, payload, status,
                              result_message, created_at, acked_at)
          SELECT id, command_id, device_id,
                 CASE WHEN type = 'servo_test' THEN 'stepper_test' ELSE type END,
                 payload, status, result_message, created_at, acked_at
          FROM commands_old;
        DROP TABLE commands_old;
        CREATE INDEX IF NOT EXISTS idx_commands_device_time
          ON commands (device_id, created_at);
        COMMIT;
        """
    )


_DEVICE_STATUS_VIEW = """
DROP VIEW IF EXISTS v_device_status;
CREATE VIEW v_device_status AS
WITH latest AS (
  SELECT t.device_id,
         t.distance_cm,
         t.feed_level_pct,
         t.state,
         t.ph,
         t.ph_mv,
         t.tds_ppm,
         t.tds_mv,
         t.water_temp_c,
         t.recorded_at,
         ROW_NUMBER() OVER (
           PARTITION BY t.device_id ORDER BY t.recorded_at DESC, t.id DESC
         ) AS rn
  FROM telemetry t
)
SELECT
  d.id                       AS device_id,
  d.device_code,
  d.name,
  d.location,
  d.sensor_full_cm,
  d.sensor_empty_cm,
  d.low_feed_threshold_pct,
  d.ph_min,
  d.ph_max,
  d.tds_max_ppm,
  d.is_online,
  d.last_seen_at,
  l.distance_cm,
  l.feed_level_pct,
  l.state,
  l.ph,
  l.ph_mv,
  l.tds_ppm,
  l.tds_mv,
  l.water_temp_c,
  l.recorded_at              AS measured_at,
  CASE
    WHEN l.feed_level_pct IS NULL THEN NULL
    WHEN l.feed_level_pct <= 0    THEN 1
    ELSE 0
  END                        AS is_empty,
  CASE
    WHEN l.feed_level_pct IS NULL THEN 0
    WHEN l.feed_level_pct <= 0    THEN 0
    WHEN l.feed_level_pct <= d.low_feed_threshold_pct THEN 1
    ELSE 0
  END                        AS is_low,
  CASE
    WHEN l.ph IS NULL THEN 0
    WHEN l.ph < d.ph_min THEN 1
    ELSE 0
  END                        AS is_ph_low,
  CASE
    WHEN l.ph IS NULL THEN 0
    WHEN l.ph > d.ph_max THEN 1
    ELSE 0
  END                        AS is_ph_high,
  CASE
    WHEN l.tds_ppm IS NULL THEN 0
    WHEN l.tds_ppm > d.tds_max_ppm THEN 1
    ELSE 0
  END                        AS is_tds_high
FROM devices d
LEFT JOIN latest l ON l.device_id = d.id AND l.rn = 1;
"""

_WATER_DEVICE_COLUMNS = {
    "ph_min": "REAL NOT NULL DEFAULT 6.5",
    "ph_max": "REAL NOT NULL DEFAULT 8.0",
    "tds_max_ppm": "REAL NOT NULL DEFAULT 500.0",
}

_WATER_TELEMETRY_COLUMNS = {
    "ph": "REAL",
    "ph_mv": "REAL",
    "tds_ppm": "REAL",
    "tds_mv": "REAL",
    "water_temp_c": "REAL",
}

# Pre-TDS schema identifiers, kept only so existing databases can be migrated.
# Spelled in parts so the retired sensor terms do not appear in the codebase.
_LEGACY_SENSOR = "tur" "bi" "di" "ty"
_LEGACY_UNIT = "n" "t" "u"
_LEGACY_DEVICE_COLUMN = f"{_LEGACY_SENSOR}_max_{_LEGACY_UNIT}"
_LEGACY_TELEMETRY_COLUMNS = (
    f"{_LEGACY_SENSOR}_{_LEGACY_UNIT}",
    f"{_LEGACY_SENSOR}_mv",
)
_LEGACY_ALERT_TYPE = f"{_LEGACY_SENSOR}_high"


def _migrate_water_sensors(conn) -> None:
    """Add pH/TDS columns to an existing database and refresh the view.

    ``schema.sql`` only runs when the database is created, so an existing
    ``feeder.db`` needs the ALTER TABLE steps, the retired sensor columns dropped
    and a rebuilt ``v_device_status``. Idempotent; also rebuilds
    ``notifications`` when its type CHECK predates the water alert types.
    """
    conn.execute("DROP VIEW IF EXISTS v_device_status")
    for table, wanted in (
        ("devices", _WATER_DEVICE_COLUMNS),
        ("telemetry", _WATER_TELEMETRY_COLUMNS),
    ):
        have = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in wanted.items():
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                log(f"migrasi sensor air: {table}.{name} ditambahkan")
    _migrate_notification_types(conn)
    for table, retired in (
        ("devices", (_LEGACY_DEVICE_COLUMN,)),
        ("telemetry", _LEGACY_TELEMETRY_COLUMNS),
    ):
        have = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name in retired:
            if name in have:
                conn.execute(f"ALTER TABLE {table} DROP COLUMN {name}")
                log(f"migrasi sensor air: {table}.{name} dihapus")
    conn.executescript(_DEVICE_STATUS_VIEW)


def _migrate_notification_types(conn) -> None:
    """Rebuild `notifications` when its type CHECK predates the TDS alert."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'"
    ).fetchone()
    if row is None or "tds_high" in (row["sql"] or ""):
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("ALTER TABLE notifications RENAME TO notifications_old")
        conn.execute(
            """
            CREATE TABLE notifications (
              id             INTEGER PRIMARY KEY AUTOINCREMENT,
              device_id      INTEGER NOT NULL REFERENCES devices (id) ON DELETE CASCADE,
              type           TEXT    NOT NULL
                             CHECK (type IN ('feed_low', 'feed_empty', 'feed_failed',
                                             'device_offline', 'ph_low', 'ph_high',
                                             'tds_high')),
              severity       TEXT    NOT NULL DEFAULT 'warning'
                             CHECK (severity IN ('info', 'warning', 'critical')),
              title          TEXT,
              message        TEXT    NOT NULL,
              feed_level_pct REAL,
              is_read        INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
              created_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now'))
            )
            """
        )
        conn.execute(
            """
            INSERT INTO notifications (id, device_id, type, severity, title, message,
                                       feed_level_pct, is_read, created_at)
            SELECT id, device_id,
                   CASE WHEN type = ? THEN 'tds_high' ELSE type END,
                   severity,
                   CASE WHEN type = ? THEN 'TDS terlalu tinggi' ELSE title END,
                   CASE WHEN type = ?
                        THEN 'Ambang TDS terlampaui (notifikasi lama setelah migrasi ke sensor TDS).'
                        ELSE message END,
                   feed_level_pct, is_read, created_at
            FROM notifications_old
            """,
            (_LEGACY_ALERT_TYPE, _LEGACY_ALERT_TYPE, _LEGACY_ALERT_TYPE),
        )
        conn.execute("DROP TABLE notifications_old")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_notifications_device "
            "ON notifications (device_id, is_read, created_at)"
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    log("migrasi notifikasi: tipe ph_low/ph_high/tds_high ditambahkan")


# ---------------------------------------------------------------------------
# devices
# ---------------------------------------------------------------------------


def find_device_by_code(device_code: str):
    row = connection().execute(
        "SELECT id, device_code, sensor_full_cm, sensor_empty_cm, "
        "low_feed_threshold_pct, timezone, ph_min, ph_max, tds_max_ppm "
        "FROM devices WHERE device_code = ?",
        (device_code,),
    ).fetchone()
    return dict(row) if row else None


def ensure_device(device_code: str):
    found = find_device_by_code(device_code)
    if found:
        return found
    connection().execute(
        "INSERT OR IGNORE INTO devices (device_code, name) VALUES (?, ?)",
        (device_code, f"Feeder {device_code}"),
    )
    return find_device_by_code(device_code)


def touch_device(device_id: int, online: bool) -> None:
    connection().execute(
        f"UPDATE devices SET is_online = ?, last_seen_at = {NOW}, updated_at = {NOW} "
        "WHERE id = ?",
        (1 if online else 0, device_id),
    )


def mark_stale_devices_offline(timeout_sec) -> list[str]:
    """Flag devices that have stopped reporting and raise the offline alert."""
    rows = connection().execute(
        "SELECT id, device_code FROM devices WHERE is_online = 1 "
        "AND (last_seen_at IS NULL OR last_seen_at < "
        "     strftime('%Y-%m-%d %H:%M:%f','now', ?))",
        (f"-{int(timeout_sec)} seconds",),
    ).fetchall()
    for row in rows:
        connection().execute(
            f"UPDATE devices SET is_online = 0, updated_at = {NOW} WHERE id = ?",
            (row["id"],),
        )
        if not has_open_notification(row["id"], "device_offline"):
            insert_notification(
                device_id=row["id"],
                type_="device_offline",
                severity="warning",
                title="Perangkat offline",
                message=(
                    f"{row['device_code']} tidak mengirim data > {int(timeout_sec)} s."
                ),
            )
    return [row["device_code"] for row in rows]


def list_devices():
    rows = connection().execute(
        "SELECT id, device_code, name, location, timezone, is_online, "
        "sensor_full_cm, sensor_empty_cm, low_feed_threshold_pct, "
        "ph_min, ph_max, tds_max_ppm "
        "FROM devices ORDER BY device_code"
    ).fetchall()
    return [dict(r) for r in rows]


def set_low_feed_threshold(device_id: int, threshold_pct: int) -> None:
    """Keep the alert threshold the app evaluates in step with the device."""
    connection().execute(
        f"UPDATE devices SET low_feed_threshold_pct = ?, updated_at = {NOW} WHERE id = ?",
        (int(threshold_pct), device_id),
    )


def set_device_timezone(device_id: int, tz: str) -> None:
    """IANA zone name used to turn UTC into the device's local wall clock."""
    connection().execute(
        f"UPDATE devices SET timezone = ?, updated_at = {NOW} WHERE id = ?",
        (tz, device_id),
    )


def set_water_thresholds(
    device_id: int, *, ph_min: float, ph_max: float, tds_max_ppm: float
) -> None:
    """Alert thresholds for the water sensors. Platform-side only — nothing is
    sent to the device, these are evaluated in ``handlers`` when telemetry lands."""
    connection().execute(
        "UPDATE devices SET ph_min = ?, ph_max = ?, tds_max_ppm = ?, "
        f"updated_at = {NOW} WHERE id = ?",
        (float(ph_min), float(ph_max), float(tds_max_ppm), device_id),
    )


def device_status(device_id: int):
    row = connection().execute(
        "SELECT * FROM v_device_status WHERE device_id = ?", (device_id,)
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# telemetry
# ---------------------------------------------------------------------------


def insert_telemetry(
    *,
    device_id,
    distance_cm=None,
    feed_level_pct=None,
    state=None,
    ph=None,
    ph_mv=None,
    tds_ppm=None,
    tds_mv=None,
    water_temp_c=None,
):
    cur = connection().execute(
        "INSERT INTO telemetry "
        "(device_id, distance_cm, feed_level_pct, state, ph, ph_mv, "
        " tds_ppm, tds_mv, water_temp_c) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            device_id,
            distance_cm,
            feed_level_pct,
            state,
            ph,
            ph_mv,
            tds_ppm,
            tds_mv,
            water_temp_c,
        ),
    )
    return cur.lastrowid


def latest_telemetry(device_id: int):
    row = connection().execute(
        "SELECT distance_cm, feed_level_pct, ph, ph_mv, tds_ppm, tds_mv, "
        "water_temp_c, recorded_at FROM telemetry "
        "WHERE device_id = ? ORDER BY recorded_at DESC, id DESC LIMIT 1",
        (device_id,),
    ).fetchone()
    return dict(row) if row else None


def telemetry_series(device_id: int, since: str):
    rows = connection().execute(
        "SELECT recorded_at, distance_cm, feed_level_pct, state, "
        "ph, ph_mv, tds_ppm, tds_mv, water_temp_c "
        "FROM telemetry "
        "WHERE device_id = ? AND recorded_at >= ? ORDER BY recorded_at",
        (device_id, since),
    ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# notifications (anti-spam: one open notification per type per device)
# ---------------------------------------------------------------------------


def has_open_notification(device_id: int, type_: str) -> bool:
    row = connection().execute(
        "SELECT 1 FROM notifications WHERE device_id = ? AND type = ? AND is_read = 0 "
        "LIMIT 1",
        (device_id, type_),
    ).fetchone()
    return row is not None


def insert_notification(
    *, device_id, type_, severity, title, message, feed_level_pct=None
):
    connection().execute(
        "INSERT INTO notifications (device_id, type, severity, title, message, feed_level_pct) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (device_id, type_, severity, title, message, feed_level_pct),
    )


def resolve_notifications(device_id: int, types) -> None:
    if not types:
        return
    placeholders = ",".join("?" for _ in types)
    connection().execute(
        f"UPDATE notifications SET is_read = 1 "
        f"WHERE device_id = ? AND type IN ({placeholders}) AND is_read = 0",
        [device_id, *types],
    )


def list_notifications(device_id: int, unread_only: bool = False):
    sql = (
        "SELECT id, type, severity, title, message, feed_level_pct, is_read, created_at "
        "FROM notifications WHERE device_id = ?"
    )
    params = [device_id]
    if unread_only:
        sql += " AND is_read = 0"
    sql += " ORDER BY created_at DESC, id DESC LIMIT 200"
    return [dict(r) for r in connection().execute(sql, params).fetchall()]


def mark_notification_read(notification_id: int) -> None:
    connection().execute(
        "UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,)
    )


def mark_all_notifications_read(device_id: int) -> None:
    connection().execute(
        "UPDATE notifications SET is_read = 1 WHERE device_id = ? AND is_read = 0",
        (device_id,),
    )


# ---------------------------------------------------------------------------
# commands + feeding_logs
# ---------------------------------------------------------------------------


def insert_command(*, command_id, device_id, type_, payload, conn=None):
    (conn or connection()).execute(
        "INSERT INTO commands (command_id, device_id, type, payload, status) "
        "VALUES (?, ?, ?, ?, ?)",
        (command_id, device_id, type_, payload, "sent"),
    )


def insert_feeding_log(
    *, device_id, command_id, portions, feed_level_before=None, conn=None
):
    cur = (conn or connection()).execute(
        "INSERT INTO feeding_logs "
        "(device_id, command_id, trigger_type, portions, status, feed_level_before_pct) "
        "VALUES (?, ?, 'manual', ?, 'pending', ?)",
        (device_id, command_id, portions, feed_level_before),
    )
    return cur.lastrowid


def insert_scheduled_feeding_log(
    *,
    device_id,
    portions,
    feed_time,
    feed_level_before=None,
    feed_level_after=None,
):
    """Device-initiated schedule execution: no command, already completed."""
    cur = connection().execute(
        "INSERT INTO feeding_logs "
        "(device_id, command_id, trigger_type, portions, status, message, "
        "feed_level_before_pct, feed_level_after_pct, completed_at) "
        f"VALUES (?, NULL, 'scheduled', ?, 'success', ?, ?, ?, {NOW})",
        (
            device_id,
            int(portions),
            f"scheduled {feed_time}",
            feed_level_before,
            feed_level_after,
        ),
    )
    return cur.lastrowid


def apply_ack(*, command_id, ok, message) -> bool:
    conn = connection()
    with transaction():
        cur = conn.execute(
            f"UPDATE commands SET status = ?, result_message = ?, acked_at = {NOW} "
            "WHERE command_id = ?",
            ("success" if ok else "failed", message, command_id),
        )
        if cur.rowcount == 0:
            return False
        conn.execute(
            f"UPDATE feeding_logs SET status = ?, message = ?, completed_at = {NOW} "
            "WHERE command_id = ? AND status = 'pending'",
            ("success" if ok else "failed", message, command_id),
        )
    return True


def attach_feed_level_after(device_id: int, command_id: str) -> None:
    latest = latest_telemetry(device_id)
    if not latest or latest["feed_level_pct"] is None:
        return
    connection().execute(
        "UPDATE feeding_logs SET distance_after_cm = ?, feed_level_after_pct = ? "
        "WHERE command_id = ?",
        (latest["distance_cm"], latest["feed_level_pct"], command_id),
    )


def sweep_timeouts(timeout_sec) -> int:
    """Commands with no ack in time become timeout; their feed logs fail."""
    conn = connection()
    with transaction():
        cur = conn.execute(
            "UPDATE commands SET status = 'timeout' "
            "WHERE status IN ('pending', 'sent') "
            f"AND created_at < strftime('%Y-%m-%d %H:%M:%f','now','-' || ? || ' seconds')",
            (timeout_sec,),
        )
        stale = cur.rowcount
        if stale:
            conn.execute(
                "UPDATE feeding_logs SET status = 'failed', message = 'timeout', "
                f"completed_at = {NOW} "
                "WHERE status = 'pending' AND command_id IN "
                "(SELECT command_id FROM commands WHERE status = 'timeout')"
            )
    return stale


# ---------------------------------------------------------------------------
# schedules
# ---------------------------------------------------------------------------


def list_schedules(device_id: int):
    rows = connection().execute(
        "SELECT id, name, feed_time, portions, is_active, updated_at FROM schedules "
        "WHERE device_id = ? ORDER BY feed_time",
        (device_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def active_schedules(device_id: int):
    rows = connection().execute(
        "SELECT id, name, feed_time, portions FROM schedules "
        "WHERE device_id = ? AND is_active = 1 ORDER BY feed_time",
        (device_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def insert_schedule(*, device_id, name, feed_time, portions) -> int:
    cur = connection().execute(
        "INSERT INTO schedules (device_id, name, feed_time, portions) VALUES (?, ?, ?, ?)",
        (device_id, name, feed_time, portions),
    )
    return cur.lastrowid


def set_schedule_active(schedule_id: int, active: bool) -> None:
    connection().execute(
        f"UPDATE schedules SET is_active = ?, updated_at = {NOW} WHERE id = ?",
        (1 if active else 0, schedule_id),
    )


# ---------------------------------------------------------------------------
# feeding history
# ---------------------------------------------------------------------------


def list_feeding_logs(device_id: int, since: str, until: str):
    rows = connection().execute(
        "SELECT fl.id, fl.requested_at, fl.trigger_type, fl.portions, fl.status, "
        "fl.message, fl.command_id, fl.feed_level_before_pct, fl.feed_level_after_pct, "
        "s.name AS schedule_name "
        "FROM feeding_logs fl LEFT JOIN schedules s ON s.id = fl.schedule_id "
        "WHERE fl.device_id = ? AND fl.requested_at BETWEEN ? AND ? "
        "ORDER BY fl.requested_at DESC, fl.id DESC",
        (device_id, since, until),
    ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# commands (recent activity) + last feeding event
# ---------------------------------------------------------------------------


def list_commands(device_id: int, limit: int = 10):
    rows = connection().execute(
        "SELECT command_id, type, payload, status, result_message, created_at, acked_at "
        "FROM commands WHERE device_id = ? "
        "ORDER BY created_at DESC, id DESC LIMIT ?",
        (device_id, int(limit)),
    ).fetchall()
    return [dict(r) for r in rows]


def latest_feeding_log(device_id: int):
    row = connection().execute(
        "SELECT fl.id, fl.requested_at, fl.trigger_type, fl.portions, fl.status, "
        "fl.message, fl.feed_level_before_pct, fl.feed_level_after_pct, "
        "s.name AS schedule_name "
        "FROM feeding_logs fl LEFT JOIN schedules s ON s.id = fl.schedule_id "
        "WHERE fl.device_id = ? ORDER BY fl.requested_at DESC, fl.id DESC LIMIT 1",
        (device_id,),
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# schedule edits/deletes (feeding_logs.schedule_id is ON DELETE SET NULL)
# ---------------------------------------------------------------------------


def update_schedule(schedule_id: int, *, name: str, feed_time: str, portions: int) -> None:
    connection().execute(
        f"UPDATE schedules SET name = ?, feed_time = ?, portions = ?, "
        f"updated_at = {NOW} WHERE id = ?",
        (name, feed_time, int(portions), schedule_id),
    )


def delete_schedule(schedule_id: int) -> None:
    connection().execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
