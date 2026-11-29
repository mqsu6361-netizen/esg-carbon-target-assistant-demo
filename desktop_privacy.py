"""Local privacy controls for the Windows desktop edition.

The application currently performs extraction and retrieval locally. This
module is a mandatory guard for any future online-AI adapter: no document text
may be sent to an external provider unless the local user has explicitly opted
in on this device.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

import streamlit as st


def is_desktop_private_mode() -> bool:
    return os.getenv("ESG_APP_MODE", "local").strip().lower() == "desktop_private"


def _settings_path() -> Path:
    local_app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return local_app_data / "ESGCarbonAssistant" / "online_ai_consent.json"


def _load_consent() -> dict[str, Any]:
    path = _settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {"enabled": False}
    return data if isinstance(data, dict) else {"enabled": False}


def _save_consent(enabled: bool) -> None:
    """Store only the local choice and timestamp, never documents or API keys."""
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "enabled": enabled,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "policy_version": 1,
    }
    temporary_path = path.with_suffix(".tmp")
    temporary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_path.replace(path)


def online_ai_is_permitted() -> bool:
    """Return whether this Windows user opted in; adapters must call this first."""
    return bool(_load_consent().get("enabled", False))


def require_online_ai_consent(operation: str) -> None:
    """Block a future online-AI request when consent has not been granted.

    Consent is a product control, not an authorisation mechanism. A real
    provider adapter must still minimise/redact data and use TLS plus a
    securely stored API credential.
    """
    if not online_ai_is_permitted():
        raise PermissionError(f"“{operation}”需要调用在线 AI；当前设备尚未授权发送资料内容。")


def render_online_ai_consent_panel() -> None:
    """Render a local, explicit opt-in UI for the desktop edition only."""
    if not is_desktop_private_mode():
        return

    current = online_ai_is_permitted()
    with st.sidebar.expander("在线 AI 辅助（可选）", icon=":material/psychology:"):
        if current:
            st.success("已允许在线 AI 辅助。未来启用的在线功能可能会把你主动选择的文本发送至指定服务商。")
            if st.button("停止使用在线 AI", icon=":material/cloud_off:", key="disable_online_ai"):
                _save_consent(False)
                st.rerun()
        else:
            st.info("当前为本地处理模式：不会将资料内容发送给任何在线 AI 服务。")
            st.caption("未来启用在线功能时，仅应发送完成该次任务所必需的、经你确认的文本；不要发送密钥、完整合同或不必要的个人信息。")
            with st.form("online_ai_consent_form", border=False):
                understood = st.checkbox(
                    "我理解：启用后，未来的在线 AI 功能可能向所选服务商传输我主动提交的内容。",
                    key="online_ai_consent_understood",
                )
                submitted = st.form_submit_button("允许在线 AI 辅助", icon=":material/verified_user:")
            if submitted:
                if not understood:
                    st.error("请先阅读并勾选确认说明。")
                else:
                    _save_consent(True)
                    st.rerun()
