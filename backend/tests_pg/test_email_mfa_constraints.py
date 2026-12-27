"""真實 PostgreSQL：正規化信箱唯一與恢復碼原子消耗。

怎麼跑
------

    cd backend && DATABASE_URL='postgresql+psycopg://postgres:<pw>@localhost:5432/cloud360' \\
      python3 -m unittest tests_pg.test_email_mfa_constraints -v
"""

from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from models import RecoveryCode, User
from services.auth import get_password_hash
from tests_pg import require_pg_url


class EmailMfaPostgresConstraintsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(require_pg_url())
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def test_normalized_email_unique(self):
        """
        @purpose 同一正規化信箱在 PostgreSQL 只能有一列
        @given 兩筆 users 寫入相同 email
        @step 第二筆 INSERT | 唯一約束失敗
        @pass 資料庫拒絕第二筆
        @story US1.1
        """
        suffix = datetime.now(timezone.utc).strftime("%H%M%S%f")
        email = f"uniq{suffix}@example.test"
        db = self.Session()
        try:
            db.add(
                User(
                    username=f"u1{suffix}"[:20],
                    password_hash=None,
                    email=email,
                    role="Developer",
                    email_verified=True,
                )
            )
            db.commit()
            db.add(
                User(
                    username=f"u2{suffix}"[:20],
                    password_hash=None,
                    email=email,
                    role="Developer",
                    email_verified=True,
                )
            )
            with self.assertRaises(Exception):
                db.commit()
            db.rollback()
        finally:
            db.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})
            db.commit()
            db.close()

    def test_recovery_code_consume_is_atomic(self):
        """
        @purpose 同一枚恢復碼同時提交只成功一次
        @given 一枚 used_at 為空的恢復碼
        @step 兩個連線同時 UPDATE used_at WHERE used_at IS NULL | 只有一列受影響合計為 1
        @pass 最終只有一次消耗成功
        @story US3.2
        """
        suffix = datetime.now(timezone.utc).strftime("%H%M%S%f")
        db = self.Session()
        user = User(
            username=f"rc{suffix}"[:20],
            password_hash=None,
            email=f"rc{suffix}@example.test",
            role="Developer",
            email_verified=True,
            mfa_enabled=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        raw_hash = get_password_hash("atomic-code-0001")
        row = RecoveryCode(user_id=user.id, code_hash=raw_hash)
        db.add(row)
        db.commit()
        db.refresh(row)
        code_id = row.id
        user_id = user.id
        db.close()

        def consume() -> int:
            session = self.Session()
            try:
                result = session.execute(
                    text(
                        "UPDATE recovery_codes SET used_at = NOW() "
                        "WHERE id = :id AND used_at IS NULL"
                    ),
                    {"id": code_id},
                )
                session.commit()
                return int(result.rowcount or 0)
            finally:
                session.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            counts = list(pool.map(lambda _: consume(), range(2)))
        self.assertEqual(sum(counts), 1)

        cleanup = self.Session()
        cleanup.execute(text("DELETE FROM recovery_codes WHERE user_id = :u"), {"u": user_id})
        cleanup.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        cleanup.commit()
        cleanup.close()
