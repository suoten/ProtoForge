"""Module: session."""

import json
import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import aiosqlite

from protoforge.models.device import DeviceConfig, PointConfig
from protoforge.models.scenario import Rule, ScenarioConfig
from protoforge.models.template import TemplateDetail

logger = logging.getLogger(__name__)


def _safe_json_loads(value: str, default=None):
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError, ValueError) as e:
        logger.warning("Failed to parse JSON value: %s, using default", e)
        return default if default is not None else []

try:
    # FIXED(v1.6.0): 走 app_root（冻结模式 = exe 旁 data/），配置随目录走
    from protoforge.core.paths import app_root as _app_root
    _DEFAULT_DB_PATH = _app_root() / "data" / "protoforge.db"
except Exception as e:
    logger.debug("<module>: ignored exception: %s", e)
    _DEFAULT_DB_PATH = Path(__file__).parent.parent / "data" / "protoforge.db"

_BUSY_TIMEOUT_MS = 5000
_MAX_QUERY_COUNT = 10000
_MAX_QUERY_OFFSET = 1000000
_AUDIT_LOG_LIMIT = 5000


class Database:
    def __init__(self, db_path: str | None = None):
        self._db_path = db_path or str(_DEFAULT_DB_PATH)
        self._db: aiosqlite.Connection | None = None
        self._is_postgres = False
        self._pg_pool = None
        self._checkpoint_task: asyncio.Task | None = None

    def _is_postgresql_url(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme in ("postgresql", "postgres", "postgresql+asyncpg")

    async def connect(self) -> None:
        if self._is_postgresql_url(self._db_path):
            await self._connect_postgres()
        else:
            await self._connect_sqlite()

    async def _connect_sqlite(self) -> None:
        import sqlite3

        try:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)

            # ---- Phase 1: Check and recover corrupted database ----
            await self._attempt_db_recovery(self._db_path, shutil, sqlite3)

            # ---- Phase 2: Connect normally ----
            self._db = await aiosqlite.connect(self._db_path)
            self._db.row_factory = aiosqlite.Row
            await self._db.execute("PRAGMA journal_mode=WAL")
            await self._db.execute("PRAGMA synchronous=NORMAL")
            await self._db.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
            # FIXED(严重数据丢失 Bug): 周期性被动 checkpoint —— 桌面模式 checkpoint 少，
            # WAL 会远大于主库（曾触发“删 WAL 防损坏”的错误逻辑导致用户设备全丢），
            # 且主库长期不更新会误导用户判断。每 60s 被动 checkpoint 保持 WAL 有界。
            self._checkpoint_task = asyncio.create_task(self._periodic_checkpoint())
            await self._create_tables_sqlite()
            logger.info("SQLite database connected: %s", self._db_path)
        except Exception as e:
            logger.exception("Failed to connect to SQLite database at %s: %s", self._db_path, e)
            raise RuntimeError(f"SQLite connection failed: {e}") from e

    async def _attempt_db_recovery(self, db_path: str, shutil, sqlite3) -> None:
        """Attempt to detect and recover a corrupted SQLite database, trying multiple strategies."""
        db_file = Path(db_path)
        db_exists = db_file.exists()

        # ---- Strategy 1: WAL checkpoint recovery ----
        if db_exists:
            await self._try_wal_recovery(db_path)

        # ---- Strategy 2: Check integrity after WAL recovery ----
        if db_exists and db_file.exists():
            try:
                check_conn = await aiosqlite.connect(db_path)
                try:
                    cursor = await check_conn.execute("PRAGMA integrity_check")
                    row = await cursor.fetchone()
                    if row and row[0] == "ok":
                        logger.info("Database integrity check passed")
                        return
                    else:
                        logger.warning("Database integrity check failed: %s, will attempt rebuild", row[0] if row else "unknown")
                finally:
                    await check_conn.close()
            except Exception as check_err:
                logger.warning("Database integrity check error: %s, will attempt rebuild", check_err)

        # ---- Strategy 3: SQLite .recover ----
        if db_exists and db_file.exists():
            await self._try_sqlite_recover(db_path, sqlite3)

        # ---- Strategy 4: Final check ----
        if db_exists and db_file.exists():
            try:
                check_conn = await aiosqlite.connect(db_path)
                try:
                    cursor = await check_conn.execute("PRAGMA integrity_check")
                    row = await cursor.fetchone()
                    if row and row[0] == "ok":
                        logger.info("Database recovered successfully after repair attempts")
                        return
                finally:
                    await check_conn.close()
            except Exception as e:
                logger.debug("Database integrity check failed after recovery attempts: %s", e)

            # ---- Strategy 5: Backup corrupted and recreate ----
            backup_path = db_path + ".corrupted"
            try:
                shutil.move(db_path, backup_path)
                logger.warning("Corrupted database moved to %s, will recreate", backup_path)
            except OSError as move_err:
                logger.exception("Failed to backup corrupted database: %s", move_err)
                # Last resort: try to delete and recreate
                try:
                    db_file.unlink(missing_ok=True)
                    logger.warning("Deleted corrupted database, will recreate")
                except OSError as del_err:
                    logger.exception("Failed to delete corrupted database: %s", del_err)
                    raise RuntimeError(
                        f"Database is corrupted and could not be recovered or backed up. "
                        f"Please manually delete {db_path} and restart."
                    ) from move_err

    async def _try_wal_recovery(self, db_path: str) -> bool:
        """Try to recover database via WAL checkpoint. Returns True if recovery succeeded."""
        db_file = Path(db_path)
        wal_path = db_path + "-wal"
        shm_path = db_path + "-shm"

        # If WAL file is very large relative to main db, the WAL itself may be the problem
        wal_path_obj = Path(wal_path)
        if wal_path_obj.exists() and db_file.exists():
            try:
                wal_size = db_file.stat().st_size
                if wal_size > 0:
                    wal_size_ratio = Path(wal_path).stat().st_size / wal_size
                    # FIXED(严重数据丢失 Bug): 原实现在 WAL > 主库 10 倍时直接删除 WAL ——
                    # 但本项目写入模式下 WAL 大于主库是正常状态（checkpoint 少，主库长期
                    # 只有几 KB），删除 WAL 会毁灭所有未 checkpoint 的已提交数据。
                    # 用户实测：建设备→关进程→重启，WAL 被删，设备全部丢失。
                    # SQLite 打开时自带 WAL 重放与损坏帧处理，删除 WAL 永远是错的。
                    # 正确做法：正常打开 + 下方 checkpoint 把 WAL 合并进主库。
                    if wal_size_ratio > 10:
                        logger.info(
                            "WAL file is %dx larger than main database (normal for write-heavy "
                            "workloads with few checkpoints); merging via checkpoint instead of deleting",
                            wal_size_ratio,
                        )
            except Exception as e:
                logger.debug("WAL size check failed: %s", e)

        try:
            recover_conn = await aiosqlite.connect(db_path)
            try:
                await recover_conn.execute("PRAGMA journal_mode=WAL")
                await recover_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                cursor2 = await recover_conn.execute("PRAGMA integrity_check")
                row2 = await cursor2.fetchone()
                if row2 and row2[0] == "ok":
                    logger.info("Database recovered after WAL checkpoint")
                    return True
            finally:
                try:
                    await recover_conn.close()
                except Exception as e:
                    logger.debug("Failed to close recovery connection: %s", e)
        except Exception as e:
            logger.debug("WAL checkpoint recovery attempt failed: %s", e)
        return False

    async def _try_sqlite_recover(self, db_path: str, sqlite3) -> None:
        """Use SQLite's .recover command-line utility to recover data from corrupted database."""
        import datetime
        import os
        import subprocess

        db_file = Path(db_path)
        if not db_file.exists():
            return

        try:
            # Use sqlite3 CLI .recover if available
            # BUG-06: 恢复输出文件必须与主库同目录（保证 os.replace 原子替换，避免跨分区 copy+unlink）
            temp_path = None
            try:
                temp_path = str(db_file.parent / f".{db_file.name}.recover-{os.getpid()}.tmp")
                # Try to recover using sqlite3 CLI
                result = await asyncio.to_thread(
                    subprocess.run,
                    ["sqlite3", db_path, ".recover", ".output", temp_path, ".quit"],  # noqa: S607
                    capture_output=True, timeout=60,
                )
                if result.returncode == 0 and Path(temp_path).stat().st_size > 0:
                    # Verify recovered database
                    verify_conn = sqlite3.connect(temp_path)
                    try:
                        cursor = verify_conn.execute("PRAGMA integrity_check")
                        row = cursor.fetchone()
                        verify_conn.close()
                        if row and row[0] == "ok":
                            # BUG-06: 先把损坏库与旧 WAL/SHM 备份到时间戳目录再替换，
                            # 并清理旧 -wal/-shm（旧 WAL 与恢复后的新主库不匹配会导致二次损坏）
                            backup_dir = db_file.parent / f".corrupt-backup-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"
                            backup_dir.mkdir(parents=True, exist_ok=True)
                            for suffix in ("", "-wal", "-shm"):
                                src = Path(str(db_file) + suffix)
                                if src.exists():
                                    try:
                                        os.replace(str(src), str(backup_dir / src.name))
                                    except Exception as e:
                                        logger.debug("Failed to back up %s: %s", src, e)
                            os.replace(temp_path, db_path)
                            logger.info("Database recovered using sqlite3 .recover (corrupt files backed up to %s)", backup_dir)
                            return
                    except Exception as e:
                        logger.debug("Failed to verify recovered database: %s", e)
                if temp_path and Path(temp_path).exists():
                    try:
                        os.unlink(temp_path)
                    except Exception as e:
                        logger.debug("Failed to clean up temp database file: %s", e)
            except Exception as e:
                logger.debug("sqlite3 .recover failed: %s", e)
                if temp_path and Path(temp_path).exists():
                    try:
                        os.unlink(temp_path)
                    except Exception as e:
                        logger.debug("Failed to clean up temp database file: %s", e)
        except Exception as e:
            logger.debug("SQLite recover strategy failed: %s", e)

    async def _connect_postgres(self) -> None:
        try:
            import asyncpg
        except ImportError:
            raise RuntimeError(
                "PostgreSQL support requires asyncpg. Install it with: pip install asyncpg"
            ) from None
        try:
            self._pg_pool = await asyncpg.create_pool(self._db_path, min_size=2, max_size=10)
            self._is_postgres = True
            assert self._pg_pool is not None, "PostgreSQL pool creation failed"
            async with self._pg_pool.acquire() as conn:
                await self._create_tables_postgres(conn)
                await self._migrate_postgres_tables(conn)
            logger.info("PostgreSQL database connected")
        except Exception as e:
            logger.exception("Failed to connect to PostgreSQL database: %s", e)
            raise RuntimeError(f"PostgreSQL connection failed: {e}") from e

    async def _periodic_checkpoint(self) -> None:
        """周期性 WAL 被动 checkpoint：保持 WAL 体积有界、主库数据实时。"""
        try:
            while True:
                await asyncio.sleep(60)
                try:
                    if self._db:
                        await self._db.execute("PRAGMA wal_checkpoint(PASSIVE)")
                except Exception as e:
                    logger.debug("Periodic WAL checkpoint failed: %s", e)
        except asyncio.CancelledError:
            pass

    async def close(self) -> None:
        if self._is_postgres and self._pg_pool:
            await self._pg_pool.close()
            self._pg_pool = None
        elif self._db:
            if self._checkpoint_task:
                self._checkpoint_task.cancel()
                self._checkpoint_task = None
            # FIXED: 关闭前执行 WAL checkpoint，确保数据完整落盘，避免下次启动时损坏
            try:
                await self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception as e:
                logger.debug("WAL checkpoint on close failed: %s", e)
            await self._db.close()
            self._db = None

    async def _create_tables_sqlite(self) -> None:
        assert self._db is not None, "SQLite database not connected"
        await self._db.executescript("""
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                template_id TEXT,
                points TEXT NOT NULL DEFAULT '[]',
                protocol_config TEXT NOT NULL DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_devices_protocol ON devices(protocol);

            CREATE TABLE IF NOT EXISTS scenarios (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                devices TEXT NOT NULL DEFAULT '[]',
                rules TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS templates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                description TEXT DEFAULT '',
                manufacturer TEXT DEFAULT '',
                model TEXT DEFAULT '',
                points TEXT NOT NULL DEFAULT '[]',
                protocol_config TEXT NOT NULL DEFAULT '{}',
                tags TEXT NOT NULL DEFAULT '[]'
            );
            CREATE INDEX IF NOT EXISTS idx_templates_protocol ON templates(protocol);

            CREATE TABLE IF NOT EXISTS test_cases (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                tags TEXT NOT NULL DEFAULT '[]',
                steps TEXT NOT NULL DEFAULT '[]',
                setup_steps TEXT NOT NULL DEFAULT '[]',
                teardown_steps TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS test_suites (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                test_case_ids TEXT NOT NULL DEFAULT '[]',
                tags TEXT NOT NULL DEFAULT '[]',
                created_at REAL DEFAULT 0,
                updated_at REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS test_reports (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                start_time REAL DEFAULT 0,
                end_time REAL DEFAULT 0,
                total INTEGER DEFAULT 0,
                passed INTEGER DEFAULT 0,
                failed INTEGER DEFAULT 0,
                errors INTEGER DEFAULT 0,
                skipped INTEGER DEFAULT 0,
                environment TEXT NOT NULL DEFAULT '{}',
                test_cases TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                id TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at REAL DEFAULT 0,
                login_attempts INTEGER DEFAULT 0,
                locked_until REAL DEFAULT 0,
                token_version INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp REAL NOT NULL,
                action TEXT NOT NULL,
                username TEXT NOT NULL,
                resource_type TEXT NOT NULL DEFAULT '',
                resource_id TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT '',
                ip_address TEXT NOT NULL DEFAULT '',
                user_agent TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
            CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username);
            CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);

            CREATE TABLE IF NOT EXISTS recordings (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL DEFAULT 0,
                messages TEXT NOT NULL DEFAULT '[]',
                metadata TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_recordings_protocol ON recordings(protocol);

            CREATE TABLE IF NOT EXISTS integration_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT '{}',
                updated_at REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS alarm_reaction_rules (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                condition TEXT NOT NULL DEFAULT '{}',
                actions TEXT NOT NULL DEFAULT '[]',
                enabled INTEGER DEFAULT 1,
                created_at REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS test_plans (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                version TEXT NOT NULL DEFAULT '1.0.0',
                description TEXT DEFAULT '',
                config TEXT NOT NULL DEFAULT '{}',
                created_by TEXT NOT NULL DEFAULT 'admin',
                created_at REAL DEFAULT 0,
                updated_at REAL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'draft'
            );

            CREATE TABLE IF NOT EXISTS test_runs (
                id TEXT PRIMARY KEY,
                plan_id TEXT NOT NULL,
                plan_version TEXT NOT NULL DEFAULT '',
                plan_name TEXT NOT NULL DEFAULT '',
                plan_snapshot TEXT NOT NULL DEFAULT '{}',
                triggered_by TEXT NOT NULL DEFAULT 'manual',
                trigger_source TEXT NOT NULL DEFAULT 'manual',
                start_time REAL DEFAULT 0,
                end_time REAL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'running',
                environment TEXT NOT NULL DEFAULT '{}',
                results_summary TEXT NOT NULL DEFAULT '{}',
                report_data TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_test_runs_plan_id ON test_runs(plan_id);

            CREATE TABLE IF NOT EXISTS compliance_reports (
                id TEXT PRIMARY KEY,
                protocol TEXT NOT NULL,
                recording_id TEXT DEFAULT '',
                total_messages INTEGER DEFAULT 0,
                total_rules INTEGER DEFAULT 0,
                violations TEXT NOT NULL DEFAULT '[]',
                compliance_score REAL DEFAULT 100.0,
                passed INTEGER DEFAULT 1,
                created_at REAL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_compliance_protocol ON compliance_reports(protocol);
        """)
        await self._db.commit()
        await self._migrate_sqlite_tables()

    async def _migrate_sqlite_tables(self) -> None:
        assert self._db is not None, "SQLite database not connected"
        try:
            cursor = await self._db.execute("PRAGMA table_info(users)")
            columns = {row[1] for row in await cursor.fetchall()}
            if "login_attempts" not in columns:
                await self._db.execute("ALTER TABLE users ADD COLUMN login_attempts INTEGER DEFAULT 0")
            if "locked_until" not in columns:
                await self._db.execute("ALTER TABLE users ADD COLUMN locked_until REAL DEFAULT 0")
            if "token_version" not in columns:
                await self._db.execute("ALTER TABLE users ADD COLUMN token_version INTEGER DEFAULT 0")
            await self._db.commit()
        except Exception as e:
            logger.warning("SQLite migration warning: %s", e)

    async def _migrate_postgres_tables(self, conn) -> None:
        try:
            rows = await conn.fetch(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
            )
            columns = {r["column_name"] for r in rows}
            if "login_attempts" not in columns:
                await conn.execute("ALTER TABLE users ADD COLUMN login_attempts INTEGER DEFAULT 0")
            if "locked_until" not in columns:
                await conn.execute("ALTER TABLE users ADD COLUMN locked_until DOUBLE PRECISION DEFAULT 0")
            if "token_version" not in columns:
                await conn.execute("ALTER TABLE users ADD COLUMN token_version INTEGER DEFAULT 0")
        except Exception as e:
            logger.warning("PostgreSQL migration warning: %s", e)

    async def _create_tables_postgres(self, conn) -> None:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                template_id TEXT,
                points TEXT NOT NULL DEFAULT '[]',
                protocol_config TEXT NOT NULL DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_devices_protocol ON devices(protocol)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS scenarios (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                devices TEXT NOT NULL DEFAULT '[]',
                rules TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS templates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                description TEXT DEFAULT '',
                manufacturer TEXT DEFAULT '',
                model TEXT DEFAULT '',
                points TEXT NOT NULL DEFAULT '[]',
                protocol_config TEXT NOT NULL DEFAULT '{}',
                tags TEXT NOT NULL DEFAULT '[]'
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_templates_protocol ON templates(protocol)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS test_cases (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                tags TEXT NOT NULL DEFAULT '[]',
                steps TEXT NOT NULL DEFAULT '[]',
                setup_steps TEXT NOT NULL DEFAULT '[]',
                teardown_steps TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS test_suites (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                test_case_ids TEXT NOT NULL DEFAULT '[]',
                tags TEXT NOT NULL DEFAULT '[]',
                created_at REAL DEFAULT 0,
                updated_at REAL DEFAULT 0
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS test_reports (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                start_time REAL DEFAULT 0,
                end_time REAL DEFAULT 0,
                total INTEGER DEFAULT 0,
                passed INTEGER DEFAULT 0,
                failed INTEGER DEFAULT 0,
                errors INTEGER DEFAULT 0,
                skipped INTEGER DEFAULT 0,
                environment TEXT NOT NULL DEFAULT '{}',
                test_cases TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                id TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at REAL DEFAULT 0,
                login_attempts INTEGER DEFAULT 0,
                locked_until REAL DEFAULT 0,
                token_version INTEGER DEFAULT 0
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id SERIAL PRIMARY KEY,
                timestamp REAL NOT NULL,
                action TEXT NOT NULL,
                username TEXT NOT NULL,
                resource_type TEXT NOT NULL DEFAULT '',
                resource_id TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT '',
                ip_address TEXT NOT NULL DEFAULT '',
                user_agent TEXT NOT NULL DEFAULT ''
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username)")
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS recordings (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL DEFAULT 0,
                messages TEXT NOT NULL DEFAULT '[]',
                metadata TEXT NOT NULL DEFAULT '{}'
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_recordings_protocol ON recordings(protocol)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS integration_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT '{}',
                updated_at REAL DEFAULT 0
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS alarm_reaction_rules (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                condition TEXT NOT NULL DEFAULT '{}',
                actions TEXT NOT NULL DEFAULT '[]',
                enabled INTEGER DEFAULT 1,
                created_at REAL DEFAULT 0
            )
        """)

    async def _execute(self, sql: str, params: tuple = ()) -> None:
        if self._is_postgres:
            if self._pg_pool is None:
                raise RuntimeError("PostgreSQL connection pool not initialized")
            async with self._pg_pool.acquire() as conn:
                await conn.execute(sql, *params)
        else:
            # FIXED: W4 - SQLite 分支 commit 失败时 rollback 保护
            assert self._db is not None, "SQLite database not connected"
            try:
                await self._db.execute(sql, params)
                await self._db.commit()
            except Exception:
                await self._db.rollback()
                raise

    async def _fetchone(self, sql: str, params: tuple = ()) -> dict | None:
        if self._is_postgres:
            if self._pg_pool is None:
                raise RuntimeError("PostgreSQL connection pool not initialized")
            async with self._pg_pool.acquire() as conn:
                row = await conn.fetchrow(sql, *params)
                return dict(row) if row else None
        else:
            assert self._db is not None, "SQLite database not connected"
            async with self._db.execute(sql, params) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def _fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        if self._is_postgres:
            if self._pg_pool is None:
                raise RuntimeError("PostgreSQL connection pool not initialized")
            async with self._pg_pool.acquire() as conn:
                rows = await conn.fetch(sql, *params)
                return [dict(r) for r in rows]
        else:
            assert self._db is not None, "SQLite database not connected"
            async with self._db.execute(sql, params) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    def _upsert_sql(self, table: str, columns: list[str], conflict_key: str = "id") -> str:
        cols = ", ".join(columns)
        placeholders_pg = ", ".join(f"${i}" for i in range(1, len(columns) + 1))
        placeholders_sqlite = ", ".join("?" for _ in columns)
        update_set = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != conflict_key)

        pg_sql = (
            f"INSERT INTO {table} ({cols}) VALUES ({placeholders_pg})"
            f" ON CONFLICT ({conflict_key}) DO UPDATE SET {update_set}"
        )
        sqlite_sql = (
            f"INSERT INTO {table} ({cols}) VALUES ({placeholders_sqlite})"
            f" ON CONFLICT ({conflict_key}) DO UPDATE SET {update_set}"
        )
        if self._is_postgres:
            return pg_sql
        return sqlite_sql

    def _where_sql(self, column: str) -> str:
        return f"{column} = $1" if self._is_postgres else f"{column} = ?"

    async def save_device(self, config: DeviceConfig) -> None:
        points_json = json.dumps([p.model_dump() for p in config.points])
        config_dict = config.protocol_config
        if config.position:
            config_dict = dict(config_dict)
            config_dict["_position"] = config.position
        config_json = json.dumps(config_dict)
        sql = self._upsert_sql("devices", ["id", "name", "protocol", "template_id", "points", "protocol_config"])
        await self._execute(
            sql,
            (config.id, config.name, config.protocol, config.template_id, points_json, config_json),
        )

    async def load_device(self, device_id: str) -> DeviceConfig | None:
        row = await self._fetchone(
            f"SELECT * FROM devices WHERE {self._where_sql('id')}",
            (device_id,),
        )
        if not row:
            return None
        return self._row_to_device(row)

    async def load_all_devices(self, limit: int = 0, offset: int = 0) -> list[DeviceConfig]:
        if limit > 0:
            limit_clause = f"LIMIT ${1} OFFSET ${2}" if self._is_postgres else "LIMIT ? OFFSET ?"
            rows = await self._fetchall(f"SELECT * FROM devices {limit_clause}", (limit, offset))
        else:
            rows = await self._fetchall("SELECT * FROM devices")
        return [self._row_to_device(row) for row in rows]

    async def delete_device(self, device_id: str) -> None:
        await self._execute(
            f"DELETE FROM devices WHERE {self._where_sql('id')}",
            (device_id,),
        )

    async def save_scenario(self, config: ScenarioConfig) -> None:
        devices_json = json.dumps([d.model_dump() for d in config.devices])
        rules_json = json.dumps([r.model_dump() for r in config.rules])
        sql = self._upsert_sql("scenarios", ["id", "name", "description", "devices", "rules"])
        await self._execute(
            sql,
            (config.id, config.name, config.description, devices_json, rules_json),
        )

    async def load_scenario(self, scenario_id: str) -> ScenarioConfig | None:
        row = await self._fetchone(
            f"SELECT * FROM scenarios WHERE {self._where_sql('id')}",
            (scenario_id,),
        )
        if not row:
            return None
        return self._row_to_scenario(row)

    async def load_all_scenarios(self, limit: int = 0, offset: int = 0) -> list[ScenarioConfig]:
        if limit > 0:
            limit_clause = f"LIMIT ${1} OFFSET ${2}" if self._is_postgres else "LIMIT ? OFFSET ?"
            rows = await self._fetchall(f"SELECT * FROM scenarios {limit_clause}", (limit, offset))
        else:
            rows = await self._fetchall("SELECT * FROM scenarios")
        return [self._row_to_scenario(row) for row in rows]

    async def delete_scenario(self, scenario_id: str) -> None:
        await self._execute(
            f"DELETE FROM scenarios WHERE {self._where_sql('id')}",
            (scenario_id,),
        )

    async def save_template(self, template: TemplateDetail) -> None:
        points_json = json.dumps([p.model_dump() for p in template.points])
        config_json = json.dumps(template.protocol_config)
        tags_json = json.dumps(template.tags)
        sql = self._upsert_sql("templates", ["id", "name", "protocol", "description", "manufacturer", "model", "points", "protocol_config", "tags"])
        await self._execute(
            sql,
            (template.id, template.name, template.protocol, template.description,
             template.manufacturer, template.model, points_json, config_json, tags_json),
        )

    async def load_all_templates(self, limit: int = 0, offset: int = 0) -> list[TemplateDetail]:
        if limit > 0:
            limit_clause = f"LIMIT ${1} OFFSET ${2}" if self._is_postgres else "LIMIT ? OFFSET ?"
            rows = await self._fetchall(f"SELECT * FROM templates {limit_clause}", (limit, offset))
        else:
            rows = await self._fetchall("SELECT * FROM templates")
        return [self._row_to_template(row) for row in rows]

    async def load_template(self, template_id: str) -> TemplateDetail | None:
        row = await self._fetchone(
            f"SELECT * FROM templates WHERE {self._where_sql('id')}",
            (template_id,),
        )
        if not row:
            return None
        return self._row_to_template(row)

    async def delete_template(self, template_id: str) -> None:
        await self._execute(
            f"DELETE FROM templates WHERE {self._where_sql('id')}",
            (template_id,),
        )

    def _row_to_device(self, row: dict[str, Any]) -> DeviceConfig:
        points = [PointConfig(**p) for p in _safe_json_loads(row["points"], [])]
        protocol_config = _safe_json_loads(row["protocol_config"], {})
        position = None
        if isinstance(protocol_config, dict):
            position = protocol_config.get("_position")
            protocol_config = {k: v for k, v in protocol_config.items() if k != "_position"}
        return DeviceConfig(
            id=row["id"],
            name=row["name"],
            protocol=row["protocol"],
            template_id=row.get("template_id"),
            points=points,
            protocol_config=protocol_config,
            position=position,
        )

    def _row_to_scenario(self, row: dict[str, Any]) -> ScenarioConfig:
        devices = [DeviceConfig(**d) for d in _safe_json_loads(row["devices"], [])]
        rules = [Rule(**r) for r in _safe_json_loads(row["rules"], [])]
        return ScenarioConfig(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            devices=devices,
            rules=rules,
        )

    def _row_to_template(self, row: dict[str, Any]) -> TemplateDetail:
        points = [PointConfig(**p) for p in _safe_json_loads(row["points"], [])]
        return TemplateDetail(
            id=row["id"],
            name=row["name"],
            protocol=row["protocol"],
            description=row["description"],
            manufacturer=row["manufacturer"],
            model=row["model"],
            points=points,
            protocol_config=_safe_json_loads(row["protocol_config"], {}),
            tags=_safe_json_loads(row["tags"], []),
        )

    async def save_test_case(self, case_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("test_cases", ["id", "name", "description", "tags", "steps", "setup_steps", "teardown_steps"])
        await self._execute(
            sql,
            (case_data["id"], case_data.get("name", ""), case_data.get("description", ""),
             json.dumps(case_data.get("tags", [])), json.dumps(case_data.get("steps", [])),
             json.dumps(case_data.get("setup_steps", [])), json.dumps(case_data.get("teardown_steps", []))),
        )

    async def load_test_case(self, case_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(
            f"SELECT * FROM test_cases WHERE {self._where_sql('id')}",
            (case_id,),
        )
        if not row:
            return None
        return {
            "id": row["id"], "name": row["name"], "description": row["description"],
            "tags": _safe_json_loads(row["tags"], []), "steps": _safe_json_loads(row["steps"], []),
            "setup_steps": _safe_json_loads(row["setup_steps"], []),
            "teardown_steps": _safe_json_loads(row["teardown_steps"], []),
        }

    async def load_all_test_cases(self) -> list[dict[str, Any]]:
        rows = await self._fetchall("SELECT * FROM test_cases")
        return [{
            "id": r["id"], "name": r["name"], "description": r["description"],
            "tags": _safe_json_loads(r["tags"], []), "steps": _safe_json_loads(r["steps"], []),
            "setup_steps": _safe_json_loads(r["setup_steps"], []),
            "teardown_steps": _safe_json_loads(r["teardown_steps"], []),
        } for r in rows]

    async def delete_test_case(self, case_id: str) -> None:
        await self._execute(
            f"DELETE FROM test_cases WHERE {self._where_sql('id')}",
            (case_id,),
        )

    async def save_test_suite(self, suite_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("test_suites", ["id", "name", "description", "test_case_ids", "tags", "created_at", "updated_at"])
        await self._execute(
            sql,
            (suite_data["id"], suite_data.get("name", ""), suite_data.get("description", ""),
             json.dumps(suite_data.get("test_case_ids", [])), json.dumps(suite_data.get("tags", [])),
             suite_data.get("created_at", 0), suite_data.get("updated_at", 0)),
        )

    async def load_all_test_suites(self) -> list[dict[str, Any]]:
        rows = await self._fetchall("SELECT * FROM test_suites")
        return [{
            "id": r["id"], "name": r["name"], "description": r["description"],
            "test_case_ids": _safe_json_loads(r["test_case_ids"], []), "tags": _safe_json_loads(r["tags"], []),
            "created_at": r["created_at"], "updated_at": r["updated_at"],
        } for r in rows]

    async def delete_test_suite(self, suite_id: str) -> None:
        await self._execute(
            f"DELETE FROM test_suites WHERE {self._where_sql('id')}",
            (suite_id,),
        )

    async def load_test_suite(self, suite_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(
            f"SELECT * FROM test_suites WHERE {self._where_sql('id')}",
            (suite_id,),
        )
        if not row:
            return None
        return {
            "id": row["id"], "name": row["name"], "description": row["description"],
            "test_case_ids": _safe_json_loads(row["test_case_ids"], []), "tags": _safe_json_loads(row["tags"], []),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        }

    async def save_test_report(self, report_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("test_reports", ["id", "name", "start_time", "end_time", "total", "passed", "failed", "errors", "skipped", "environment", "test_cases"])
        await self._execute(
            sql,
            (report_data["id"], report_data.get("name", ""),
             report_data.get("start_time", 0), report_data.get("end_time", 0),
             report_data.get("total", 0), report_data.get("passed", 0),
             report_data.get("failed", 0), report_data.get("errors", 0),
             report_data.get("skipped", 0),
             json.dumps(report_data.get("environment", {})),
             json.dumps(report_data.get("test_cases", []))),
        )

    async def load_test_reports(self, count: int = 50) -> list[dict[str, Any]]:
        count = max(1, min(count, _MAX_QUERY_COUNT))
        limit_clause = f"LIMIT ${1}" if self._is_postgres else "LIMIT ?"
        rows = await self._fetchall(
            f"SELECT * FROM test_reports ORDER BY created_at DESC {limit_clause}",
            (count,),
        )
        return [{
            "id": r["id"], "name": r["name"],
            "start_time": r["start_time"], "end_time": r["end_time"],
            "total": r["total"], "passed": r["passed"], "failed": r["failed"],
            "errors": r["errors"], "skipped": r["skipped"],
            "environment": _safe_json_loads(r["environment"], {}),
            "test_cases": _safe_json_loads(r["test_cases"], []),
        } for r in rows]

    async def delete_test_report(self, report_id: str) -> None:
        await self._execute(
            f"DELETE FROM test_reports WHERE {self._where_sql('id')}",
            (report_id,),
        )

    async def load_test_report(self, report_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(
            f"SELECT * FROM test_reports WHERE {self._where_sql('id')}",
            (report_id,),
        )
        if not row:
            return None
        return {
            "id": row["id"], "name": row["name"],
            "start_time": row["start_time"], "end_time": row["end_time"],
            "total": row["total"], "passed": row["passed"], "failed": row["failed"],
            "errors": row["errors"], "skipped": row["skipped"],
            "environment": _safe_json_loads(row["environment"], {}),
            "test_cases": _safe_json_loads(row["test_cases"], []),
        }

    async def save_user(self, user_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("users", ["username", "id", "password_hash", "role", "created_at", "login_attempts", "locked_until", "token_version"], conflict_key="username")
        await self._execute(
            sql,
            (user_data["username"], user_data["id"], user_data["password_hash"],
             user_data.get("role", "user"), user_data.get("created_at", 0),
             user_data.get("login_attempts", 0), user_data.get("locked_until", 0.0),
             user_data.get("token_version", 0)),
        )

    async def load_all_users(self) -> list[dict[str, Any]]:
        rows = await self._fetchall("SELECT * FROM users")
        return [{
            "id": r["id"], "username": r["username"],
            "password_hash": r["password_hash"], "role": r["role"],
            "created_at": r["created_at"],
            "login_attempts": r["login_attempts"],
            "locked_until": r["locked_until"],
            "token_version": r["token_version"] if "token_version" in r.keys() else 0,
        } for r in rows]

    async def load_user(self, username: str) -> dict[str, Any] | None:
        row = await self._fetchone(
            f"SELECT * FROM users WHERE {self._where_sql('username')}",
            (username,),
        )
        if not row:
            return None
        return {
            "id": row["id"], "username": row["username"],
            "password_hash": row["password_hash"], "role": row["role"],
            "created_at": row["created_at"],
            "login_attempts": row["login_attempts"],
            "locked_until": row["locked_until"],
            "token_version": row["token_version"] if "token_version" in row.keys() else 0,
        }

    async def delete_user(self, username: str) -> None:
        await self._execute(
            f"DELETE FROM users WHERE {self._where_sql('username')}",
            (username,),
        )

    async def save_audit_entry(self, entry: dict[str, Any]) -> None:
        if self._is_postgres:
            sql = "INSERT INTO audit_log (timestamp, action, username, resource_type, resource_id, detail, ip_address, user_agent) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)"
        else:
            sql = "INSERT INTO audit_log (timestamp, action, username, resource_type, resource_id, detail, ip_address, user_agent) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
        await self._execute(
            sql,
            (entry["timestamp"], entry["action"], entry["username"],
             entry.get("resource_type", ""), entry.get("resource_id", ""),
             entry.get("detail", ""), entry.get("ip_address", ""),
             entry.get("user_agent", "")),
        )

    async def query_audit_entries(
        self,
        username: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        start_time: float | None = None,
        end_time: float | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        limit = max(1, min(limit, _MAX_QUERY_COUNT))
        offset = max(0, min(offset, _MAX_QUERY_OFFSET))
        conditions = []
        params: list[Any] = []
        idx = 1

        if username:
            conditions.append(f"username = ${idx}" if self._is_postgres else "username = ?")
            params.append(username)
            idx += 1
        if action:
            # 同时支持别名映射，搜索run_test也能匹配post_tests等旧格式
            from protoforge.observability.audit import _get_action_aliases
            aliases = _get_action_aliases(action)
            if len(aliases) == 1:
                conditions.append(f"action LIKE ${idx}" if self._is_postgres else "action LIKE ?")
                params.append(f"%{aliases[0]}%")
                idx += 1
            else:
                like_clauses = []
                for alias in aliases:
                    like_clauses.append(f"action LIKE ${idx}" if self._is_postgres else "action LIKE ?")
                    params.append(f"%{alias}%")
                    idx += 1
                conditions.append(f"({') OR ('.join(like_clauses)})")
        if resource_type:
            conditions.append(f"resource_type = ${idx}" if self._is_postgres else "resource_type = ?")
            params.append(resource_type)
            idx += 1
        if start_time is not None:
            conditions.append(f"timestamp >= ${idx}" if self._is_postgres else "timestamp >= ?")
            params.append(start_time)
            idx += 1
        if end_time is not None:
            conditions.append(f"timestamp <= ${idx}" if self._is_postgres else "timestamp <= ?")
            params.append(end_time)
            idx += 1

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        limit_clause = f"LIMIT ${idx}" if self._is_postgres else "LIMIT ?"
        offset_clause = f"OFFSET ${idx + 1}" if self._is_postgres else "OFFSET ?"
        params.extend([limit, offset])

        rows = await self._fetchall(
            f"SELECT id, timestamp, action, username, resource_type, resource_id, detail, ip_address, user_agent "
            f"FROM audit_log {where_clause} ORDER BY timestamp DESC {limit_clause} {offset_clause}",
            tuple(params),
        )
        from protoforge.observability.audit import _normalize_action
        entries = [{
            "id": r["id"], "timestamp": r["timestamp"], "action": _normalize_action(r["action"]),
            "username": r["username"], "resource_type": r["resource_type"],
            "resource_id": r["resource_id"], "detail": r["detail"],
            "ip_address": r["ip_address"], "user_agent": r["user_agent"],
        } for r in rows]

        count_params = params[:-2]
        count_rows = await self._fetchall(
            f"SELECT COUNT(*) as cnt FROM audit_log {where_clause}",
            tuple(count_params) if count_params else (),
        )
        total = count_rows[0]["cnt"] if count_rows else 0

        return entries, total

    async def load_audit_entries(self, limit: int = 1000) -> list[dict[str, Any]]:
        limit_clause = f"LIMIT ${1}" if self._is_postgres else "LIMIT ?"
        rows = await self._fetchall(
            f"SELECT id, timestamp, action, username, resource_type, resource_id, detail, ip_address, user_agent FROM audit_log ORDER BY timestamp DESC {limit_clause}",
            (limit,),
        )
        return [{
            "id": r["id"], "timestamp": r["timestamp"], "action": r["action"],
            "username": r["username"], "resource_type": r["resource_type"],
            "resource_id": r["resource_id"], "detail": r["detail"],
            "ip_address": r["ip_address"], "user_agent": r["user_agent"],
        } for r in rows]

    async def delete_audit_entry(self, entry_id: int) -> bool:
        if self._is_postgres:
            result = await self._fetchone(
                "DELETE FROM audit_log WHERE id = $1 RETURNING id",
                (entry_id,),
            )
        else:
            assert self._db is not None, "SQLite database not connected"
            cursor = await self._db.execute(
                "DELETE FROM audit_log WHERE id = ?", (entry_id,)
            )
            await self._db.commit()
            return cursor.rowcount > 0
        return result is not None

    async def clear_audit_entries(self, before_timestamp: float | None = None) -> int:
        if before_timestamp is not None:
            if self._is_postgres:
                count_result = await self._fetchone(
                    "SELECT COUNT(*) as cnt FROM audit_log WHERE timestamp < $1",
                    (before_timestamp,),
                )
                count = count_result["cnt"] if count_result else 0
                await self._execute(
                    "DELETE FROM audit_log WHERE timestamp < $1",
                    (before_timestamp,),
                )
                return count
            else:
                assert self._db is not None, "SQLite database not connected"
                cursor = await self._db.execute(
                    "DELETE FROM audit_log WHERE timestamp < ?", (before_timestamp,)
                )
                await self._db.commit()
                return cursor.rowcount
        elif self._is_postgres:
            count_result = await self._fetchone("SELECT COUNT(*) as cnt FROM audit_log")
            count = count_result["cnt"] if count_result else 0
            await self._execute("DELETE FROM audit_log")
            return count
        else:
            assert self._db is not None, "SQLite database not connected"
            cursor = await self._db.execute("DELETE FROM audit_log")
            await self._db.commit()
            return cursor.rowcount

    async def save_recording(self, recording_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("recordings", ["id", "name", "protocol", "start_time", "end_time", "messages", "metadata"])
        await self._execute(
            sql,
            (recording_data["id"], recording_data["name"], recording_data["protocol"],
             recording_data["start_time"], recording_data.get("end_time", 0),
             json.dumps(recording_data.get("messages", [])),
             json.dumps(recording_data.get("metadata", {}))),
        )

    async def load_recording(self, rec_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(
            f"SELECT * FROM recordings WHERE {self._where_sql('id')}",
            (rec_id,),
        )
        if not row:
            return None
        return {
            "id": row["id"], "name": row["name"], "protocol": row["protocol"],
            "start_time": row["start_time"], "end_time": row["end_time"],
            "messages": _safe_json_loads(row["messages"], []),
            "metadata": _safe_json_loads(row["metadata"], {}),
        }

    async def load_all_recordings(self) -> list[dict[str, Any]]:
        rows = await self._fetchall("SELECT id, name, protocol, start_time, end_time, metadata FROM recordings")
        return [{
            "id": r["id"], "name": r["name"], "protocol": r["protocol"],
            "start_time": r["start_time"], "end_time": r["end_time"],
            "metadata": _safe_json_loads(r["metadata"], {}),
        } for r in rows]

    async def delete_recording(self, rec_id: str) -> None:
        await self._execute(
            f"DELETE FROM recordings WHERE {self._where_sql('id')}",
            (rec_id,),
        )

    # ── Test Plan / Test Run / Compliance Report persistence ───────────

    async def save_test_plan(self, plan_data: dict[str, Any]) -> None:
        config = json.dumps({
            "test_suite_ids": plan_data.get("test_suite_ids", []),
            "device_configs": plan_data.get("device_configs", []),
            "protocol_configs": plan_data.get("protocol_configs", []),
            "fault_scenarios": plan_data.get("fault_scenarios", []),
            "schedule": plan_data.get("schedule", {}),
        })
        sql = self._upsert_sql("test_plans", ["id", "name", "version", "description", "config", "created_by", "created_at", "updated_at", "status"])
        await self._execute(
            sql,
            (plan_data["id"], plan_data.get("name", ""), plan_data.get("version", "1.0.0"),
             plan_data.get("description", ""), config, plan_data.get("created_by", "admin"),
             plan_data.get("created_at", 0), plan_data.get("updated_at", 0),
             plan_data.get("status", "draft")),
        )

    async def load_all_test_plans(self) -> list[dict[str, Any]]:
        rows = await self._fetchall("SELECT * FROM test_plans ORDER BY updated_at DESC")
        result = []
        for r in rows:
            config = _safe_json_loads(r["config"], {})
            result.append({
                "id": r["id"], "name": r["name"], "version": r["version"],
                "description": r["description"], "created_by": r["created_by"],
                "created_at": r["created_at"], "updated_at": r["updated_at"],
                "status": r["status"],
                "test_suite_ids": config.get("test_suite_ids", []),
                "device_configs": config.get("device_configs", []),
                "protocol_configs": config.get("protocol_configs", []),
                "fault_scenarios": config.get("fault_scenarios", []),
                "schedule": config.get("schedule", {}),
            })
        return result

    async def delete_test_plan(self, plan_id: str) -> None:
        await self._execute(f"DELETE FROM test_plans WHERE {self._where_sql('id')}", (plan_id,))

    async def save_test_run(self, run_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("test_runs", ["id", "plan_id", "plan_version", "plan_name", "plan_snapshot", "triggered_by", "trigger_source", "start_time", "end_time", "status", "environment", "results_summary", "report_data"])
        await self._execute(
            sql,
            (run_data["id"], run_data.get("plan_id", ""), run_data.get("plan_version", ""),
             run_data.get("plan_name", ""), json.dumps(run_data.get("plan_snapshot", {})),
             run_data.get("triggered_by", "manual"), run_data.get("trigger_source", "manual"),
             run_data.get("start_time", 0), run_data.get("end_time", 0),
             run_data.get("status", "running"), json.dumps(run_data.get("environment", {})),
             json.dumps(run_data.get("results_summary", {})), json.dumps(run_data.get("report_data", {}))),
        )

    async def load_all_test_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        limit_clause = f"LIMIT ${1}" if self._is_postgres else "LIMIT ?"
        rows = await self._fetchall(f"SELECT * FROM test_runs ORDER BY start_time DESC {limit_clause}", (limit,))
        return [{
            "id": r["id"], "plan_id": r["plan_id"], "plan_version": r["plan_version"],
            "plan_name": r["plan_name"], "plan_snapshot": _safe_json_loads(r["plan_snapshot"], {}),
            "triggered_by": r["triggered_by"], "trigger_source": r["trigger_source"],
            "start_time": r["start_time"], "end_time": r["end_time"], "status": r["status"],
            "environment": _safe_json_loads(r["environment"], {}),
            "results_summary": _safe_json_loads(r["results_summary"], {}),
            "report_data": _safe_json_loads(r["report_data"], {}),
        } for r in rows]

    async def load_test_run(self, run_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(f"SELECT * FROM test_runs WHERE {self._where_sql('id')}", (run_id,))
        if not row:
            return None
        return {
            "id": row["id"], "plan_id": row["plan_id"], "plan_version": row["plan_version"],
            "plan_name": row["plan_name"], "plan_snapshot": _safe_json_loads(row["plan_snapshot"], {}),
            "triggered_by": row["triggered_by"], "trigger_source": row["trigger_source"],
            "start_time": row["start_time"], "end_time": row["end_time"], "status": row["status"],
            "environment": _safe_json_loads(row["environment"], {}),
            "results_summary": _safe_json_loads(row["results_summary"], {}),
            "report_data": _safe_json_loads(row["report_data"], {}),
        }

    async def save_compliance_report(self, report_data: dict[str, Any]) -> None:
        sql = self._upsert_sql("compliance_reports", ["id", "protocol", "recording_id", "total_messages", "total_rules", "violations", "compliance_score", "passed", "created_at"])
        await self._execute(
            sql,
            (report_data["id"], report_data.get("protocol", ""), report_data.get("recording_id", ""),
             report_data.get("total_messages", 0), report_data.get("total_rules", 0),
             json.dumps(report_data.get("violations", [])), report_data.get("compliance_score", 100.0),
             1 if report_data.get("passed", True) else 0, report_data.get("created_at", 0)),
        )

    async def load_compliance_report(self, report_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(f"SELECT * FROM compliance_reports WHERE {self._where_sql('id')}", (report_id,))
        if not row:
            return None
        return {
            "id": row["id"], "protocol": row["protocol"], "recording_id": row["recording_id"],
            "total_messages": row["total_messages"], "total_rules": row["total_rules"],
            "violations": _safe_json_loads(row["violations"], []),
            "compliance_score": row["compliance_score"], "passed": bool(row["passed"]),
            "created_at": row["created_at"],
        }

    async def load_all_compliance_reports(self, limit: int = 50) -> list[dict[str, Any]]:
        limit_clause = f"LIMIT ${1}" if self._is_postgres else "LIMIT ?"
        rows = await self._fetchall(f"SELECT * FROM compliance_reports ORDER BY created_at DESC {limit_clause}", (limit,))
        return [{
            "id": r["id"], "protocol": r["protocol"], "recording_id": r["recording_id"],
            "total_messages": r["total_messages"], "total_rules": r["total_rules"],
            "violations": _safe_json_loads(r["violations"], []),
            "compliance_score": r["compliance_score"], "passed": bool(r["passed"]),
            "created_at": r["created_at"],
        } for r in rows]

    _VALID_TABLES = {"devices", "scenarios", "templates", "test_cases",
                      "test_suites", "test_reports", "users", "recordings", "audit_log",
                      "integration_config", "alarm_reaction_rules",
                      "test_plans", "test_runs", "compliance_reports"}

    async def export_all(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        # BUG-01: 导出与导入表清单对齐——补上 test_plans / test_runs / compliance_reports
        for table in ("devices", "scenarios", "templates", "test_cases",
                       "test_suites", "test_reports", "users", "recordings",
                       "integration_config", "alarm_reaction_rules",
                       "test_plans", "test_runs", "compliance_reports"):
            if table not in self._VALID_TABLES:
                continue
            try:
                if table == "users":  # FIXED-P1: 导出时排除password_hash，防止备份文件泄露后离线暴力破解
                    # SEC-04: 补导 token_version，避免恢复备份后会话吊销状态被重置
                    rows = await self._fetchall(f"SELECT username, id, role, created_at, login_attempts, locked_until, token_version FROM {table}")
                    rows = [{**r, "password_hash": ""} for r in rows]
                else:
                    rows = await self._fetchall(f"SELECT * FROM {table}")
                result[table] = rows
            except Exception as e:
                logger.debug("Failed to export table %s: %s", table, e)
                result[table] = []
        try:
            rows = await self._fetchall(f"SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT {_AUDIT_LOG_LIMIT}")
            result["audit_log"] = rows
        except Exception as e:
            logger.debug("Failed to export audit_log: %s", e)
            result["audit_log"] = []
        return result

    async def import_all(self, data: dict[str, Any]) -> dict[str, Any]:
        restored: dict[str, Any] = {}
        errors: list[str] = []
        table_columns = {
            "devices": ["id", "name", "protocol", "template_id", "points", "protocol_config"],
            "scenarios": ["id", "name", "description", "devices", "rules"],
            "templates": ["id", "name", "protocol", "description", "manufacturer", "model", "points", "protocol_config", "tags"],
            "test_cases": ["id", "name", "description", "tags", "steps", "setup_steps", "teardown_steps"],
            "test_suites": ["id", "name", "description", "test_case_ids", "tags", "created_at", "updated_at"],
            "test_reports": ["id", "name", "start_time", "end_time", "total", "passed", "failed", "errors", "skipped", "environment", "test_cases"],
            "users": ["username", "id", "password_hash", "role", "created_at", "login_attempts", "locked_until", "token_version"],
            "recordings": ["id", "name", "protocol", "start_time", "end_time", "messages", "metadata"],
            # FIXED: 添加alarm_reaction_rules到table_columns，使其支持导入导出
            "alarm_reaction_rules": ["id", "name", "description", "condition", "actions", "enabled", "created_at"],
            # BUG-01: 补齐此前导入遗漏的 5 张表（导出有、导入丢，恢复备份后数据静默丢失）
            "integration_config": ["key", "value", "updated_at"],
            "audit_log": ["timestamp", "action", "username", "resource_type", "resource_id", "detail", "ip_address", "user_agent"],
            "test_plans": ["id", "name", "version", "description", "config", "created_by", "created_at", "updated_at", "status"],
            "test_runs": ["id", "plan_id", "plan_version", "plan_name", "plan_snapshot", "triggered_by", "trigger_source", "start_time", "end_time", "status", "environment", "results_summary", "report_data"],
            "compliance_reports": ["id", "protocol", "recording_id", "total_messages", "total_rules", "violations", "compliance_score", "passed", "created_at"],
        }
        for table in list(data.keys()):
            if table not in self._VALID_TABLES:
                logger.warning("Skipping unknown table during import: %s", table)
                del data[table]
        numeric_defaults = {
            "start_time": 0, "end_time": 0, "total": 0, "passed": 0,
            "failed": 0, "errors": 0, "skipped": 0, "created_at": 0,
            "updated_at": 0, "login_attempts": 0, "locked_until": 0,
        }
        # FIXED: W5 - import_all 添加事务保护，失败时回滚已导入行
        if not self._is_postgres:
            assert self._db is not None, "SQLite database not connected"
            await self._db.execute("BEGIN TRANSACTION")
        # FIXED-P1: PostgreSQL 使用 conn.transaction() 实现事务保护
        pg_conn = None
        pg_txn = None
        if self._is_postgres:
            assert self._pg_pool is not None, "PostgreSQL pool not initialized"
            pg_conn = await self._pg_pool.acquire()
            pg_txn = pg_conn.transaction()
            await pg_txn.start()
        try:
            for table, columns in table_columns.items():
                rows = data.get(table, [])
                count = 0
                for idx, row in enumerate(rows):
                    try:
                        # BUG-01: 导出时 password_hash 已被置空（防离线爆破），导入时
                        # 不得用空哈希覆盖用户表——保留库中原哈希；全新用户则写入
                        # 占位符 "!"（bcrypt 必失败=锁定），需管理员重置密码后启用。
                        if table == "users" and not str(row.get("password_hash") or "").strip():
                            existing = await self._fetchone(
                                f"SELECT password_hash FROM users WHERE {self._where_sql('username')}",
                                (row.get("username"),),
                            )
                            if existing:
                                row = {**row, "password_hash": existing["password_hash"]}
                            else:
                                row = {**row, "password_hash": "!"}
                        values = []
                        for c in columns:
                            v = row.get(c)
                            if v is None or v == "":
                                v = numeric_defaults.get(c, "")
                            values.append(v)
                        sql = self._upsert_sql(table, columns)
                        if self._is_postgres and pg_conn:  # FIXED-P0: 使用同一pg_conn执行SQL，确保事务保护生效
                            await pg_conn.execute(sql, *values)
                        else:
                            await self._execute(sql, tuple(values))
                        count += 1
                    except Exception as e:
                        # BUG-01: 行级失败不再静默吞掉（此前仅 logger.debug 且整体返回 200），
                        # 收集后随 API 响应返回，让用户明确知道哪些数据没有恢复成功。
                        logger.warning("Failed to import row %d into %s: %s", idx, table, e)
                        errors.append(f"{table}[{idx}]: {e}")
                restored[table] = count
            if not self._is_postgres:
                assert self._db is not None, "SQLite database not connected"
                await self._db.commit()
            elif pg_txn:
                await pg_txn.commit()
        except Exception:
            if not self._is_postgres:
                assert self._db is not None, "SQLite database not connected"
                await self._db.rollback()
            elif pg_txn:
                await pg_txn.rollback()
            raise
        finally:
            # FIXED-P1: 释放 PostgreSQL 连接回连接池
            if pg_conn and self._is_postgres and self._pg_pool:
                await self._pg_pool.release(pg_conn)
        if errors:
            restored["errors"] = errors
        return restored
