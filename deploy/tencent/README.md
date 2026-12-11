# 腾讯云轻量应用服务器部署少伴

准备一台装有 Docker Compose 的专用 Linux 实例和一个指向服务器公网 IP 的域名。腾讯云防火墙让 80/TCP 与 443/TCP 对访客开放，SSH 按需限制来源。Compose 只向公网发布 HTTPS 代理的端口；应用在专用容器网络内，由 Caddy 转发并签发网站证书。已有网站占用这两个端口时，请先查清现有代理，再接入对应的站点配置。

将发布版本放到服务器。工作站和服务器之间可用 SSH 上传代码快照，也可以在服务器上通过只读 GitHub 授权取得私有仓库源码。不要上传开发机的 `.env`、邀请码、数据库或后台令牌。

在仓库的 `deploy/tencent` 目录下复制 `shaoban.env.example` 为 `shaoban.env`，设置文件权限 600，在服务器填写域名和所需变量。每个上线环境应使用独立的签名、加密和管理员凭证，后续更新保留这些变量。管理员令牌可以为 `owner:随机令牌:invites:manage|routes:read|routes:write|routes:publish`。

```bash
cd deploy/tencent
docker compose --env-file shaoban.env config --quiet
docker compose --env-file shaoban.env up -d --build --wait
docker compose --env-file shaoban.env ps
```

打开域名的 `/health` 检查服务，匿名访问首页应跳转至邀请码登录。进入 `/admin#invites` 生成试用码，在新浏览器会话验证有效码和真实对话。部署完成后可重启服务并用同一个码登录，确认会话数据保存于命名卷。

`app_data` 保存 SQLite、对话状态和邀请码，`proxy_data` 保存证书。更新用 `up -d --build`，避免 `down -v`。服务器退役前先备份数据卷及必要的配置。
