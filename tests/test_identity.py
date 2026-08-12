from lobster_orchestrator.bootstrap import build_runtime
from lobster_orchestrator.core.identity import IdentityStore
from lobster_orchestrator.core.models import UserCommand


def test_openid_is_mapped_to_internal_user_id(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOBSTER_IDENTITY_DB_PATH", str(tmp_path / "identity.sqlite3"))
    store = IdentityStore()

    user_id = store.resolve_user_id(platform="wechat_official", external_user_id="openid-123")

    assert user_id != "openid-123"
    assert store.resolve_user_id(platform="wechat_official", external_user_id="openid-123") == user_id
    link = store.get_identity_link(platform="wechat_official", external_user_id="openid-123")
    assert link.user_id == user_id


def test_runtime_blocks_unauthorized_platforms(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOBSTER_IDENTITY_DB_PATH", str(tmp_path / "identity.sqlite3"))
    monkeypatch.setenv("LOBSTER_MEMORY_DB_PATH", str(tmp_path / "memory.sqlite3"))
    runtime = build_runtime()

    runtime.set_user_access(
        user_id="tester-001",
        platform_scopes=["douyin"],
        action_scopes=["report:read"],
        can_execute=False,
    )

    command = UserCommand(
        text="查看微信数据",
        user_id="tester-001",
        requested_by="tester-001",
        channels=["wechat_video"],
        require_approval=True,
    )

    try:
        runtime.handle_command(command)
    except PermissionError as exc:
        assert "no permission" in str(exc)
    else:
        raise AssertionError("expected PermissionError for unauthorized platform")
