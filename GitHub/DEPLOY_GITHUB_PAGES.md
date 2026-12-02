# 纯静态版部署（GitHub Pages / Cloudflare Pages）

这个版本不依赖 Python 后端、Render、Vercel，也不需要绑定银行卡。

```text
浏览器
├── 页面：GitHub Pages / Cloudflare Pages
├── 朗读：speechSynthesis（浏览器自带英文语音）
├── 词典：data/dictionary.json + data/lexicon.json
└── 缓存：浏览器本地，无服务器缓存
```

适合长期稳定展示和个人使用。代价是朗读音色取决于浏览器/操作系统，不使用腾讯云 TTS。

---

## 1. 项目里新增了什么

- `app/index.html` 增加 `echoread-mode` 标记；
- `app/app.js` 支持静态模式：
  - 本地切句；
  - 本地词库；
  - 浏览器语音朗读；
- `data/dictionary.json`：精选词卡；
- `scripts/build-static.mjs`：静态构建；
- `.github/workflows/pages.yml`：GitHub Pages 自动部署。

---

## 2. 本地验证静态版

```bash
node scripts/build-static.mjs
python -m http.server 8020 --directory dist
```

打开：

```text
http://127.0.0.1:8020/
```

应该看到右上角：

```text
纯静态版 · 浏览器语音
```

点击「生成朗读」、句子、单词，都应正常工作。

---

## 3. 部署到 GitHub Pages（推荐）

### 3.1 推送代码

确认仓库里有：

```text
app/
data/dictionary.json
data/lexicon.json
scripts/build-static.mjs
scripts/vercel-build.mjs
package.json
.github/workflows/pages.yml
```

然后在 Codespace 或本地：

```bash
git add .
git commit -m "Add static browser-speech version"
git push
```

### 3.2 开启 GitHub Pages

1. 打开 GitHub 仓库。
2. **Settings → Pages**。
3. 在 **Build and deployment** 里，把 **Source** 选成：

```text
GitHub Actions
```

4. 打开仓库的 **Actions** 标签页。
5. 等待 `Deploy EchoRead static site` 工作流完成。
6. 部署完成后地址是：

```text
https://swallow3361.github.io/English-speaking-practice/
```

> 第一次 push 后如果没有自动运行，进入 Actions → `Deploy EchoRead static site` → **Run workflow**。

### 3.3 更新网站

以后每次修改代码，只要：

```bash
git add .
git commit -m "Update"
git push
```

GitHub Actions 会自动重新构建并发布。

---

## 4. 部署到 Cloudflare Pages（可选）

如果 GitHub Pages 访问慢，也可以用 Cloudflare Pages 托管同一个静态版本。

| 配置 | 值 |
| --- | --- |
| Framework preset | None |
| Build command | `npm run build:static` |
| Build output directory | `dist` |
| Root directory | 留空 |
| 环境变量 | 不需要 |

部署后地址类似：

```text
https://english-speaking-practice.pages.dev
```

这个版本不需要 `ECHOREAD_API_BASE`，也不需要 Render。

---

## 5. 数据文件必须部署

静态版依赖：

```text
data/dictionary.json
data/lexicon.json
```

`scripts/build-static.mjs` 会自动把它们复制到：

```text
dist/data/
```

如果页面能打开但点击单词提示“本地词典文件加载失败”，检查：

```text
https://你的站点/data/lexicon.json
```

能不能直接打开。

---

## 6. 静态版的限制

- 朗读使用浏览器 `speechSynthesis`，不是腾讯云 TTS；
- 音色取决于设备安装的英文语音包；
- 没有服务端 MP3 缓存；
- 没有在线词典补全（使用本地 5,000 词库）；
- 不需要 API Key、不需要后端、不会产生服务器费用。

如果需要腾讯云发音，仍可使用原来的动态版（Cloudflare Pages + Render 或本机后端）。
