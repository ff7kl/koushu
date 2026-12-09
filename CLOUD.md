# 后端与云端部署

## 后端在哪里

本项目没有单独的 FastAPI/Node 服务。Streamlit 的 Python 进程同时负责网页和后端：

- `app.py`：启动入口；`student_pages.py`、`demo_ui.py`、`agent_ui.py`：页面。
- `agent_service.py`：五角色调用、交接与人工确认。
- `deepseek_roles.py`：角色指令；`deepseek_client.py`：服务器端请求 DeepSeek。
- `role_validation.py`：返回结构、来源、摘录和动作校验。
- `workflow.py`：材料、证据、稿件版本、待办和回退流程。
- `storage.py`：SQLite 连接与初始化。

默认数据库是 `data/projects.sqlite3`；设置服务端环境变量 `ORAL_HISTORY_DB` 可以指定其他位置。数据库和密钥不随 GitHub 源码上传。迁移已有项目时应先停止应用，再单独安全复制数据库。

## 只做在线演示

1. 将源码上传 GitHub。
2. 登录 https://share.streamlit.io/ ，创建应用，选择仓库、分支和入口 `app.py`，Python 选择 3.11。
3. 在应用的 Advanced settings / Secrets 配置 `[deepseek]` 下的 `api_key`、`model` 和 `timeout`，不要写入仓库。也可以不配置密钥，使用“示例练习”。
4. 部署后用虚构匿名材料验证五步体验。

注意：Streamlit Community Cloud 不保证本地文件持久保存，所以现有 SQLite 方案在该平台只适合演示，不能承诺长期保存学生项目。

官方部署说明：https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy

## 沿用 SQLite 并长期保存

选择有持久磁盘的云服务器，先保持单实例运行：

1. 安装 Git、Python 3.11，拉取仓库，创建虚拟环境，安装 `requirements.txt`。
2. 把数据库放在持久磁盘，例如 `/srv/oral-history-data/projects.sqlite3`，设置 `ORAL_HISTORY_DB` 指向它，并安排备份。
3. 在服务端配置 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`，或私密的 `.streamlit/secrets.toml`。
4. 使用进程管理服务运行 `python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501`。
5. 用反向代理提供 HTTPS，并支持 WebSocket。密钥保留在服务器上。
6. 验证重启后材料、稿件版本、待办能续接，再提供访问地址。

当前系统没有学生账号和按账号隔离的访问权限；项目编号校验不等于登录权限。正式面向多班学生开放前，需要补上登录及项目访问授权。多人并发量增加后再评估将 SQLite 迁移为 PostgreSQL。

本文是部署说明，本次没有创建云资源或实际公网部署。
