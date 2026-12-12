from .base import ChatContext


class FakeAIClient:
    """Deterministic, offline client. Its reply shows which context it received."""

    def reply(self, context: ChatContext) -> str:
        last = context.history[-1].content if context.history else ""
        return (
            f"[fake] task={context.task.title}; history={len(context.history)}; "
            f"about_me={'yes' if context.about_me else 'no'}; you said: {last}"
        )
