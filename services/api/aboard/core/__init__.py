"""Agent core: planning loop, memory, tools, approvals."""


class ApprovalRequired(Exception):
    """Raised when an action needs owner approval before it can run."""


def require_approval(action: str, pre_approved: bool = False) -> None:
    """Gate external actions (send, spend, delete) behind approval."""
    if not pre_approved:
        raise ApprovalRequired(f"Approval required before: {action}")
