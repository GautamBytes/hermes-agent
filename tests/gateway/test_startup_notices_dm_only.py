"""Regression tests for keeping operator startup notices out of shared/group chats (#173348)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent.status_output import deliver_kept_startup_notices
from gateway.config import Platform
from gateway.run_status_filter import is_dm_chat_type, status_chat_type
from gateway.run_turn_runner import TurnRunner
from hermes_cli.left_core_migration import claim_kept_notices, keep_startup_notice


def _make_turn_holder(source, *, delivered: list[tuple[object, str]]):
    def _deliver(src, line):
        delivered.append((src, line))
        return ("delivered", src, line)

    runner = SimpleNamespace(_deliver_platform_notice=_deliver)
    ctx = SimpleNamespace(
        mute_notification_reply=False,
        source=source,
        user_config={},
    )
    return SimpleNamespace(
        _ctx=ctx,
        _runner=runner,
        _status_live=lambda: True,
        _schedule=lambda coro, _label: coro,
    )


@pytest.mark.parametrize(
    ("chat_type", "shared_session", "expected_dm"),
    [
        ("dm", False, True),
        ("private", False, True),
        ("direct", False, True),
        ("", False, True),
        (None, False, True),
        ("group", False, False),
        ("supergroup", False, False),
        ("channel", False, False),
        ("thread", False, False),
        ("dm", True, False),  # Slack shared DM
    ],
)
def test_is_dm_chat_type_classifies_shared_and_private_sources(chat_type, shared_session, expected_dm):
    source = SimpleNamespace(chat_type=chat_type, shared_session=shared_session)
    assert is_dm_chat_type(status_chat_type(source)) is expected_dm


def test_deliver_kept_startup_notices_holds_notices_on_shared_chat_for_next_dm(tmp_path, monkeypatch):
    """A gateway group turn must not claim kept operator notices; the next private DM claims them once."""
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    notice_text = "✓ Plugins updated automatically: demo (1.0 -> 1.1)."
    assert keep_startup_notice(notice_text) is True

    group_seen: list[str] = []
    group_agent = SimpleNamespace(
        platform="whatsapp",
        suppress_status_output=False,
        notice_callback=lambda _n: None,
        _allow_kept_startup_notices=False,
        _emit_startup_warning=lambda msg: group_seen.append(msg),
    )
    deliver_kept_startup_notices(group_agent)
    assert group_seen == []

    # The kept notice is still stored and delivered once to the next private DM turn.
    dm_seen: list[str] = []
    dm_agent = SimpleNamespace(
        platform="whatsapp",
        suppress_status_output=False,
        notice_callback=lambda _n: None,
        _allow_kept_startup_notices=True,
        _emit_startup_warning=lambda msg: dm_seen.append(msg),
    )
    deliver_kept_startup_notices(dm_agent)
    assert dm_seen == [notice_text]
    assert claim_kept_notices() == []


@pytest.mark.parametrize(
    ("chat_type", "shared_session"),
    [
        ("group", False),
        ("channel", False),
        ("dm", True),
    ],
)
def test_notice_callback_requeues_startup_warning_in_shared_chats(
    tmp_path, monkeypatch, chat_type, shared_session
):
    """Even if a startup-warning.* notice reaches _notice_callback_sync during a shared chat,
    it must not be posted there and must be re-kept for the next DM/CLI/Desktop turn."""
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    delivered: list[tuple[object, str]] = []
    source = SimpleNamespace(platform=Platform.WHATSAPP, chat_type=chat_type, shared_session=shared_session)
    holder = _make_turn_holder(source, delivered=delivered)

    text = "✓ Plugins updated automatically: demo (1.0 -> 1.1)."
    TurnRunner._notice_callback_sync(
        holder,
        SimpleNamespace(key="startup-warning.deadbeef", level="success", text=text),
    )

    assert delivered == []
    assert claim_kept_notices() == [text]


def test_notice_callback_delivers_startup_warning_in_private_dm(tmp_path, monkeypatch):
    """Private DM turns still deliver startup-warning.* notices normally."""
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    delivered: list[tuple[object, str]] = []
    source = SimpleNamespace(platform=Platform.WHATSAPP, chat_type="dm", shared_session=False)
    holder = _make_turn_holder(source, delivered=delivered)

    text = "✓ Plugins updated automatically: demo (1.0 -> 1.1)."
    TurnRunner._notice_callback_sync(
        holder,
        SimpleNamespace(key="startup-warning.deadbeef", level="success", text=text),
    )

    assert len(delivered) == 1
    assert delivered[0][0] is source
    assert text in delivered[0][1]
    assert claim_kept_notices() == []


def test_wire_turn_agent_callbacks_updates_kept_notice_flag_per_turn(monkeypatch):
    """A reused agent must get _allow_kept_startup_notices=False on a group turn and True on a DM turn."""
    monkeypatch.setattr("gateway.session_surface.arm_surface_turn", lambda *_a, **_k: None)
    monkeypatch.setattr("gateway.session_usage.idle_usage_publisher", lambda *_a, **_k: None)

    agent = SimpleNamespace()
    for chat_type, shared_session, expected in (
        ("group", False, False),
        ("dm", True, False),
        ("dm", False, True),
    ):
        source = SimpleNamespace(platform=Platform.WHATSAPP, chat_type=chat_type, shared_session=shared_session)
        ctx = SimpleNamespace(
            user_config={},
            source=source,
            session_key="sess-1",
            voice_turn=False,
            progress_callback=None,
            native_tool_start_callback=None,
            voice_ack_callback=None,
            _voice_ack_guild=[None],
            _native_slack_task_cards=False,
            native_tool_complete_callback=None,
            _hooks_ref=SimpleNamespace(loaded_hooks=[]),
            _step_callback_sync=None,
            _status_callback_sync=None,
            _event_callback_sync=None,
            _status_adapter=None,
            _thinking_enabled=False,
            mute_notification_reply=False,
            agent_holder=[None],
            process_task_id="task-1",
            process_baseline=frozenset(),
            tools_holder=[None],
        )
        holder = SimpleNamespace(
            _ctx=ctx,
            _runner=SimpleNamespace(
                _consume_pending_turn_sidecar_notes=lambda _k: (),
                _reply_will_be_spoken=lambda *_a, **_k: False,
            ),
            _approval_owner=None,
            _local_notice_callback_sync=lambda _n: None,
            _notice_callback_sync=lambda _n: None,
            _local_notice_clear_callback_sync=lambda _n: None,
            _merge_turn_request_overrides=lambda *_a, **_k: None,
            _make_bg_review_callbacks=lambda: (None, None),
            _clarify_callback_sync=None,
            _attach_session_title_callback=lambda *_a, **_k: None,
        )
        TurnRunner._wire_turn_agent_callbacks(holder, agent, {}, None, None, None, False)
        assert agent._allow_kept_startup_notices is expected
