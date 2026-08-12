from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from lobster_orchestrator.bootstrap import get_runtime
from lobster_orchestrator.connectors.wechat_official import WeChatOfficialConnector
from lobster_orchestrator.core.logging import get_logger
from lobster_orchestrator.core.settings import get_wechat_official_settings


router = APIRouter(prefix="/webhooks/wechat")
logger = get_logger(__name__)


def _get_connector() -> WeChatOfficialConnector:
    return WeChatOfficialConnector(get_wechat_official_settings())


def _normalize_path(path: str) -> str:
    normalized = path.strip() or "/"
    if not normalized.startswith("/"):
        normalized = f"/{normalized}"
    return normalized.rstrip("/") or "/"


def _validate_path(request: Request) -> None:
    settings = get_wechat_official_settings()
    if not settings.enabled:
        raise HTTPException(status_code=503, detail="wechat official webhook disabled")
    if _normalize_path(request.url.path) != settings.normalized_callback_path:
        raise HTTPException(status_code=404, detail="wechat callback path not configured for this route")


@router.get("")
@router.get("/{tail:path}")
async def verify_wechat(request: Request, tail: str = "") -> PlainTextResponse:
    _validate_path(request)
    connector = _get_connector()
    logger.info("公众号校验请求 path=%s", request.url.path)
    params = request.query_params
    echo = connector.verify_request(
        signature=params.get("signature", ""),
        timestamp=params.get("timestamp", ""),
        nonce=params.get("nonce", ""),
        echostr=params.get("echostr", ""),
    )
    if echo is None:
        logger.warning("公众号签名校验失败 path=%s", request.url.path)
        raise HTTPException(status_code=403, detail="invalid wechat signature")
    logger.info("公众号签名校验通过 path=%s", request.url.path)
    return PlainTextResponse(echo)


@router.post("")
@router.post("/{tail:path}")
async def receive_wechat_message(request: Request, tail: str = "") -> PlainTextResponse:
    _validate_path(request)
    connector = _get_connector()
    logger.info("公众号收到消息 path=%s method=%s", request.url.path, request.method)

    params = request.query_params
    signature = params.get("signature", "")
    timestamp = params.get("timestamp", "")
    nonce = params.get("nonce", "")
    if not connector.verify_signature(signature=signature, timestamp=timestamp, nonce=nonce):
        logger.warning("公众号消息签名无效 client=%s", request.client.host if request.client else "")
        raise HTTPException(status_code=403, detail="invalid wechat signature")

    inbound = connector.parse_xml_message(await request.body())
    runtime = get_runtime()
    resolved_user_id = runtime.resolve_user_id(
        platform=connector.name,
        external_user_id=inbound.from_user,
    )
    logger.info("公众号消息解析完成 openid=%s user_id=%s 消息类型=%s 内容=%s", inbound.from_user, resolved_user_id, inbound.msg_type, inbound.content)

    if inbound.msg_type != "text":
        logger.info("公众号非文本消息已忽略 openid=%s", inbound.from_user)
        reply = connector.build_text_reply(
            to_user=inbound.from_user,
            from_user=inbound.to_user,
            content="当前仅支持文本消息，请发送一段文字指令。",
        )
        return PlainTextResponse(reply, media_type="application/xml")

    request_id = connector.is_confirmation_message(inbound.content)
    if request_id is not None:
        try:
            logger.info("公众号收到确认 request_id=%s user_id=%s", request_id, resolved_user_id)
            result = runtime.approve_and_execute(request_id=request_id, approved_by=resolved_user_id)
            reply_text = connector.render_confirmation_reply(request_id=request_id, approved=True)
            if result.execution_receipt is not None:
                reply_text = f"{reply_text}\n{connector.render_result(inbound, result)}"
        except KeyError:
            logger.warning("公众号审批单不存在 request_id=%s", request_id)
            reply_text = connector.render_confirmation_reply(request_id=request_id, approved=False)
        except PermissionError as exc:
            logger.warning("公众号确认执行被拒绝 request_id=%s error=%s", request_id, exc)
            reply_text = connector.build_error_reply(str(exc))
        reply = connector.build_text_reply(
            to_user=inbound.from_user,
            from_user=inbound.to_user,
            content=reply_text,
        )
        return PlainTextResponse(reply, media_type="application/xml")

    command = connector.build_user_command(inbound, user_id=resolved_user_id)
    try:
        logger.info("公众号指令进入总龙虾 user_id=%s 文本=%s", resolved_user_id, inbound.content)
        result = runtime.handle_command(command)
    except PermissionError as exc:
        logger.warning("公众号指令被权限拒绝 user_id=%s error=%s", resolved_user_id, exc)
        reply = connector.build_text_reply(
            to_user=inbound.from_user,
            from_user=inbound.to_user,
            content=connector.build_error_reply(str(exc)),
        )
        logger.info("公众号回复内容 user_id=%s reply=%s", resolved_user_id, str(exc))
        return PlainTextResponse(reply, media_type="application/xml")
    reply_text = connector.render_result(inbound, result)
    logger.info("公众号回复内容 user_id=%s reply=%s", resolved_user_id, reply_text)
    reply = connector.build_text_reply(
        to_user=inbound.from_user,
        from_user=inbound.to_user,
        content=reply_text,
    )
    return PlainTextResponse(reply, media_type="application/xml")
