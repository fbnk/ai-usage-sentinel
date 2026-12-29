"""Project validated collector state onto a minimal display payload."""
from ..storage import validate_state


def project(state):
    if state is None:
        state = {"schema_version": 1, "failures": 0}
    validate_state(state)
    snapshot = state.get("snapshot") or {}
    limits = snapshot.get("limits", {})
    def window(name):
        source = limits.get(name) or {}
        return {key: source.get(key) for key in
                ("remaining_percent", "duration_minutes", "resets_at")}
    credits = limits.get("credits", {})
    return {
        "schema_version": 1,
        "primary": window("primary"),
        "secondary": window("secondary"),
        "credits": {key: credits.get(key) for key in
                    ("balance", "has_credits", "unlimited")},
        "reset_credits": snapshot.get("reset_credits", {}).get("available_count"),
        "ordinary_usage_allowed": snapshot.get("ordinary_usage_allowed"),
        "status": state.get("status"),
        "last_success": state.get("last_success"),
        "failures": state["failures"],
    }
