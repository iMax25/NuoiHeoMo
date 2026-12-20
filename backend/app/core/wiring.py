"""Shared cross-module port wiring for both FastAPI web workers and Celery workers."""


def wire_cross_module_ports() -> None:
    """Wire live cross-module ports (01-buyer <-> 02-opportunity <-> 05-export-order core)."""
    from app.modules.buyer.ports import (
        set_opportunity_lifecycle_port,
        set_opportunity_read_port,
        set_order_history_read_port,
    )
    from app.modules.export_order.public_service import (
        LiveOrderHistoryReadPort,
        set_order_opportunity_link_reader,
    )
    from app.modules.export_order.service import set_order_profit_changed_hook
    from app.modules.opportunity.public_service import (
        LiveOpportunityLifecyclePort,
        LiveOpportunityReadPort,
        OpportunityPublicService,
        on_export_order_profit_changed,
    )

    set_opportunity_read_port(LiveOpportunityReadPort())
    set_opportunity_lifecycle_port(LiveOpportunityLifecyclePort())
    set_order_history_read_port(LiveOrderHistoryReadPort())
    set_order_profit_changed_hook(on_export_order_profit_changed)
    set_order_opportunity_link_reader(OpportunityPublicService.get_primary_opportunity_ids_for_orders)
