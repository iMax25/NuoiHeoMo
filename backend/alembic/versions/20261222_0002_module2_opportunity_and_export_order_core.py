"""Module 2 (02-opportunity) + Minimal 05-export-order Core + Shared Catalogs/FX/Attachments

Revision ID: 20261222_0002
Revises: 20261222_0001
Create Date: 2026-12-22 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261222_0002"
down_revision: str | None = "20261222_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Sequences
    # ------------------------------------------------------------------
    op.execute("CREATE SEQUENCE IF NOT EXISTS seq_opportunity_code START 1 INCREMENT 1 NO CYCLE")
    op.execute("CREATE SEQUENCE IF NOT EXISTS seq_export_order_code START 1 INCREMENT 1 NO CYCLE")

    # ------------------------------------------------------------------
    # Shared Extensions (M2-0)
    # ------------------------------------------------------------------
    op.add_column(
        "role_export_policies",
        sa.Column(
            "can_export_opportunity_excel",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute(
        """
        UPDATE role_export_policies
        SET can_export_opportunity_excel = true
        WHERE role IN ('director', 'group_manager', 'dept_manager')
        """
    )

    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("default_unit", sa.String(length=32), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["product_group_id"], ["product_groups.id"], name="fk_products_product_group_id_product_groups"),
        sa.PrimaryKeyConstraint("id", name="pk_products"),
        sa.UniqueConstraint("code", name="uq_products_code"),
    )
    op.create_index("ix_products_product_group_id", "products", ["product_group_id"])

    op.create_table(
        "export_cost_categories",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("code", name="pk_export_cost_categories"),
    )

    op.create_table(
        "exchange_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_currency", sa.String(length=3), nullable=False),
        sa.Column("to_currency", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("rate", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("source_note", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("rate > 0", name="ck_exchange_rates_positive_rate"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name="fk_exchange_rates_created_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_exchange_rates"),
    )
    op.create_index(
        "uq_exchange_rates_pair_date",
        "exchange_rates",
        ["from_currency", "to_currency", "effective_date"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )
    op.create_index(
        "ix_exchange_rates_pair_effective",
        "exchange_rates",
        ["from_currency", "to_currency", "effective_date"],
    )

    op.create_table(
        "company_bank_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_code", sa.String(length=32), nullable=False),
        sa.Column("bank_name", sa.String(length=200), nullable=False),
        sa.Column("account_number", sa.String(length=64), nullable=False),
        sa.Column("account_holder", sa.String(length=200), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_company_bank_accounts"),
        sa.UniqueConstraint("account_code", name="uq_company_bank_accounts_account_code"),
    )

    op.create_table(
        "attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("module_name", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_attachments_positive_file_size"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_attachments_department_id_departments"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], name="fk_attachments_uploaded_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_attachments"),
        sa.UniqueConstraint("storage_key", name="uq_attachments_storage_key"),
    )
    op.create_index("ix_attachments_entity", "attachments", ["module_name", "entity_type", "entity_id"])
    op.create_index("ix_attachments_dept", "attachments", ["department_id", "uploaded_at"])

    op.create_table(
        "department_alert_thresholds",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("setting_key", sa.String(length=128), nullable=False),
        sa.Column("value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_department_alert_thresholds_department_id_departments"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name="fk_department_alert_thresholds_updated_by_user_id_users"),
        sa.PrimaryKeyConstraint("id", name="pk_department_alert_thresholds"),
        sa.UniqueConstraint("department_id", "setting_key", name="uq_department_alert_thresholds_dept_key"),
    )
    op.create_index("ix_dept_alert_thresholds_dept", "department_alert_thresholds", ["department_id"])

    # ------------------------------------------------------------------
    # Module 01 Buyer Activity Extensions (Decision B5)
    # ------------------------------------------------------------------
    op.add_column("buyer_activities", sa.Column("result", sa.Text(), nullable=True))
    op.add_column("buyer_activities", sa.Column("email_body_text", sa.Text(), nullable=True))
    op.add_column(
        "buyer_activities",
        sa.Column("adjustment_requested", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("buyer_activities", sa.Column("adjustment_request_note", sa.Text(), nullable=True))
    op.add_column(
        "buyer_activities",
        sa.Column("adjustment_requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "buyer_activities",
        sa.Column("adjustment_requested_at", sa.DateTime(timezone=True), nullable=True),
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

    # ------------------------------------------------------------------
    # Minimal 05-export-order Core Tables (Decision B2)
    # ------------------------------------------------------------------
    op.create_table(
        "export_order_code_sequences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("id", name="pk_export_order_code_sequences"),
    )

    op.create_table(
        "export_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_code", sa.String(length=32), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_direct_buyer_order", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("confirmation_date", sa.Date(), nullable=False),
        sa.Column("primary_product_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("market_region_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_status", sa.String(length=32), nullable=False, server_default=sa.text("'confirmed'")),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("exchange_rate_to_usd", sa.Numeric(18, 6), nullable=False, server_default=sa.text("1.000000")),
        sa.Column("rate_effective_date", sa.Date(), nullable=False),
        sa.Column("actual_export_revenue", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_purchasing_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_export_cost", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_order_profit", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_export_revenue_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_purchasing_cost_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_export_cost_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("actual_order_profit_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("profit_confirmation_status", sa.String(length=32), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("profit_proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("profit_proposed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("profit_confirmed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("profit_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("profit_confirmation_note", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("exchange_rate_to_usd > 0", name="ck_export_orders_positive_fx_rate"),
        sa.CheckConstraint("actual_export_revenue >= 0", name="ck_export_orders_non_negative_revenue"),
        sa.CheckConstraint("actual_purchasing_cost >= 0", name="ck_export_orders_non_negative_purchasing"),
        sa.CheckConstraint("actual_export_cost >= 0", name="ck_export_orders_non_negative_export_cost"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_export_orders_department_id_departments"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], name="fk_export_orders_owner_user_id_users"),
        sa.ForeignKeyConstraint(["primary_product_group_id"], ["product_groups.id"], name="fk_export_orders_primary_product_group_id_product_groups"),
        sa.ForeignKeyConstraint(["market_region_id"], ["market_regions.id"], name="fk_export_orders_market_region_id_market_regions"),
        sa.PrimaryKeyConstraint("id", name="pk_export_orders"),
        sa.UniqueConstraint("order_code", name="uq_export_orders_order_code"),
    )
    op.create_index("ix_export_orders_dept_date", "export_orders", ["department_id", "confirmation_date"])
    op.create_index("ix_export_orders_buyer", "export_orders", ["department_id", "buyer_id"])
    op.create_index("ix_export_orders_owner", "export_orders", ["department_id", "owner_user_id"])

    op.create_table(
        "export_order_profit_adjustments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("before_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("proposed_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["order_id"], ["export_orders.id"], name="fk_export_order_profit_adjustments_order_id_export_orders"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_export_order_profit_adjustments_department_id_departments"),
        sa.PrimaryKeyConstraint("id", name="pk_export_order_profit_adjustments"),
    )
    op.create_index("ix_export_order_profit_adj_order", "export_order_profit_adjustments", ["order_id", "proposed_at"])
    op.create_index("ix_export_order_profit_adj_dept_status", "export_order_profit_adjustments", ["department_id", "decision_status"])

    op.create_table(
        "export_order_post_won_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("impact_details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["order_id"], ["export_orders.id"], name="fk_export_order_post_won_events_order_id_export_orders"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_export_order_post_won_events_department_id_departments"),
        sa.PrimaryKeyConstraint("id", name="pk_export_order_post_won_events"),
    )
    op.create_index("ix_export_order_post_won_order", "export_order_post_won_events", ["order_id", "event_date"])

    # ------------------------------------------------------------------
    # Module 02 Opportunity Tables
    # ------------------------------------------------------------------
    op.create_table(
        "opportunity_code_sequences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_code_sequences"),
    )

    op.create_table(
        "opportunities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_code", sa.String(length=32), nullable=False),
        sa.Column("opportunity_name", sa.String(length=255), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("buyer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("primary_contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assignment_status", sa.String(length=32), nullable=False, server_default=sa.text("'assigned'")),
        sa.Column("pipeline_stage", sa.String(length=48), nullable=False, server_default=sa.text("'identified_need'")),
        sa.Column("stage_entered_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("is_on_hold", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("on_hold_reason", sa.Text(), nullable=True),
        sa.Column("on_hold_review_date", sa.Date(), nullable=True),
        sa.Column("on_hold_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("won_type", sa.String(length=32), nullable=True),
        sa.Column("won_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lost_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lost_reason", sa.Text(), nullable=True),
        sa.Column("is_post_dispute_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("priority", sa.String(length=8), nullable=True),
        sa.Column("data_completeness", sa.String(length=32), nullable=False, server_default=sa.text("'incomplete'")),
        sa.Column("buying_requirement", sa.Text(), nullable=True),
        sa.Column("expected_purchase_time", sa.String(length=120), nullable=True),
        sa.Column("expected_purchase_date", sa.Date(), nullable=True),
        sa.Column("destination_country_code", sa.String(length=2), nullable=True),
        sa.Column("destination_port", sa.String(length=150), nullable=True),
        sa.Column("incoterms", sa.String(length=32), nullable=True),
        sa.Column("expected_delivery_time", sa.String(length=120), nullable=True),
        sa.Column("final_destination", sa.String(length=255), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("payment_terms", sa.String(length=64), nullable=True),
        sa.Column("payment_details", sa.Text(), nullable=True),
        sa.Column("custom_exchange_rate", sa.Numeric(18, 6), nullable=True),
        sa.Column("custom_exchange_rate_currency", sa.String(length=3), nullable=True),
        sa.Column("custom_exchange_rate_approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("custom_exchange_rate_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_profit_version_no", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("estimated_revenue_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_purchasing_cost_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_export_cost_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("allocated_export_cost_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("estimated_profit_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("is_profit_calculable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("profit_confirmed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("profit_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_substantive_activity_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_action_due_date", sa.Date(), nullable=True),
        sa.Column("no_next_action_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_opportunities_department_id_departments"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], name="fk_opportunities_owner_user_id_users"),
        sa.ForeignKeyConstraint(["destination_country_code"], ["countries.code"], name="fk_opportunities_destination_country_code_countries"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunities"),
        sa.UniqueConstraint("opportunity_code", name="uq_opportunities_opportunity_code"),
    )
    op.create_index("ix_opportunities_dept_stage", "opportunities", ["department_id", "pipeline_stage", "is_on_hold"])
    op.create_index("ix_opportunities_dept_owner", "opportunities", ["department_id", "owner_user_id"])
    op.create_index("ix_opportunities_buyer", "opportunities", ["department_id", "buyer_id"])
    op.create_index("ix_opportunities_stage_entered", "opportunities", ["pipeline_stage", "stage_entered_at"])

    op.create_table(
        "opportunity_line_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("product_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("product_specification", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("packaging", sa.String(length=255), nullable=True),
        sa.Column("pricing_mode", sa.String(length=16), nullable=False, server_default=sa.text("'unit_based'")),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("target_unit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("target_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("unit_selling_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("unit_purchasing_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_selling_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_purchasing_amount", sa.Numeric(18, 4), nullable=True),
        sa.Column("exchange_rate_to_usd", sa.Numeric(18, 6), nullable=False, server_default=sa.text("1.000000")),
        sa.Column("rate_effective_date", sa.Date(), nullable=True),
        sa.Column("estimated_selling_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_purchasing_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("allocated_export_cost_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("estimated_profit_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("is_calculable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("required_delivery_time", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("removal_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("exchange_rate_to_usd > 0", name="ck_opportunity_line_items_positive_line_fx"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opportunity_line_items_opportunity_id_opportunities"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_opportunity_line_items_department_id_departments"),
        sa.ForeignKeyConstraint(["product_group_id"], ["product_groups.id"], name="fk_opportunity_line_items_product_group_id_product_groups"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_opportunity_line_items_product_id_products"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_line_items"),
    )
    op.create_index("ix_opp_line_items_opp", "opportunity_line_items", ["opportunity_id", "is_active"])
    op.create_index("ix_opp_line_items_product_group", "opportunity_line_items", ["product_group_id"])

    op.create_table(
        "opportunity_line_item_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("before_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_line_hist_opp"),
        sa.ForeignKeyConstraint(["line_item_id"], ["opportunity_line_items.id"], name="fk_opp_line_hist_item"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_line_item_history"),
    )
    op.create_index("ix_opp_line_item_hist_opp", "opportunity_line_item_history", ["opportunity_id", "acted_at"])

    op.create_table(
        "opportunity_competitors",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("competitor_name", sa.String(length=200), nullable=False),
        sa.Column("competitor_country_code", sa.String(length=2), nullable=True),
        sa.Column("competitor_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("competitor_currency_code", sa.String(length=3), nullable=True),
        sa.Column("competitor_price_unit", sa.String(length=32), nullable=True),
        sa.Column("competitor_advantages", sa.Text(), nullable=True),
        sa.Column("reason_buyer_chooses", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_comp_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_competitors"),
    )
    op.create_index("ix_opp_competitors_opp", "opportunity_competitors", ["opportunity_id", "is_active"])

    op.create_table(
        "opportunity_assignment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("new_owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("previous_assignment_status", sa.String(length=32), nullable=True),
        sa.Column("new_assignment_status", sa.String(length=32), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_assign_hist_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_assignment_history"),
    )
    op.create_index("ix_opp_assign_hist_opp", "opportunity_assignment_history", ["opportunity_id", "acted_at"])

    op.create_table(
        "opportunity_priority_proposals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_priority", sa.String(length=8), nullable=False),
        sa.Column("proposal_reason", sa.Text(), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("approved_priority", sa.String(length=8), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_prio_prop_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_priority_proposals"),
    )
    op.create_index("ix_opp_priority_prop_dept_status", "opportunity_priority_proposals", ["department_id", "decision_status"])
    op.create_index("ix_opp_priority_prop_opp", "opportunity_priority_proposals", ["opportunity_id", "proposed_at"])

    op.create_table(
        "opportunity_priority_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_priority", sa.String(length=8), nullable=True),
        sa.Column("to_priority", sa.String(length=8), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_prio_hist_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_priority_history"),
    )
    op.create_index("ix_opp_priority_hist_opp", "opportunity_priority_history", ["opportunity_id", "acted_at"])

    op.create_table(
        "opportunity_stage_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_kind", sa.String(length=32), nullable=False),
        sa.Column("from_stage", sa.String(length=48), nullable=False),
        sa.Column("target_stage", sa.String(length=48), nullable=True),
        sa.Column("proposal_reason", sa.Text(), nullable=False),
        sa.Column("deposit_amount_due", sa.Numeric(18, 4), nullable=True),
        sa.Column("actual_deposit_received", sa.Numeric(18, 4), nullable=True),
        sa.Column("outstanding_deposit", sa.Numeric(18, 4), nullable=True),
        sa.Column("deposit_currency_code", sa.String(length=3), nullable=True),
        sa.Column("deposit_received_date", sa.Date(), nullable=True),
        sa.Column("receiving_company_account_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("accounting_verification_note", sa.Text(), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column("override_conditions", sa.Text(), nullable=True),
        sa.Column("on_hold_review_date", sa.Date(), nullable=True),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_stage_req_opp"),
        sa.ForeignKeyConstraint(["receiving_company_account_id"], ["company_bank_accounts.id"], name="fk_opp_stage_req_bank"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_stage_requests"),
    )
    op.create_index("ix_opp_stage_req_dept_status", "opportunity_stage_requests", ["department_id", "decision_status"])
    op.create_index("ix_opp_stage_req_opp", "opportunity_stage_requests", ["opportunity_id", "proposed_at"])

    op.create_table(
        "opportunity_stage_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_stage", sa.String(length=48), nullable=True),
        sa.Column("to_stage", sa.String(length=48), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("won_type", sa.String(length=32), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_stage_hist_opp"),
        sa.ForeignKeyConstraint(["request_id"], ["opportunity_stage_requests.id"], name="fk_opp_stage_hist_req"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_stage_history"),
    )
    op.create_index("ix_opp_stage_hist_opp", "opportunity_stage_history", ["opportunity_id", "acted_at"])

    op.create_table(
        "opportunity_export_cost_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cost_category_code", sa.String(length=64), nullable=False),
        sa.Column("cost_name", sa.String(length=200), nullable=False),
        sa.Column("original_currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("original_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("exchange_rate_to_usd", sa.Numeric(18, 6), nullable=False),
        sa.Column("rate_effective_date", sa.Date(), nullable=False),
        sa.Column("amount_usd", sa.Numeric(18, 4), nullable=False),
        sa.Column("service_provider", sa.String(length=200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.CheckConstraint("original_amount >= 0", name="ck_opp_export_costs_non_negative"),
        sa.CheckConstraint("exchange_rate_to_usd > 0", name="ck_opp_export_costs_positive_fx"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_exp_cost_opp"),
        sa.ForeignKeyConstraint(["cost_category_code"], ["export_cost_categories.code"], name="fk_opp_exp_cost_cat"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_export_cost_items"),
    )
    op.create_index("ix_opp_export_costs_opp", "opportunity_export_cost_items", ["opportunity_id", "is_active"])

    op.create_table(
        "opportunity_export_cost_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allocated_amount_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("allocation_note", sa.Text(), nullable=True),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("allocated_amount_usd >= 0", name="ck_opp_cost_alloc_non_negative"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_cost_alloc_opp"),
        sa.ForeignKeyConstraint(["line_item_id"], ["opportunity_line_items.id"], name="fk_opp_cost_alloc_line"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_export_cost_allocations"),
        sa.UniqueConstraint("opportunity_id", "line_item_id", name="uq_opp_cost_alloc_line"),
    )

    op.create_table(
        "opportunity_export_cost_allocation_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("before_allocations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after_allocations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_cost_alloc_hist_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_export_cost_allocation_history"),
    )
    op.create_index("ix_opp_cost_alloc_hist_opp", "opportunity_export_cost_allocation_history", ["opportunity_id", "acted_at"])

    op.create_table(
        "opportunity_fx_rate_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_currency", sa.String(length=3), nullable=False),
        sa.Column("to_currency", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("system_rate_snapshot", sa.Numeric(18, 6), nullable=False),
        sa.Column("proposed_rate", sa.Numeric(18, 6), nullable=False),
        sa.Column("deviation_pct", sa.Numeric(18, 6), nullable=False),
        sa.Column("required_approver_role", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("proposed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("decision_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.CheckConstraint("proposed_rate > 0", name="ck_opp_fx_req_positive_rate"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_fx_req_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_fx_rate_requests"),
    )
    op.create_index("ix_opp_fx_req_dept_status", "opportunity_fx_rate_requests", ["department_id", "decision_status"])
    op.create_index("ix_opp_fx_req_opp", "opportunity_fx_rate_requests", ["opportunity_id", "proposed_at"])

    op.create_table(
        "opportunity_profit_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("estimated_revenue_usd", sa.Numeric(18, 4), nullable=False),
        sa.Column("estimated_purchasing_cost_usd", sa.Numeric(18, 4), nullable=False),
        sa.Column("estimated_export_cost_usd", sa.Numeric(18, 4), nullable=False),
        sa.Column("estimated_profit_usd", sa.Numeric(18, 4), nullable=False),
        sa.Column("unallocated_export_cost_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("line_items_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("export_costs_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("exchange_rates_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("adjustment_reason", sa.Text(), nullable=False),
        sa.Column("confirmation_status", sa.String(length=32), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("confirmed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmation_note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_prof_ver_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_profit_versions"),
        sa.UniqueConstraint("opportunity_id", "version_no", name="uq_opp_profit_versions_no"),
    )
    op.create_index("ix_opp_profit_versions_opp", "opportunity_profit_versions", ["opportunity_id", "version_no"])

    op.create_table(
        "opportunity_quotations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("quotation_code", sa.String(length=48), nullable=False),
        sa.Column("quotation_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("exchange_rate_to_usd", sa.Numeric(18, 6), nullable=False, server_default=sa.text("1.000000")),
        sa.Column("incoterms", sa.String(length=32), nullable=True),
        sa.Column("payment_terms", sa.String(length=64), nullable=True),
        sa.Column("payment_details", sa.Text(), nullable=True),
        sa.Column("delivery_time", sa.String(length=120), nullable=True),
        sa.Column("validity_date", sa.Date(), nullable=True),
        sa.Column("commercial_terms_note", sa.Text(), nullable=True),
        sa.Column("total_selling_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("total_selling_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("linked_profit_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("estimated_profit_usd", sa.Numeric(18, 4), nullable=True),
        sa.Column("estimated_margin_pct", sa.Numeric(18, 6), nullable=True),
        sa.Column("file_attachment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approval_status", sa.String(length=32), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("requires_executive_approval", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("escalation_trigger_reason", sa.Text(), nullable=True),
        sa.Column("prepared_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sent_channel", sa.String(length=32), nullable=True),
        sa.Column("supersedes_quotation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_quot_opp"),
        sa.ForeignKeyConstraint(["linked_profit_version_id"], ["opportunity_profit_versions.id"], name="fk_opp_quot_pv"),
        sa.ForeignKeyConstraint(["file_attachment_id"], ["attachments.id"], name="fk_opp_quot_att"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_quotations"),
        sa.UniqueConstraint("quotation_code", name="uq_opportunity_quotations_quotation_code"),
        sa.UniqueConstraint("opportunity_id", "version_no", name="uq_opp_quotations_version"),
    )
    op.create_index("ix_opp_quotations_dept_status", "opportunity_quotations", ["department_id", "approval_status"])

    op.create_table(
        "opportunity_quotation_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quotation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("line_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("product_group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("product_specification", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("packaging", sa.String(length=255), nullable=True),
        sa.Column("unit_selling_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("total_selling_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["quotation_id"], ["opportunity_quotations.id"], name="fk_opp_quot_items_quot"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_quotation_items"),
    )
    op.create_index("ix_opp_quotation_items_quot", "opportunity_quotation_items", ["quotation_id"])

    op.create_table(
        "opportunity_quotation_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quotation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("step_role", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["quotation_id"], ["opportunity_quotations.id"], name="fk_opp_quot_appr_quot"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_quotation_approvals"),
    )
    op.create_index("ix_opp_quot_approvals_quot", "opportunity_quotation_approvals", ["quotation_id", "acted_at"])

    op.create_table(
        "opportunity_negotiation_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("topic", sa.String(length=48), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("previous_terms", sa.Text(), nullable=True),
        sa.Column("agreed_or_proposed_terms", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("edit_history", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_neg_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_negotiation_notes"),
    )
    op.create_index("ix_opp_neg_notes_opp", "opportunity_negotiation_notes", ["opportunity_id", "occurred_at"])

    op.create_table(
        "opportunity_activity_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("activity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_act_link_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_activity_links"),
        sa.UniqueConstraint("opportunity_id", "activity_id", name="uq_opp_activity_link"),
    )
    op.create_index("ix_opp_activity_links_act", "opportunity_activity_links", ["activity_id"])

    op.create_table(
        "opportunity_next_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_activity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_description", sa.Text(), nullable=False),
        sa.Column("responsible_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("priority", sa.String(length=8), nullable=False, server_default=sa.text("'B'")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'not_started'")),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reschedule_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("previous_due_date", sa.Date(), nullable=True),
        sa.Column("last_reschedule_reason", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_na_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_next_actions"),
    )
    op.create_index("ix_opp_next_actions_opp_status", "opportunity_next_actions", ["opportunity_id", "status", "due_date"])
    op.create_index("ix_opp_next_actions_resp_status", "opportunity_next_actions", ["responsible_user_id", "status", "due_date"])

    op.create_table(
        "opportunity_order_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("link_code", sa.String(length=40), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allocated_profit_usd", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0.0000")),
        sa.Column("allocation_note", sa.Text(), nullable=True),
        sa.Column("allocation_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_ord_link_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_order_links"),
        sa.UniqueConstraint("link_code", name="uq_opportunity_order_links_link_code"),
    )
    op.create_index(
        "uq_opp_order_active_link",
        "opportunity_order_links",
        ["opportunity_id", "order_id"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )
    op.create_index("ix_opp_order_links_order", "opportunity_order_links", ["order_id", "is_active"])
    op.create_index("ix_opp_order_links_dept", "opportunity_order_links", ["department_id", "is_active"])

    op.create_table(
        "opportunity_order_link_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=48), nullable=False),
        sa.Column("before_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_order_link_history"),
    )
    op.create_index("ix_opp_order_link_hist_order", "opportunity_order_link_history", ["order_id", "acted_at"])

    op.create_table(
        "opportunity_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("dedup_key", sa.String(length=200), nullable=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("opportunity_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], name="fk_opp_alerts_opp"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_alerts"),
    )
    op.create_index("ix_opp_alerts_assignee_status", "opportunity_alerts", ["assigned_to_user_id", "status"])
    op.create_index("ix_opp_alerts_dept_status", "opportunity_alerts", ["department_id", "status"])
    op.create_index("ix_opp_alerts_dedup", "opportunity_alerts", ["dedup_key"])

    op.create_table(
        "opportunity_alert_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=True),
        sa.Column("from_level", sa.String(length=32), nullable=True),
        sa.Column("to_level", sa.String(length=32), nullable=True),
        sa.Column("assigned_to_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("acted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["alert_id"], ["opportunity_alerts.id"], name="fk_opp_alert_hist_alert"),
        sa.PrimaryKeyConstraint("id", name="pk_opportunity_alert_history"),
    )
    op.create_index("ix_opp_alert_hist_alert", "opportunity_alert_history", ["alert_id", "acted_at"])

    # ------------------------------------------------------------------
    # PostgreSQL No-Hard-Delete & Immutability Triggers (Section IX & db-conventions.md)
    # ------------------------------------------------------------------
    for tbl in (
        "opportunities",
        "opportunity_line_items",
        "opportunity_quotations",
        "opportunity_profit_versions",
        "export_orders",
        "opportunity_order_links",
        "buyer_activities",
        "attachments",
    ):
        op.execute(
            f"""
            CREATE TRIGGER trg_{tbl}_no_delete
            BEFORE DELETE ON {tbl}
            FOR EACH ROW EXECUTE FUNCTION fn_prevent_hard_delete();
            """
        )

    for hist_tbl in (
        "buyer_activity_edit_history",
        "opportunity_line_item_history",
        "opportunity_stage_history",
        "opportunity_quotation_approvals",
        "export_order_post_won_events",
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
        "export_order_post_won_events",
        "opportunity_quotation_approvals",
        "opportunity_stage_history",
        "opportunity_line_item_history",
        "buyer_activity_edit_history",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{hist_tbl}_immutable ON {hist_tbl};")

    for tbl in (
        "attachments",
        "buyer_activities",
        "opportunity_order_links",
        "export_orders",
        "opportunity_profit_versions",
        "opportunity_quotations",
        "opportunity_line_items",
        "opportunities",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{tbl}_no_delete ON {tbl};")

    op.drop_table("opportunity_alert_history")
    op.drop_table("opportunity_alerts")
    op.drop_table("opportunity_order_link_history")
    op.drop_table("opportunity_order_links")
    op.drop_table("opportunity_next_actions")
    op.drop_table("opportunity_activity_links")
    op.drop_table("opportunity_negotiation_notes")
    op.drop_table("opportunity_quotation_approvals")
    op.drop_table("opportunity_quotation_items")
    op.drop_table("opportunity_quotations")
    op.drop_table("opportunity_profit_versions")
    op.drop_table("opportunity_fx_rate_requests")
    op.drop_table("opportunity_export_cost_allocation_history")
    op.drop_table("opportunity_export_cost_allocations")
    op.drop_table("opportunity_export_cost_items")
    op.drop_table("opportunity_stage_history")
    op.drop_table("opportunity_stage_requests")
    op.drop_table("opportunity_priority_history")
    op.drop_table("opportunity_priority_proposals")
    op.drop_table("opportunity_assignment_history")
    op.drop_table("opportunity_competitors")
    op.drop_table("opportunity_line_item_history")
    op.drop_table("opportunity_line_items")
    op.drop_table("opportunities")
    op.drop_table("opportunity_code_sequences")
    op.drop_table("export_order_post_won_events")
    op.drop_table("export_order_profit_adjustments")
    op.drop_table("export_orders")
    op.drop_table("export_order_code_sequences")
    op.drop_table("buyer_activity_edit_history")
    op.drop_column("buyer_activities", "adjustment_requested_at")
    op.drop_column("buyer_activities", "adjustment_requested_by_user_id")
    op.drop_column("buyer_activities", "adjustment_request_note")
    op.drop_column("buyer_activities", "adjustment_requested")
    op.drop_column("buyer_activities", "email_body_text")
    op.drop_column("buyer_activities", "result")
    op.drop_table("department_alert_thresholds")
    op.drop_table("attachments")
    op.drop_table("company_bank_accounts")
    op.drop_table("exchange_rates")
    op.drop_table("export_cost_categories")
    op.drop_table("products")
    op.drop_column("role_export_policies", "can_export_opportunity_excel")
    op.execute("DROP SEQUENCE IF EXISTS seq_export_order_code")
    op.execute("DROP SEQUENCE IF EXISTS seq_opportunity_code")
