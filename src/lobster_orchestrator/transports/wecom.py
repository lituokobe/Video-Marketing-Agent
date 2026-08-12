from lobster_orchestrator.core.models import ApprovalRequest, ExecutionReceipt
from lobster_orchestrator.transports.base import BaseTransport


class WeComTransport(BaseTransport):
    name = "wecom"

    def send_approval_request(self, request: ApprovalRequest) -> None:
        print(f"[wecom] approval request sent: {request.request_id}")

    def send_execution_receipt(self, receipt: ExecutionReceipt) -> None:
        print(f"[wecom] execution receipt sent: {receipt.request_id}")
