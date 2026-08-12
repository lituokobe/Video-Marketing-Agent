from lobster_orchestrator.core.models import ApprovalRequest, ExecutionReceipt
from lobster_orchestrator.transports.base import BaseTransport


class FeishuTransport(BaseTransport):
    name = "feishu"

    def send_approval_request(self, request: ApprovalRequest) -> None:
        print(f"[feishu] approval request sent: {request.request_id}")

    def send_execution_receipt(self, receipt: ExecutionReceipt) -> None:
        print(f"[feishu] execution receipt sent: {receipt.request_id}")
