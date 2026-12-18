# 后端与云端部署

## 课程作业正式入口

[访问课程系统](https://koushu-j8qbhmzwe9ygmwze6x3euu.streamlit.app/) · 部署分支 `codex/public-demo`。

首页选择「开启探索」创建项目，或选择「开始教程」练习校园读书节调查。右侧五位助手对应采访设计、材料复核、证据核对、写作和评价，可随时切换。手机端的助手位于任务上方。教程使用虚构材料，可展开「回看材料」核对原文。

Streamlit Community Cloud 选择 `cloud_app.py`，Python 3.11。Advanced settings 的 Secrets 设置顶层 `DEEPSEEK_API_KEY = "在这里填入自己的密钥"`。按需设置 `DEEPSEEK_MODEL` 和字符串 `ORAL_HISTORY_DAILY_LIMIT = "60"`。不要将密钥提交到 Git。未配置密钥时，正式项目仍能手动保存，助手禁用。使用教程始终采用固定规则。

不需要学生账号。每个会话有独立内存项目库，刷新后可能丢失。每个会话最多 12 次模型请求。全站计数仅保存日期与次数，默认每个实例每天 60 次。重新部署或本地文件重置会重置总计数，不能当作金额上限。仅使用虚构或获准匿名材料。

## 公开演示

仅公开固定的虚构读书节练习时，在 Streamlit Community Cloud 选择 `public_app.py`。不要配置 API 密钥。该入口不提供自由录入，服务端只保存内置材料，五个助手均为规则模拟。不连接个人数据库。部署后在应用分享设置中核对公开可见性，并从未登录的浏览器检查链接。

## 访客演示

面向他人展示请选择 `guest_app.py`。每个 Streamlit 会话使用独立内存数据库，仅提供固定规则反馈。无需上传密钥或业务数据库。刷新、新开标签页或服务重启会开启新的体验，原项目无法从新会话恢复。离开前可在侧栏选择“结束体验”并确认清除。仅用虚构材料，不用于真实学生记录或作业留存。

本地个人版入口为 `app.py`，项目保存在本地，切勿直接作为多人共享入口。两种入口均默认使用示例练习。个人版开启智能助手后，每个数据库默认每日最多 60 次 DeepSeek 请求，按北京时间自然日重置。请求失败、自动重试和角色交接分别计数。可设置环境变量 `ORAL_HISTORY_DAILY_LIMIT`，0 表示禁用。请求次数不能直接换算为费用。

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
2. 登录 https://share.streamlit.io/ ，创建应用，选择仓库、含更新的分支和入口 `guest_app.py`，Python 选择 3.11。
3. 访客演示不配置密钥。检查仓库和应用的可见范围，私密演示应在私密仓库中部署并限定受邀用户。
4. 部署后用两个独立浏览器会话验证项目隔离和五步体验，再分享应用网址。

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
