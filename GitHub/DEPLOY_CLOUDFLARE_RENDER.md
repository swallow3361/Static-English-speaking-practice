# Cloudflare Pages 前端 + Render 后端部署指南

可以。Cloudflare Pages 完全可以替代 Vercel 托管这个静态前端；Python 后端仍然部署在 Render。

```text
Cloudflare Pages（静态前端）                 Render（Python 后端）
┌──────────────────────────┐    HTTPS    ┌──────────────────────────────┐
│ app/index.html           │  ─────────▶ │ server.py                    │
│ app/app.js               │             │ /api/health /api/split       │
│ app/styles.css           │             │ /api/tts /api/dictionary     │
└──────────────────────────┘             │ /audio/<hash>.mp3            │
                                         └──────────────┬───────────────┘
                                                        ▼
                                               腾讯云 TTS / 在线词典
```

> 只把静态前端放 Cloudflare Pages。不要尝试把 `server.py` 部署到 Pages，Pages 不运行 Python 后端。

---

## 1. 先确认 Render 后端地址

如果后端还没部署，先按 [DEPLOY_VERCEL_RENDER.md](DEPLOY_VERCEL_RENDER.md) 的 Render 部分完成。

拿到地址，例如：

```text
https://echoread-api.onrender.com
```

打开确认：

```text
https://echoread-api.onrender.com/api/health
```

返回 `200` 即可。

---

## 2. 在 Cloudflare Pages 导入仓库

1. 登录 [Cloudflare Dashboard](https://dash.cloudflare.com/)。
2. 左侧选择 **Workers & Pages**。
3. 点击 **Create** / **创建应用**。
4. 选择 **Pages** → **Connect to Git**。
5. 授权 Cloudflare 访问 GitHub，选择仓库：

```text
swallow3361/English-speaking-practice
```

6. 选择生产分支：

```text
main
```

7. 构建配置填写：

| 配置项 | 值 |
| --- | --- |
| Project name | `echoread`（可自定义） |
| Framework preset | `None` / 无 |
| Build command | `npm run build` |
| Build output directory | `dist` |
| Root directory | 留空，保持仓库根目录 |

不要选 Vite、Next.js 等框架预设，否则构建命令会被覆盖。

8. 展开 **Environment variables**，添加：

```dotenv
ECHOREAD_API_BASE=https://echoread-api.onrender.com
NODE_VERSION=20
```

`ECHOREAD_API_BASE` 是 Render 后端地址；`NODE_VERSION` 是可选项，如果构建报 Node 版本问题就加上。

9. 点击 **Save and Deploy**。

---

## 3. 构建时发生了什么

Cloudflare Pages 会执行：

```bash
npm install
npm run build
```

`npm run build` 会调用：

```text
scripts/vercel-build.mjs
```

这个脚本会：

1. 把 `app/` 复制到 `dist/`；
2. 把 `ECHOREAD_API_BASE` 注入 `dist/index.html` 的 meta 标签；
3. 输出静态站点。

构建完成后，用浏览器查看页面源代码，应看到：

```html
<meta name="echoread-api-base" content="https://echoread-api.onrender.com">
```

---

## 4. 拿到 Pages 域名

部署成功后，Cloudflare 会给一个地址，例如：

```text
https://echoread.pages.dev
```

打开它，输入一段英文，点击「生成朗读」测试。

如果页面能打开但接口报错，优先检查：

1. `ECHOREAD_API_BASE` 是否填成了 Render 地址；
2. Cloudflare 构建时是否真的注入了 meta；
3. Render 的 `CORS_ALLOW_ORIGIN` 是否允许 `https://echoread.pages.dev`。

---

## 5. 配置 Render 的跨域

最简单先保持：

```dotenv
CORS_ALLOW_ORIGIN=*
```

测试通过后，改成：

```dotenv
CORS_ALLOW_ORIGIN=https://echoread.pages.dev
```

如果同时使用 Cloudflare 预览域名，用英文逗号分隔：

```dotenv
CORS_ALLOW_ORIGIN=https://echoread.pages.dev,https://预览域名.pages.dev
```

修改后 Render 会自动重启。

> Cloudflare Pages 的预览域名每次可能不同；如果无法固定，可以暂时保留 `*`，或把需要的预览域名逐个加入。

---

## 6. 自定义域名

1. Cloudflare Pages → 项目 → **Custom domains**。
2. 添加你的域名，例如：

```text
read.example.com
```

3. 按提示在 Cloudflare DNS 添加 CNAME。
4. 生效后，把 Render 的 CORS 改成：

```dotenv
CORS_ALLOW_ORIGIN=https://read.example.com
```

---

## 7. 常见问题

| 现象 | 处理 |
| --- | --- |
| 构建失败：找不到 `dist` | Build output directory 必须是 `dist` |
| 构建失败：找不到 `app/index.html` | Root directory 必须留空，不能填 `app` |
| 页面 404 / API 请求发到 Pages | `ECHOREAD_API_BASE` 没配置或构建后没重新部署 |
| 浏览器 CORS 报错 | Render 的 `CORS_ALLOW_ORIGIN` 不包含 Pages 域名 |
| 页面能开但朗读没声音 | 未配置腾讯云时使用浏览器语音，确认浏览器有英文语音包 |
| 构建报 Node 版本错误 | 环境变量加 `NODE_VERSION=20` |
| 修改 API 地址不生效 | Cloudflare 需要重新触发一次部署 |

---

## 8. Vercel 和 Cloudflare Pages 怎么选

| 对比 | Vercel | Cloudflare Pages |
| --- | --- | --- |
| 静态前端 | 支持 | 支持 |
| GitHub 自动部署 | 支持 | 支持 |
| 构建命令 | `npm run build` | `npm run build` |
| 输出目录 | `dist` | `dist` |
| Vercel 登录困难 | — | 可改用 Cloudflare |
| 后端 | 需要 Render | 同样需要 Render |

当前登录不了 Vercel 不影响项目代码，直接用 Cloudflare Pages 即可。
