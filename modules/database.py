import sqlite3
import traceback

class DataBase:
    def __init__(self):
        self.database_name = "base/db.db"
        self.create_base()

    # создание бд
    def create_base(self):
        try:
            conn = sqlite3.connect(self.database_name)
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER,
                    work    INTEGER DEFAULT (0)
                );
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    payload TEXT NOT NULL,
                    charge_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT ('paid'),
                    created_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
                );
            ''')
            # Ledger of every balance change (top-ups, spends, refunds, admin grants).
            # `ref` is the unique token that ties a spend to the download it paid for,
            # so a failed download can be refunded back to the balance exactly once.
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS balance_tx (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    amount INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    ref TEXT,
                    created_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
                );
            ''')
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_balance_tx_ref ON balance_tx (ref)")
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS deeplinks (
                    token TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    created_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
                );
            ''')
            # Новая таблица для отслеживания активных загрузок
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS active_downloads (
                    download_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    format_id TEXT,
                    process_pid INTEGER,
                    file_path TEXT,
                    message_id INTEGER,
                    started_at INTEGER DEFAULT (strftime('%s','now')),
                    status TEXT DEFAULT 'downloading' -- 'downloading', 'completed', 'cancelled', 'failed'
                );
            ''')
            # Try to add message_id if it doesn't exist (migration)
            try:
                cursor.execute("ALTER TABLE active_downloads ADD COLUMN message_id INTEGER")
            except sqlite3.OperationalError:
                pass
            # Which balance spend paid for a running download, so an interrupted
            # one can be refunded when the bot comes back up (migration)
            try:
                cursor.execute("ALTER TABLE active_downloads ADD COLUMN payment_ref TEXT")
            except sqlite3.OperationalError:
                pass
            # Star balance (migration)
            try:
                cursor.execute("ALTER TABLE users ADD COLUMN balance INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass
            # Bot language: NULL = user from before languages (detected from
            # Telegram on next visit), '' = new user who hasn't chosen yet (migration)
            try:
                cursor.execute("ALTER TABLE users ADD COLUMN lang TEXT")
            except sqlite3.OperationalError:
                pass
            # Paid amount in stars, so a refunded top-up can be taken back off the balance (migration)
            try:
                cursor.execute("ALTER TABLE payments ADD COLUMN amount INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass
            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            print("An error occurred:", e)

    # команды
    def add_user(self, user_id):
        # lang '' marks a new user: /start asks them to pick a language.
        self.insert_delete_request("INSERT INTO users (user_id, lang) VALUES (?, '')", (user_id,))

    def get_lang_row(self, user_id):
        """(lang,) for a known user, None if there is no such user."""
        return self.select_request("SELECT lang FROM users WHERE user_id = ?", (user_id,), one=True)

    def set_lang(self, user_id, lang: str):
        self.insert_delete_request("UPDATE users SET lang = ? WHERE user_id = ?", (lang, user_id))

    def get_user(self, user_id):
        # Explicit columns: callers unpack this as (user_id, work), so `SELECT *`
        # would break as soon as a column is added to the table.
        user = self.select_request("SELECT user_id, work FROM users WHERE user_id = ?", (user_id,), one=True)
        return user

    def get_users(self):
        return self.select_request(f"SELECT user_id FROM users")

    def set_work(self, user_id, status):
        self.insert_delete_request(f"UPDATE users set work = {status} where user_id = {user_id}")

    def reset_work(self):
        self.insert_delete_request(f"UPDATE users set work = 0")

    # payments
    def add_payment(self, user_id: int, payload: str, charge_id: str, amount: int = 0):
        self.insert_delete_request(
            "INSERT INTO payments (user_id, payload, charge_id, status, amount) VALUES (?, ?, ?, 'paid', ?)",
            (user_id, payload, charge_id, int(amount or 0))
        )

    def get_payment_by_payload(self, payload: str):
        return self.select_request(
            "SELECT id, user_id, payload, charge_id, status, amount FROM payments WHERE payload = ? ORDER BY id DESC LIMIT 1",
            (payload,), one=True
        )

    def get_payment_by_id(self, payment_id: int):
        return self.select_request(
            "SELECT id, user_id, payload, charge_id, status, amount FROM payments WHERE id = ? LIMIT 1",
            (payment_id,), one=True
        )

    def get_payment_by_charge_id(self, charge_id: str):
        return self.select_request(
            "SELECT id, user_id, payload, charge_id, status, amount FROM payments WHERE charge_id = ? ORDER BY id DESC LIMIT 1",
            (charge_id,), one=True
        )

    def mark_payment_refunded(self, payload: str):
        self.insert_delete_request(
            "UPDATE payments SET status = 'refunded' WHERE payload = ?",
            (payload,)
        )

    # star balance
    def get_balance(self, user_id: int) -> int:
        row = self.select_request(
            "SELECT balance FROM users WHERE user_id = ?", (user_id,), one=True
        )
        return int(row[0] or 0) if row else 0

    def add_balance(self, user_id: int, amount: int, kind: str = 'topup', ref: str | None = None) -> int:
        """Credit `amount` stars and return the new balance (0 on failure)."""
        amount = int(amount)
        conn = sqlite3.connect(self.database_name)
        try:
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET balance = COALESCE(balance, 0) + ? WHERE user_id = ?", (amount, user_id))
            if cursor.rowcount == 0:
                # User row missing (e.g. paid before the middleware ever saw them).
                cursor.execute("INSERT INTO users (user_id, work, balance) VALUES (?, 0, ?)", (user_id, amount))
            cursor.execute(
                "INSERT INTO balance_tx (user_id, amount, kind, ref) VALUES (?, ?, ?, ?)",
                (user_id, amount, kind, ref),
            )
            conn.commit()
            cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            return int(row[0] or 0) if row else 0
        except sqlite3.Error:
            conn.rollback()
            print(str(traceback.format_exc())[:4096])
            return 0
        finally:
            conn.close()

    def spend_balance(self, user_id: int, amount: int, ref: str) -> bool:
        """Atomically debit `amount` stars. Returns False if the balance can't cover it."""
        amount = int(amount)
        if amount <= 0:
            return False
        conn = sqlite3.connect(self.database_name)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ? AND COALESCE(balance, 0) >= ?",
                (amount, user_id, amount),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return False
            cursor.execute(
                "INSERT INTO balance_tx (user_id, amount, kind, ref) VALUES (?, ?, 'spend', ?)",
                (user_id, -amount, ref),
            )
            conn.commit()
            return True
        except sqlite3.Error:
            conn.rollback()
            print(str(traceback.format_exc())[:4096])
            return False
        finally:
            conn.close()

    def refund_balance_spend(self, ref: str) -> tuple[bool, str, int]:
        """Give back a spend identified by `ref`. Idempotent: a ref refunds at most once.

        Returns (ok, message, new_balance).
        """
        conn = sqlite3.connect(self.database_name)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT user_id, amount FROM balance_tx WHERE ref = ? AND kind = 'spend' LIMIT 1", (ref,)
            )
            row = cursor.fetchone()
            if not row:
                return False, "Payment not found", 0
            user_id, amount = int(row[0]), abs(int(row[1]))

            cursor.execute("SELECT 1 FROM balance_tx WHERE ref = ? AND kind = 'refund' LIMIT 1", (ref,))
            if cursor.fetchone():
                return False, "Already refunded", 0

            cursor.execute("UPDATE users SET balance = COALESCE(balance, 0) + ? WHERE user_id = ?", (amount, user_id))
            cursor.execute(
                "INSERT INTO balance_tx (user_id, amount, kind, ref) VALUES (?, ?, 'refund', ?)",
                (user_id, amount, ref),
            )
            conn.commit()
            cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
            bal = cursor.fetchone()
            return True, "ok", int(bal[0] or 0) if bal else 0
        except sqlite3.Error:
            conn.rollback()
            print(str(traceback.format_exc())[:4096])
            return False, "Database error", 0
        finally:
            conn.close()

    def set_balance(self, user_id: int, amount: int, ref: str | None = None) -> int:
        """Set an absolute balance, recording the difference in the ledger.

        Used by the admin panel. Writing the delta (rather than the new total)
        keeps balance_tx a truthful running record of the balance.
        """
        amount = max(0, int(amount))
        conn = sqlite3.connect(self.database_name)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COALESCE(balance, 0) FROM users WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if row is None:
                current = 0
                cursor.execute("INSERT INTO users (user_id, work, balance) VALUES (?, 0, ?)", (user_id, amount))
            else:
                current = int(row[0] or 0)
                cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (amount, user_id))
            delta = amount - current
            if delta:
                cursor.execute(
                    "INSERT INTO balance_tx (user_id, amount, kind, ref) VALUES (?, ?, 'admin', ?)",
                    (user_id, delta, ref),
                )
            conn.commit()
            return amount
        except sqlite3.Error:
            conn.rollback()
            print(str(traceback.format_exc())[:4096])
            return -1
        finally:
            conn.close()

    def admin_stats(self) -> dict:
        """Counters for the admin panel."""
        def one(query, default=0):
            row = self.select_request(query, one=True)
            return (row[0] if row and row[0] is not None else default)

        return {
            "users": one("SELECT COUNT(*) FROM users"),
            "working": one("SELECT COUNT(*) FROM users WHERE work = 1"),
            "holders": one("SELECT COUNT(*) FROM users WHERE COALESCE(balance,0) > 0"),
            "balance_total": one("SELECT SUM(COALESCE(balance,0)) FROM users"),
            "payments": one("SELECT COUNT(*) FROM payments"),
            "refunded": one("SELECT COUNT(*) FROM payments WHERE status = 'refunded'"),
            "stars_paid": one("SELECT SUM(amount) FROM payments WHERE status != 'refunded'"),
            "active_downloads": one("SELECT COUNT(*) FROM active_downloads WHERE status = 'downloading'"),
        }

    def get_balance_history(self, user_id: int, limit: int = 10):
        return self.select_request(
            "SELECT amount, kind, created_at FROM balance_tx WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, int(limit)),
        )

    # deeplinks
    def add_deeplink(self, token: str, url: str):
        self.insert_delete_request(
            "INSERT OR REPLACE INTO deeplinks (token, url) VALUES (?, ?)",
            (token, url)
        )

    def get_deeplink(self, token: str):
        row = self.select_request(
            "SELECT url FROM deeplinks WHERE token = ?",
            (token,), one=True
        )
        return row[0] if row else None

    def delete_deeplink(self, token: str):
        self.insert_delete_request(
            "DELETE FROM deeplinks WHERE token = ?",
            (token,)
        )

    # active downloads management
    def add_active_download(self, download_id: str, user_id: int, chat_id: int, url: str, 
                           format_id: str = None, process_pid: int = None, file_path: str = None, message_id: int = None,
                           payment_ref: str = None):
        self.insert_delete_request(
            """INSERT INTO active_downloads 
               (download_id, user_id, chat_id, url, format_id, process_pid, file_path, message_id, payment_ref, status) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'downloading')""",
            (download_id, user_id, chat_id, url, format_id, process_pid, file_path, message_id, payment_ref)
        )

    def get_interrupted_paid_downloads(self):
        """Paid downloads still marked running - i.e. killed with the process."""
        return self.select_request(
            """SELECT download_id, user_id, chat_id, payment_ref FROM active_downloads
               WHERE status = 'downloading' AND payment_ref IS NOT NULL AND payment_ref != ''"""
        )

    def get_active_downloads(self, user_id: int):
        return self.select_request(
            "SELECT download_id, url, format_id, started_at FROM active_downloads WHERE user_id = ? AND status = 'downloading' ORDER BY started_at DESC",
            (user_id,)
        )

    def get_download_by_id(self, download_id: str):
        return self.select_request(
            "SELECT download_id, user_id, chat_id, url, format_id, process_pid, file_path, status, message_id FROM active_downloads WHERE download_id = ?",
            (download_id,), one=True
        )

    def get_download_pid(self, download_id: str):
        row = self.select_request(
            "SELECT process_pid FROM active_downloads WHERE download_id = ?",
            (download_id,), one=True
        )
        return row[0] if row else None

    def update_download_status(self, download_id: str, status: str):
        self.insert_delete_request(
            "UPDATE active_downloads SET status = ? WHERE download_id = ?",
            (status, download_id)
        )

    def update_download_pid(self, download_id: str, process_pid: int):
        self.insert_delete_request(
            "UPDATE active_downloads SET process_pid = ? WHERE download_id = ?",
            (process_pid, download_id)
        )

    def update_download_message_id(self, download_id: str, message_id: int):
        self.insert_delete_request(
            "UPDATE active_downloads SET message_id = ? WHERE download_id = ?",
            (message_id, download_id)
        )

    def remove_active_download(self, download_id: str):
        self.insert_delete_request(
            "DELETE FROM active_downloads WHERE download_id = ?",
            (download_id,)
        )

    def cleanup_old_downloads(self, hours_old: int = 24):
        self.insert_delete_request(
            "DELETE FROM active_downloads WHERE started_at < strftime('%s','now') - ? * 3600",
            (hours_old,)
        )

    def select_request(self, query, params=(), one=False):
        conn = sqlite3.connect(self.database_name)
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            if one:
                return cursor.fetchone()
            else:
                return cursor.fetchall()
        except sqlite3.Error as e:
            error = str(traceback.format_exc())[:4096]
            print(error)
        conn.close()

    # Структура для выполнения insert/delete запросов
    def insert_delete_request(self, query, params=()):
        conn = sqlite3.connect(self.database_name)
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            conn.commit()
        except sqlite3.Error as e:
            error = str(traceback.format_exc())[:4096]
            print(error)
        conn.close()
