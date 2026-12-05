"""Initial SwiftDeliver schema."""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
        BEGIN
          NEW.updated_at = now();
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    statements = [
        """
        CREATE TABLE users (
          id UUID PRIMARY KEY,
          email VARCHAR(255) UNIQUE,
          phone VARCHAR(32) UNIQUE,
          password_hash TEXT NOT NULL,
          role VARCHAR(16) NOT NULL,
          is_active BOOLEAN NOT NULL DEFAULT TRUE,
          full_name VARCHAR(200) NOT NULL,
          locale VARCHAR(8) NOT NULL DEFAULT 'en',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT users_role_chk CHECK (role IN ('admin', 'agent')),
          CONSTRAINT users_identity_chk CHECK (
            (role = 'admin' AND email IS NOT NULL) OR (role = 'agent' AND phone IS NOT NULL)
          )
        )
        """,
        """
        CREATE TABLE delivery_agents (
          id UUID PRIMARY KEY,
          user_id UUID NOT NULL UNIQUE REFERENCES users(id),
          photo_path TEXT,
          employment_start_date DATE,
          vehicle_type VARCHAR(32) NOT NULL DEFAULT 'motorcycle',
          vehicle_registration VARCHAR(64),
          address TEXT,
          salary_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
          salary_currency VARCHAR(3) NOT NULL DEFAULT 'USD',
          approval_status VARCHAR(16) NOT NULL DEFAULT 'pending',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT agents_vehicle_chk CHECK (vehicle_type IN ('motorcycle', 'car', 'van', 'bicycle')),
          CONSTRAINT agents_approval_chk CHECK (approval_status IN ('pending', 'approved', 'rejected')),
          CONSTRAINT agents_currency_chk CHECK (salary_currency IN ('USD', 'LBP')),
          CONSTRAINT agents_salary_chk CHECK (salary_amount >= 0)
        )
        """,
        """
        CREATE TABLE customers (
          id UUID PRIMARY KEY,
          phone VARCHAR(32) NOT NULL UNIQUE,
          name VARCHAR(200),
          notes TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE customer_addresses (
          id UUID PRIMARY KEY,
          customer_id UUID NOT NULL REFERENCES customers(id),
          label VARCHAR(80),
          address_line TEXT NOT NULL,
          location geography(Point, 4326),
          is_default BOOLEAN NOT NULL DEFAULT FALSE,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE customer_calls (
          id UUID PRIMARY KEY,
          customer_id UUID REFERENCES customers(id),
          phone VARCHAR(32) NOT NULL,
          customer_name_snapshot VARCHAR(200),
          logged_by UUID REFERENCES users(id),
          notes TEXT,
          called_at TIMESTAMPTZ NOT NULL,
          source VARCHAR(16) NOT NULL DEFAULT 'manual',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT calls_source_chk CHECK (source IN ('manual', 'webhook'))
        )
        """,
        """
        CREATE TABLE order_daily_counters (
          day DATE PRIMARY KEY,
          last_value INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE orders (
          id UUID PRIMARY KEY,
          reference VARCHAR(32) NOT NULL UNIQUE,
          customer_id UUID NOT NULL REFERENCES customers(id),
          customer_name_snapshot VARCHAR(200),
          customer_phone_snapshot VARCHAR(32) NOT NULL,
          pickup_address TEXT NOT NULL,
          pickup_location geography(Point, 4326),
          delivery_address TEXT NOT NULL,
          delivery_location geography(Point, 4326),
          delivery_date DATE NOT NULL,
          assigned_agent_id UUID REFERENCES delivery_agents(id),
          delivery_fee NUMERIC(18,2) NOT NULL,
          delivery_fee_currency VARCHAR(3) NOT NULL,
          cod_amount NUMERIC(18,2),
          cod_currency VARCHAR(3),
          payment_method VARCHAR(16) NOT NULL,
          payment_status VARCHAR(16) NOT NULL DEFAULT 'unpaid',
          status VARCHAR(32) NOT NULL DEFAULT 'pending',
          description TEXT,
          instructions TEXT,
          priority VARCHAR(16) NOT NULL DEFAULT 'normal',
          failure_reason VARCHAR(40),
          failure_notes TEXT,
          fee_collected BOOLEAN NOT NULL DEFAULT FALSE,
          cod_collected BOOLEAN NOT NULL DEFAULT FALSE,
          completed_at TIMESTAMPTZ,
          cancelled_at TIMESTAMPTZ,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT orders_status_chk CHECK (status IN ('pending','assigned','picked_up','on_the_way','delivered','failed','cancelled')),
          CONSTRAINT orders_pay_method_chk CHECK (payment_method IN ('cash','card','transfer','whish','omt')),
          CONSTRAINT orders_pay_status_chk CHECK (payment_status IN ('unpaid','partial','paid','waived')),
          CONSTRAINT orders_priority_chk CHECK (priority IN ('low','normal','high')),
          CONSTRAINT orders_fee_ccy_chk CHECK (delivery_fee_currency IN ('USD','LBP')),
          CONSTRAINT orders_fee_chk CHECK (delivery_fee >= 0),
          CONSTRAINT orders_cod_pair_chk CHECK (
            (cod_amount IS NULL AND cod_currency IS NULL) OR (cod_amount IS NOT NULL AND cod_currency IS NOT NULL)
          ),
          CONSTRAINT orders_cod_chk CHECK (cod_amount IS NULL OR cod_amount >= 0),
          CONSTRAINT orders_cod_ccy_chk CHECK (cod_currency IS NULL OR cod_currency IN ('USD','LBP')),
          CONSTRAINT orders_failure_chk CHECK (
            failure_reason IS NULL OR failure_reason IN (
              'customer_unavailable','customer_refused','incorrect_address','vehicle_issue','other'
            )
          )
        )
        """,
        """
        CREATE TABLE order_status_history (
          id UUID PRIMARY KEY,
          order_id UUID NOT NULL REFERENCES orders(id),
          from_status VARCHAR(32),
          to_status VARCHAR(32) NOT NULL,
          actor_id UUID REFERENCES users(id),
          note TEXT,
          location geography(Point, 4326),
          failure_reason VARCHAR(40),
          idempotency_key VARCHAR(80),
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE order_assignments (
          id UUID PRIMARY KEY,
          order_id UUID NOT NULL REFERENCES orders(id),
          agent_id UUID NOT NULL REFERENCES delivery_agents(id),
          assigned_by UUID REFERENCES users(id),
          assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          unassigned_at TIMESTAMPTZ
        )
        """,
        """
        CREATE TABLE financial_transactions (
          id UUID PRIMARY KEY,
          order_id UUID REFERENCES orders(id),
          type VARCHAR(32) NOT NULL,
          direction VARCHAR(8) NOT NULL,
          amount NUMERIC(18,2) NOT NULL,
          currency VARCHAR(3) NOT NULL,
          payment_method VARCHAR(16),
          status VARCHAR(16) NOT NULL DEFAULT 'posted',
          occurred_at TIMESTAMPTZ NOT NULL,
          recorded_by UUID REFERENCES users(id),
          idempotency_key VARCHAR(80),
          notes TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT fin_type_chk CHECK (type IN ('delivery_fee','cod_collection','salary_payment','adjustment')),
          CONSTRAINT fin_direction_chk CHECK (direction IN ('credit','debit')),
          CONSTRAINT fin_status_chk CHECK (status IN ('posted','void')),
          CONSTRAINT fin_amount_chk CHECK (amount >= 0),
          CONSTRAINT fin_currency_chk CHECK (currency IN ('USD','LBP'))
        )
        """,
        """
        CREATE TABLE salary_records (
          id UUID PRIMARY KEY,
          agent_id UUID NOT NULL REFERENCES delivery_agents(id),
          year INTEGER NOT NULL,
          month INTEGER NOT NULL,
          agreed_amount NUMERIC(18,2) NOT NULL,
          currency VARCHAR(3) NOT NULL,
          notes TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT uq_salary_period UNIQUE (agent_id, year, month, currency),
          CONSTRAINT salary_month_chk CHECK (month BETWEEN 1 AND 12),
          CONSTRAINT salary_agreed_chk CHECK (agreed_amount >= 0),
          CONSTRAINT salary_ccy_chk CHECK (currency IN ('USD','LBP'))
        )
        """,
        """
        CREATE TABLE salary_payments (
          id UUID PRIMARY KEY,
          salary_record_id UUID NOT NULL REFERENCES salary_records(id),
          amount NUMERIC(18,2) NOT NULL,
          currency VARCHAR(3) NOT NULL,
          paid_at TIMESTAMPTZ NOT NULL,
          payment_method VARCHAR(16) NOT NULL,
          recorded_by UUID REFERENCES users(id),
          notes TEXT,
          idempotency_key VARCHAR(80) NOT NULL UNIQUE,
          financial_transaction_id UUID UNIQUE REFERENCES financial_transactions(id),
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT salary_pay_amount_chk CHECK (amount > 0),
          CONSTRAINT salary_pay_ccy_chk CHECK (currency IN ('USD','LBP'))
        )
        """,
        """
        CREATE TABLE delivery_proofs (
          id UUID PRIMARY KEY,
          order_id UUID NOT NULL REFERENCES orders(id),
          file_path TEXT NOT NULL,
          content_type VARCHAR(64) NOT NULL,
          uploaded_by UUID REFERENCES users(id),
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE notifications (
          id UUID PRIMARY KEY,
          user_id UUID NOT NULL REFERENCES users(id),
          type VARCHAR(40) NOT NULL,
          title VARCHAR(200) NOT NULL,
          body TEXT NOT NULL,
          data JSONB,
          read_at TIMESTAMPTZ,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE refresh_tokens (
          id UUID PRIMARY KEY,
          user_id UUID NOT NULL REFERENCES users(id),
          token_hash VARCHAR(64) NOT NULL UNIQUE,
          expires_at TIMESTAMPTZ NOT NULL,
          revoked_at TIMESTAMPTZ,
          replaced_by UUID,
          user_agent VARCHAR(300),
          ip VARCHAR(64),
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE audit_logs (
          id UUID PRIMARY KEY,
          actor_id UUID REFERENCES users(id),
          action VARCHAR(80) NOT NULL,
          entity_type VARCHAR(40) NOT NULL,
          entity_id VARCHAR(64),
          metadata JSONB,
          ip VARCHAR(64),
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE company_settings (
          id INTEGER PRIMARY KEY,
          company_name VARCHAR(120) NOT NULL DEFAULT 'SwiftDeliver',
          logo_path TEXT,
          colors JSONB NOT NULL,
          map_center_lat NUMERIC(9,6) NOT NULL,
          map_center_lng NUMERIC(9,6) NOT NULL,
          map_zoom INTEGER NOT NULL DEFAULT 14,
          timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Beirut',
          navigation_url_template TEXT NOT NULL,
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CONSTRAINT company_settings_singleton CHECK (id = 1)
        )
        """,
        """
        CREATE TABLE login_attempts (
          id UUID PRIMARY KEY,
          identifier VARCHAR(255) NOT NULL,
          ip VARCHAR(64) NOT NULL,
          success BOOLEAN NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        "CREATE INDEX ix_orders_delivery_date ON orders (delivery_date)",
        "CREATE INDEX ix_orders_status ON orders (status)",
        "CREATE INDEX ix_orders_agent ON orders (assigned_agent_id)",
        "CREATE INDEX ix_orders_customer ON orders (customer_id)",
        "CREATE INDEX ix_orders_created ON orders (created_at)",
        "CREATE INDEX ix_orders_delivery_geo ON orders USING GIST (delivery_location)",
        "CREATE INDEX ix_orders_pickup_geo ON orders USING GIST (pickup_location)",
        "CREATE INDEX ix_addresses_customer ON customer_addresses (customer_id)",
        "CREATE INDEX ix_addresses_geo ON customer_addresses USING GIST (location)",
        "CREATE INDEX ix_calls_customer ON customer_calls (customer_id)",
        "CREATE INDEX ix_calls_phone ON customer_calls (phone)",
        "CREATE INDEX ix_history_order ON order_status_history (order_id, created_at)",
        "CREATE UNIQUE INDEX uq_status_idempotency ON order_status_history (order_id, idempotency_key) WHERE idempotency_key IS NOT NULL",
        "CREATE INDEX ix_assign_order ON order_assignments (order_id, assigned_at)",
        "CREATE INDEX ix_fin_occurred ON financial_transactions (occurred_at)",
        "CREATE INDEX ix_fin_order ON financial_transactions (order_id)",
        "CREATE INDEX ix_fin_type_ccy ON financial_transactions (type, currency, status)",
        "CREATE UNIQUE INDEX uq_fin_idem ON financial_transactions (idempotency_key) WHERE idempotency_key IS NOT NULL",
        "CREATE UNIQUE INDEX uq_fee_per_order ON financial_transactions (order_id) WHERE type = 'delivery_fee' AND status = 'posted'",
        "CREATE UNIQUE INDEX uq_cod_per_order ON financial_transactions (order_id) WHERE type = 'cod_collection' AND status = 'posted'",
        "CREATE INDEX ix_salary_agent ON salary_records (agent_id, year, month)",
        "CREATE INDEX ix_salary_pay_record ON salary_payments (salary_record_id)",
        "CREATE INDEX ix_proofs_order ON delivery_proofs (order_id)",
        "CREATE INDEX ix_notifications_user ON notifications (user_id, created_at DESC)",
        "CREATE INDEX ix_refresh_user ON refresh_tokens (user_id)",
        "CREATE INDEX ix_audit_created ON audit_logs (created_at)",
        "CREATE INDEX ix_login_identifier ON login_attempts (identifier, created_at)",
        "CREATE INDEX ix_login_ip ON login_attempts (ip, created_at)",
        """
        INSERT INTO company_settings (
          id, company_name, colors, map_center_lat, map_center_lng, map_zoom, timezone, navigation_url_template
        ) VALUES (
          1,
          'SwiftDeliver',
          '{"primary":"#0f766e","navy":"#0b1f3a","success":"#15803d","failed":"#b91c1c","on_the_way":"#c2410c","picked_up":"#1d4ed8","pending":"#6b7280"}'::jsonb,
          33.253890,
          35.271670,
          14,
          'Asia/Beirut',
          'https://www.google.com/maps/dir/?api=1&destination={lat},{lng}'
        )
        """,
    ]
    for statement in statements:
        op.execute(statement)

    for table in (
        "users",
        "delivery_agents",
        "customers",
        "customer_addresses",
        "orders",
        "salary_records",
        "company_settings",
    ):
        op.execute(
            f"CREATE TRIGGER trg_{table}_updated BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS login_attempts, audit_logs, refresh_tokens, notifications, delivery_proofs, salary_payments, salary_records, financial_transactions, order_assignments, order_status_history, orders, order_daily_counters, customer_calls, customer_addresses, customers, delivery_agents, users, company_settings CASCADE")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at()")
