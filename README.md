# 基于证据推理的初中探究性写作多智能体系统

以口述史采访与写作为例。访客演示请选择 `guest_app.py`，每个会话单独使用内存数据库，仅提供固定规则反馈。个人版仍使用 `app.py`，保存到本地数据库。详见 [使用说明](使用说明.md)。运行 `python build_student_release.py` 可生成当前学生版交付包 `local_delivery/OralHistory-v2.zip`，不含本机数据库、密钥和历史测试数据。

后端文件位置、GitHub 源码与数据的区别、在线演示和持久化云服务器部署步骤见 [CLOUD.md](CLOUD.md)。

## 学生从这里开始

打开网页后先看首页说明，点击“开始我的探究”填写项目名称与想弄清的问题；如果还不熟悉，点击“先看一个示例”。示例与自己的项目分开，历史验收数据默认隐藏。

体验示例已重做为唯一的五步案例：**先看一个示例 → 开始这次体验**。依次使用访谈策划员、访谈复核员、证据核对员、写作引导员和形成性评价员；每页只处理一步。原预填入口与十步练习已撤掉，学生自己的项目保留。

新建项目后使用页面顶部的五步导航。当前步骤高亮显示，下方提示根据保存的进度更新。切换步骤前请先保存表单。

1. **拟采访提纲**　确定调查问题，请访谈策划员建议追问方向。
2. **检查采访材料**　输入匿名来源与原话，请访谈复核员检查。
3. **核对说法**　关联材料并记录支持范围，展开证据关系图核对原话。
4. **整理成文**　写稿、关联说法、保存版本，按需请求修改建议。
5. **评价复核**　切换版本查看当时的出处与反馈，再由师生共同复核。该流程没有教师身份认证。

新版页面把反馈整理为中文问题、理由和下一步操作，不默认展示 JSON 和技术编号。左侧“学习助手设置”可选择智能助手（DeepSeek）或示例练习（固定规则）；老师主动勾选运行详情后，才显示技术记录。学生自己的项目正常保留；以前的示例和明确标注的验收项目移至老师详情中的历史区，没有删除。

**当前学生界面的浏览器验收：** `py -3.11 tests/browser_student_site.py`。它验证首页、历史项目隐藏、五角色中文反馈、两个稿件版本、出处、人工复核与独立示例，不发出真实 API 请求。下方第 5 步操作稿及旧浏览器脚本记录的是界面整理前的验收，标签与截图不代表当前页面；日常使用以上述学生入口为准。

面向八年级语文与历史跨学科项目。本地 Streamlit 网页、Python 工作流、SQLite，支持固定规则模拟和 DeepSeek。学生亲自采访、判断证据、撰写和修订；系统给提纲、支持范围反馈与引导问题。所有内置演示均为虚构匿名材料。

## Windows 首次启动

要求 Python 3.11。解压交付包，进入该目录，在 PowerShell 执行：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

打开 <http://127.0.0.1:8501>。安装后也可双击“启动.cmd”。终端按 Ctrl+C 停止，重新执行最后一行即重启。无需激活虚拟环境或改 PowerShell 执行策略。不对公网监听。

`requirements.txt` 为最小直接依赖；`requirements-lock.txt` 是本次独立虚拟环境实装通过的依赖快照，适用于已验证的 Windows/Python 3.11。首次安装需要可用的 Python 包网络源。

## 演示入口

- 左侧展开“答辩演示（虚构匿名）”，点击“开始一轮全新演示”。每次新建空项目及调查问题；没有学生摘录时只运行策划员，不编造复核材料。
- 3–5 分钟操作稿、复制用材料与讲述词：[DEMO_SCRIPT.md](DEMO_SCRIPT.md)。推荐答辩现场先使用模拟模式。
- 已完成演示的回放：双击“演示启动.cmd”，它使用交付中的 `data/demo.sqlite3`。成功项目及模式见 [ACCEPTANCE.md](ACCEPTANCE.md)，可查看角色输出、重启补证历史和两个稿件版本。
- 默认“启动.cmd”使用自己的 `data/projects.sqlite3`，首次自动初始化。移动或备份项目时一起保存该数据库；请勿为了重置演示删除数据库。

## 日常操作与出处回查

1. 新建项目，填写项目名称和可核实的调查问题。之后可从项目列表重新打开。
2. 采访：先生成提纲；学生自行提交匿名来源与逐字摘录，保存后获得稳定来源编号。再运行复核，查看亲历/转述标记及缺口。
3. 证据：建立说法，关联当前项目来源，记录支持和不支持的范围，保存状态。有材料支持、仅有单一来源、存在分歧、待确认是不同状态，不自动证明真实性。
4. 运行核对后先审阅结果。确认建议才建立补访/补证待办；确认保存核对结果才更新证据。补充材料后返回原说法关联新来源并重新保存，再提交处理结果完成本次待办。仍无法确认可保持待确认。
5. 写作：每次保存均产生独立新版本，选择对应说法作为引用。改写建议经确认后，学生自行保存新稿，选修订版标记待复核；模型可提交反馈不自动完成复核。
6. **从修订稿一句话追到原始出处：写作 → 查看稿件版本 2 → 展开“本版本引用记录（保存时的证据快照）” → 阅读说法编号、来源编号、原文和支持范围 → 采访页找到同一来源编号核对原文。** 切回版本 1 可比较当时“首次”表述及旧证据快照；后来编辑说法不会改掉旧稿引用。

项目状态由已保存的材料、证据、稿件和未完成任务推导。未点击保存的输入不是持久记录。业务接口在 `workflow.py`，角色服务经这些接口写入，保留原手动流程。

## DeepSeek 服务端配置

默认模拟模式，无密钥也能运行完整流程。真实调用只在左侧选 DeepSeek 模式并点击运行后发生；请使用虚构匿名材料联调。

将 `.streamlit/secrets.toml.example` 复制为 `.streamlit/secrets.toml`，仅在本机私密编辑：

```toml
[deepseek]
api_key = ""
model = "deepseek-flash"
timeout = 60
```

只在空引号之间填写实际密钥，保存并重启。也支持服务端环境变量 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_TIMEOUT`，优先于文件配置。真实密钥文件被 Git 忽略，交付包不含此文件；不要把密钥粘贴到聊天、命令参数、截图或日志。

页面只显示是否配置和模型名。五角色共用 Chat Completions 客户端，启用 JSON Output。每个角色只接收当前任务所需材料；写作与评价使用选定版本的证据快照。模型必须返回七项业务字段；版本等元数据由服务端绑定，主动返回错误版本仍会拒绝。

程序校验 JSON、字段、动作、来源归属、原文子串及稿件原句；不把引文存在当成语义判断正确。角色输出与人工确认分开记录。无效输出不进入下一角色、不提供可确认建议；超时、鉴权、限流等显示安全错误，保留既有数据。用户可点击重试或切换模式，没有自动降级冒充真实结果。

## 验收命令

业务代码测试无需密钥，也无需浏览器：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

可选浏览器测试依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests/browser_acceptance.py
.\.venv\Scripts\python.exe tests/browser_step2.py
.\.venv\Scripts\python.exe tests/browser_step3.py
.\.venv\Scripts\python.exe tests/browser_step5.py
.\.venv\Scripts\python.exe tests/browser_step5.py --live
.\.venv\Scripts\python.exe tests/browser_step5_fault.py
```

浏览器脚本在 8502 启停独立应用。第 5 步从页面新建项目，使用 `data/acceptance-step5.sqlite3`，不写默认业务数据库；故障测试需先有第 5 步模拟成功记录。`--live` 需要服务端密钥，会发生真实 API 调用；其他受控响应测试不代表真实调用。浏览器可通过 `ORAL_HISTORY_CHROME` 指定已有 Chromium，可通过 `ORAL_HISTORY_PYTHON` 指定测试服务解释器。

独立数据库可在启动前通过 `ORAL_HISTORY_DB` 指定绝对路径。例如演示脚本使用 `data/demo.sqlite3`，首次初始化验收使用另一条新路径。已有数据库采用兼容增表/增列方式，不要求删除或覆盖。

## 文件与限制

- `app.py`、`agent_ui.py`：中文界面及模式操作。
- `storage.py`、`workflow.py`：SQLite 和两类回退、版本、证据快照。
- `simulated_agents.py`：五个纯规则角色；规则覆盖范围在页面标明。
- `agent_service.py`：协作、运行/失败/确认记录及去重。
- `deepseek_client.py`、`deepseek_roles.py`、`role_validation.py`：真实 API、角色契约、裁剪、校验。
- `tests/`、`ACCEPTANCE.md`、`artifacts/`：可复现测试和少量虚构演示证据。

本地单用户教学原型；未验收公网、多应用进程并发、移动端和真实学生材料场景。模型输出不确定，校验和人工判断需保留。资料的真实性、独立性、采访同意等仍由项目参与者负责；系统不替学生补造史实。
