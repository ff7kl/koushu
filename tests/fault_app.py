"""仅用于自动验收的受控故障入口，不连接真实 API。"""
from pathlib import Path
import runpy
import sys
from unittest.mock import patch
from uuid import uuid4
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import streamlit as st
from deepseek_client import Config, RoleError
import agent_service
import agent_ui

configuration = Config(uuid4().hex, "controlled-fault-test")
with patch.object(agent_service, "load_config", return_value=configuration), patch.object(agent_ui, "load_config", return_value=configuration), patch("deepseek_client.DeepSeekClient.complete", side_effect=RoleError("network", "受控 API 故障：连接失败，可重试或切换模拟模式。")):
    runpy.run_path(str(ROOT / "app.py"), run_name="__main__")
st.warning("受控故障演示：非真实 API 响应，仅用于验证失败保护。")
