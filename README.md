# 少伴 · Personal Agent

**一个有长期记忆、能帮你安排日常工作的 AI 个人助理。**

用一句话记下待办、设定提醒或记录项目进展。早上看简报，晚上把工作记录整理成可核对、可编辑的日报。少伴会记住你确认或提供的个人信息，并通过确认卡和执行回执告诉你任务进展。

LangGraph · FastAPI · 原生 JS 前端 · MIT

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](Dockerfile)
[![Version](https://img.shields.io/badge/version-0.8.2-informational.svg)](VERSION)
[![Deploy to Render](https://img.shields.io/badge/Deploy-Render-46E3B7.svg)](https://render.com/deploy?repo=https://github.com/hubooooooo/Personal-Agent)

[能做什么](#能做什么) · [快速开始](#快速开始) · [工作原理](#工作原理) · [部署与试用](#部署与试用) · [测试与开发](#测试与开发)

![少伴工作台首页，左侧是功能导航，中间是对话入口，右侧是天气与今日待办](docs/assets/shaoban-home.png)

## 能做什么

| 功能 | 你可以怎样用 |
| --- | --- |
| 对话与长期记忆 | 告诉少伴你的城市、职业或偏好，后续对话可以复用。打开记忆卡查看、修改或删除已保存的信息。 |
| 待办与定时提醒 | 在对话里记待办，也能在面板里筛选、延期或完成。要在指定时间收到通知时，创建提醒并在卡片上确认日期、时间和时区。 |
| 工作记录与日报 | 按项目记录进展、阻塞和明日计划。完成待办后，经确认可写入工作记录。日报按项目和类别汇总，保留来源记录，可编辑、定稿和复制。 |
| 每日晨间简报 | 把指定城市的当前天气、今日截止及逾期待办、昨日记录里的「明日计划」汇总在一起。支持手动生成和定时生成。 |
| 天气与网页阅读 | 查询城市当前天气和数据时间，或发一个公开网页链接，让少伴读取并概括正文。 |
| 写作草稿与执行状态 | 起草邮件、消息和笔记，通过确认卡编辑或定稿。在「能力与状态」查看模型配置、调度开关和最近的工具执行回执。 |

第一次打开，可以从这几句开始：

> 帮我记一条明天早上九点截止的待办，提交项目周报。  
> 明天下午三点提醒我交报告。  
> 记一下少伴项目：今天修复了提醒名称缺失的问题。  
> 查一下太原现在的天气。  
> 读一下这个链接，帮我总结主要内容：〈公开网页 URL〉

待办的截止时间用于管理事项。如需通知，请单独设置提醒。一次性提醒按北京时间核对，含糊或已过的时间会请你补充。日报和晨报的预设分别为**工作日 19:00** 和**每天 08:00**，需要在面板确认启用，并保持服务运行。自动生成的日报进入站内收件箱，由你核对后定稿。

[待办与执行状态](docs/todos.md) · [工作记录与日报](docs/worklog.md) · [晨间简报](docs/morning.md) · [天气查询](docs/weather.md)

## 快速开始

### 本地运行

需要 Python 3.12。打开终端，在项目根目录运行：

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -c requirements.lock
test -f .env || cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

把最后一条命令生成的随机串填入 `.env` 的 `AUTH_SECRET`。本地已有正在使用的 `AUTH_SECRET` 时，保留现有值。

- **体验界面和基本流程**可以先不填模型密钥，模型对话使用离线占位模式。
- **接入真实模型**时，模板默认使用 Kimi，填入 `KIMI_API_KEY` 即可使用模板上的路由。使用 DeepSeek 时，填写 `DEEPSEEK_API_KEY`，同时将所需档位的服务地址和模型 ID 切到 DeepSeek，也可以在管理后台配置。 [模型网关与服务商配置](docs/llm-gateway.md)

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
```

打开 [少伴工作台](http://127.0.0.1:8787/)。[健康检查](http://127.0.0.1:8787/health)可以确认服务是否启动。[管理后台](http://127.0.0.1:8787/admin)需要单独配置管理员令牌。

### 用 Docker 运行

先按上面的步骤准备 `.env`，再运行：

```bash
docker build -t shaoban .
docker run --rm --name shaoban \
  --env-file .env -e DATA_DIR=/app/data -e PORT=8787 \
  -p 127.0.0.1:8787:8787 \
  -v shaoban-data:/app/data \
  shaoban
```

Docker 使用独立的 `shaoban-data` 数据卷保存本地数据库和对话状态。 [部署与存储说明](docs/deploy.md)

### 常用配置

| 想启用的功能 | 配置 |
| --- | --- |
| 创建网页会话 | `AUTH_SECRET` |
| 定时提醒 | `PROACTIVE_ENABLED=1`，默认时区为北京时间（`Asia/Shanghai`） |
| 单独开启自动日报或晨报 | `WORKLOG_REPORTS_ENABLED=1` 或 `MORNING_BRIEFS_ENABLED=1`，再在对应面板确认创建任务 |
| 邀请码登录 | `INVITE_REQUIRED=1`，并配置带 `invites:manage` 权限的管理员令牌 |
| 网页管理模型 | 配置模型管理权限，在 `/admin#routes` 测试并启用路由 |
| 向量记忆 | `MEMORY_VECTOR_ENABLED=1`，并配置相应的嵌入模型 |

完整配置见 [`.env.example`](.env.example) 和 [管理后台说明](docs/admin.md)。模型密钥、签名密钥和管理员令牌放在本地 `.env` 或部署平台的受保护变量中。

## 工作原理

| 模块 | 实现 |
| --- | --- |
| 工作流 | FastAPI 接收请求，LangGraph 按意图进入对话、草稿确认或档案管理子图，通过 checkpoint 保存会话状态。 |
| 工具调用 | 统一注册工具、风险等级和超时。定时任务变更等流程先生成确认卡，对外执行类工具绑定一次性确认凭证。 |
| 记忆 | 分开保存会话工作状态、用户档案和历史情节。通过关键词、标签和对话摘要复用上下文，向量检索可以按需开启。 |
| 模型网关 | 按任务分配 FAST / STRONG 档位。配置多模型链后，可按策略处理超时、限流和空响应，切换到备用模型。 |
| 存储 | 默认使用 SQLite。业务数据库支持配置 PostgreSQL 和行级安全（RLS）。会话 checkpoint 等仍有本地文件，部署时需一起考虑持久化。 |
| 渠道 | Web 是当前主要入口。飞书长连接与微信 OpenClaw 桥接已提供适配，默认关闭，配置并绑定后可共用用户档案和记忆。 |

少伴在流程入口识别敏感信息，将公开网页正文按不可信数据处理，并在回复出站前检查密钥、系统提示词及他人数据泄露。用户身份来自服务端签发的会话，执行轨迹脱敏后记录。隐私防护、危机响应和确认流程有对应的回归用例。

[技术架构](docs/技术架构.md) · [工具清单](docs/tools.md) · [模型网关](docs/llm-gateway.md) · [渠道配置](docs/channels.md) · [PostgreSQL 与 RLS](docs/postgres-rls.md)

## 部署与试用

项目已完成本地及容器运行验证，公网部署尚未完成。仓库提供两种部署配置：

- **Docker Compose**。用于可运行 Docker 的 Linux 服务器。仓库提供腾讯云轻量应用服务器配置，应用数据卷保存邀请码、SQLite 和对话状态。 [腾讯云部署说明](deploy/tencent/README.md)
- **Render Blueprint**。仓库根目录的 `render.yaml` 配置 Web Service 与持久磁盘。创建服务前在 Render 核对当前计划、付款要求和磁盘配置。 [Render 部署说明](docs/deploy.md)

部署后访问 `/health` 检查服务，确认匿名访问会进入邀请码登录页。管理员可到 `/admin#invites` 生成试用码，再用独立浏览器会话验证登录和真实模型对话。重启一次服务，确认同一个邀请码和历史记录仍可使用。邀请码用于访问控制，模型调用仍计入服务端配置的供应商账户。

## 测试与开发

```bash
python -m pip install -r requirements-dev.txt -c requirements.lock
python -m pytest -q
AUTH_SECRET=local-golden-only python tests/golden/run_golden.py --mode mock
```

金标用例覆盖日期理解、网页读取、晨报、草稿确认、危机响应、隐私泄露和轨迹鉴权。项目还提供真实模型验证与发布工作流，入口见 [贡献指南](CONTRIBUTING.md)。

| 想修改什么 | 从哪里开始 |
| --- | --- |
| 新增工具或调整工具权限 | [工具注册表](docs/tool-registry.md) |
| 调整模型路由或模型参数 | [模型网关](docs/llm-gateway.md) |
| 修改记忆、摘要及上下文 | [上下文组装](docs/context-assembly.md) · [向量记忆](docs/vector-memory-write.md) |
| 接入飞书或微信 | [渠道接入](docs/channels.md) |
| 查阅提示词与工作流约定 | [贡献指南](CONTRIBUTING.md) · [Agent 技术栈](docs/agent-stack.md) |

许可证见 [MIT License](LICENSE)。
