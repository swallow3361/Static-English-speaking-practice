# Vercel 前端 + Render 后端部署指南

本项目已经把前后端拆成两部分：

```text
Vercel（静态前端）                         Render（Python 后端）
┌─────────────────────────┐   HTTPS   ┌──────────────────────────────┐
│ app/index.html          │  ───────▶ │ server.py                    │
│ app/app.js              │           │ /api/health /api/split       │
│ app/styles.css          │           │ /api/tts /api/dictionary     │
└─────────────────────────┘           │ /audio/<hash>.mp3            │
                                      └──────────────┬───────────────┘
                                                     │ HTTPS
                                                     ▼
                                       腾讯云 TTS / 在线词典
```

前端只负责显示和播放；腾讯云密钥只放在 Render 的环境变量里，Vercel 前端永远不会接触密钥。

---

## 0. 先理解两个域名

部署完成后你会得到两个地址：

```text
前端：https://your-app.vercel.app
后端：https://echoread-api.onrender.com
```

- Vercel 前端通过 `ECHOREAD_API_BASE` 找到 Render 后端；
- Render 后端通过 `PUBLIC_BASE_URL` 返回绝对音频地址；
- 两边通过 CORS 通信，默认已放开（`CORS_ALLOW_ORIGIN=*`）。

---

## 1. Render 部署后端

### 方式 A：Blueprint（推荐，仓库里已提供 `render.yaml`）

1. 把整个项目推到 GitHub / GitLab / Bitbucket。
2. 登录 [Render Dashboard](https://dashboard.render.com/)。
3. 点击 **New +** → **Blueprint**。
4. 选择仓库，Render 会读取根目录的 `render.yaml`。
5. 按提示填写两个 Secret：
   - `TENCENT_SECRET_ID`
   - `TENCENT_SECRET_KEY`
6. 点击 **Apply / Deploy**。
7. 等待构建完成，记下服务地址，例如：

```text
https://echoread-api.onrender.com
```

8. 打开健康检查：

```text
https://echoread-api.onrender.com/api/health
```

看到 `"provider": "tencent"` 且 `"configured": true` 即成功。首次启动如果还是 `browser`，检查 `TTS_PROVIDER` 和密钥是否填对。

### 方式 B：手动创建 Web Service

1. Render Dashboard → **New +** → **Web Service**。
2. 连接代码仓库。
3. 填写：

| 配置项 | 值 |
| --- | --- |
| Name | `echoread-api` |
| Language / Runtime | `Python` |
| Region | 选离你近的，例如 Singapore |
| Branch | `main` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python -u server.py` |
| Health Check Path | `/api/health` |
| Plan | Free（测试）或 Starter（稳定） |

4. **Advanced → Environment Variables** 添加：

```dotenv
HOST=0.0.0.0
TTS_PROVIDER=auto

TENCENT_SECRET_ID=你的SecretId
TENCENT_SECRET_KEY=你的SecretKey
TENCENT_REGION=ap-guangzhou

TENCENT_VOICE_UK=501008
TENCENT_VOICE_US=101050
TENCENT_VOICE_UK_NAME=WeJames
TENCENT_VOICE_US_NAME=WeJack

CORS_ALLOW_ORIGIN=*
PUBLIC_BASE_URL=https://echoread-api.onrender.com

ONLINE_DICTIONARY=1
CACHE_MAX_MB=512
```

5. 点击 **Create Web Service**。
6. 构建日志出现 `EchoRead - English Reading Studio` 和 `Local URL http://0.0.0.0:...` 即可。

> `PORT` 由 Render 自动注入，不要写死。`HOST=0.0.0.0` 必须设置，否则 Render 无法从公网访问。

### Render 自动识别

代码会在 Render 环境自动处理两件事：

```python
HOST = 0.0.0.0                  # 检测到 RENDER_EXTERNAL_URL 时
PUBLIC_BASE_URL = RENDER_EXTERNAL_URL  # 未显式设置时
```

所以即使不写 `PUBLIC_BASE_URL`，Render 通常也能返回正确的绝对音频地址。仍建议显式设置，避免平台变量变化。

### 缓存与免费实例

- 免费 Render 实例的磁盘是**临时的**：重新部署、重启、休眠唤醒后 `cache/` 可能丢失。
- 免费实例长时间无请求会休眠，首次访问有冷启动等待，这是正常现象。
- 如果需要持久缓存，升级实例并挂载 **Disk**：
  - Mount Path：`/var/data`
  - 环境变量：`CACHE_DIR=/var/data/echoread-cache`
- 即使没有持久磁盘，句子级缓存在当前实例生命周期内仍然有效。

---

## 2. Vercel 部署前端

仓库已经包含：

```text
vercel.json
package.json
scripts/vercel-build.mjs
```

构建脚本会把 `app/` 复制到 `dist/`，并把 `ECHOREAD_API_BASE` 注入到 `app/index.html` 的 meta 标签中。

### 步骤

1. 登录 [Vercel Dashboard](https://vercel.com/dashboard)。
2. 点击 **Add New** → **Project**。
3. 导入同一个代码仓库。
4. 保持 **Root Directory** 为仓库根目录（不要改成 `app`）。
5. Framework Preset 选 **Other**。
6. Build Command：`npm run build`
7. Output Directory：`dist`
8. Install Command：`npm install`（默认即可）
9. 在 **Environment Variables** 添加（Environment 勾选 Production、Preview、Development）：

```dotenv
ECHOREAD_API_BASE=https://echoread-api.onrender.com
```

10. 点击 **Deploy**。
11. 打开 Vercel 域名，例如：

```text
https://your-app.vercel.app
```

> `ECHOREAD_API_BASE` 是在构建时注入到 `index.html` 的，修改后必须在 Vercel 里重新 **Redeploy** 才会生效。

### 验证前端是否拿到后端地址

在浏览器开发者工具中打开 `index.html`，确认：

```html
<meta name="echoread-api-base" content="https://echoread-api.onrender.com">
```

或者直接看 Network：

- `/api/health` 请求应该发往 `echoread-api.onrender.com`；
- `/api/tts` 返回的 `url` 应该是 `https://echoread-api.onrender.com/audio/...`。

### 如果不用自动构建

也可以不用 `vercel.json`：

- Vercel 项目 **Root Directory** 设为 `app`；
- Framework 选 **Other**；
- Build Command 留空；
- Output Directory 留空/`.`；
- 手动把 `app/index.html` 的 meta 改成 Render 地址。

这种方式更简单，但每次切换后端地址都要改源码；推荐使用上面的自动构建。

---

## 2.1 如果登录不了 Vercel：改用 Cloudflare Pages

Cloudflare Pages 可以托管同一个静态前端，构建命令和输出目录完全一样：

```text
Build command: npm run build
Output directory: dist
Environment: ECHOREAD_API_BASE=https://你的-render-服务.onrender.com
```

完整步骤见 [DEPLOY_CLOUDFLARE_RENDER.md](DEPLOY_CLOUDFLARE_RENDER.md)。

---

## 3. API Key 通过环境变量配置

### 3.1 本地开发

复制模板：

```powershell
Copy-Item .env.example .env
```

```dotenv
TTS_PROVIDER=auto
TENCENT_SECRET_ID=你的SecretId
TENCENT_SECRET_KEY=你的SecretKey
TENCENT_REGION=ap-guangzhou
TENCENT_VOICE_UK=501008
TENCENT_VOICE_US=101050
```

`server.py` 启动时会读取 `.env`，且**已存在的系统环境变量优先**，不会覆盖 Render/Vercel 注入的值。

### 3.2 Render 生产环境

在 Render 服务页：

**Environment → Add Environment Variable**

| Key | Value | Secret |
| --- | --- | --- |
| `TENCENT_SECRET_ID` | 你的 SecretId | 是 |
| `TENCENT_SECRET_KEY` | 你的 SecretKey | 是 |
| `TTS_PROVIDER` | `auto` 或 `tencent` | 否 |
| `TENCENT_REGION` | `ap-guangzhou` | 否 |
| `TENCENT_VOICE_UK` | `501008` | 否 |
| `TENCENT_VOICE_US` | `101050` | 否 |
| `CORS_ALLOW_ORIGIN` | `*` 或 Vercel 域名 | 否 |
| `PUBLIC_BASE_URL` | `https://echoread-api.onrender.com` | 否 |

Render 会自动重启服务。修改密钥后，打开 `/api/health` 确认：

```json
{
  "provider": "tencent",
  "configured": true
}
```

### 3.3 哪些变量绝对不能放前端

不要把以下变量放进 Vercel：

```text
TENCENT_SECRET_ID
TENCENT_SECRET_KEY
```

也不要使用 `NEXT_PUBLIC_*`、`VITE_*` 等会被打包进浏览器的前缀。前端只需要：

```text
ECHOREAD_API_BASE=https://echoread-api.onrender.com
```

这是一个公开地址，不是密钥。

### 3.4 轮换密钥

如果密钥泄露：

1. 腾讯云 CAM → API 密钥管理，禁用旧密钥并新建一对；
2. 更新 Render 的 `TENCENT_SECRET_ID` / `TENCENT_SECRET_KEY`；
3. 重新部署或等待自动重启；
4. 检查腾讯云费用和调用记录。

---

## 4. 域名白名单怎么配置

这里要区分三种“白名单”。

### 4.1 EchoRead 自己的跨域白名单（CORS）

本项目默认：

```dotenv
CORS_ALLOW_ORIGIN=*
```

表示任意域名都可以调用 `/api/*` 和读取 `/audio/*`。

如果想限制为 Vercel 前端，改成：

```dotenv
CORS_ALLOW_ORIGIN=https://your-app.vercel.app
```

如果同时有正式域名、预览域名、多个环境，用英文逗号分隔：

```dotenv
CORS_ALLOW_ORIGIN=https://read.example.com,https://your-app.vercel.app,https://echoread-git-main-yourname.vercel.app
```

- 支持多个**精确来源**；
- 不支持 `https://*.vercel.app` 这种通配子域；
- 如果 Vercel 每次 Preview 都生成随机域名，要么把每个域名加进去，要么暂时保留 `*`；
- 修改后 Render 会自动重启，无需改前端代码。

配置后可以用 curl 验证：

```bash
curl -i -X OPTIONS https://echoread-api.onrender.com/api/tts \
  -H "Origin: https://your-app.vercel.app" \
  -H "Access-Control-Request-Method: POST"
```

期望看到：

```text
HTTP/2 204
access-control-allow-origin: https://your-app.vercel.app
```

如果 `Access-Control-Allow-Origin` 缺失，说明该来源不在白名单里。

### 4.2 腾讯云 TTS 有“域名白名单”吗？

腾讯云基础语音合成 API **没有浏览器域名白名单**。阿里云智能语音交互同样是 AccessKey 鉴权，通常也不是按前端域名限制。腾讯云的鉴权方式是：

```text
SecretId + SecretKey + TC3-HMAC-SHA256 签名
```

请求从 **Render 后端** 发往：

```text
https://tts.tencentcloudapi.com
```

浏览器不直接访问腾讯云，所以不存在“把 Vercel 域名加到腾讯云 TTS 白名单”这种配置。

腾讯云真正可能限制的是**来源 IP / VPC**：

- 腾讯云 CAM 支持“密钥网络访问限制”；
- 可以限制某个 SecretId 只能从指定公网 IP/CIDR 或指定 VPC 调用；
- 这是 IP 白名单，不是域名白名单；
- 该功能可能需要申请开通；如果控制台看不到入口，提交腾讯云工单申请。

参考：

- [腾讯云基础语音合成 API](https://cloud.tencent.com/document/api/1073/37995)
- [密钥级密钥网络访问限制](https://cloud.tencent.com/document/product/598/138437)
- [访问密钥网络访问限制概述](https://cloud.tencent.com/document/product/598/131331)

### 4.3 如果腾讯云密钥开了 IP 白名单

Render 免费实例的**出站 IP 默认是共享/动态的**，不能直接填一个固定 IP。两种做法：

1. **不开启**腾讯云的密钥 IP 限制（最简单，推荐先用这种方式）；
2. 使用 Render 的固定出站 IP 能力（例如 Dedicated IPs，具体以 Render 套餐为准），把固定 IP 加入腾讯云密钥的公网策略；
3. 或者用一台固定公网 IP 的服务器/NAT 网关做出口，再让 Render 走该出口（架构更复杂）。

如果开了 IP 白名单但没有加入 Render 出口 IP，腾讯云会返回鉴权/网络拒绝，典型表现是 TTS 全部失败，而 `/api/health` 仍然显示已配置。

### 4.4 企业防火墙 / 出站域名白名单

如果 Render 所在网络或企业代理限制出站域名，需要放行：

```text
tts.tencentcloudapi.com:443
api.dictionaryapi.dev:443
api.datamuse.com:443
```

只使用本地词库、不需要在线词典时，可以设置：

```dotenv
ONLINE_DICTIONARY=0
```

这样只需要放行腾讯云 TTS 域名。

---

## 5. 推荐部署顺序

1. **先部署 Render 后端**，拿到 `https://echoread-api.onrender.com`；
2. 配置腾讯云密钥，确认 `/api/health` 返回 `provider=tencent`；
3. **再部署 Vercel 前端**，设置 `ECHOREAD_API_BASE`；
4. 打开 Vercel 页面，生成一段示例朗读；
5. 回到 Render，把 `CORS_ALLOW_ORIGIN` 从 `*` 改成 Vercel 正式域名；
6. 重新测试点读、连读、单词卡发音。

---

## 6. 常见问题

| 现象 | 排查 |
| --- | --- |
| Vercel 页面能打开，但请求 404/网络错误 | `ECHOREAD_API_BASE` 没填或填错；检查构建后的 meta 标签 |
| 浏览器控制台 CORS 报错 | Render 的 `CORS_ALLOW_ORIGIN` 不包含当前 Vercel 域名 |
| 图片/音频跨域失败 | 设置 `PUBLIC_BASE_URL` 为 Render 地址，重新部署后端 |
| Render 启动后无法访问 | 没设 `HOST=0.0.0.0`，或 Start Command 写错 |
| Render 健康检查失败 | 检查 Start Command 是否为 `python -u server.py` |
| `/api/health` 显示 browser | 没填腾讯云密钥，或 `TTS_PROVIDER` 还是 `browser` |
| 腾讯云返回 SecretIdNotFound | SecretId 填错/已删除，或复制了多余空格 |
| 腾讯云返回签名失败 | 服务器时间不准、SecretKey 错误、密钥被禁用 |
| 免费 Render 第一次打开很慢 | 免费实例休眠后的冷启动，等待几十秒 |
| 重启后缓存没了 | 免费实例磁盘是临时的；挂载 Disk 并设置 `CACHE_DIR` |
| Vercel Preview 域名 CORS 失败 | 把 Preview 域名加入 `CORS_ALLOW_ORIGIN`，或暂时使用 `*` |

---

## 7. 最小验证命令

```bash
# 后端健康
curl https://echoread-api.onrender.com/api/health

# 切句
curl -X POST https://echoread-api.onrender.com/api/split \
  -H "Content-Type: application/json" \
  -d '{"text":"Small habits matter. Consistency wins."}'

# 跨域预检
curl -i -X OPTIONS https://echoread-api.onrender.com/api/tts \
  -H "Origin: https://your-app.vercel.app" \
  -H "Access-Control-Request-Method: POST"

# 词卡
curl "https://echoread-api.onrender.com/api/dictionary?word=habit"
```

如果以上都正常，再回到 Vercel 页面做完整交互测试。
