# 部署少伴

Render 从 GitHub 读取 Dockerfile 构建少伴。此分支的 Blueprint 会创建名字为 `shaoban-demo` 的免费 Web Service。访问 [Deploy to Render](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2Fliujing000%2Fshaoban%2Ftree%2Frender-free) 或在 Render Dashboard 选择 **New → Blueprint**，连接私有仓库并选 `render-free` 分支。

免费实例不能附加持久磁盘。示范数据、邀请码和使用记录保存在临时 SQLite 中，实例休眠、重启或重新部署后会丢失。需要长期保留数据时请使用带持久化存储的部署方案。

## 云端环境变量

| 变量 | 配置 |
|---|---|
| `AUTH_SECRET`、`HARNESS_ID_HMAC_KEY` | Blueprint 自动生成，后续部署时保留 |
| `INVITE_REQUIRED` | Blueprint 固定为 `1` |
| `DEEPSEEK_API_KEY` | 在 Render 的受保护变量表单填写模型密钥 |
| `SECRETS_FERNET_KEY` | 生成单独的线上 Fernet 密钥并保留。执行 `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `HARNESS_ADMIN_TOKENS` | 填写 `owner:<至少 32 个随机字符>:invites:manage|routes:read|routes:write|routes:publish`，后台只粘贴中间的令牌 |

Render 使用一套线上数据库。若要迁移本地聊天、待办或邀请码，需要另行迁移数据库及对应加密配置。Git 仓库和 Docker 镜像排除本地 `.env`、数据库和令牌文件。

## 上线验收

1. 从部署日志确认容器启动，访问 `/health` 验证服务和模型状态。
2. 匿名访问首页应跳转到 `/invite`。访问 `/admin#invites` 生成独立试用码。
3. 用独立浏览器会话测试无效码、有效码及一次真实对话。需要时到 `/admin#routes` 验证或修改模型。
4. 在后台撤销测试码，检查之前登录的会话失去访问权限。

## 发布门禁

GitHub Actions 的 **Harness Golden** 对每次推送运行测试及金标门禁。首次使用 Blueprint 创建服务前，先确认对应提交的检查通过。后续部署可以在 Render 手动按通过检查的提交发布，或配置仓库 Secrets `RENDER_API_KEY` 与 `RENDER_SERVICE_ID`，手动运行 **Deploy Render** 工作流。服务关闭了自动部署。
