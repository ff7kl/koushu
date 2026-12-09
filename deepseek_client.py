"""服务端共用 Chat Completions 客户端；不记录请求头、原始错误或密钥。"""
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import socket
import tomllib
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class RoleError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class Config:
    api_key: str = field(repr=False)
    model: str = "deepseek-flash"
    timeout: float = 60


def load_config(environ=None, secrets=None):
    env = os.environ if environ is None else environ
    if secrets is None:
        secrets = {}
        for path in (Path.home() / ".streamlit/secrets.toml", Path(__file__).resolve().parent / ".streamlit/secrets.toml"):
            try:
                if path.exists():
                    secrets.update(tomllib.loads(path.read_text(encoding="utf-8")))
            except (OSError, tomllib.TOMLDecodeError):
                raise RoleError("configuration", "服务端密钥配置文件无法读取或 TOML 格式有误。") from None
    nested = secrets.get("deepseek", {})
    if not isinstance(nested, dict):
        raise RoleError("configuration", "服务端 deepseek 配置必须是 TOML 表。")
    key = env.get("DEEPSEEK_API_KEY") or secrets.get("DEEPSEEK_API_KEY") or nested.get("api_key", "")
    model = env.get("DEEPSEEK_MODEL") or secrets.get("DEEPSEEK_MODEL") or nested.get("model", "deepseek-flash")
    timeout = env.get("DEEPSEEK_TIMEOUT") or nested.get("timeout", 60)
    if not isinstance(key, str) or not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", model):
        raise RoleError("configuration", "服务端密钥或模型配置格式不正确。")
    try:
        timeout = float(timeout)
        if not 1 <= timeout <= 120:
            raise ValueError()
    except (ValueError, TypeError):
        raise RoleError("configuration", "请求超时配置应为 1 至 120 秒。") from None
    return Config(key.strip(), model, timeout)


class DeepSeekClient:
    def __init__(self, config):
        self.config = config

    def complete(self, messages):
        if not self.config.api_key:
            raise RoleError("missing_key", "未配置服务端 DeepSeek 密钥。请配置后重试，或切换模拟模式。")
        if any(ord(c) < 33 or ord(c) > 126 for c in self.config.api_key):
            raise RoleError("configuration", "服务端密钥含空白或不支持的字符，请在服务端检查配置。")
        body = {"model": self.config.model, "messages": messages, "stream": False,
                "response_format": {"type": "json_object"}, "max_tokens": 5000, "temperature": 0,
                "thinking": {"type": "disabled"}}
        try:
            request = Request("https://api.deepseek.com/chat/completions", data=json.dumps(body).encode(),
                              headers={"Authorization": "Bearer " + self.config.api_key, "Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=self.config.timeout) as response:
                raw = response.read(2_000_001)
        except HTTPError as exc:
            status = exc.code
            exc.close()
            messages = {401: "鉴权失败，请检查服务端密钥。", 403: "访问被拒绝，请检查 API 权限。", 402: "账户额度不足。", 429: "请求受到限流，请稍后重试。"}
            raise RoleError(f"http_{status}", messages.get(status, "DeepSeek 服务请求失败，请核对模型配置或稍后重试。")) from None
        except (TimeoutError, socket.timeout):
            raise RoleError("timeout", "DeepSeek 请求超时，请重试或切换模拟模式。") from None
        except URLError as exc:
            code = "timeout" if isinstance(exc.reason, (TimeoutError, socket.timeout)) else "network"
            raise RoleError(code, "DeepSeek 网络连接失败或超时，请检查网络后重试。") from None
        except OSError:
            raise RoleError("network", "DeepSeek 网络请求失败，请稍后重试。") from None
        except Exception:
            raise RoleError("request", "DeepSeek 请求无法完成，请检查服务端配置后重试。") from None
        if len(raw) > 2_000_000:
            raise RoleError("response_size", "DeepSeek 响应过大，已拒绝处理。")
        try:
            result = json.loads(raw)
            choice = result["choices"][0]
            content = choice["message"]["content"]
            if choice.get("finish_reason") != "stop":
                raise RoleError("incomplete", "模型输出未完整结束，可能已截断；请重试。")
        except RoleError:
            raise
        except (ValueError, KeyError, IndexError, TypeError):
            raise RoleError("api_response", "DeepSeek 返回的响应结构无效。") from None
        if not isinstance(content, str) or not content.strip():
            raise RoleError("empty", "模型返回空内容，请重试。")
        if self.config.api_key in content:
            raise RoleError("sensitive_output", "响应含不应展示的配置内容，已拦截。")
        return content
