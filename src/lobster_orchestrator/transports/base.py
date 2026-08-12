from lobster_orchestrator.core.models import ApprovalRequest, ExecutionReceipt


class BaseTransport:
    name: str = "base"

    def send_approval_request(self, request: ApprovalRequest) -> None:
        raise NotImplementedError

    def send_execution_receipt(self, receipt: ExecutionReceipt) -> None:
        raise NotImplementedError
