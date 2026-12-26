import os
import logging
import bcrypt
from env_bootstrap import load_backend_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from models import Base, User

logger = logging.getLogger("cloud360.database")

# 自動判斷環境：如果有設定 APP_ENV，或是預設為 local，就去抓對應的 .env 檔案
app_env = os.environ.get("APP_ENV", "local")
if app_env == "local":
    # 這裡確保只在 local 開發時強制讀取 .env
    # 部署到正式環境 (如 production) 時，通常由平台 (AWS/Vercel) 直接注入環境變數
    # 路徑必須是明確的 backend/.env：這行比 main.py 的載入更早執行（main 在
    # 匯入本模組時就會觸發），所以它決定了整個 process 第一次看到的 .env 是哪
    # 一份。留著無參數的 load_dotenv() 會讓 main 那邊的修正完全失效。
    load_backend_dotenv()

# Database configuration
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/cloud360"
)

# 裸 `postgresql://` 的相容改寫（引入於 ut 的 4194cd2）。**目標驅動由 psycopg2
# 改為 psycopg v3**：本 repo 的 requirements.txt 裝的是 `psycopg[binary]`，
# psycopg2 已不在相依裡，所以原本改寫成 `postgresql+psycopg2://` 會在乾淨環境
# 以 `ModuleNotFoundError: No module named 'psycopg2'` 失敗（已於乾淨 venv 實測）。
# 改寫的用意——讓忘記加後綴的環境也能啟動——原樣保留，只是指向實際裝的那一個。
# 正規寫法仍是在 DATABASE_URL 直接寫 `postgresql+psycopg://`（六處設定皆已如此），
# 這段只是安全網，不是主路徑。
db_url = DATABASE_URL
if db_url.startswith("postgresql://") and not db_url.startswith("postgresql+"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

engine = create_engine(db_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# ---------------------------------------------------------------------------
# 記憶專用的資料庫連線（合併前必修第 20／29 列，2026-10-31 裁決「SQL 建角色，部署另設密碼」）
#
# `schema_rbac.sql` 的 I) 區塊建立 `cloud360_memory` 角色（無密碼），只授與 `memory`
# schema 的權限並撤銷其對 `public` 表的權限；部署流程再以 `MEMORY_DB_PASSWORD` 設定
# 密碼。本段以「主連線的主機與資料庫 ＋ 該角色與密碼」組出第二條連線。
#
# **未設定 `MEMORY_DB_PASSWORD`（本機開發的預設）或主連線不是 PostgreSQL（測試的
# SQLite）時，記憶專用連線不存在**：`memory_db_boundary_enabled()` 回 False，
# `get_memory_session()` 直接拋 `MemoryDatabaseNotConfigured`。**本函式不會**退回擁有者
# 帳號——那會讓呼叫端以為邊界生效而實際上沒有。記憶表的存取點一律經
# `services/memory_router.py` 的 `memory_session_source`（HTTP：`get_memory_db`；WS 閘道、
# 編排器、刪帳號計數：`memory_session_scope`）決定走本段的 session，或在本機
# （`LOCAL_APP_ENVS`）明示退回主連線並 WARNING、在其他環境拒絕（合併前必修第 48／52 列）。
# ---------------------------------------------------------------------------

MEMORY_DB_ROLE = "cloud360_memory"


class MemoryDatabaseNotConfigured(RuntimeError):
    """記憶專用連線未設定（`MEMORY_DB_PASSWORD` 未設，或主連線不是 PostgreSQL）。"""


def build_memory_database_url(database_url: str, password: str | None) -> str | None:
    """以主連線的主機、埠與資料庫 ＋ `cloud360_memory` 與密碼組出記憶專用連線字串。

    回 `None` 的兩種情形：密碼為空（未設定），或主連線不是 PostgreSQL。純函式，
    不讀環境變數、不連線（`tests/test_memory_db_role.py` 直接驗它）。
    """
    if not password:
        return None
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        return None
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    return url.set(username=MEMORY_DB_ROLE, password=password).render_as_string(
        hide_password=False
    )


_memory_url = build_memory_database_url(db_url, os.environ.get("MEMORY_DB_PASSWORD", ""))
# create_engine 不會連線；第一次取 session 才會。
memory_engine = create_engine(_memory_url) if _memory_url else None
MemorySessionLocal = (
    sessionmaker(autocommit=False, autoflush=False, bind=memory_engine)
    if memory_engine is not None
    else None
)


def memory_db_boundary_enabled() -> bool:
    """記憶專用連線是否已設定（不代表資料庫端的角色與密碼已就緒，只代表本程式會用它）。"""
    return MemorySessionLocal is not None


def get_memory_session():
    """取得一個以 `cloud360_memory` 連線的 session。未設定時拋 `MemoryDatabaseNotConfigured`。"""
    if MemorySessionLocal is None:
        raise MemoryDatabaseNotConfigured(
            "記憶專用資料庫連線未設定：MEMORY_DB_PASSWORD 為空或主連線不是 PostgreSQL。"
            "不會退回擁有者帳號。"
        )
    return MemorySessionLocal()

LOCAL_APP_ENVS = {"local", "test", "ci"}


def _truthy_env(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _current_app_env() -> str:
    return os.environ.get("APP_ENV", app_env).strip().lower()


def _allow_insecure_default_users() -> bool:
    """Fixed demo credentials are only acceptable in local/test, or by opt-in."""
    if _current_app_env() in LOCAL_APP_ENVS:
        return True
    return _truthy_env("ALLOW_INSECURE_DEFAULT_USERS")


def _allow_insecure_default_personas() -> bool:
    """Seed the multi-persona demo catalog only where it is intentionally useful."""
    if _current_app_env() == "local":
        return True
    return _truthy_env("ALLOW_INSECURE_DEFAULT_PERSONAS")


def _bootstrap_admin_password() -> str | None:
    password = os.environ.get("CLOUD360_BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    if password:
        return password
    if _allow_insecure_default_users():
        return "admin123"
    return None

def hash_password(password: str) -> str:
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode('utf-8')

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    logger.info("正在初始化資料庫與資料表...")
    if not memory_db_boundary_enabled():
        # 不是錯誤（本機開發與 SQLite 測試的預設），但必須看得見：此時沒有任何程式以
        # 記憶專用角色連線（合併前必修第 20 列）。
        logger.warning(
            "記憶專用資料庫連線未設定（MEMORY_DB_PASSWORD 為空或非 PostgreSQL）——"
            "以 cloud360_memory 角色連線的程式路徑不可用"
        )
    # U1：**必須早於 create_all**，方向與後面每一支 _ensure_* 相反。理由見該函式的
    # docstring；順序寫錯的後果是啟動失敗，不是延後修復。
    _ensure_vector_extension()
    Base.metadata.create_all(bind=engine)
    # A4／J5：既有 DB 補欄位／新表（create_all 不會 ALTER 舊表）
    _ensure_a4_schema()
    _ensure_j5_schema()
    _ensure_a3_schema()
    _ensure_cost_schema()
    _ensure_estimate_intake_schema()
    _ensure_last_activity_schema()
    _ensure_iac_draft_schema()
    _ensure_diagram_status_schema()
    _ensure_project_access_schema()
    _ensure_email_mfa_schema()

    db = SessionLocal()
    try:
        # 檢查是否已存在使用者
        user_count = db.query(User).count()
        if user_count == 0 and _allow_insecure_default_personas():
            logger.info("資料庫為空，開始從 personas.md 初始化 11 位預設使用者...")

            default_personas = [
                {"username": "catherine", "role": "Project_Admin", "password": "catherine123"},
                {"username": "jack", "role": "Platform_Admin", "password": "jack123"},
                {"username": "alex", "role": "Project_Architect", "password": "alex123"},
                {"username": "ben", "role": "SRE", "password": "ben123"},
                {"username": "david", "role": "FinOps_Analyst", "password": "david123"},
                {"username": "elena", "role": "Platform_Engineer", "password": "elena123"},
                {"username": "fiona", "role": "Security_Reviewer", "password": "fiona123"},
                {"username": "george", "role": "Ops_Lead", "password": "george123"},
                {"username": "hannah", "role": "Project_Editor", "password": "hannah123"},
                {"username": "ian", "role": "Developer", "password": "ian123"},
                {"username": "karen", "role": "Platform_Owner", "password": "karen123"},
            ]

            for persona in default_personas:
                hashed_pw = hash_password(persona["password"])
                db_user = User(
                    username=persona["username"],
                    password_hash=hashed_pw,
                    role=persona["role"],
                    is_active=True,
                    authorization_status="approved",
                )
                db.add(db_user)

            db.commit()
            logger.info("預設使用者初始化完成！")
        elif user_count == 0:
            logger.warning(
                "資料庫為空，但 APP_ENV=%s 未允許 demo persona seed；略過 persona 建立。",
                _current_app_env(),
            )
        else:
            logger.info(f"資料庫已存在 {user_count} 位使用者，跳過初始化。")

        # 確保預設 admin 帳號存在（與 schema_rbac.sql 對齊）
        admin = db.query(User).filter(User.username == "admin").first()
        bootstrap_admin_password = _bootstrap_admin_password()
        if admin is None:
            if bootstrap_admin_password:
                db.add(
                    User(
                        username="admin",
                        password_hash=hash_password(bootstrap_admin_password),
                        role="Platform_Admin",
                        is_active=True,
                        authorization_status="approved",
                    )
                )
                db.commit()
                logger.info("已建立 bootstrap admin / Platform_Admin")
            else:
                logger.warning(
                    "未設定 CLOUD360_BOOTSTRAP_ADMIN_PASSWORD；APP_ENV=%s 不建立固定密碼 admin。",
                    _current_app_env(),
                )
        elif bootstrap_admin_password and getattr(admin, "authorization_status", None) != "approved":
            admin.authorization_status = "approved"
            if not admin.role:
                admin.role = "Platform_Admin"
            db.commit()

        # RBAC 矩陣：空表時 seed（不覆寫 Admin UI 已調過的資料）
        from services.rbac import ensure_role_permissions_seeded

        seeded = ensure_role_permissions_seeded(db, force=False)
        if seeded:
            logger.info("role_permissions 已 seed %d 列", seeded)
        else:
            from models import RolePermission

            logger.info(
                "role_permissions 已有 %d 列，略過 seed",
                db.query(RolePermission).count(),
            )

        from services.rbac import ensure_missing_role_permissions

        missing = ensure_missing_role_permissions(db)
        if missing:
            logger.info("ensure_missing_role_permissions: inserted %d rows", missing)

        # PU-4：既有環境的目標式權限套用。**必須在 seed 之後**——種子函式只在空表
        # 寫入，既有環境不會經過它，改了預設值也不會生效（requirements C-3 另禁止
        # 以重跑整份初始化腳本作為套用手段）。
        _apply_security_reviewer_j3a_view(db)
        _apply_platform_admin_k2_no_edit(db)
        _ensure_auth_settings_row(db)
    except Exception as e:
        logger.error(f"初始化資料庫時發生錯誤: {e}")
        db.rollback()
    finally:
        db.close()


def _ensure_vector_extension():
    """確保 pgvector 擴充存在（U1 brain-infra／`NFR6.2`、`NFR6.2a`）。

    契約（缺一不可）：

    1. **呼叫點必須早於 `Base.metadata.create_all()`** —— 這是本檔 `_ensure_*`
       家族的**唯一例外**，其餘六支全在 `create_all()` 之後。它們補的是
       `create_all` 不會做的 `ALTER`；本支補的是 `create_all` **本身的前置
       條件**：`vector` 型別不存在時，任何宣告 `vector` 欄位的表在
       `create_all()` 裡就會以 `type "vector" does not exist` 失敗，而
       `init_db()` 由 `main.py` 的 startup 事件同步呼叫 —— 那是**啟動失敗**，
       uvicorn 不會進入服務狀態，`restart: unless-stopped` 之下變成重啟迴圈。
    2. **涵蓋的是「既有非空 data volume」那條路徑。** 空 volume 初始化與本機
       `psql` 兩條路徑由 `schema_rbac.sql` 的同一條敘述涵蓋（它在 db 容器的
       initdb 階段執行，必然早於 backend 啟動）。兩者互補、不是二選一。
    3. **失敗不在此拋出。** 沒有 pgvector 的伺服器上這裡只記 warning，真正的
       大聲失敗留給下游的 `create_all()`（等 U5 的 `vector(1024)` 欄位落地後
       它必然失敗，且錯誤訊息直接指出缺的是什麼）。在此拋出會讓**沒有任何
       vector 欄位**的現況也無法啟動，而那是一個今天不存在的問題。
       測試環境（in-memory SQLite）也走這條路：`CREATE EXTENSION` 在 SQLite
       是語法錯誤，吞掉它才讓 `init_db()` 在測試下可執行。
    4. **冪等** —— `IF NOT EXISTS`，重跑無副作用；與 `schema_rbac.sql` 那一處
       同時生效亦無副作用。
    """
    from sqlalchemy import text

    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    except Exception as e:
        # 不靜默：留下可搜尋的 warning。真正的阻斷由 create_all() 承擔（見 3.）。
        logger.warning("vector extension 補丁略過/失敗: %s", e)
    logger.info("vector extension 檢查完成")


def _ensure_a4_schema():
    """為既有資料庫補上 A4 欄位與 user_diagram_chats 表。"""
    from sqlalchemy import text

    statements = [
        """
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS last_opened_diagram_id INTEGER
        """,
        """
        CREATE TABLE IF NOT EXISTS user_diagram_chats (
            user_id INTEGER NOT NULL REFERENCES users(id),
            diagram_id INTEGER NOT NULL REFERENCES user_diagrams(id) ON DELETE CASCADE,
            messages_json TEXT NOT NULL DEFAULT '[]',
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            PRIMARY KEY (user_id, diagram_id)
        )
        """,
    ]
    with engine.begin() as conn:
        for sql in statements:
            try:
                conn.execute(text(sql))
            except Exception as e:
                logger.warning("A4 schema 補丁略過/失敗: %s — %s", sql[:60], e)
    logger.info("A4 schema 檢查完成")


def _ensure_j5_schema():
    """為既有資料庫補上 J5 authorization_status 與 role_authorization_requests。"""
    from sqlalchemy import text

    statements = [
        """
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS authorization_status VARCHAR(32) DEFAULT 'approved'
        """,
        """
        UPDATE users SET authorization_status = 'approved'
        WHERE authorization_status IS NULL OR authorization_status = ''
        """,
        """
        ALTER TABLE users ALTER COLUMN role DROP NOT NULL
        """,
        """
        CREATE TABLE IF NOT EXISTS role_authorization_requests (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            requested_role VARCHAR(64) NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'pending',
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            decided_by VARCHAR(128),
            decided_at TIMESTAMP WITH TIME ZONE,
            note TEXT
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_role_auth_req_user_id
        ON role_authorization_requests (user_id)
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_role_auth_req_status
        ON role_authorization_requests (status)
        """,
    ]
    with engine.begin() as conn:
        for sql in statements:
            try:
                conn.execute(text(sql))
            except Exception as e:
                logger.warning("J5 schema 補丁略過/失敗: %s — %s", sql[:60], e)
    logger.info("J5 schema 檢查完成")


def _ensure_a3_schema():
    """為既有資料庫補上 architecture_reviews／wa_lenses（A3）。"""
    from sqlalchemy import text

    statements = [
        """
        CREATE TABLE IF NOT EXISTS architecture_reviews (
            id SERIAL PRIMARY KEY,
            diagram_id INTEGER NOT NULL REFERENCES user_diagrams(id) ON DELETE CASCADE,
            created_by INTEGER NOT NULL REFERENCES users(id),
            provider VARCHAR(16) NOT NULL DEFAULT 'aws',
            status VARCHAR(32) NOT NULL DEFAULT 'pending',
            overall_score INTEGER,
            scores_json TEXT,
            findings_json TEXT DEFAULT '[]',
            suggestions_text TEXT,
            error_message TEXT,
            rule_pack_version VARCHAR(64),
            archived BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_architecture_reviews_diagram_id
        ON architecture_reviews (diagram_id)
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_architecture_reviews_created_by
        ON architecture_reviews (created_by)
        """,
        """
        CREATE TABLE IF NOT EXISTS wa_lenses (
            id SERIAL PRIMARY KEY,
            lens_id VARCHAR(64) NOT NULL DEFAULT 'cloud360-core-mvp',
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            body_json TEXT NOT NULL,
            updated_by INTEGER REFERENCES users(id),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now()
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_wa_lenses_lens_id ON wa_lenses (lens_id)
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_wa_lenses_is_active ON wa_lenses (is_active)
        """,
        """
        ALTER TABLE architecture_reviews ALTER COLUMN diagram_id DROP NOT NULL
        """,
        """
        ALTER TABLE architecture_reviews ADD COLUMN IF NOT EXISTS xml_snapshot TEXT
        """,
        """
        ALTER TABLE wa_lenses ADD COLUMN IF NOT EXISTS provider VARCHAR(16) NOT NULL DEFAULT 'aws'
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_wa_lenses_provider ON wa_lenses (provider)
        """,
    ]
    with engine.begin() as conn:
        for sql in statements:
            try:
                conn.execute(text(sql))
            except Exception as e:
                logger.warning("A3 schema 補丁略過/失敗: %s — %s", sql[:60], e)
    logger.info("A3 schema 檢查完成")


def _ensure_cost_schema():
    """C1 退場：四張舊表 rename → archive_*（保留 ≥90 天；應用零讀寫）。

    既有環境：若 live 表仍在則 RENAME。新環境：不再建立 live 表。
    到期物理 DROP 屬後續 chore／operation，本函式不做 DROP。
    """
    from sqlalchemy import text

    renames = (
        ("diagram_cost", "archive_diagram_cost"),
        ("diagram_cost_line", "archive_diagram_cost_line"),
        ("pricing_cache", "archive_pricing_cache"),
        ("cost_audit_event", "archive_cost_audit_event"),
    )
    # 每一句各包一個 SAVEPOINT（`begin_nested`）：PostgreSQL 上任一句失敗會讓整個交易進入
    # aborted 狀態，未隔離時後續每一句都以 InFailedSqlTransaction 失敗——全新庫上「constraint
    # 已是 archive_* 名稱」的預期失敗曾因此讓 index rename 記一行誤導的 WARNING（build-and-test
    # 待修 9）。savepoint 讓預期中的失敗只回滾那一句。
    with engine.begin() as conn:
        for live, archive in renames:
            try:
                # PostgreSQL / SQLite：live 存在且 archive 不存在時才 rename
                with conn.begin_nested():
                    conn.execute(
                        text(
                            f"ALTER TABLE IF EXISTS {live} RENAME TO {archive}"
                        )
                    )
            except Exception as e:
                # SQLite 舊版可能不支援 IF EXISTS；再試無 IF EXISTS
                try:
                    with conn.begin_nested():
                        conn.execute(text(f"ALTER TABLE {live} RENAME TO {archive}"))
                except Exception as e2:
                    logger.warning(
                        "Cost schema rename %s→%s 略過/失敗: %s / %s",
                        live,
                        archive,
                        e,
                        e2,
                    )
        try:
            # 全新庫上 constraint 已是 archive_* 名稱，失敗是預期中的；savepoint 隔離它。
            with conn.begin_nested():
                conn.execute(
                    text(
                        "ALTER TABLE IF EXISTS archive_cost_audit_event "
                        "RENAME CONSTRAINT cost_audit_event_pkey TO archive_cost_audit_event_pkey"
                    )
                )
        except Exception:
            pass
        try:
            with conn.begin_nested():
                conn.execute(
                    text(
                        "ALTER INDEX IF EXISTS ix_cost_audit_event_diagram_created "
                        "RENAME TO ix_archive_cost_audit_event_diagram_created"
                    )
                )
        except Exception as e:
            logger.warning("Cost schema index rename 略過/失敗: %s", e)
    logger.info("Cost schema 退場 rename 檢查完成（archive_*；應用不得讀寫）")


def _ensure_estimate_intake_schema():
    """U2：EstimateSet 樹＋Advice 空殼（雙軌：create_all ＋既有庫 CREATE IF NOT EXISTS）。"""
    from sqlalchemy import text

    statements = [
        """
        CREATE TABLE IF NOT EXISTS estimate_sets (
          id SERIAL PRIMARY KEY,
          owner_user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          diagram_id INTEGER,
          note TEXT,
          workload_context_json TEXT,
          is_saved BOOLEAN NOT NULL DEFAULT FALSE
        )
        """,
        """
        ALTER TABLE estimate_sets
          ADD COLUMN IF NOT EXISTS workload_context_json TEXT
        """,
        """
        ALTER TABLE estimate_sets
          ADD COLUMN IF NOT EXISTS is_saved BOOLEAN
        """,
        """
        UPDATE estimate_sets SET is_saved = TRUE WHERE is_saved IS NULL
        """,
        """
        ALTER TABLE estimate_sets
          ALTER COLUMN is_saved SET DEFAULT FALSE
        """,
        """
        ALTER TABLE estimate_sets
          ALTER COLUMN is_saved SET NOT NULL
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_estimate_sets_owner
          ON estimate_sets (owner_user_id)
        """,
        """
        CREATE TABLE IF NOT EXISTS estimates (
          id SERIAL PRIMARY KEY,
          estimate_set_id INTEGER NOT NULL REFERENCES estimate_sets (id) ON DELETE CASCADE,
          cloud VARCHAR(16) NOT NULL,
          stated_total NUMERIC(18, 6),
          currency VARCHAR(16),
          parsed_line_count INTEGER NOT NULL DEFAULT 0,
          unparsed_line_count INTEGER NOT NULL DEFAULT 0,
          source_format VARCHAR(8) NOT NULL,
          CONSTRAINT uq_estimates_set_cloud UNIQUE (estimate_set_id, cloud)
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_estimates_set
          ON estimates (estimate_set_id)
        """,
        """
        CREATE TABLE IF NOT EXISTS estimate_line_items (
          id SERIAL PRIMARY KEY,
          estimate_id INTEGER NOT NULL REFERENCES estimates (id) ON DELETE CASCADE,
          ordinal INTEGER NOT NULL,
          item_name TEXT,
          spec TEXT,
          spec_description TEXT,
          quantity NUMERIC(18, 6),
          amount NUMERIC(18, 6),
          currency VARCHAR(16),
          parse_status VARCHAR(32) NOT NULL,
          raw_text TEXT NOT NULL
        )
        """,
        """
        ALTER TABLE estimate_line_items
          ADD COLUMN IF NOT EXISTS spec_description TEXT
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_estimate_line_items_estimate
          ON estimate_line_items (estimate_id)
        """,
        """
        CREATE TABLE IF NOT EXISTS estimate_shares (
          estimate_set_id INTEGER NOT NULL REFERENCES estimate_sets (id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
          shared_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          PRIMARY KEY (estimate_set_id, user_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS estimate_audit_events (
          id SERIAL PRIMARY KEY,
          actor_user_id INTEGER NOT NULL REFERENCES users (id),
          estimate_set_id INTEGER NOT NULL REFERENCES estimate_sets (id) ON DELETE CASCADE,
          event_type VARCHAR(64) NOT NULL,
          occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          cloud VARCHAR(16),
          parsed_line_count INTEGER,
          unparsed_line_count INTEGER
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_estimate_audit_events_set
          ON estimate_audit_events (estimate_set_id)
        """,
        """
        CREATE TABLE IF NOT EXISTS advice (
          estimate_set_id INTEGER PRIMARY KEY
            REFERENCES estimate_sets (id) ON DELETE CASCADE,
          status VARCHAR(32) NOT NULL DEFAULT 'generating',
          saving_text TEXT,
          comparison_text TEXT,
          quality_text TEXT,
          unavailable_reasons_json TEXT,
          started_at TIMESTAMPTZ,
          completed_at TIMESTAMPTZ
        )
        """,
    ]
    with engine.begin() as conn:
        for sql in statements:
            try:
                conn.execute(text(sql))
            except Exception as e:
                logger.warning(
                    "Estimate intake schema 補丁略過/失敗: %s — %s", sql[:60], e
                )
    logger.info("Estimate intake schema 檢查完成")


def _ensure_last_activity_schema():
    """為既有資料庫補上 users.last_activity_at（PU-1／C-3）。

    `create_all` 不會 ALTER 既有表，因此新欄位在既有環境需要這支補丁。
    **不補則 staging 上每個已認證的請求都會失敗，而 CI 全綠** —— 測試以
    in-memory SQLite 直接建表、從不經過本流程。
    """
    from sqlalchemy import text

    statements = [
        """
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS last_activity_at TIMESTAMP WITH TIME ZONE
        """,
    ]
    with engine.begin() as conn:
        for sql in statements:
            try:
                conn.execute(text(sql))
            except Exception as e:
                logger.warning(
                    "last_activity schema 補丁略過/失敗: %s — %s", sql[:60], e
                )
    logger.info("last_activity schema 檢查完成")


def _ensure_email_mfa_schema():
    """既有資料庫補上信箱／MFA 欄位與新表。create_all 不會 ALTER 舊表。"""
    from sqlalchemy import inspect, text

    dialect = engine.dialect.name
    statements = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS supabase_user_id VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_user_id ON users (supabase_user_id)",
        """
        CREATE TABLE IF NOT EXISTS pending_signups (
            id SERIAL PRIMARY KEY,
            username VARCHAR NOT NULL UNIQUE,
            email VARCHAR NOT NULL UNIQUE,
            requested_role VARCHAR(64) NOT NULL,
            supabase_user_id VARCHAR NOT NULL UNIQUE,
            password_hash VARCHAR,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS auth_challenges (
            id VARCHAR(64) PRIMARY KEY,
            user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
            pending_signup_id INTEGER REFERENCES pending_signups (id) ON DELETE CASCADE,
            purpose VARCHAR(32) NOT NULL,
            first_factor VARCHAR(32) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'open',
            expires_at TIMESTAMPTZ NOT NULL,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            enroll_secret VARCHAR,
            identity_access_token VARCHAR,
            identity_refresh_token VARCHAR,
            google_email VARCHAR,
            google_subject VARCHAR,
            created_at TIMESTAMPTZ DEFAULT now()
        )
        """,
        "ALTER TABLE auth_challenges ADD COLUMN IF NOT EXISTS identity_access_token VARCHAR",
        "ALTER TABLE auth_challenges ADD COLUMN IF NOT EXISTS identity_refresh_token VARCHAR",
        """
        CREATE TABLE IF NOT EXISTS recovery_codes (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            code_hash VARCHAR NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS email_links (
            id SERIAL PRIMARY KEY,
            purpose VARCHAR(32) NOT NULL,
            email VARCHAR NOT NULL,
            token_hash VARCHAR NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            consumed_at TIMESTAMPTZ,
            user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
            pending_signup_id INTEGER REFERENCES pending_signups (id) ON DELETE CASCADE,
            created_at TIMESTAMPTZ DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS attempt_windows (
            id SERIAL PRIMARY KEY,
            kind VARCHAR(16) NOT NULL,
            subject_key VARCHAR(256) NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            window_started_at TIMESTAMPTZ NOT NULL,
            UNIQUE (kind, subject_key)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS auth_settings (
            id INTEGER PRIMARY KEY,
            min_acceptable_iat INTEGER NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS auth_audit_events (
            id SERIAL PRIMARY KEY,
            action VARCHAR(64) NOT NULL,
            actor_user_id INTEGER,
            detail VARCHAR(256),
            occurred_at TIMESTAMPTZ DEFAULT now()
        )
        """,
    ]
    if dialect == "sqlite":
        statements = [
            sql.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
            .replace("TIMESTAMPTZ", "TIMESTAMP")
            .replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN")
            for sql in statements
        ]
    with engine.begin() as conn:
        inspector = inspect(conn)
        existing_user_cols = set()
        if "users" in inspector.get_table_names():
            existing_user_cols = {c["name"] for c in inspector.get_columns("users")}
        for sql in statements:
            stripped = " ".join(sql.split())
            if stripped.startswith("ALTER TABLE users ADD COLUMN"):
                col = stripped.split("ADD COLUMN", 1)[1].strip().split()[0]
                if col in existing_user_cols:
                    continue
            try:
                conn.execute(text(sql))
            except Exception as e:
                logger.warning("email-mfa schema 補丁略過/失敗: %s — %s", sql[:80], e)
        if dialect == "postgresql":
            try:
                conn.execute(text("ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL"))
            except Exception as e:
                logger.warning("password_hash 可空補丁略過/失敗: %s", e)
    logger.info("email-mfa schema 檢查完成")


def _ensure_project_access_schema():
    """既有資料庫補上專案分享與稽核表。create_all 不會改到已存在的舊庫。"""
    from sqlalchemy import text

    statements = [
        """
        CREATE TABLE IF NOT EXISTS project_shares (
            id SERIAL PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
            recipient_user_id INTEGER NOT NULL REFERENCES users (id),
            shared_by_user_id INTEGER NOT NULL REFERENCES users (id),
            CONSTRAINT uq_project_shares_project_recipient UNIQUE (project_id, recipient_user_id)
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_project_shares_recipient
            ON project_shares (recipient_user_id)
        """,
        """
        CREATE TABLE IF NOT EXISTS project_audit_events (
            id SERIAL PRIMARY KEY,
            actor_user_id INTEGER NOT NULL REFERENCES users (id),
            action VARCHAR(32) NOT NULL,
            project_id INTEGER,
            target_user_id INTEGER,
            occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_project_audit_events_action CHECK (
                action IN (
                    'project_created',
                    'admin_write_denied',
                    'share_created',
                    'share_revoked',
                    'project_deleted'
                )
            )
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS ix_project_audit_events_project_time
            ON project_audit_events (project_id, occurred_at)
        """,
    ]
    with engine.begin() as conn:
        for statement in statements:
            try:
                conn.execute(text(statement))
            except Exception as e:
                logger.warning("專案分享 schema 補丁略過/失敗: %s", e)
    logger.info("專案分享 schema 檢查完成")


K2_ADMIN_PATCH_MARKER = "system_patch.k2_admin_no_edit"


def _apply_platform_admin_k2_no_edit(db) -> None:
    """既有種子裡的平台管理員 K2 還能編輯時，改成只能看。已由管理者調整過的列不動。"""
    from models import RolePermission

    try:
        row = (
            db.query(RolePermission)
            .filter(
                RolePermission.role == "Platform_Admin",
                RolePermission.story_id == "K2",
            )
            .first()
        )
        if row is None:
            logger.warning("K2 權限套用：未命中目標列（Platform_Admin/K2 不存在），不插入")
            return
        if not row.can_edit:
            logger.info("K2 權限套用：已跳過（Platform_Admin/K2 已不能編輯）")
            return
        seeded_markers = {"", "system_seed", K2_ADMIN_PATCH_MARKER}
        if (row.updated_by or "") not in seeded_markers:
            logger.warning(
                "K2 權限套用：未套用 —— 該列已被管理員異動（最後異動者=%r），需人工核對",
                row.updated_by,
            )
            return
        row.can_edit = False
        row.updated_by = K2_ADMIN_PATCH_MARKER
        db.commit()
        logger.info("K2 權限套用：已套用（Platform_Admin 不能建立或編輯專案）")
    except Exception as e:
        db.rollback()
        logger.error("K2 權限套用失敗，已復原：%s", e)


def _ensure_iac_draft_schema():
    """既有資料庫補上使用者主動儲存的 IaC 草稿表。"""
    from sqlalchemy import text

    statements = [
        """
        CREATE TABLE IF NOT EXISTS iac_saved_drafts (
            user_id INTEGER NOT NULL REFERENCES users(id),
            diagram_id INTEGER NOT NULL REFERENCES user_diagrams(id) ON DELETE CASCADE,
            draft_id VARCHAR(64) NOT NULL,
            files_json TEXT NOT NULL,
            advice_text TEXT,
            scan_advice_text TEXT,
            scan_json TEXT,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now(),
            PRIMARY KEY (user_id, diagram_id)
        )
        """,
        "ALTER TABLE iac_saved_drafts ADD COLUMN IF NOT EXISTS advice_text TEXT",
        "ALTER TABLE iac_saved_drafts ADD COLUMN IF NOT EXISTS scan_advice_text TEXT",
        "ALTER TABLE iac_saved_drafts ADD COLUMN IF NOT EXISTS scan_json TEXT",
    ]
    with engine.begin() as conn:
        for statement in statements:
            try:
                conn.execute(text(statement))
            except Exception as e:
                logger.warning("IaC draft schema 補丁略過/失敗: %s", e)
    logger.info("IaC draft schema 檢查完成")


def _ensure_diagram_status_schema(bind=None):
    """為既有資料庫補上 user_diagrams.status（261116-brain-create-diagram FR6.5）。

    形狀比照 `_ensure_last_activity_schema`：只碰這一欄、可重跑、欄位已在即不動。
    `models.UserDiagram.status` 已被 ORM 映射，所有讀圖查詢都會選取它——舊 volume
    若沒有這一欄，工作區、專案頁、評核的讀圖端點全數 500，而部署後探針只打登入，
    不會發現。故掛在啟動路徑上，不再依賴人工執行 `run_hierarchy_migration.py`。

    **只補欄位，不跑整套階層遷移**：DDL 沿用 `hierarchy_migration._ensure_diagram_status_column`
    （同一條敘述含 NOT NULL、DEFAULT 'ready' 與 CHECK；與 `schema_rbac.sql` 的一致性已由
    既有測試鎖住），不經 `_ensure_hierarchy_schema`／`run_hierarchy_migration`，所以不會
    建立專案／系統、也不改寫任何圖的 `system_id`。

    與其他 `_ensure_*` 的差別：**失敗會往外拋**。缺這一欄時讀圖必然 500，吞成 warning
    只會讓服務帶著壞狀態啟動；往外拋讓啟動失敗、部署探針判定失敗並觸發 rollback。

    `bind` 供測試注入；正式路徑使用模組層的 `engine`。
    """
    from sqlalchemy import inspect
    from sqlalchemy.orm import Session
    from services.hierarchy_migration import _ensure_diagram_status_column

    target = bind if bind is not None else engine
    inspector = inspect(target)
    if not inspector.has_table("user_diagrams"):
        # create_all 之後不會發生；防禦性處理——沒有表就沒有欄位可補。
        logger.warning("diagram status schema 補丁略過：user_diagrams 不存在")
        return
    columns = {col["name"] for col in inspector.get_columns("user_diagrams")}
    if "status" in columns:
        logger.info("diagram status schema 檢查完成（欄位已存在）")
        return
    session = Session(bind=target)
    try:
        _ensure_diagram_status_column(session, columns)
    except Exception:
        session.rollback()
        logger.error("diagram status schema 補丁失敗：user_diagrams.status 未補上")
        raise
    finally:
        session.close()
    logger.info("diagram status schema 補丁完成：已補 user_diagrams.status（既有圖為 ready）")


# 本補丁的識別字。與使用者帳號共用同一個欄位，而帳號無格式約束，故理論上可能
# 撞名；以帶點號的形式降低碰撞機率（帳號正規化只做去空白與轉小寫，不會產生點號
# 以外的區隔，但實務上不會有人取這個名字）。
J3A_PATCH_MARKER = "system_patch.j3a_view"


def _apply_security_reviewer_j3a_view(db) -> None:
    """開通 Security_Reviewer 對 J3a 的檢視權限（PU-4／C-7）。

    契約（缺一不可）：

    1. **只更新、不插入** —— 目標列不存在時記錄「未命中目標列」並結束。插入會在
       空表情境下建立孤兒列，而後續的 seed 會因表非空而整份跳過，導致 308 列預設
       矩陣不被建立、全系統 RBAC 端點盡數拒絕存取，且沒有任何測試會發現。
    2. **條件式套用** —— 僅在該列仍為系統種子所寫（`updated_by == "system_seed"`）
       時才翻轉，避免覆蓋管理者在 Admin UI 上的人工調整。
    3. **自行管理交易** —— 沿用既有 `_ensure_*` 的提交慣例；不提交則寫入被靜默丟棄
       而日誌仍報「已套用」，與「無自動化驗證」疊加成雙重靜默。
    4. **四態日誌**（承 U4 的 business-rules R4，該站把上游的三態拆為四態）——
       已套用／已跳過（無需動作）／**未套用：該列已被管理員異動**／**未命中目標
       列**。**後兩態同級，皆為 warning、皆需人工處置** —— R2 的死角恰好落在
       「已被管理員異動」，若把它併進常態的「已跳過」，這個唯一的執行期訊號就
       正好在最該照亮的地方關掉。部署後人工核對是本變更唯一的驗證方式。
    """
    from models import RolePermission

    try:
        row = (
            db.query(RolePermission)
            .filter(
                RolePermission.role == "Security_Reviewer",
                RolePermission.story_id == "J3a",
            )
            .first()
        )
        if row is None:
            logger.warning(
                "J3a 權限套用：未命中目標列（Security_Reviewer/J3a 不存在），不插入"
            )
            return
        if row.can_view:
            logger.info("J3a 權限套用：已跳過（Security_Reviewer/J3a 已為可檢視）")
            return
        # 「尚未被人工調整」有**兩種**合法形態，缺一會讓套用在真實環境失靜默失敗：
        #   - `system_seed`：由 ensure_role_permissions_seeded() 寫入（空表 seed）
        #   - NULL／空字串：由 schema_rbac.sql 的 INSERT 寫入（該 INSERT 不含此欄）
        # Admin UI 的人工調整會把它設成該管理者的 username（user_router.py:834/841），
        # 只有那種情況才不覆寫。實測：以 schema_rbac.sql 建立的資料庫，本欄全為 NULL。
        seeded_markers = {"", "system_seed", J3A_PATCH_MARKER}
        if (row.updated_by or "") not in seeded_markers:
            # 第三態。**與「未命中目標列」同級（warning，需人工處置）**，不是
            # 常態跳過：管理者可能是刻意撤銷（應予尊重），也可能是本元件該做而
            # 做不成。把該欄實際值帶進日誌供部署後判讀。
            logger.warning(
                "J3a 權限套用：未套用 —— 該列已被管理員異動（最後異動者=%r），"
                "需人工核對是刻意撤銷還是套用失敗",
                row.updated_by,
            )
            return
        row.can_view = True
        # 寫入本補丁的識別字：讓第二次以後的啟動落在「已跳過（無需動作）」而非
        # 被誤判為管理員異動，也讓部署後的人工核對看得出這一列是誰改的。
        row.updated_by = J3A_PATCH_MARKER
        db.commit()
        logger.info("J3a 權限套用：已套用（Security_Reviewer 取得 J3a 檢視權限）")
    except Exception as e:
        db.rollback()
        logger.error("J3a 權限套用失敗，已復原：%s", e)


def _ensure_auth_settings_row(db) -> None:
    """切換當下記下最早可接受簽發時間。缺列時補一列；已存在則不覆寫。"""
    from datetime import datetime, timezone
    from models import AuthSetting

    try:
        row = db.query(AuthSetting).filter(AuthSetting.id == 1).first()
        if row is None:
            db.add(
                AuthSetting(
                    id=1,
                    min_acceptable_iat=int(datetime.now(timezone.utc).timestamp()),
                )
            )
            db.commit()
            logger.info("已寫入 auth_settings 切換門檻")
    except Exception as e:
        db.rollback()
        logger.error("auth_settings 切換門檻寫入失敗：%s", e)
        raise
