"""Build a clean student distribution without copying project data or secrets."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
FILES = (
    "app.py cloud_app.py team_view.py team.png guest_app.py public_app.py agent_service.py agent_ui.py deepseek_client.py deepseek_roles.py "
    "demo_ui.py journey.py project_catalog.py role_validation.py simulated_agents.py "
    "storage.py student_pages.py student.css workflow.py requirements-lock.txt requirements.txt "
    ".streamlit/config.toml 访客体验.cmd 启动.cmd 使用说明.md"
).split()


def build():
    target = ROOT / "local_delivery" / "OralHistory-v2.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, "OralHistory/" + name)
    with ZipFile(target) as archive:
        if archive.testzip() or set(archive.namelist()) != {"OralHistory/" + f for f in FILES}:
            raise RuntimeError("交付包校验失败")
        for name in FILES:
            if archive.read("OralHistory/" + name) != (ROOT / name).read_bytes():
                raise RuntimeError("源码不一致：" + name)
    manifest = {"sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "files": FILES}
    target.with_suffix(".json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(target, manifest["sha256"])


if __name__ == "__main__":
    build()
