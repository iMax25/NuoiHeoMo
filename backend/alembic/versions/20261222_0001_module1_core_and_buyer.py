"""Module 1 Consolidated Schema: Core Shared Foundation & Two-Tier Buyer Management (01-buyer)

Revision ID: 20261222_0001
Revises:
Create Date: 2026-12-22 13:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261222_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Extensions, Search Normalization Function & Code Sequences
    # ------------------------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_normalize_search_text(input_text text)
        RETURNS text
        LANGUAGE sql
        IMMUTABLE
        PARALLEL SAFE
        AS $$
            SELECT replace(public.unaccent(lower(coalesce(input_text, ''))), 'đ', 'd')
        $$;
        """
    )
    op.execute("CREATE SEQUENCE IF NOT EXISTS seq_buyer_master_code START 1 INCREMENT 1 NO CYCLE")
    op.execute("CREATE SEQUENCE IF NOT EXISTS seq_buyer_code START 1 INCREMENT 1 NO CYCLE")

    # ------------------------------------------------------------------
    # Shared Core Foundation Tables
    # ------------------------------------------------------------------
    op.create_table(
        "sales_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("manager_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_sales_groups"),
        sa.UniqueConstraint("code", name="uq_sales_groups_code"),
    )

    op.create_table(
        "departments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("manager_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["group_id"], ["sales_groups.id"], name="fk_departments_group_id_sales_groups"),
        sa.PrimaryKeyConstraint("id", name="pk_departments"),
        sa.UniqueConstraint("code", name="uq_departments_code"),
    )
    op.create_index("ix_departments_group_id", "departments", ["group_id"])

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("microsoft_oid", sa.String(length=128), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("is_local_rescue_account", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("mailbox_assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lock_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_users_department_id_departments"),
        sa.ForeignKeyConstraint(["group_id"], ["sales_groups.id"], name="fk_users_group_id_sales_groups"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("ix_users_department_id", "users", ["department_id"])
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index(
        "uq_users_active_email",
        "users",
        ["email"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )
    op.create_index(
        "uq_users_active_microsoft_oid",
        "users",
        ["microsoft_oid"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE AND microsoft_oid IS NOT NULL"),
    )

    op.create_table(
        "delegation_grants",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grantee_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("granted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("access_level", sa.String(length=48), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("scope_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("allowed_report_types", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'active'")),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("expires_at > starts_at", name="ck_delegation_grants_valid_window"),
        sa.ForeignKeyConstraint(["grantee_user_id"], ["users.id"], name="fk_delegation_grants_grantee_user_id_users"),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["users.id"], name="fk_delegation_grants_granted_by_user_id_users"),
        sa.ForeignKeyConstraint(["revoked_by_user_id"], ["users.id"], name="fk_delegation_grants_revoked_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_delegation_grants"),
    )
    op.create_index("ix_delegation_grants_grantee_status", "delegation_grants", ["grantee_user_id", "status"])

    op.create_table(
        "market_regions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_market_regions"),
        sa.UniqueConstraint("code", name="uq_market_regions_code"),
    )

    op.create_table(
        "countries",
        sa.Column("code", sa.String(length=2), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("market_region_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["market_region_id"], ["market_regions.id"], name="fk_countries_market_region_id_market_regions"),
        sa.PrimaryKeyConstraint("code", name="pk_countries"),
    )
    op.create_index("ix_countries_market_region_id", "countries", ["market_region_id"])

    op.create_table(
        "product_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_product_groups"),
        sa.UniqueConstraint("code", name="uq_product_groups_code"),
    )

    op.create_table(
        "buyer_sources",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("requires_other_detail", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("code", name="pk_buyer_sources"),
    )

    op.create_table(
        "buyer_types",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("requires_other_detail", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("code", name="pk_buyer_types"),
    )

    op.execute(
        """
        INSERT INTO buyer_sources (code, name, requires_other_detail, display_order, is_active) VALUES
          ('alibaba', 'Sàn Alibaba', false, 1, true),
          ('tradesparq', 'Dữ liệu Tradesparq', false, 2, true),
          ('google_search', 'Tìm kiếm trực tuyến', false, 3, true),
          ('importer_website', 'Trang web nhà nhập khẩu', false, 4, true),
          ('company_importer_list', 'Danh sách nhà nhập khẩu công ty', false, 5, true),
          ('referral_relationship', 'Giới thiệu / Quan hệ', false, 6, true),
          ('trade_fair_exhibition', 'Hội chợ / Triển lãm', false, 7, true),
          ('other', 'Nguồn khác (ghi rõ)', true, 99, true)
        ON CONFLICT (code) DO NOTHING;
        """
    )
    op.execute(
        """
        INSERT INTO buyer_types (code, name, requires_other_detail, display_order, is_active) VALUES
          ('importer', 'Nhà nhập khẩu', false, 1, true),
          ('distributor', 'Nhà phân phối', false, 2, true),
          ('wholesaler', 'Đơn vị bán buôn', false, 3, true),
          ('manufacturer', 'Nhà sản xuất', false, 4, true),
          ('trading_company', 'Công ty thương mại', false, 5, true),
          ('agent_broker', 'Đại lý / Môi giới', false, 6, true),
          ('retailer', 'Đơn vị bán lẻ', false, 7, true),
          ('other', 'Loại khác (ghi rõ)', true, 99, true)
        ON CONFLICT (code) DO NOTHING;
        """
    )

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name="fk_system_settings_updated_by_user_id_users"),
        sa.PrimaryKeyConstraint("key", name="pk_system_settings"),
    )

    op.create_table(
        "role_export_policies",
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("can_export_buyer_excel", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_export_reports", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name="fk_role_export_policies_updated_by_user_id_users"),
        sa.PrimaryKeyConstraint("role", name="pk_role_export_policies"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=64), nullable=False),
        sa.Column("delegation_grant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("module_name", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("before_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_occurred_at", "audit_logs", ["occurred_at"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["module_name", "entity_type", "entity_id"])
    op.create_index("ix_audit_logs_actor", "audit_logs", ["actor_user_id", "occurred_at"])
    op.create_index("ix_audit_logs_department", "audit_logs", ["department_id", "occurred_at"])

    # ------------------------------------------------------------------
    # Module 01 (Tier 1): Hidden Back-Office Buyer Master Data
    # ------------------------------------------------------------------
    op.create_table(
        "buyer_master_code_sequences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_master_code_sequences"),
    )

    op.create_table(
        "buyer_masters",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("master_buyer_code", sa.String(length=32), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=True),
        sa.Column("trading_name", sa.String(length=255), nullable=True),
        sa.Column("abbreviated_name", sa.String(length=120), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_company_name", sa.String(length=255), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("market_region_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_state_province", sa.String(length=150), nullable=True),
        sa.Column("detailed_address", sa.Text(), nullable=True),
        sa.Column("website", sa.String(length=255), nullable=True),
        sa.Column("normalized_domain", sa.String(length=255), nullable=True),
        sa.Column("buyer_type", sa.String(length=64), nullable=True),
        sa.Column("buyer_type_other_detail", sa.String(length=255), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False, server_default=sa.text("'unverified'")),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_merged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("merged_into_master_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("merged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("merged_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "COALESCE(NULLIF(TRIM(legal_name), ''), NULLIF(TRIM(trading_name), ''), NULLIF(TRIM(abbreviated_name), '')) IS NOT NULL",
            name="ck_buyer_masters_master_at_least_one_company_name",
        ),
        sa.CheckConstraint(
            "buyer_type IS NULL OR buyer_type <> 'other' OR NULLIF(TRIM(buyer_type_other_detail), '') IS NOT NULL",
            name="ck_buyer_masters_master_buyer_type_other_required",
        ),
        sa.ForeignKeyConstraint(["country_code"], ["countries.code"], name="fk_buyer_masters_country_code_countries"),
        sa.ForeignKeyConstraint(["market_region_id"], ["market_regions.id"], name="fk_buyer_masters_market_region_id_market_regions"),
        sa.ForeignKeyConstraint(["verified_by_user_id"], ["users.id"], name="fk_buyer_masters_verified_by_user_id_users"),
        sa.ForeignKeyConstraint(["merged_into_master_id"], ["buyer_masters.id"], name="fk_buyer_masters_merged_into_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["merged_by_user_id"], ["users.id"], name="fk_buyer_masters_merged_by_user_id_users"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyer_masters_created_by_user_id_users"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name="fk_buyer_masters_updated_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_masters"),
        sa.UniqueConstraint("master_buyer_code", name="uq_buyer_masters_master_buyer_code"),
    )
    op.create_index("ix_buyer_masters_country", "buyer_masters", ["country_code"])
    op.create_index("ix_buyer_masters_verification", "buyer_masters", ["verification_status"])
    op.create_index(
        "uq_buyer_masters_normalized_domain",
        "buyer_masters",
        ["normalized_domain"],
        unique=True,
        postgresql_where=sa.text("normalized_domain IS NOT NULL AND is_merged IS FALSE"),
    )
    op.create_index(
        "uq_buyer_masters_norm_name_country",
        "buyer_masters",
        ["normalized_company_name", "country_code"],
        unique=True,
        postgresql_where=sa.text("is_merged IS FALSE"),
    )
    op.execute(
        """
        CREATE INDEX ix_buyer_masters_trgm_names
        ON buyer_masters
        USING GIN (
            (
                fn_normalize_search_text(
                    coalesce(legal_name, '')
                    || ' '
                    || coalesce(trading_name, '')
                    || ' '
                    || coalesce(abbreviated_name, '')
                )
            )
            gin_trgm_ops
        );
        """
    )

    op.create_table(
        "buyer_master_code_aliases",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("master_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legacy_master_buyer_code", sa.String(length=32), nullable=False),
        sa.Column("source_master_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("merged_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("merged_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["master_id"], ["buyer_masters.id"], name="fk_buyer_master_code_aliases_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["source_master_id"], ["buyer_masters.id"], name="fk_buyer_master_code_aliases_source_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["merged_by_user_id"], ["users.id"], name="fk_buyer_master_code_aliases_merged_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_master_code_aliases"),
        sa.UniqueConstraint("legacy_master_buyer_code", name="uq_buyer_master_code_aliases_legacy_master_buyer_code"),
    )
    op.create_index("ix_buyer_master_code_aliases_master_id", "buyer_master_code_aliases", ["master_id"])

    op.create_table(
        "buyer_master_change_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_master_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by_department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("proposed_changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_master_id"], ["buyer_masters.id"], name="fk_buyer_master_change_requests_buyer_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], name="fk_buyer_master_change_requests_requested_by_user_id_users"),
        sa.ForeignKeyConstraint(["requested_by_department_id"], ["departments.id"], name="fk_buyer_master_change_requests_dept_id_departments"),
        sa.ForeignKeyConstraint(["decided_by_user_id"], ["users.id"], name="fk_buyer_master_change_requests_decided_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_master_change_requests"),
    )
    op.create_index("ix_buyer_master_change_requests_master_status", "buyer_master_change_requests", ["buyer_master_id", "decision_status"])
    op.create_index("ix_buyer_master_change_requests_status_created", "buyer_master_change_requests", ["decision_status", "created_at"])

    op.create_table(
        "buyer_master_edit_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_master_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("before_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("after_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("change_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_master_id"], ["buyer_masters.id"], name="fk_buyer_master_edit_history_buyer_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["change_request_id"], ["buyer_master_change_requests.id"], name="fk_buyer_master_edit_history_req_id"),
        sa.ForeignKeyConstraint(["acted_by_user_id"], ["users.id"], name="fk_buyer_master_edit_history_acted_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_master_edit_history"),
    )
    op.create_index("ix_buyer_master_edit_history_master_time", "buyer_master_edit_history", ["buyer_master_id", "acted_at"])

    # ------------------------------------------------------------------
    # Module 01 (Tier 2): Department-Isolated Buyer Core, Contacts & Assignment
    # ------------------------------------------------------------------
    op.create_table(
        "buyer_code_sequences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_code_sequences"),
    )

    op.create_table(
        "buyers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_master_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_code", sa.String(length=32), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=True),
        sa.Column("trading_name", sa.String(length=255), nullable=True),
        sa.Column("abbreviated_name", sa.String(length=120), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("market_region_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_state_province", sa.String(length=150), nullable=True),
        sa.Column("detailed_address", sa.Text(), nullable=True),
        sa.Column("website", sa.String(length=255), nullable=True),
        sa.Column("normalized_domain", sa.String(length=255), nullable=True),
        sa.Column("buyer_source", sa.String(length=64), nullable=False),
        sa.Column("buyer_source_other_detail", sa.String(length=255), nullable=True),
        sa.Column("buyer_type", sa.String(length=64), nullable=True),
        sa.Column("buyer_type_other_detail", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=64), nullable=False, server_default=sa.text("'newly_recorded'")),
        sa.Column("special_classification", sa.String(length=64), nullable=True),
        sa.Column("potential_level", sa.String(length=8), nullable=True),
        sa.Column("assignment_status", sa.String(length=32), nullable=False, server_default=sa.text("'assigned'")),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_merged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("merged_into_buyer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("merged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("merged_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_interaction_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_substantive_interaction_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_action_due_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "COALESCE(NULLIF(TRIM(legal_name), ''), NULLIF(TRIM(trading_name), ''), NULLIF(TRIM(abbreviated_name), '')) IS NOT NULL",
            name="ck_buyers_at_least_one_company_name",
        ),
        sa.CheckConstraint(
            "buyer_source <> 'other' OR NULLIF(TRIM(buyer_source_other_detail), '') IS NOT NULL",
            name="ck_buyers_buyer_source_other_required",
        ),
        sa.CheckConstraint(
            "buyer_type IS NULL OR buyer_type <> 'other' OR NULLIF(TRIM(buyer_type_other_detail), '') IS NOT NULL",
            name="ck_buyers_buyer_type_other_required",
        ),
        sa.ForeignKeyConstraint(["buyer_master_id"], ["buyer_masters.id"], name="fk_buyers_buyer_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyers_department_id_departments"),
        sa.ForeignKeyConstraint(["country_code"], ["countries.code"], name="fk_buyers_country_code_countries"),
        sa.ForeignKeyConstraint(["market_region_id"], ["market_regions.id"], name="fk_buyers_market_region_id_market_regions"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], name="fk_buyers_owner_user_id_users"),
        sa.ForeignKeyConstraint(["merged_into_buyer_id"], ["buyers.id"], name="fk_buyers_merged_into_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyers_created_by_user_id_users"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name="fk_buyers_updated_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyers"),
        sa.UniqueConstraint("buyer_code", name="uq_buyers_buyer_code"),
    )
    op.create_index("ix_buyers_master_id", "buyers", ["buyer_master_id"])
    op.create_index(
        "uq_buyers_master_department",
        "buyers",
        ["buyer_master_id", "department_id"],
        unique=True,
        postgresql_where=sa.text("is_merged IS FALSE"),
    )
    op.create_index("ix_buyers_dept_status", "buyers", ["department_id", "status"])
    op.create_index("ix_buyers_dept_owner", "buyers", ["department_id", "owner_user_id"])
    op.create_index("ix_buyers_dept_country", "buyers", ["department_id", "country_code"])
    op.create_index("ix_buyers_normalized_domain", "buyers", ["normalized_domain"])
    op.execute(
        """
        CREATE INDEX ix_buyers_trgm_names ON buyers
        USING gin (
            lower(
                coalesce(legal_name, '') || ' ' ||
                coalesce(trading_name, '') || ' ' ||
                coalesce(abbreviated_name, '')
            ) gin_trgm_ops
        )
        """
    )

    op.create_table(
        "buyer_code_aliases",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("legacy_buyer_code", sa.String(length=32), nullable=False),
        sa.Column("source_buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("merged_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("merged_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_code_aliases_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["source_buyer_id"], ["buyers.id"], name="fk_buyer_code_aliases_source_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["merged_by_user_id"], ["users.id"], name="fk_buyer_code_aliases_merged_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_code_aliases"),
        sa.UniqueConstraint("legacy_buyer_code", name="uq_buyer_code_aliases_legacy_buyer_code"),
    )
    op.create_index("ix_buyer_code_aliases_buyer_id", "buyer_code_aliases", ["buyer_id"])

    op.create_table(
        "buyer_product_interests",
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_product_interests_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["product_group_id"], ["product_groups.id"], name="fk_buyer_product_interests_product_group_id_product_groups"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyer_product_interests_created_by_user_id_users"),
        sa.PrimaryKeyConstraint("buyer_id", "product_group_id", name="pk_buyer_product_interests"),
    )

    op.create_table(
        "buyer_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contact_name", sa.String(length=200), nullable=False),
        sa.Column("job_title", sa.String(length=150), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("email_normalized", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("whatsapp", sa.String(length=64), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_contacts_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_contacts_department_id_departments"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyer_contacts_created_by_user_id_users"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name="fk_buyer_contacts_updated_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_contacts"),
    )
    op.create_index("ix_buyer_contacts_buyer_id", "buyer_contacts", ["buyer_id"])
    op.create_index("ix_buyer_contacts_dept_email", "buyer_contacts", ["department_id", "email_normalized"])
    op.create_index(
        "uq_buyer_contacts_one_primary",
        "buyer_contacts",
        ["buyer_id"],
        unique=True,
        postgresql_where=sa.text("is_primary IS TRUE AND is_active IS TRUE"),
    )

    op.create_table(
        "buyer_primary_contact_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("new_contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_primary_contact_history_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["previous_contact_id"], ["buyer_contacts.id"], name="fk_buyer_prim_contact_hist_prev_contact_id"),
        sa.ForeignKeyConstraint(["new_contact_id"], ["buyer_contacts.id"], name="fk_buyer_prim_contact_hist_new_contact_id"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], name="fk_buyer_primary_contact_history_changed_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_primary_contact_history"),
    )
    op.create_index("ix_buyer_primary_contact_history_buyer", "buyer_primary_contact_history", ["buyer_id", "changed_at"])

    op.create_table(
        "buyer_assignment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("new_owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("previous_assignment_status", sa.String(length=32), nullable=True),
        sa.Column("new_assignment_status", sa.String(length=32), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_assignment_history_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_assignment_history_department_id_departments"),
        sa.ForeignKeyConstraint(["previous_owner_user_id"], ["users.id"], name="fk_buyer_assignment_history_previous_owner_user_id_users"),
        sa.ForeignKeyConstraint(["new_owner_user_id"], ["users.id"], name="fk_buyer_assignment_history_new_owner_user_id_users"),
        sa.ForeignKeyConstraint(["acted_by_user_id"], ["users.id"], name="fk_buyer_assignment_history_acted_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_assignment_history"),
    )
    op.create_index("ix_buyer_assignment_history_buyer", "buyer_assignment_history", ["buyer_id", "acted_at"])

    # ------------------------------------------------------------------
    # Module 01: Status Approvals, Potential A/B/C, Activities & Next Actions
    # ------------------------------------------------------------------
    op.create_table(
        "buyer_status_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_kind", sa.String(length=32), nullable=False),
        sa.Column("target_status", sa.String(length=64), nullable=True),
        sa.Column("target_special_classification", sa.String(length=64), nullable=True),
        sa.Column("proposal_reason", sa.Text(), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_status_requests_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_status_requests_department_id_departments"),
        sa.ForeignKeyConstraint(["proposed_by_user_id"], ["users.id"], name="fk_buyer_status_requests_proposed_by_user_id_users"),
        sa.ForeignKeyConstraint(["decided_by_user_id"], ["users.id"], name="fk_buyer_status_requests_decided_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_status_requests"),
    )
    op.create_index("ix_buyer_status_requests_dept_decision", "buyer_status_requests", ["department_id", "decision_status"])
    op.create_index("ix_buyer_status_requests_buyer", "buyer_status_requests", ["buyer_id", "proposed_at"])

    op.create_table(
        "buyer_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_changed", sa.String(length=32), nullable=False),
        sa.Column("from_value", sa.String(length=64), nullable=True),
        sa.Column("to_value", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_status_history_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_status_history_department_id_departments"),
        sa.ForeignKeyConstraint(["request_id"], ["buyer_status_requests.id"], name="fk_buyer_status_history_request_id_buyer_status_requests"),
        sa.ForeignKeyConstraint(["acted_by_user_id"], ["users.id"], name="fk_buyer_status_history_acted_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_status_history"),
    )
    op.create_index("ix_buyer_status_history_buyer", "buyer_status_history", ["buyer_id", "acted_at"])

    op.create_table(
        "buyer_potential_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_level", sa.String(length=8), nullable=False),
        sa.Column("criteria_product_fit", sa.Text(), nullable=True),
        sa.Column("criteria_buying_scale", sa.Text(), nullable=True),
        sa.Column("criteria_decision_maker_access", sa.Text(), nullable=True),
        sa.Column("criteria_real_demand_evidence", sa.Text(), nullable=True),
        sa.Column("proposal_reason", sa.Text(), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("approved_level", sa.String(length=8), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_potential_proposals_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_potential_proposals_department_id_departments"),
        sa.ForeignKeyConstraint(["proposed_by_user_id"], ["users.id"], name="fk_buyer_potential_proposals_proposed_by_user_id_users"),
        sa.ForeignKeyConstraint(["decided_by_user_id"], ["users.id"], name="fk_buyer_potential_proposals_decided_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_potential_proposals"),
    )
    op.create_index("ix_buyer_potential_proposals_dept_decision", "buyer_potential_proposals", ["department_id", "decision_status"])
    op.create_index("ix_buyer_potential_proposals_buyer", "buyer_potential_proposals", ["buyer_id", "proposed_at"])

    op.create_table(
        "buyer_potential_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_level", sa.String(length=8), nullable=True),
        sa.Column("to_level", sa.String(length=8), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_potential_history_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_potential_history_department_id_departments"),
        sa.ForeignKeyConstraint(["proposed_by_user_id"], ["users.id"], name="fk_buyer_potential_history_proposed_by_user_id_users"),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name="fk_buyer_potential_history_approved_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_potential_history"),
    )
    op.create_index("ix_buyer_potential_history_buyer", "buyer_potential_history", ["buyer_id", "acted_at"])

    op.create_table(
        "buyer_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("activity_scope", sa.String(length=32), nullable=False, server_default=sa.text("'buyer_level'")),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("interaction_type", sa.String(length=32), nullable=False),
        sa.Column("interaction_quality", sa.String(length=32), nullable=False, server_default=sa.text("'ordinary'")),
        sa.Column("quality_proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quality_adjusted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("quality_adjusted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("quality_adjustment_reason", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=sa.text("'manual'")),
        sa.Column("internet_message_id", sa.String(length=512), nullable=True),
        sa.Column("outlook_graph_message_id", sa.String(length=512), nullable=True),
        sa.Column("email_direction", sa.String(length=16), nullable=True),
        sa.Column("email_sender", sa.String(length=255), nullable=True),
        sa.Column("email_recipients", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("email_subject", sa.String(length=500), nullable=True),
        sa.Column("email_body_preview", sa.Text(), nullable=True),
        sa.Column("email_body_text", sa.Text(), nullable=True),
        sa.Column("adjustment_requested", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("adjustment_request_note", sa.Text(), nullable=True),
        sa.Column("adjustment_requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("adjustment_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "activity_scope <> 'opportunity_level' OR opportunity_id IS NOT NULL",
            name="ck_buyer_activities_opportunity_id_required_for_opp_scope",
        ),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_activities_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_activities_department_id_departments"),
        sa.ForeignKeyConstraint(["contact_id"], ["buyer_contacts.id"], name="fk_buyer_activities_contact_id_buyer_contacts"),
        sa.ForeignKeyConstraint(["quality_proposed_by_user_id"], ["users.id"], name="fk_buyer_activities_quality_proposed_by_user_id_users"),
        sa.ForeignKeyConstraint(["quality_adjusted_by_user_id"], ["users.id"], name="fk_buyer_activities_quality_adjusted_by_user_id_users"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyer_activities_created_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_activities"),
    )
    op.create_index("ix_buyer_activities_buyer_occurred", "buyer_activities", ["buyer_id", "occurred_at"])
    op.create_index("ix_buyer_activities_dept_quality", "buyer_activities", ["department_id", "interaction_quality", "occurred_at"])
    op.create_index(
        "uq_buyer_activities_dept_msgid",
        "buyer_activities",
        ["department_id", "internet_message_id"],
        unique=True,
        postgresql_where=sa.text("internet_message_id IS NOT NULL"),
    )

    op.create_table(
        "buyer_activity_edit_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("activity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("new_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("edit_reason", sa.Text(), nullable=False),
        sa.Column("edited_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["activity_id"], ["buyer_activities.id"], name="fk_buyer_activity_edit_history_activity_id_buyer_activities"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_activity_edit_history_department_id_departments"),
        sa.ForeignKeyConstraint(["edited_by_user_id"], ["users.id"], name="fk_buyer_activity_edit_history_edited_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_activity_edit_history"),
    )
    op.create_index("ix_buyer_activity_edit_history_activity", "buyer_activity_edit_history", ["activity_id", "edited_at"])

    op.create_table(
        "buyer_next_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_activity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_description", sa.Text(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completion_result", sa.Text(), nullable=True),
        sa.Column("reschedule_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_reschedule_reason", sa.Text(), nullable=True),
        sa.Column("previous_due_date", sa.Date(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_next_actions_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_next_actions_department_id_departments"),
        sa.ForeignKeyConstraint(["assigned_user_id"], ["users.id"], name="fk_buyer_next_actions_assigned_user_id_users"),
        sa.ForeignKeyConstraint(["source_activity_id"], ["buyer_activities.id"], name="fk_buyer_next_actions_source_activity_id_buyer_activities"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyer_next_actions_created_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_next_actions"),
    )
    op.create_index("ix_buyer_next_actions_buyer_status", "buyer_next_actions", ["buyer_id", "status", "due_date"])
    op.create_index("ix_buyer_next_actions_dept_due", "buyer_next_actions", ["department_id", "status", "due_date"])

    # ------------------------------------------------------------------
    # Module 01: Microsoft 365 Outlook Sync (Reserved for Phase 2 Rollout)
    # ------------------------------------------------------------------
    op.create_table(
        "outlook_sync_states",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("mailbox_email", sa.String(length=255), nullable=False),
        sa.Column("delta_link_inbox", sa.Text(), nullable=True),
        sa.Column("delta_link_sent", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sync_status", sa.String(length=32), nullable=False, server_default=sa.text("'idle'")),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("mailbox_assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_outlook_sync_states_user_id_users"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_outlook_sync_states_department_id_departments"),
        sa.PrimaryKeyConstraint("user_id", name="pk_outlook_sync_states"),
    )

    op.create_table(
        "outlook_unmatched_emails",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("internet_message_id", sa.String(length=512), nullable=False),
        sa.Column("outlook_graph_message_id", sa.String(length=512), nullable=True),
        sa.Column("email_direction", sa.String(length=16), nullable=False),
        sa.Column("email_sender", sa.String(length=255), nullable=False),
        sa.Column("email_recipients", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("counterparty_emails", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("email_subject", sa.String(length=500), nullable=True),
        sa.Column("email_body_preview", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("candidate_buyer_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("match_reason", sa.String(length=64), nullable=False),
        sa.Column("queue_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("linked_activity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_outlook_unmatched_emails_user_id_users"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_outlook_unmatched_emails_department_id_departments"),
        sa.ForeignKeyConstraint(["linked_activity_id"], ["buyer_activities.id"], name="fk_outlook_unmatched_emails_linked_activity_id_buyer_activities"),
        sa.PrimaryKeyConstraint("id", name="pk_outlook_unmatched_emails"),
    )
    op.create_index("uq_outlook_unmatched_user_msgid", "outlook_unmatched_emails", ["user_id", "internet_message_id"], unique=True)
    op.create_index("ix_outlook_unmatched_user_status", "outlook_unmatched_emails", ["user_id", "queue_status", "occurred_at"])

    # ------------------------------------------------------------------
    # Module 01: Duplicate Detection (Intra-Department & Master-Level)
    # ------------------------------------------------------------------
    op.create_table(
        "buyer_duplicate_flags",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("match_level", sa.String(length=32), nullable=False),
        sa.Column("buyer_a_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("buyer_b_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("master_a_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("master_b_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("department_a_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("department_b_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("match_signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'open'")),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["buyer_a_id"], ["buyers.id"], name="fk_buyer_duplicate_flags_buyer_a_id_buyers"),
        sa.ForeignKeyConstraint(["buyer_b_id"], ["buyers.id"], name="fk_buyer_duplicate_flags_buyer_b_id_buyers"),
        sa.ForeignKeyConstraint(["master_a_id"], ["buyer_masters.id"], name="fk_buyer_duplicate_flags_master_a_id_buyer_masters"),
        sa.ForeignKeyConstraint(["master_b_id"], ["buyer_masters.id"], name="fk_buyer_duplicate_flags_master_b_id_buyer_masters"),
        sa.ForeignKeyConstraint(["department_a_id"], ["departments.id"], name="fk_buyer_duplicate_flags_department_a_id_departments"),
        sa.ForeignKeyConstraint(["department_b_id"], ["departments.id"], name="fk_buyer_duplicate_flags_department_b_id_departments"),
        sa.ForeignKeyConstraint(["group_id"], ["sales_groups.id"], name="fk_buyer_duplicate_flags_group_id_sales_groups"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], name="fk_buyer_duplicate_flags_reviewed_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_duplicate_flags"),
    )
    op.create_index(
        "uq_buyer_duplicate_flags_pair",
        "buyer_duplicate_flags",
        ["buyer_a_id", "buyer_b_id"],
        unique=True,
        postgresql_where=sa.text("buyer_a_id IS NOT NULL AND buyer_b_id IS NOT NULL"),
    )
    op.create_index(
        "uq_buyer_duplicate_flags_master_pair",
        "buyer_duplicate_flags",
        ["master_a_id", "master_b_id"],
        unique=True,
        postgresql_where=sa.text("master_a_id IS NOT NULL AND master_b_id IS NOT NULL"),
    )
    op.create_index("ix_buyer_duplicate_flags_scope_status", "buyer_duplicate_flags", ["scope", "status"])
    op.create_index("ix_buyer_duplicate_flags_dept_a", "buyer_duplicate_flags", ["department_a_id", "scope", "status"])

    op.create_table(
        "buyer_disputes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dispute_code", sa.String(length=32), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("supervisor_role", sa.String(length=32), nullable=False),
        sa.Column("buyer_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("department_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'open'")),
        sa.Column("winning_buyer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("winning_department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolution_reason", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["group_id"], ["sales_groups.id"], name="fk_buyer_disputes_group_id_sales_groups"),
        sa.ForeignKeyConstraint(["winning_buyer_id"], ["buyers.id"], name="fk_buyer_disputes_winning_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["winning_department_id"], ["departments.id"], name="fk_buyer_disputes_winning_department_id_departments"),
        sa.ForeignKeyConstraint(["resolved_by_user_id"], ["users.id"], name="fk_buyer_disputes_resolved_by_user_id_users"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_buyer_disputes_created_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_disputes"),
        sa.UniqueConstraint("dispute_code", name="uq_buyer_disputes_dispute_code"),
    )
    op.create_index("ix_buyer_disputes_scope_status", "buyer_disputes", ["scope", "status"])

    op.create_table(
        "buyer_dispute_evidences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dispute_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_type", sa.String(length=48), nullable=False),
        sa.Column("activity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("attachment_url", sa.Text(), nullable=True),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["dispute_id"], ["buyer_disputes.id"], name="fk_buyer_dispute_evidences_dispute_id_buyer_disputes"),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_buyer_dispute_evidences_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_dispute_evidences_department_id_departments"),
        sa.ForeignKeyConstraint(["activity_id"], ["buyer_activities.id"], name="fk_buyer_dispute_evidences_activity_id_buyer_activities"),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["users.id"], name="fk_buyer_dispute_evidences_submitted_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_dispute_evidences"),
    )
    op.create_index("ix_buyer_dispute_evidences_dispute", "buyer_dispute_evidences", ["dispute_id", "buyer_id"])

    # ------------------------------------------------------------------
    # Module 01: Excel Import Jobs, Preview Rows & Export Logs
    # ------------------------------------------------------------------
    op.create_table(
        "buyer_import_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'preview_ready'")),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_warning_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("imported_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("skipped_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("confirmed_by_dept_mgr_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmation_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_buyer_import_jobs_department_id_departments"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], name="fk_buyer_import_jobs_uploaded_by_user_id_users"),
        sa.ForeignKeyConstraint(["confirmed_by_dept_mgr_id"], ["users.id"], name="fk_buyer_import_jobs_confirmed_by_dept_mgr_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_import_jobs"),
    )
    op.create_index("ix_buyer_import_jobs_dept_created", "buyer_import_jobs", ["department_id", "created_at"])

    op.create_table(
        "buyer_import_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("normalized_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("validation_errors", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("duplicate_candidates", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("matched_master_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolution_action", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("target_buyer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_buyer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["job_id"], ["buyer_import_jobs.id"], name="fk_buyer_import_rows_job_id_buyer_import_jobs"),
        sa.ForeignKeyConstraint(["matched_master_id"], ["buyer_masters.id"], name="fk_buyer_import_rows_matched_master_id_buyer_masters"),
        sa.ForeignKeyConstraint(["target_buyer_id"], ["buyers.id"], name="fk_buyer_import_rows_target_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["created_buyer_id"], ["buyers.id"], name="fk_buyer_import_rows_created_buyer_id_buyers"),
        sa.PrimaryKeyConstraint("id", name="pk_buyer_import_rows"),
    )
    op.create_index("ix_buyer_import_rows_job_row", "buyer_import_rows", ["job_id", "row_number"])

    op.create_table(
        "export_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("exported_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("delegation_grant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("export_kind", sa.String(length=32), nullable=False),
        sa.Column("report_type", sa.String(length=64), nullable=True),
        sa.Column("file_format", sa.String(length=16), nullable=False),
        sa.Column("scope_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("exported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["exported_by_user_id"], ["users.id"], name="fk_export_logs_exported_by_user_id_users"),
        sa.ForeignKeyConstraint(["delegation_grant_id"], ["delegation_grants.id"], name="fk_export_logs_delegation_grant_id_delegation_grants"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_export_logs_department_id_departments"),
        sa.PrimaryKeyConstraint("id", name="pk_export_logs"),
    )
    op.create_index("ix_export_logs_actor_time", "export_logs", ["exported_by_user_id", "exported_at"])

    # ------------------------------------------------------------------
    # Module 01: Governance Alerts & 4-Level Escalation History
    # ------------------------------------------------------------------
    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("dedup_key", sa.String(length=160), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("target_entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("current_level", sa.String(length=32), nullable=False),
        sa.Column("assigned_to_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'new'")),
        sa.Column("resolution_reason", sa.Text(), nullable=True),
        sa.Column("escalation_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_alerts_department_id_departments"),
        sa.ForeignKeyConstraint(["group_id"], ["sales_groups.id"], name="fk_alerts_group_id_sales_groups"),
        sa.ForeignKeyConstraint(["buyer_id"], ["buyers.id"], name="fk_alerts_buyer_id_buyers"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], name="fk_alerts_assigned_to_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_alerts"),
    )
    op.create_index("ix_alerts_assigned_status", "alerts", ["assigned_to_user_id", "status"])
    op.create_index("ix_alerts_dept_status", "alerts", ["department_id", "status"])
    op.create_index("ix_alerts_dedup_status", "alerts", ["dedup_key", "status"])

    op.create_table(
        "alert_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=True),
        sa.Column("from_level", sa.String(length=32), nullable=True),
        sa.Column("to_level", sa.String(length=32), nullable=True),
        sa.Column("assigned_to_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["alert_id"], ["alerts.id"], name="fk_alert_history_alert_id_alerts"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], name="fk_alert_history_assigned_to_user_id_users"),
        sa.ForeignKeyConstraint(["acted_by_user_id"], ["users.id"], name="fk_alert_history_acted_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_alert_history"),
    )
    op.create_index("ix_alert_history_alert_time", "alert_history", ["alert_id", "acted_at"])

    # ------------------------------------------------------------------
    # PostgreSQL Immutability & No-Hard-Delete Governance Triggers
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_append_only_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'Table % is append-only: % operations are forbidden by Viet Delta governance policy.',
                TG_TABLE_NAME, TG_OP
                USING ERRCODE = '42501';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_hard_delete()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'Permanent DELETE on % is forbidden by Viet Delta data preservation policy.',
                TG_TABLE_NAME
                USING ERRCODE = '42501';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_master_buyer_code_update()
        RETURNS trigger AS $$
        BEGIN
            IF NEW.master_buyer_code IS DISTINCT FROM OLD.master_buyer_code THEN
                RAISE EXCEPTION 'master_buyer_code is strictly immutable and cannot be modified at any privilege level.'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_buyer_code_update()
        RETURNS trigger AS $$
        BEGIN
            IF NEW.buyer_code IS DISTINCT FROM OLD.buyer_code THEN
                RAISE EXCEPTION 'buyer_code is strictly immutable and cannot be modified at any privilege level.'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute(
        """
        CREATE TRIGGER trg_buyer_masters_immutable_code
        BEFORE UPDATE ON buyer_masters
        FOR EACH ROW EXECUTE FUNCTION fn_prevent_master_buyer_code_update();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_buyers_immutable_code
        BEFORE UPDATE ON buyers
        FOR EACH ROW EXECUTE FUNCTION fn_prevent_buyer_code_update();
        """
    )

    for no_del_tbl in (
        "buyer_masters",
        "buyer_master_code_aliases",
        "buyer_master_change_requests",
        "buyers",
        "buyer_contacts",
        "buyer_activities",
        "buyer_next_actions",
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{no_del_tbl}_no_delete
            BEFORE DELETE ON {no_del_tbl}
            FOR EACH ROW EXECUTE FUNCTION fn_prevent_hard_delete();
            """
        )

    for hist_tbl in (
        "audit_logs",
        "export_logs",
        "buyer_master_edit_history",
        "buyer_activity_edit_history",
        "buyer_assignment_history",
        "buyer_status_history",
        "buyer_potential_history",
        "buyer_primary_contact_history",
        "alert_history",
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{hist_tbl}_immutable
            BEFORE UPDATE OR DELETE ON {hist_tbl}
            FOR EACH ROW EXECUTE FUNCTION fn_prevent_append_only_mutation();
            """
        )


def downgrade() -> None:
    for hist_tbl in (
        "alert_history",
        "buyer_primary_contact_history",
        "buyer_potential_history",
        "buyer_status_history",
        "buyer_assignment_history",
        "buyer_activity_edit_history",
        "buyer_master_edit_history",
        "export_logs",
        "audit_logs",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{hist_tbl}_immutable ON {hist_tbl};")

    for no_del_tbl in (
        "buyer_next_actions",
        "buyer_activities",
        "buyer_contacts",
        "buyers",
        "buyer_master_change_requests",
        "buyer_master_code_aliases",
        "buyer_masters",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{no_del_tbl}_no_delete ON {no_del_tbl};")

    op.execute("DROP TRIGGER IF EXISTS trg_buyers_immutable_code ON buyers;")
    op.execute("DROP TRIGGER IF EXISTS trg_buyer_masters_immutable_code ON buyer_masters;")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_buyer_code_update();")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_master_buyer_code_update();")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_hard_delete();")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_append_only_mutation();")

    op.drop_table("alert_history")
    op.drop_table("alerts")
    op.drop_table("export_logs")
    op.drop_table("buyer_import_rows")
    op.drop_table("buyer_import_jobs")
    op.drop_table("buyer_dispute_evidences")
    op.drop_table("buyer_disputes")
    op.drop_table("buyer_duplicate_flags")
    op.drop_table("outlook_unmatched_emails")
    op.drop_table("outlook_sync_states")
    op.drop_table("buyer_next_actions")
    op.drop_table("buyer_activity_edit_history")
    op.drop_table("buyer_activities")
    op.drop_table("buyer_potential_history")
    op.drop_table("buyer_potential_proposals")
    op.drop_table("buyer_status_history")
    op.drop_table("buyer_status_requests")
    op.drop_table("buyer_assignment_history")
    op.drop_table("buyer_primary_contact_history")
    op.drop_table("buyer_contacts")
    op.drop_table("buyer_product_interests")
    op.drop_table("buyer_code_aliases")
    op.execute("DROP INDEX IF EXISTS ix_buyers_trgm_names")
    op.drop_table("buyers")
    op.drop_table("buyer_code_sequences")
    op.drop_table("buyer_master_edit_history")
    op.drop_table("buyer_master_change_requests")
    op.drop_table("buyer_master_code_aliases")
    op.execute("DROP INDEX IF EXISTS ix_buyer_masters_trgm_names")
    op.drop_table("buyer_masters")
    op.drop_table("buyer_master_code_sequences")
    op.drop_table("audit_logs")
    op.drop_table("role_export_policies")
    op.drop_table("system_settings")
    op.drop_table("buyer_types")
    op.drop_table("buyer_sources")
    op.drop_table("product_groups")
    op.drop_table("countries")
    op.drop_table("market_regions")
    op.drop_table("delegation_grants")
    op.drop_table("users")
    op.drop_table("departments")
    op.drop_table("sales_groups")
    op.execute("DROP SEQUENCE IF EXISTS seq_buyer_code")
    op.execute("DROP SEQUENCE IF EXISTS seq_buyer_master_code")
    op.execute("DROP FUNCTION IF EXISTS fn_normalize_search_text(text);")
