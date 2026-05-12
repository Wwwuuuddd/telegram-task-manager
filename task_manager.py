import sqlite3


class TaskManager:
    def __init__(self):
        self.conn = sqlite3.connect("tasks.db", check_same_thread=False)
        self.create_table()
        self.ensure_columns()

    def create_table(self):
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            completed INTEGER DEFAULT 0
        )
        """)
        self.conn.commit()

    def ensure_columns(self):
        cursor = self.conn.execute("PRAGMA table_info(tasks)")
        columns = [column[1] for column in cursor.fetchall()]

        if "category" not in columns:
            self.conn.execute("ALTER TABLE tasks ADD COLUMN category TEXT")
            self.conn.commit()

        if "deadline" not in columns:
            self.conn.execute("ALTER TABLE tasks ADD COLUMN deadline TEXT")
            self.conn.commit()

    def add_task(self, title, category=None, deadline=None):
        self.conn.execute(
            """
            INSERT INTO tasks (title, category, deadline, completed)
            VALUES (?, ?, ?, ?)
            """,
            (title, category, deadline, 0)
        )
        self.conn.commit()

    def get_all_tasks(self):
        cursor = self.conn.execute(
            """
            SELECT id, title, category, deadline, completed
            FROM tasks
            ORDER BY
                CASE WHEN deadline IS NULL OR deadline = '' THEN 1 ELSE 0 END,
                deadline,
                id
            """
        )
        return cursor.fetchall()

    def get_task_by_id(self, task_id):
        cursor = self.conn.execute(
            """
            SELECT id, title, category, deadline, completed
            FROM tasks
            WHERE id = ?
            """,
            (task_id,)
        )
        return cursor.fetchone()

    def get_tasks_between_dates(self, start_date, end_date):
        cursor = self.conn.execute(
            """
            SELECT id, title, category, deadline, completed
            FROM tasks
            WHERE deadline IS NOT NULL
              AND deadline != ''
              AND deadline >= ?
              AND deadline <= ?
            ORDER BY deadline, id
            """,
            (start_date, end_date)
        )
        return cursor.fetchall()

    def delete_task(self, task_id):
        self.conn.execute(
            "DELETE FROM tasks WHERE id = ?",
            (task_id,)
        )
        self.conn.commit()

    def clear_all_tasks(self):
        self.conn.execute("DELETE FROM tasks")
        self.conn.commit()

    def toggle_task(self, task_id):
        self.conn.execute("""
            UPDATE tasks
            SET completed = CASE completed WHEN 0 THEN 1 ELSE 0 END
            WHERE id = ?
        """, (task_id,))
        self.conn.commit()