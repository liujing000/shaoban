# 部署少伴

少伴是 FastAPI 应用，Render 从 GitHub 读取 Dockerfile 构建。仓库根目录的 Blueprint 创建一个 Web Service，使用 HTTPS、受邀请码保护的首页和挂载到 `/app/data` 的 1 GB 持久磁盘。持久磁盘用于保存用户记录、模型设置和邀请码。使用 Render Dashboard 的 **New → Blueprint**，选择自己的私有部署仓库。套餐及计费以提交前的 Render 面板为准。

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
4. 在试用者加入前重启一次服务，确认同一个邀请码还能登录同一个账户。
5. 在后台撤销测试码，检查之前登录的会话失去访问权限。

## 发布门禁

GitHub Actions 的 **Harness Golden** 对每次推送运行测试及金标门禁。首次使用 Blueprint 创建服务前，先确认对应提交的检查通过。后续部署可以在 Render 手动按通过检查的提交发布，或配置仓库 Secrets `RENDER_API_KEY` 与 `RENDER_SERVICE_ID`，手动运行 **Deploy Render** 工作流。服务关闭了自动部署。
