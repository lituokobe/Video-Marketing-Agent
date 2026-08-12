from lobster_orchestrator.bootstrap import build_runtime
from lobster_orchestrator.core.models import UserCommand


def _prepare_runtime_env(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOBSTER_MEMORY_DB_PATH", str(tmp_path / "memory.sqlite3"))
    monkeypatch.setenv("LOBSTER_IDENTITY_DB_PATH", str(tmp_path / "identity.sqlite3"))


def test_command_generates_approval_request(tmp_path, monkeypatch) -> None:
    _prepare_runtime_env(monkeypatch, tmp_path)
    runtime = build_runtime()
    result = runtime.handle_command(
        UserCommand(
            text="分析最近三天投放并准备执行优化",
            requested_by="tester",
            channels=["douyin"],
            require_approval=True,
        )
    )

    assert result.approval_request is not None
    assert result.approval_request.status.value == "pending"
    assert result.plan.channel_plans[0].channel == "douyin"
    assert result.plan.channel_plans[0].insights[0].prompt_id != ""
    assert result.plan.channel_plans[0].insights[0].llm_provider != ""


def test_topology_contains_global_and_channel_lobsters(tmp_path, monkeypatch) -> None:
    _prepare_runtime_env(monkeypatch, tmp_path)
    runtime = build_runtime()
    topology = runtime.describe_topology()

    assert topology["global_chief_lobster"] == "global_chief_lobster"
    assert topology["channels"]["kuaishou"]["chief"] == "kuaishou_chief_lobster"
    assert "douyin_click_analyst_lobster" in topology["channels"]["douyin"]["analysts"]
