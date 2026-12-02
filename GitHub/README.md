# 声页 EchoRead · 英文文本转语音朗读平台

一个可直接运行的英文朗读练习网页：粘贴英文文本 → 生成朗读音频 → 逐句点读、整篇连读、点击任意单词查看音标 / 词性 / 释义 / 搭配 / 例句，并可分别试听英式、美式发音。

前端是原生 HTML / CSS / JavaScript，后端是**零第三方依赖的 Python 标准库 HTTP 服务**。本地运行不需要 Node、npm、Flask 或数据库；只有 Vercel 静态构建会用到仓库里的 Node 脚本（用于注入 API 地址）。

![声页 EchoRead 界面预览](docs/preview.png)

> **长期稳定版**：纯静态版，不需要后端/API Key/Render，使用浏览器语音，可直接部署到 GitHub Pages。  
> 详见 [DEPLOY_GITHUB_PAGES.md](DEPLOY_GITHUB_PAGES.md)。
>
> 需要腾讯云 TTS 时：Vercel / Cloudflare Pages + Render，见 [DEPLOY_VERCEL_RENDER.md](DEPLOY_VERCEL_RENDER.md) 与 [DEPLOY_CLOUDFLARE_RENDER.md](DEPLOY_CLOUDFLARE_RENDER.md)。

---

## 1. 功能一览

| 功能 | 说明 |
| --- | --- |
| 整篇生成 | 粘贴最多 5,000 字符英文，点击「生成朗读」 |
| 英式 / 美式 | 页面顶部切换；云端模式映射到不同 TTS 音色，浏览器模式使用 `en-GB` / `en-US` |
| 点读模式 | 点击任意句子，只朗读该句 |
| 连续播放 | 从当前句开始，一直读到全文结尾 |
| 句子级缓存 | 每句单独缓存为 MP3；修改一句，只重合成这一句 |
| 单词卡片 | 音标、词性、中文释义、常用搭配、例句；支持英美发音试听 |
| 本地词库 | 约 5,000 个常用词离线释义 + 27 个精选词卡（含中文例句与搭配） |
| 在线补全 | 非常用词自动向 Free Dictionary API / Datamuse 补充例句和搭配，并缓存 |
| 浏览器语音兜底 | 不配置任何密钥也能完整体验（使用浏览器自带的 `speechSynthesis`） |
| 音频 Range | 支持拖动进度、断点续传式读取 |
| 跨域 | 默认 `CORS_ALLOW_ORIGIN=*`，已取消域名白名单 |
| 分离部署 | 提供 Vercel / Cloudflare Pages 前端构建配置 + Render Blueprint |
| 纯静态模式 | `npm run build:static`，可部署 GitHub Pages；无后端、无 API Key |
| 响应式 | 桌面双栏、移动端单词卡自动变为底部抽屉 |

---

## 2. 30 秒跑起来（无需 API Key）

要求：**Python 3.10+**（Windows / macOS / Linux 均可）。

```bash
cd 项目目录
python -u server.py
```

然后打开：

```text
http://127.0.0.1:8000
```

Windows 也可以直接双击 `run.bat`。

首次打开会看到「浏览器语音 · 演示模式」：

- 不需要任何密钥；
- 点击「生成朗读」即可播放；
- 英式 / 美式使用浏览器系统语音（Chrome / Edge 自带 `en-GB`、`en-US`）；
- 单词卡、点读、连读、缓存 UI 都能完整体验；
- 浏览器模式下音频由浏览器合成，**不会写入服务端 MP3 缓存**。

> 浏览器语音的音色取决于操作系统 / 浏览器安装的语音包。Edge 通常有较自然的在线神经语音；Chrome 可使用系统语音。页面会显示当前选中的语音名称。

---

## 3. 接入腾讯云语音合成（正式模式）

### 3.1 开通语音合成服务

1. 注册并完成腾讯云实名认证：<https://cloud.tencent.com/>
2. 打开语音合成控制台：<https://console.cloud.tencent.com/tts>
3. 按页面提示**开通语音合成服务**。新用户通常有免费额度或体验资源包，具体以控制台活动 / 计费页为准。
4. 在控制台的「音色列表 / 合成音频」页面试听后，记下要用的英文音色 ID。

参考文档：

- 基础语音合成 API：<https://cloud.tencent.com/document/api/1073/37995>
- 音色列表：<https://cloud.tencent.com/document/product/1073/92668>
- 访问管理（TTS 权限）：<https://cloud.tencent.com/document/product/598/98190>

### 3.2 创建 API 密钥

1. 打开访问管理 → API 密钥管理：<https://console.cloud.tencent.com/cam/capi>
2. 点击「新建密钥」，得到 `SecretId` 和 `SecretKey`。
3. 生产环境不建议直接用主账号密钥。推荐：
   - 创建**子用户**，开启「编程访问」；
   - 在 CAM 策略中授予语音合成（TTS）相关权限，至少允许调用 `TextToVoice`；
   - 将子用户的 `SecretId` / `SecretKey` 填入 `.env`。
4. **SecretKey 只放服务端**。本项目的前端 JS 永远不会接触密钥。

### 3.3 填写 `.env`

复制示例文件：

```bash
# Windows PowerShell
Copy-Item .env.example .env

# macOS / Linux
cp .env.example .env
```

编辑 `.env`：

```dotenv
TTS_PROVIDER=auto

TENCENT_SECRET_ID=你的SecretId
TENCENT_SECRET_KEY=你的SecretKey
TENCENT_REGION=ap-guangzhou

# 英文音色（可在控制台试听后替换）
TENCENT_VOICE_UK=501008
TENCENT_VOICE_US=101050

# 已取消域名白名单；如需限制改成具体来源
CORS_ALLOW_ORIGIN=*
```

重启服务：

```bash
python -u server.py
```

健康检查：

```bash
curl http://127.0.0.1:8000/api/health
```

看到 `"provider": "tencent"` 且 `"configured": true` 即接入成功。页面右上角会变为「腾讯云 TTS · 已连接」。

### 3.4 关于英式 / 美式音色（重要）

腾讯云官方英文音色主要有：

| 音色 ID | 名称 | 类型 |
| --- | --- | --- |
| `501008` | WeJames | 外语男声，大模型音色 |
| `501009` | WeWinny | 外语女声，大模型音色 |
| `101050` | WeJack | 英文男声，精品音色 |
| `101051` | WeRose | 英文女声，精品音色 |

官方文档**没有明确标注英式 / 美式口音**。本项目默认：

- 英式 → `501008`（WeJames）
- 美式 → `101050`（WeJack）

这只是便于区分的默认映射。请务必在腾讯云控制台试听，然后按自己的听感修改：

```dotenv
TENCENT_VOICE_UK=501008
TENCENT_VOICE_US=101050
# 仅影响页面展示名称，可选
TENCENT_VOICE_UK_NAME=WeJames
TENCENT_VOICE_US_NAME=WeJack
```

如果你对英 / 美口音的纯正度要求很高，可以：

1. 不配置腾讯云，使用浏览器语音演示模式（系统 `en-GB` / `en-US` 音色区分明确）；或
2. 在 `server.py` 的 `TencentTTS` 旁边增加 Azure Speech 等支持 `en-GB-*` / `en-US-*` 神经音色的 provider；前端和缓存接口无需改动。

---

## 4. 页面怎么用

1. **输入 / 粘贴英文**：默认已填入一段示例文本，可直接点击「生成朗读」。
2. **选择发音**：英式 / 美式。切换后需要重新生成音频（已缓存的句子会秒回）。
3. **生成朗读**：后端按句切分，逐句调用 TTS，返回每句音频 URL。
4. **点读模式**：点击句子或句子左侧的小播放按钮，只读这一句。
5. **连续模式**：从当前句开始顺序读完整篇；顶部播放键从当前句继续，进度条可拖动。
6. **点单词**：任意英文单词会弹出词卡：
   - 英式 / 美式音标与试听；
   - 词性 + 中文释义；
   - 常用搭配；
   - 例句（精选词卡带中文翻译）；
   - 词形变化（若词库有）。
7. **速度 / 音量**：0.75× ~ 1.5×，实时生效。

快捷键：`Space` 播放 / 暂停，`Esc` 关闭词卡或说明弹窗。

---

## 5. 项目结构

```text
.
├── server.py                 # 后端：HTTP、切句、腾讯云签名、缓存、词典、静态文件
├── app/
│   ├── index.html            # 页面结构
│   ├── styles.css            # 视觉与响应式
│   ├── app.js                # 播放器、点读、单词卡、交互
│   └── favicon.svg
├── data/
│   └── lexicon.json          # 5,000 常用词：音标 + 中文释义（MIT 数据）
├── docs/
│   └── preview.png           # 界面预览
├── .github/workflows/
│   └── pages.yml             # GitHub Pages 自动部署
├── scripts/
│   ├── vercel-build.mjs      # 构建：注入 API 地址 / 静态模式
│   └── build-static.mjs      # 纯静态构建入口
├── cache/                    # 运行时生成
│   ├── audio/                # <sha256>.mp3 句子音频
│   └── dictionary/           # 词卡查询结果缓存
├── DEPLOY_GITHUB_PAGES.md    # 纯静态版 / 长期稳定部署指南
├── DEPLOY_VERCEL_RENDER.md   # Vercel + Render 分离部署详细指南
├── DEPLOY_CLOUDFLARE_RENDER.md # Cloudflare Pages + Render 指南
├── package.json              # 仅用于 Vercel 静态构建
├── vercel.json               # Vercel 构建配置
├── render.yaml               # Render Blueprint
├── .env.example
├── requirements.txt          # 仅说明零第三方依赖
├── run.bat / run.sh
├── Dockerfile
├── docker-compose.yml
└── README.md
```

### 数据来源与许可

- `data/lexicon.json` 来自 [FirepadCN/pocket_dict_5000](https://github.com/FirepadCN/pocket_dict_5000)（MIT），其数据由 [ECDICT](https://github.com/skywind3000/ECDICT)（MIT）提取。
- 在线例句来自 [Free Dictionary API](https://dictionaryapi.dev/)（Wiktionary，CC BY-SA 3.0）。
- 在线搭配来自 [Datamuse API](https://www.datamuse.com/api/)。
- 项目代码可自由修改、二次分发；上述数据请同时遵守各自许可。

---

## 6. 后端接口

### `GET /api/health`

返回当前 provider、音色、缓存统计。

```json
{
  "ok": true,
  "provider": "tencent",
  "configured": true,
  "voices": {
    "uk": { "voiceId": "501008", "voiceName": "WeJames" },
    "us": { "voiceId": "101050", "voiceName": "WeJack" }
  },
  "cache": { "audioFiles": 12, "audioBytes": 345678, "audioHuman": "337.6 KB" },
  "cors": { "allowOrigin": "*", "publicBaseUrl": null }
}
```

### `POST /api/split`

只切句，不合成。用于页面实时预览。

```json
{ "text": "The quiet power of small habits is easy to underestimate." }
```

返回：

```json
{
  "segments": [
    { "index": 0, "paragraph": 0, "text": "The quiet power...", "chars": 57, "wordCount": 10 }
  ],
  "count": 1
}
```

### `POST /api/tts`

```json
{ "text": "Your English text...", "accent": "uk" }
```

`accent` 只能是 `uk` / `us`。返回：

```json
{
  "provider": "tencent",
  "segments": [
    {
      "index": 0,
      "paragraph": 0,
      "text": "The quiet power...",
      "url": "/audio/4f2c....mp3",
      "cached": true,
      "chars": 57
    }
  ],
  "stats": { "segments": 1, "cached": 1, "generated": 0, "chars": 57 }
}
```

浏览器语音模式下 `url` 为 `null`，`provider` 为 `browser`，由前端使用 `speechSynthesis` 播放。

### `POST /api/tts/word`

```json
{ "word": "habit", "accent": "us" }
```

返回单个单词的音频 URL，缓存逻辑与句子一致。

### `GET /api/dictionary?word=habit`

返回词卡数据；优先本地精选词卡，其次 5,000 常用词库，最后在线词典补全。

### `GET /audio/<sha256>.mp3`

音频文件。支持 `Range` 请求，`Cache-Control: public, max-age=31536000, immutable`。

### 跨域响应头

所有响应默认带有：

```text
Access-Control-Allow-Origin: *
Access-Control-Allow-Methods: GET, POST, HEAD, OPTIONS
Access-Control-Allow-Headers: Content-Type, Range, If-Range
Access-Control-Expose-Headers: Content-Range, Content-Length, Accept-Ranges
```

`OPTIONS` 预检返回 `204`。如不希望完全放开，把 `CORS_ALLOW_ORIGIN` 改成具体来源即可。

---

## 7. 缓存设计

- 句子先归一化空白，再计算：

  ```text
  sha256("tencent|version|region|voiceId|modelType|sampleRate|codec|normalizedText")
  ```

- 文件存到 `cache/audio/<hash>.mp3`。
- 同一句、同一音色、同一参数再次请求时直接命中，不调用腾讯云，不重复计费。
- 文本中只改一句时，其他句子仍命中缓存。
- 腾讯云基础语音合成单次英文上限为 500 个字母；后端按约 420 字符切句，避免超限。
- `CACHE_MAX_MB` 控制音频缓存上限（默认 512 MB）；超过后按修改时间删除旧文件。
- 词典结果缓存在 `cache/dictionary/`，减少在线查询。

清空缓存：

```bash
# Windows PowerShell
Remove-Item -Recurse -Force cache\audio, cache\dictionary

# macOS / Linux
rm -rf cache/audio cache/dictionary
```

---

## 8. 部署

### 8.1 Windows 本机

```bat
run.bat
```

Linux / macOS 首次运行前：

```bash
chmod +x run.sh
./run.sh
```

或：

```powershell
python -u server.py
```

### 8.2 Linux 服务器（systemd）

```bash
sudo mkdir -p /opt/echoread
sudo cp -r . /opt/echoread
cd /opt/echoread
sudo python3 -m venv .venv
# 无需 pip install；venv 仅用于隔离
sudo cp .env.example .env
sudo nano .env
```

`/etc/systemd/system/echoread.service`：

```ini
[Unit]
Description=EchoRead English TTS
After=network.target

[Service]
WorkingDirectory=/opt/echoread
EnvironmentFile=/opt/echoread/.env
ExecStart=/opt/echoread/.venv/bin/python -u /opt/echoread/server.py
Restart=always
RestartSec=3
User=www-data

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now echoread
sudo systemctl status echoread
```

记得 `.env` 中：

```dotenv
HOST=0.0.0.0
PORT=8000
```

### 8.3 Docker / Docker Compose

```bash
cp .env.example .env
# 编辑 .env，填腾讯云密钥
docker compose up -d --build
```

打开 `http://服务器IP:8000`。音频缓存通过 `./cache` 挂载持久化。

### 8.4 Nginx 反向代理 + HTTPS

```nginx
server {
    listen 80;
    server_name read.example.com;

    client_max_body_size 2m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 180s;
    }
}
```

用 Certbot 或云厂商证书配置 HTTPS。生产环境建议：

- 加登录 / 邀请码或内网访问限制；
- 在 Nginx 层加 `limit_req` 限流；
- 不要把 `TENCENT_SECRET_KEY` 写进前端或提交到 Git；
- 定期清理 `cache/audio`；
- 关注腾讯云 TTS 并发 / 字符配额。

---

### 8.5 纯静态版：GitHub Pages（长期稳定，推荐）

不需要后端、Render、API Key 或银行卡：

```bash
npm run build:static
```

推送到 GitHub 后，在仓库 **Settings → Pages → Source** 选择 **GitHub Actions**，工作流会自动发布到：

```text
https://<用户名>.github.io/<仓库名>/
```

完整步骤见 **[DEPLOY_GITHUB_PAGES.md](DEPLOY_GITHUB_PAGES.md)**。

### 8.6 Vercel 前端 + Render 后端（需要腾讯云 TTS）

完整步骤、环境变量、跨域和域名白名单说明见：

**[DEPLOY_VERCEL_RENDER.md](DEPLOY_VERCEL_RENDER.md)**

仓库已提供：

- `vercel.json`：Vercel 构建到 `dist/`
- `package.json` + `scripts/vercel-build.mjs`：把 `ECHOREAD_API_BASE` 注入前端 meta
- `render.yaml`：Render Blueprint

---

## 9. 自定义词卡

`server.py` 内置 27 个精选词卡，覆盖示例文本中的重点词。也可以在 `data/dictionary.json` 覆盖 / 新增：

```json
{
  "words": {
    "serendipity": {
      "phonetics": { "uk": "/ˌserənˈdɪpəti/", "us": "/ˌserənˈdɪpəti/" },
      "meanings": [
        { "pos": "n.", "def": "意外发现美好事物的运气；机缘巧合" }
      ],
      "phrases": [
        { "en": "pure serendipity", "zh": "纯粹的意外之喜" }
      ],
      "examples": [
        {
          "en": "Finding that little bookshop was pure serendipity.",
          "zh": "发现那家小书店纯属机缘巧合。"
        }
      ]
    }
  }
}
```

服务启动时会自动合并该文件（同名词条会覆盖内置词卡）。

`data/lexicon.json` 是 5,000 常用词的基础词库，字段：

```json
{
  "words": {
    "habit": {
      "word": "habit",
      "phonetic": "/ˈhæbit/",
      "translation": "n. 习惯, 嗜好, 习性；vt. 使穿衣",
      "exchange": ""
    }
  }
}
```

在线词典开关：

```dotenv
ONLINE_DICTIONARY=0
```

关闭后完全离线，但非常用词的搭配和例句会使用基础自动示例。

---

## 10. 常见问题

| 现象 | 排查 |
| --- | --- |
| 页面能打开但「生成朗读」报 503 | 没配腾讯云但 `TTS_PROVIDER=tencent`。改成 `auto` 或填密钥 |
| `AuthFailure.SignatureFailure` | 检查 SecretId / SecretKey 是否复制完整、服务器时间是否准确（误差需在 5 分钟内） |
| `UnsupportedOperation.ServerNotOpen` | 腾讯云控制台尚未开通语音合成服务 |
| `InvalidParameterValue.VoiceType` | `.env` 中的音色 ID 不可用；到控制台复制有效 ID，或换回 `501008` / `101050` |
| 腾讯云返回 403 / 欠费 | 检查免费额度、资源包、账户状态 |
| 浏览器模式没有声音 | 点击页面播放键；检查系统是否安装英文语音；Chrome 需用户手势后才能播放 |
| 单词卡没有例句 | 该词不在精选词卡 / 在线词典未返回例句；可自己在 `data/dictionary.json` 补充 |
| 粘贴按钮不可用 | Clipboard API 需要 HTTPS 或 localhost；可用 `Ctrl / Cmd + V` |
| 修改文本后播放键无反应 | 文本已修改，需要重新点击「生成朗读」；未改动的句子会走缓存 |
| 进度条总时长不准 | 音频元数据加载前使用字符数估算，加载完成后会自动校正 |

---

## 11. 安全与隐私说明

- 腾讯云密钥只在服务端读取；前端请求不包含任何密钥。
- 英文文本会发送到腾讯云 TTS（仅云端模式）；单词会发送到在线词典（仅未关闭在线补全时）。
- 音频与词卡缓存保存在本机 `cache/`，不会上传到第三方。
- 本项目没有用户系统；公网部署请自行加访问控制、HTTPS 和限流。
- `.env` 已在 `.gitignore` / `.dockerignore` 中排除。

### 跨域 / 域名白名单

本项目已按需求**取消域名白名单**：

```dotenv
CORS_ALLOW_ORIGIN=*
```

- `*` 表示任意来源都可以调用 `/api/*`、读取 `/audio/*`；
- 可以填英文逗号分隔的多个精确来源，例如 `https://a.vercel.app,https://read.example.com`；
- 同时支持 `OPTIONS` 预检和 `Range` 请求；
- 如果前端和 API 不在同一个域名：
  1. 在 `app/index.html` 的 meta 中填入 API 地址：

  ```html
  <meta name="echoread-api-base" content="https://tts.example.com">
  ```

  2. 在服务端 `.env` 中设置音频绝对地址前缀：

  ```dotenv
  PUBLIC_BASE_URL=https://tts.example.com
  ```

  这样 `/api/*` 请求会发往 API 域名，`/api/tts` 返回的音频地址也会是绝对地址。

> 安全提醒：放开跨域后，任何网站都可以消耗你的 TTS 配额。正式公网部署请务必加 Nginx 限流、登录鉴权或 API Key 校验；如果不需要完全放开，把 `CORS_ALLOW_ORIGIN` 改成具体来源即可恢复白名单。

---

## 12. 参考链接

- 腾讯云语音合成控制台：<https://console.cloud.tencent.com/tts>
- 基础语音合成 API 文档：<https://cloud.tencent.com/document/api/1073/37995>
- 腾讯云音色列表：<https://cloud.tencent.com/document/product/1073/92668>
- 腾讯云 API 密钥：<https://console.cloud.tencent.com/cam/capi>
- 腾讯云 TTS 访问管理：<https://cloud.tencent.com/document/product/598/98190>
- Free Dictionary API：<https://dictionaryapi.dev/>
- Datamuse API：<https://www.datamuse.com/api/>
- ECDICT：<https://github.com/skywind3000/ECDICT>
