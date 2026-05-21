# 采集端快速部署说明

这个目录是对外公开的采集端小应用。它只开放参与者采集流程，不开放用户管理、截图管理、导出或模型评测。

## 1. 准备服务器

在 Linux/VPS 上安装 Python 3.11+ 和 uv：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

同步项目代码到服务器后，在项目根目录安装环境：

```bash
uv sync
```

## 2. 准备共享数据库和媒体目录

采集端和管理员端应指向同一个 SQLite 数据库，例如：

```bash
mkdir -p data
```

如果管理员端已经有 `data/gesture_data.sqlite` 和 `data/media/`，把它们同步到服务器同一位置。采集端录制的视频会写入同一个 `data/media/videos/`，管理员端无需导入即可看到新数据。

管理员需要先在截图管理页勾选“发布到采集端/用于采集数据”，采集端只会抽样这些已发布截图。

## 3. 启动采集服务

推荐命令：

```bash
uv run python -m gesture_eval.web serve-collect \
  --db data/gesture_data.sqlite \
  --host 0.0.0.0 \
  --port 8766
```

后台启动：

```bash
uv run python -m gesture_eval.web start-collect \
  --db data/gesture_data.sqlite \
  --host 0.0.0.0 \
  --port 8766
```

默认采集端口是 `8766`。如果服务器防火墙开启，请放行该端口，或者使用 Nginx/Caddy 反向代理到 `127.0.0.1:8766`。

## 4. HTTPS 和发布链接

浏览器摄像头权限在公网环境通常需要 HTTPS。建议使用域名和反向代理申请 TLS 证书，例如把：

```text
https://collect.example.com
```

反向代理到：

```text
http://127.0.0.1:8766
```

确认页面能打开、摄像头能授权后，把 HTTPS URL 发给被采集者即可。

## 5. 验证

访问采集端 URL 后应只看到采集入口。以下管理员路由应返回 404：

```text
/users
/screenshots
/records
/evaluate
/export
```

采集完成后，在管理员服务中打开“手势数据管理”即可看到新记录。
