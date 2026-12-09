"""区分学生项目与历史示例，只调整可见性，不删除或改写项目。"""
from uuid import uuid4
import agent_service
import storage


def category(project):
    if project["id"].startswith("example-") or project["id"] in ("demo-fictional-001", agent_service.DEMO_ID):
        return "example"
    prefixes = ("第2步浏览器验收", "第3步协作验收", "第4步无密钥验收", "第5步端到端", "重启验收项目", "真实API联调", "答辩演示")
    if project["id"].startswith(("browser-", "live-deepseek-")) or project["name"].startswith(prefixes):
        return "archive"
    return "student"


def new_example():
    project_id = "example-" + str(uuid4())
    agent_service.seed_demo(project_id, "体验：校园读书节（虚构匿名）")
    return project_id


def new_walkthrough():
    project_id="example-walk-"+str(uuid4())
    with storage.connect() as conn:
        conn.execute("INSERT INTO projects VALUES(?,?,?)",(project_id,"从头练习：校园读书节（虚构匿名）","校园读书节从哪一年开始？哪些材料能核实？"))
    return project_id
