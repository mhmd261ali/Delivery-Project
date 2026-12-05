from app.core.errors import AppError

FAILURE_REASONS = {
    "customer_unavailable",
    "customer_refused",
    "incorrect_address",
    "vehicle_issue",
    "other",
}

ADMIN_ALLOWED = {
    "pending": {"assigned", "cancelled"},
    "assigned": {"picked_up", "failed", "cancelled"},
    "picked_up": {"on_the_way", "failed", "cancelled"},
    "on_the_way": {"delivered", "failed", "cancelled"},
}

AGENT_ALLOWED = {
    "assigned": {"picked_up", "failed"},
    "picked_up": {"on_the_way", "failed"},
    "on_the_way": {"delivered", "failed"},
}

TERMINAL = {"delivered", "failed", "cancelled"}


def allowed_targets(role: str, current: str) -> set[str]:
    table = AGENT_ALLOWED if role == "agent" else ADMIN_ALLOWED
    return set(table.get(current, set()))


def assert_transition(role: str, current: str, target: str) -> None:
    if target not in allowed_targets(role, current):
        raise AppError(
            "ORDER_INVALID_TRANSITION",
            f"Cannot move an order from {current} to {target}",
            409,
            {"from": current, "to": target},
        )
    if target == "failed":
        return
