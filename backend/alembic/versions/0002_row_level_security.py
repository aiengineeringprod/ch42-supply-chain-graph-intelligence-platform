"""Row-level security on tenant-scoped tables (FEATURE_RLS support). Idempotent.

Creates the NOLOGIN role scgip_app, grants it DML on public tables, and enables RLS with a policy that compares
tenant_id to current_setting('app.tenant_id'). The policy is created unconditionally (it has no effect for the
table owner or superusers), and the application only switches to scgip_app when FEATURE_RLS is on.
RLS is deliberately NOT forced on the owner: FORCE would also restrict the migration and seed role.
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_ROLE_AND_GRANTS = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'scgip_app') THEN
    CREATE ROLE scgip_app NOLOGIN;
  END IF;
END
$$
"""

_GRANTS = [
    "GRANT USAGE ON SCHEMA public TO scgip_app",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO scgip_app",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO scgip_app",
    # Lets a non-superuser application role run SET ROLE scgip_app. Superusers may already do so.
    "DO $$ BEGIN EXECUTE format('GRANT scgip_app TO %I', current_user); END $$",
]

_POLICIES = """
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT table_name FROM information_schema.columns
           WHERE table_schema = 'public' AND column_name = 'tenant_id' LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', r.table_name);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', r.table_name);
    EXECUTE format(
      'CREATE POLICY tenant_isolation ON %I '
      'USING (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid) '
      'WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'', true), '''')::uuid)',
      r.table_name);
  END LOOP;
END
$$
"""

_DOWN_POLICIES = """
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT table_name FROM information_schema.columns
           WHERE table_schema = 'public' AND column_name = 'tenant_id' LOOP
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', r.table_name);
    EXECUTE format('ALTER TABLE %I DISABLE ROW LEVEL SECURITY', r.table_name);
  END LOOP;
END
$$
"""


def upgrade() -> None:
    op.execute(_ROLE_AND_GRANTS)
    for stmt in _GRANTS:
        op.execute(stmt)
    op.execute(_POLICIES)


def downgrade() -> None:
    op.execute(_DOWN_POLICIES)
