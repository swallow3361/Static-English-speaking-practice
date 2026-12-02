/* ==========================================================================
   声页 EchoRead — front-end controller
   ========================================================================== */

(() => {
  "use strict";

  const SAMPLE_TEXT = `The quiet power of small habits is easy to underestimate. A single page read each night may seem insignificant, yet over a year it becomes a library. Likewise, ten minutes of deliberate practice can slowly reshape the way we think and speak. The secret is not intensity, but consistency. Start small, stay curious, and let time do the rest.`;

  const WORD_PATTERN = /[A-Za-z]+(?:['’\-][A-Za-z]+)*/g;
  const API_BASE = (document.querySelector('meta[name="echoread-api-base"]')?.content || "")
    .trim()
    .replace(/\/+$/, "");
  const STATIC_MODE =
    (document.querySelector('meta[name="echoread-mode"]')?.content || "").trim().toLowerCase() === "static";
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function apiUrl(path) {
    return `${API_BASE}${path}`;
  }

  function resolveAudioUrl(url) {
    if (!url) return null;
    if (/^https?:\/\//i.test(url) || url.startsWith("blob:") || url.startsWith("data:")) return url;
    return API_BASE ? `${API_BASE}${url.startsWith("/") ? "" : "/"}${url}` : url;
  }

  const dom = {
    textInput: $("#textInput"),
    countText: $("#countText"),
    limitText: $("#limitText"),
    sampleBtn: $("#sampleBtn"),
    pasteBtn: $("#pasteBtn"),
    clearBtn: $("#clearBtn"),
    accentToggle: $("#accentToggle"),
    voiceHint: $("#voiceHint"),
    generateBtn: $("#generateBtn"),
    generateMeta: $("#generateMeta"),
    cacheNoteText: $("#cacheNoteText"),
    providerBadge: $("#providerBadge"),
    providerLabel: $("#providerLabel"),
    heroNote: $("#heroNote"),
    heroNoteText: $("#heroNoteText"),
    modeToggle: $("#modeToggle"),
    waveStage: $("#waveStage"),
    nowKicker: $("#nowKicker"),
    nowText: $("#nowText"),
    nowMeta: $("#nowMeta"),
    progressRange: $("#progressRange"),
    currentTime: $("#currentTime"),
    totalTime: $("#totalTime"),
    playBtn: $("#playBtn"),
    prevBtn: $("#prevBtn"),
    nextBtn: $("#nextBtn"),
    speedSelect: $("#speedSelect"),
    volumeRange: $("#volumeRange"),
    sentenceStat: $("#sentenceStat"),
    cacheStat: $("#cacheStat"),
    modeStat: $("#modeStat"),
    readingEmpty: $("#readingEmpty"),
    readingBody: $("#readingBody"),
    proseBadge: $("#proseBadge"),
    footerCache: $("#footerCache"),
    wordOverlay: $("#wordOverlay"),
    wordCard: $("#wordCard"),
    wordClose: $("#wordClose"),
    wordLoading: $("#wordLoading"),
    wordContent: $("#wordContent"),
    wordTitle: $("#wordTitle"),
    wordForms: $("#wordForms"),
    wordSource: $("#wordSource"),
    phoneticGrid: $("#phoneticGrid"),
    meaningList: $("#meaningList"),
    phraseList: $("#phraseList"),
    exampleList: $("#exampleList"),
    wordFootnote: $("#wordFootnote"),
    helpBtn: $("#helpBtn"),
    helpDialog: $("#helpDialog"),
    helpClose: $("#helpClose"),
    helpDone: $("#helpDone"),
    helpStatus: $("#helpStatus"),
    toast: $("#toast"),
    toastText: $("#toastText"),
    audioPlayer: $("#audioPlayer"),
    wordAudio: $("#wordAudio"),
  };

  const state = {
    text: "",
    accent: "uk",
    mode: "point",
    provider: null,
    health: null,
    segments: [],
    generated: false,
    stale: false,
    generatedText: "",
    generatedAccent: "",
    busy: false,
    currentIndex: -1,
    playing: false,
    speed: 1,
    volume: 0.9,
    splitToken: 0,
    splitTimer: null,
    splitController: null,
    playToken: 0,
    durations: new Map(),
    browserVoices: [],
    voiceRefreshTimer: null,
    wordCache: new Map(),
    wordAudioCache: new Map(),
    wordRequestToken: 0,
    cardWord: "",
    cardAnchor: null,
    wordAudioEl: null,
    browserProgress: 0,
    browserStartedAt: 0,
    browserEstimatedDuration: 0,
    browserRaf: 0,
    lastScrollIndex: -1,
    toastTimer: null,
    stats: null,
    helpShown: false,
    staticDataPromise: null,
    staticCurated: null,
    staticLexicon: null,
  };

  const hasSpeech = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;

  /* ------------------------------------------------------------------------
     Small utilities
     ------------------------------------------------------------------------ */

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function normalizeSpace(value) {
    return String(value ?? "").replace(/\s+/g, " ").trim();
  }

  function countWords(text) {
    const matches = String(text ?? "").match(WORD_PATTERN);
    return matches ? matches.length : 0;
  }

  function wordLookup(value) {
    return String(value ?? "")
      .toLowerCase()
      .replaceAll("’", "'")
      .replace(/^[^a-z]+|[^a-z'\-]+$/g, "")
      .replace(/'s$/, "");
  }

  const STATIC_POS_ZH = {
    n: "n.",
    v: "v.",
    vt: "vt.",
    vi: "vi.",
    a: "adj.",
    adj: "adj.",
    ad: "adv.",
    adv: "adv.",
    prep: "prep.",
    pron: "pron.",
    conj: "conj.",
    num: "num.",
    art: "art.",
    aux: "aux.",
    int: "int.",
    abbr: "abbr.",
  };

  async function loadStaticData() {
    if (state.staticDataPromise) return state.staticDataPromise;
    state.staticDataPromise = Promise.all([
      fetch(new URL("data/dictionary.json", document.baseURI))
        .then((response) => (response.ok ? response.json() : {}))
        .catch(() => ({})),
      fetch(new URL("data/lexicon.json", document.baseURI))
        .then((response) => (response.ok ? response.json() : {}))
        .catch(() => ({})),
    ])
      .then(([dictionary, lexicon]) => {
        state.staticCurated = dictionary?.words || {};
        state.staticLexicon = lexicon?.words || {};
        return { curated: state.staticCurated, lexicon: state.staticLexicon };
      })
      .catch(() => {
        state.staticCurated = {};
        state.staticLexicon = {};
        return { curated: {}, lexicon: {} };
      });
    return state.staticDataPromise;
  }

  function staticPos(line) {
    const match = String(line || "").match(
      /^(n|v|vt|vi|a|adj|ad|adv|prep|pron|conj|num|art|aux|int|abbr)\.\s*/i
    );
    if (!match) return "";
    return STATIC_POS_ZH[match[1].toLowerCase()] || `${match[1].toLowerCase()}.`;
  }

  function staticMeanings(translation) {
    const meanings = [];
    for (let line of String(translation || "").split(/[\n;；]+/)) {
      line = line.trim();
      if (!line) continue;
      const pos = staticPos(line) || "释义";
      const definition = line
        .replace(/^(n|v|vt|vi|a|adj|ad|adv|prep|pron|conj|num|art|aux|int|abbr)\.\s*/i, "")
        .replace(/\[[^\]]*\]/g, "")
        .replace(/\s+/g, " ")
        .replace(/^[;,，；\s]+|[;,，；\s]+$/g, "");
      if (definition) meanings.push({ pos, def: definition });
      if (meanings.length >= 5) break;
    }
    return meanings;
  }

  function staticFallbackPhrases(word, pos) {
    const p = String(pos || "").toLowerCase().replace(".", "");
    let pairs;
    if (["v", "vt", "vi"].includes(p)) {
      pairs = [
        [`to ${word}`, "做……"],
        [`${word} again`, "再做一次"],
      ];
    } else if (p === "adj") {
      pairs = [
        [`very ${word}`, "非常……"],
        [`really ${word}`, "确实……"],
      ];
    } else if (p === "adv") {
      pairs = [
        [`${word} enough`, "足够……地"],
        [`quite ${word}`, "相当……地"],
      ];
    } else if (p === "n") {
      pairs = [
        [`a ${word}`, "一个……"],
        [`the ${word}`, "这个……"],
      ];
    } else {
      pairs = [
        [`${word} in context`, "语境中的……"],
        [`the word ${word}`, "单词……"],
      ];
    }
    return pairs.map(([en, zh]) => ({ en, zh, auto: true }));
  }

  function staticFallbackExamples(word, pos) {
    const p = String(pos || "").toLowerCase().replace(".", "");
    let en;
    if (["v", "vt", "vi"].includes(p)) {
      en = `They decided to ${word} before the meeting ended.`;
    } else if (p === "adj") {
      en = `The result was surprisingly ${word}.`;
    } else if (p === "adv") {
      en = `She explained the idea ${word}.`;
    } else if (p === "n") {
      en = `The ${word} made a real difference to the project.`;
    } else {
      en = `The word “${word}” appears often in everyday English.`;
    }
    return [{ en, zh: "静态词库自动示例句，建议结合上下文理解。", auto: true }];
  }

  function buildStaticLexiconEntry(word, raw) {
    const meanings = staticMeanings(raw.translation);
    const phonetic = raw.phonetic || "";
    const pos = meanings[0]?.pos || "—";
    const entry = {
      word,
      phonetics: { uk: phonetic, us: phonetic },
      meanings: meanings.length ? meanings : [{ pos: "—", def: "暂无中文释义" }],
      phrases: staticFallbackPhrases(word, pos),
      examples: staticFallbackExamples(word, pos),
      forms: "",
      source: "本地常用词库",
      sourceKey: "lexicon",
      auto: { phrases: true, examples: true },
    };
    return entry;
  }

  function buildStaticUnknown(word) {
    return {
      word,
      phonetics: { uk: "", us: "" },
      meanings: [{ pos: "—", def: "本地词库中没有这个词；可尝试点击发音跟读。" }],
      phrases: staticFallbackPhrases(word, ""),
      examples: staticFallbackExamples(word, ""),
      forms: "",
      source: "静态词库",
      sourceKey: "static",
      auto: { phrases: true, examples: true },
    };
  }

  async function staticDictionaryEntry(rawWord) {
    const word = wordLookup(rawWord);
    const data = await loadStaticData();

    if (data.curated[word]) {
      const entry = JSON.parse(JSON.stringify(data.curated[word]));
      entry.word = word;
      entry.source = "精选词卡";
      entry.sourceKey = "curated";
      entry.auto = { phrases: false, examples: false };
      return entry;
    }

    if (data.lexicon[word]) {
      return buildStaticLexiconEntry(word, data.lexicon[word]);
    }

    const candidates = [];
    if (word.endsWith("ies")) candidates.push(word.slice(0, -3) + "y");
    if (word.endsWith("es")) candidates.push(word.slice(0, -2));
    if (word.endsWith("s")) candidates.push(word.slice(0, -1));
    if (word.endsWith("ed")) candidates.push(word.slice(0, -2), word.slice(0, -1));
    if (word.endsWith("ing")) candidates.push(word.slice(0, -3), word.slice(0, -3) + "e");
    const base = candidates.find((candidate) => data.curated[candidate] || data.lexicon[candidate]);
    if (base) {
      const entry = data.curated[base]
        ? await staticDictionaryEntry(base)
        : buildStaticLexiconEntry(base, data.lexicon[base]);
      entry.matchedForm = word;
      return entry;
    }

    return buildStaticUnknown(word);
  }

  function formatTime(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) seconds = 0;
    const whole = Math.floor(seconds);
    const mins = Math.floor(whole / 60);
    const secs = whole % 60;
    return `${mins}:${String(secs).padStart(2, "0")}`;
  }

  function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
  }

  function debounce(fn, wait) {
    let timer = 0;
    return (...args) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn(...args), wait);
    };
  }

  function showToast(message, tone = "info", duration = 3600) {
    window.clearTimeout(state.toastTimer);
    dom.toast.hidden = false;
    dom.toast.className = `toast${tone === "error" ? " is-error" : tone === "warn" ? " is-warn" : ""}`;
    dom.toastText.textContent = message;
    state.toastTimer = window.setTimeout(() => {
      dom.toast.hidden = true;
    }, duration);
  }

  async function api(path, { method = "GET", body, timeout = 30000 } = {}) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeout);
    try {
      const response = await fetch(apiUrl(path), {
        method,
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        const error = new Error(data.error || `请求失败（HTTP ${response.status}）`);
        error.detail = data.detail || "";
        error.status = response.status;
        throw error;
      }
      return data;
    } catch (error) {
      if (error.name === "AbortError") {
        throw new Error("请求超时，请稍后重试");
      }
      throw error;
    } finally {
      window.clearTimeout(timer);
    }
  }

  /* ------------------------------------------------------------------------
     Text and preview
     ------------------------------------------------------------------------ */

  function updateCounts() {
    const text = dom.textInput.value;
    const words = countWords(text);
    dom.countText.textContent = `${words} 词 · ${text.length} 字符`;
    dom.limitText.textContent = `${text.length.toLocaleString("en-US")} / 5,000`;
    dom.limitText.style.color = text.length > 4700 ? "var(--coral)" : "";
  }

  function setProseBadge() {
    dom.proseBadge.classList.remove("is-ready", "is-stale");
    if (state.stale) {
      dom.proseBadge.textContent = "文本已修改";
      dom.proseBadge.classList.add("is-stale");
    } else if (state.generated) {
      dom.proseBadge.textContent = state.provider === "browser" ? "浏览器语音" : "可朗读";
      dom.proseBadge.classList.add("is-ready");
    } else {
      dom.proseBadge.textContent = "待生成";
    }
  }

  function setBusy(busy, label = "生成朗读") {
    state.busy = busy;
    dom.generateBtn.disabled = busy;
    dom.generateBtn.classList.toggle("is-busy", busy);
    dom.generateBtn.setAttribute("aria-busy", busy ? "true" : "false");
    const labelEl = $(".generate-label", dom.generateBtn);
    if (labelEl) labelEl.textContent = label;
    dom.generateMeta.textContent = busy ? "WORKING" : "TTS";
  }

  function renderReading() {
    const segments = state.segments;
    dom.readingBody.replaceChildren();

    if (!segments.length) {
      dom.readingEmpty.style.display = "";
      dom.readingBody.classList.remove("has-content");
      setProseBadge();
      updatePlayerStats();
      return;
    }

    dom.readingEmpty.style.display = "none";
    dom.readingBody.classList.add("has-content");

    let previousParagraph = null;
    segments.forEach((segment, index) => {
      if (previousParagraph !== null && segment.paragraph !== previousParagraph) {
        const gap = document.createElement("span");
        gap.className = "paragraph-break";
        gap.setAttribute("aria-hidden", "true");
        dom.readingBody.append(gap);
      }
      previousParagraph = segment.paragraph;

      const sentence = document.createElement("div");
      sentence.className = "sentence";
      sentence.dataset.index = String(index);
      sentence.setAttribute("role", "group");
      sentence.setAttribute("aria-label", `第 ${index + 1} 句：${segment.text.slice(0, 80)}`);

      const marker = document.createElement("div");
      marker.className = "sentence-marker";

      const number = document.createElement("span");
      number.className = "sentence-number";
      number.textContent = String(index + 1).padStart(2, "0");
      marker.append(number);

      const sentencePlay = document.createElement("button");
      sentencePlay.type = "button";
      sentencePlay.className = "sentence-play";
      sentencePlay.dataset.sentenceIndex = String(index);
      sentencePlay.setAttribute("aria-label", `朗读第 ${index + 1} 句`);
      sentencePlay.innerHTML = '<svg viewBox="0 0 10 12" aria-hidden="true"><path d="M1 1.3v9.4L9 6 1 1.3z"></path></svg>';
      marker.append(sentencePlay);

      const text = document.createElement("div");
      text.className = "sentence-text";
      text.dataset.sentenceIndex = String(index);
      appendTokens(text, segment.text);

      sentence.append(marker, text);
      dom.readingBody.append(sentence);
    });

    setProseBadge();
    setActiveSentence(state.currentIndex, false);
    updatePlayerStats();
  }

  function appendTokens(container, text) {
    let lastIndex = 0;
    WORD_PATTERN.lastIndex = 0;
    let match;
    while ((match = WORD_PATTERN.exec(text)) !== null) {
      if (match.index > lastIndex) {
        container.append(document.createTextNode(text.slice(lastIndex, match.index)));
      }
      const token = document.createElement("button");
      token.type = "button";
      token.className = "word-token";
      token.textContent = match[0];
      token.dataset.word = match[0];
      token.dataset.lookup = wordLookup(match[0]);
      token.setAttribute("aria-label", `查看 ${match[0]} 的单词卡片`);
      container.append(token);
      lastIndex = WORD_PATTERN.lastIndex;
    }
    if (lastIndex < text.length) {
      container.append(document.createTextNode(text.slice(lastIndex)));
    }
  }

  function localSegments(text) {
    const raw = String(text ?? "").replace(/\r\n?/g, "\n").trim();
    if (!raw) return [];
    const paragraphs = raw.split(/\n\s*\n+/);
    const segments = [];
    let index = 0;
    paragraphs.forEach((paragraph, paragraphIndex) => {
      const clean = normalizeSpace(paragraph.replace(/\n+/g, " "));
      if (!clean) return;
      const pieces = clean.split(/(?<=[.!?])\s+(?=[A-Z0-9"“'(\[])/);
      pieces.forEach((piece) => {
        const sentence = piece.trim();
        if (!sentence) return;
        segments.push({
          index,
          paragraph: paragraphIndex,
          text: sentence,
          chars: sentence.length,
          wordCount: countWords(sentence),
          url: null,
          cached: false,
        });
        index += 1;
      });
    });
    return segments;
  }

  async function refreshSegments({ silent = false } = {}) {
    const text = dom.textInput.value.trim();
    if (!text) {
      state.splitToken += 1;
      if (state.splitController) state.splitController.abort();
      state.segments = [];
      renderReading();
      updateCounts();
      return;
    }

    if (STATIC_MODE) {
      state.splitToken += 1;
      state.segments = localSegments(text);
      renderReading();
      return;
    }

    const token = ++state.splitToken;
    if (state.splitController) state.splitController.abort();
    const controller = new AbortController();
    state.splitController = controller;

    try {
      const response = await fetch(apiUrl("/api/split"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
        signal: controller.signal,
      });
      const data = await response.json().catch(() => ({}));
      if (token !== state.splitToken) return;
      if (!response.ok) throw new Error(data.error || "切分文本失败");
      const segments = (data.segments || []).map((segment) => ({
        ...segment,
        url: null,
        cached: false,
      }));
      state.segments = segments;
      renderReading();
    } catch (error) {
      if (error.name === "AbortError") return;
      if (token !== state.splitToken) return;
      if (!silent) {
        state.segments = localSegments(text);
        renderReading();
        showToast("服务端切分暂时不可用，已使用本地预览", "warn", 2600);
      }
    }
  }

  function handleInput() {
    updateCounts();
    const text = dom.textInput.value;
    if (state.generated && normalizeSpace(text) !== state.generatedText) {
      markStale();
    }
    window.clearTimeout(state.splitTimer);
    state.splitTimer = window.setTimeout(() => refreshSegments(), 380);
  }

  function markStale() {
    if (!state.generated && !state.busy) {
      setProseBadge();
      return;
    }
    stopPlayback({ keepIndex: false, quiet: true });
    state.generated = false;
    state.stale = true;
    state.currentIndex = -1;
    state.stats = null;
    state.durations.clear();
    state.segments = state.segments.map((segment) => ({
      ...segment,
      url: null,
      cached: false,
    }));
    if (!state.busy) setBusy(false);
    setProseBadge();
    updatePlayerStats();
    resetPlayerCopy("文本已修改", "重新生成后即可继续朗读", state.accent);
    showToast("文本已修改，请重新生成朗读", "warn", 2600);
  }

  /* ------------------------------------------------------------------------
     Generate TTS
     ------------------------------------------------------------------------ */

  async function generate() {
    if (state.busy) return;
    const text = dom.textInput.value.trim();
    if (!text) {
      showToast("请先输入一段英文文本", "warn");
      dom.textInput.focus();
      return;
    }
    if (text.length > 5000) {
      showToast("文本超过 5,000 字符，请缩短后再试", "error");
      return;
    }
    if (!/[A-Za-z]/.test(text)) {
      showToast("请至少输入一个英文单词", "warn");
      return;
    }

    if (STATIC_MODE) {
      stopPlayback({ keepIndex: false, quiet: true });
      state.provider = "browser";
      state.generated = true;
      state.stale = false;
      state.generatedText = normalizeSpace(text);
      state.generatedAccent = state.accent;
      state.stats = {
        segments: localSegments(text).length,
        cached: 0,
        generated: 0,
        chars: text.length,
      };
      state.segments = localSegments(text);
      state.durations.clear();
      state.currentIndex = -1;
      state.browserProgress = 0;
      setBusy(false);
      renderReading();
      updatePlayerStats();
      showToast(
        hasSpeech ? "朗读稿已就绪，正在使用浏览器语音播放" : "朗读稿已就绪，但当前浏览器不支持语音播放",
        hasSpeech ? "info" : "warn",
        3200
      );
      await playFrom(0, { autoplay: true });
      return;
    }

    const requestedAccent = state.accent;
    stopPlayback({ keepIndex: false, quiet: true });
    setBusy(true, "正在合成");
    dom.waveStage.classList.remove("is-playing");
    dom.nowKicker.textContent = "SYNTHESIZING";
    dom.nowText.textContent = "正在把文字变成声音…";
    dom.nowMeta.textContent = "句子会逐段生成并写入缓存";

    try {
      const response = await api("/api/tts", {
        method: "POST",
        body: { text, accent: requestedAccent },
        timeout: 120000,
      });

      if (
        normalizeSpace(dom.textInput.value) !== normalizeSpace(text) ||
        state.accent !== requestedAccent
      ) {
        setBusy(false);
        resetPlayerCopy("READY", "文本或发音已变化，请重新生成朗读", state.accent);
        showToast("生成期间文本或发音已修改，请重新生成", "warn", 3800);
        return;
      }

      state.provider = response.provider;
      state.generated = true;
      state.stale = false;
      state.generatedText = normalizeSpace(text);
      state.generatedAccent = state.accent;
      state.stats = response.stats || null;
      state.segments = (response.segments || []).map((segment) => ({
        ...segment,
        url: resolveAudioUrl(segment.url),
      }));
      state.durations.clear();
      state.currentIndex = -1;
      state.browserProgress = 0;

      setBusy(false);
      renderReading();
      preloadDurations();

      const stats = response.stats || {};
      if (response.provider === "browser") {
        showToast(
          hasSpeech
            ? "朗读稿已就绪，正在使用浏览器语音播放"
            : "朗读稿已就绪，但当前浏览器不支持语音播放",
          hasSpeech ? "info" : "warn",
          3200
        );
      } else {
        const cached = Number(stats.cached || 0);
        const generated = Number(stats.generated || 0);
        showToast(
          cached > 0
            ? `已就绪：缓存命中 ${cached} 句，新合成 ${generated} 句`
            : `已合成 ${generated || state.segments.length} 句音频`,
          "info",
          3400
        );
      }

      updatePlayerStats();
      await playFrom(0, { autoplay: true });
    } catch (error) {
      setBusy(false);
      resetPlayerCopy("生成失败", "请检查密钥配置或网络后重试", state.accent);
      showToast(error.detail ? `${error.message}：${error.detail}` : error.message, "error", 7000);
    }
  }

  /* ------------------------------------------------------------------------
     Duration / progress
     ------------------------------------------------------------------------ */

  function estimateDuration(text) {
    const words = countWords(text);
    return Math.max(1.05, words * 0.39 + String(text).length * 0.008 + 0.42);
  }

  function segmentDuration(index) {
    if (state.durations.has(index)) return state.durations.get(index);
    const segment = state.segments[index];
    return segment ? estimateDuration(segment.text) : 0;
  }

  function totalDuration() {
    let total = 0;
    state.segments.forEach((_, index) => {
      total += segmentDuration(index);
    });
    return Math.max(total, 0.01);
  }

  function elapsedBefore(index) {
    let total = 0;
    for (let i = 0; i < index; i += 1) total += segmentDuration(i);
    return total;
  }

  function preloadDurations() {
    state.segments.forEach((segment, index) => {
      if (!segment || !segment.url) return;
      const probe = new Audio();
      probe.preload = "metadata";
      probe.src = segment.url;
      probe.addEventListener(
        "loadedmetadata",
        () => {
          if (Number.isFinite(probe.duration) && probe.duration > 0) {
            state.durations.set(index, probe.duration);
            updateProgressUI();
          }
        },
        { once: true }
      );
    });
  }

  function currentElapsed() {
    if (state.currentIndex < 0) return 0;
    const before = elapsedBefore(state.currentIndex);
    if (state.provider === "browser") {
      return before + clamp(state.browserProgress, 0, 1) * segmentDuration(state.currentIndex);
    }
    const audio = dom.audioPlayer;
    const duration = Number.isFinite(audio.duration) ? audio.duration : segmentDuration(state.currentIndex);
    const base = elapsedBefore(state.currentIndex);
    return base + clamp(audio.currentTime || 0, 0, duration);
  }

  function updateProgressUI() {
    const total = totalDuration();
    const elapsed = state.generated ? currentElapsed() : 0;
    const ratio = total > 0 ? clamp(elapsed / total, 0, 1) : 0;
    const value = Math.round(ratio * 1000);
    dom.progressRange.value = String(value);
    dom.progressRange.style.setProperty("--progress", `${(ratio * 100).toFixed(2)}%`);
    dom.currentTime.textContent = formatTime(elapsed);
    dom.totalTime.textContent = state.generated ? formatTime(total) : "0:00";
  }

  function seekOverall(value) {
    if (!state.generated || state.stale || !state.segments.length) return;
    const ratio = clamp(Number(value) / 1000, 0, 1);
    const total = totalDuration();
    const target = ratio * total;
    let index = 0;
    let before = 0;
    for (let i = 0; i < state.segments.length; i += 1) {
      const duration = segmentDuration(i);
      if (target <= before + duration || i === state.segments.length - 1) {
        index = i;
        break;
      }
      before += duration;
    }
    const within = clamp((target - before) / Math.max(segmentDuration(index), 0.01), 0, 1);
    const wasPlaying = state.playing;
    stopPlayback({ keepIndex: true, quiet: true });

    if (state.provider === "browser") {
      playFrom(index, { autoplay: wasPlaying });
      return;
    }

    state.currentIndex = index;
    const segment = state.segments[index];
    if (!segment || !segment.url) return;
    const audio = dom.audioPlayer;
    state.playToken += 1;
    const token = state.playToken;
    audio.src = segment.url;
    audio.playbackRate = state.speed;
    audio.volume = state.volume;
    audio.addEventListener(
      "loadedmetadata",
      () => {
        if (token !== state.playToken) return;
        audio.currentTime = within * (Number.isFinite(audio.duration) ? audio.duration : 0);
        if (wasPlaying) {
          audio.play().catch(() => {});
        }
        updateProgressUI();
      },
      { once: true }
    );
    setActiveSentence(index, wasPlaying);
    updatePlayerStats();
    if (!wasPlaying) {
      resetPlayerCopy("已定位", segment.text, state.accent);
    }
  }

  /* ------------------------------------------------------------------------
     Playback
     ------------------------------------------------------------------------ */

  function updatePlayUI() {
    dom.playBtn.classList.toggle("is-playing", state.playing);
    dom.playBtn.setAttribute("aria-label", state.playing ? "暂停" : "播放");
    dom.waveStage.classList.toggle("is-playing", state.playing);
  }

  function updatePlayerStats() {
    const count = state.segments.length;
    dom.sentenceStat.textContent = state.currentIndex >= 0 ? `${state.currentIndex + 1} / ${count}` : `0 / ${count}`;
    dom.modeStat.textContent = state.mode === "point" ? "点读" : "连续";
    if (!state.generated) {
      dom.cacheStat.textContent = "—";
    } else if (state.provider === "browser") {
      dom.cacheStat.textContent = "实时合成";
    } else if (state.stats) {
      dom.cacheStat.textContent = `${state.stats.cached || 0} 句命中`;
    } else {
      dom.cacheStat.textContent = "本地缓存";
    }
    dom.progressRange.disabled = !state.generated || state.stale;
  }

  function setActiveSentence(index, playing) {
    $$(".sentence", dom.readingBody).forEach((element) => {
      const elementIndex = Number(element.dataset.index);
      element.classList.toggle("is-active", elementIndex === index);
      element.classList.toggle("is-playing", elementIndex === index && playing);
    });
    const active = index >= 0 ? $(`.sentence[data-index="${index}"]`, dom.readingBody) : null;
    if (active && playing) {
      const rect = active.getBoundingClientRect();
      const outOfView = rect.top < 80 || rect.bottom > window.innerHeight - 40;
      if (outOfView && state.lastScrollIndex !== index) {
        state.lastScrollIndex = index;
        active.scrollIntoView({ block: "center", behavior: "smooth" });
      }
    }
    updatePlayerStats();
  }

  function setNowPlaying(index) {
    const segment = state.segments[index];
    if (!segment) return;
    dom.nowKicker.textContent = `NOW READING · ${String(index + 1).padStart(2, "0")}`;
    dom.nowText.textContent = segment.text;
    const accentLabel = state.accent === "uk" ? "英式发音" : "美式发音";
    const modeLabel = state.mode === "point" ? "点读模式" : "连续模式";
    dom.nowMeta.textContent = `${modeLabel} · ${accentLabel}`;
  }

  function resetPlayerCopy(kicker, text, accent) {
    dom.nowKicker.textContent = kicker;
    dom.nowText.textContent = text;
    dom.nowMeta.textContent = `${state.mode === "point" ? "点读模式" : "连续模式"} · ${
      accent === "uk" ? "英式发音" : "美式发音"
    }`;
    updateProgressUI();
  }

  function finishPlayback(quiet = false) {
    state.playing = false;
    state.browserProgress = 0;
    cancelAnimationFrame(state.browserRaf);
    setActiveSentence(state.currentIndex, false);
    if (state.mode === "continuous") {
      state.currentIndex = -1;
      setActiveSentence(-1, false);
    }
    updatePlayUI();
    updateProgressUI();
    if (!quiet) {
      dom.nowKicker.textContent = state.mode === "point" ? "SENTENCE COMPLETE" : "FINISHED";
      dom.nowText.textContent = "朗读完成。可以点任意句子继续练习。";
      dom.nowMeta.textContent = "点击句子重新开始，或切换到连续模式整篇播放";
    }
  }

  function stopAudioElement() {
    const audio = dom.audioPlayer;
    audio.pause();
    audio.onended = null;
  }

  function stopPlayback({ keepIndex = true, quiet = false } = {}) {
    state.playToken += 1;
    state.playing = false;
    cancelAnimationFrame(state.browserRaf);
    if (hasSpeech) window.speechSynthesis.cancel();
    stopAudioElement();
    if (!keepIndex) {
      state.currentIndex = -1;
      state.browserProgress = 0;
    }
    setActiveSentence(state.currentIndex, false);
    updatePlayUI();
    updateProgressUI();
    if (!quiet && state.generated) {
      dom.nowKicker.textContent = "PAUSED";
      dom.nowText.textContent = "已暂停";
      dom.nowMeta.textContent = "按播放键继续，或点击其他句子";
    }
  }

  function chooseBrowserVoice(accent) {
    const lang = accent === "uk" ? "en-GB" : "en-US";
    const voices = state.browserVoices.length ? state.browserVoices : window.speechSynthesis.getVoices();
    const candidates = voices.filter((voice) => String(voice.lang || "").toLowerCase().startsWith(lang.toLowerCase()));
    if (!candidates.length) {
      return voices.find((voice) => String(voice.lang || "").toLowerCase().startsWith("en")) || null;
    }
    const score = (voice) => {
      const name = String(voice.name || "");
      let value = 0;
      if (/natural/i.test(name)) value += 12;
      if (/google/i.test(name)) value += 9;
      if (/online/i.test(name)) value += 7;
      if (/samantha|daniel|serena|ryan|guy|aria|jenny|sonia|libby|maisie/i.test(name)) value += 5;
      if (voice.localService) value += 2;
      if (voice.default) value += 1;
      return value;
    };
    return candidates.slice().sort((a, b) => score(b) - score(a))[0] || null;
  }

  function browserVoiceHint(accent) {
    if (!hasSpeech) return "当前浏览器不支持 speechSynthesis，请使用 Chrome / Edge。";
    const voice = chooseBrowserVoice(accent);
    if (!voice) {
      return `未检测到 ${accent === "uk" ? "en-GB" : "en-US"} 语音，请在系统或浏览器中安装英文语音包。`;
    }
    return `浏览器语音：${voice.name} · ${voice.lang}`;
  }

  function speakBrowserSegment(index, token) {
    if (!hasSpeech) {
      showToast("当前浏览器不支持语音播放，请改用 Chrome / Edge", "error");
      finishPlayback();
      return;
    }
    const segment = state.segments[index];
    if (!segment) return;
    const utterance = new SpeechSynthesisUtterance(segment.text);
    utterance.lang = state.accent === "uk" ? "en-GB" : "en-US";
    const voice = chooseBrowserVoice(state.accent);
    if (voice) utterance.voice = voice;
    utterance.rate = state.speed;
    utterance.volume = state.volume;

    state.browserProgress = 0;
    state.browserEstimatedDuration = estimateDuration(segment.text) / state.speed;
    state.browserStartedAt = performance.now();
    cancelAnimationFrame(state.browserRaf);

    const tick = () => {
      if (token !== state.playToken) return;
      state.browserProgress = clamp(
        (performance.now() - state.browserStartedAt) / 1000 / Math.max(state.browserEstimatedDuration, 0.1),
        0,
        0.98
      );
      updateProgressUI();
      if (state.playing) state.browserRaf = requestAnimationFrame(tick);
    };

    utterance.onstart = () => {
      if (token !== state.playToken) return;
      state.playing = true;
      setNowPlaying(index);
      setActiveSentence(index, true);
      updatePlayUI();
      state.browserRaf = requestAnimationFrame(tick);
    };

    utterance.onboundary = (event) => {
      if (token !== state.playToken || !Number.isFinite(event.charIndex)) return;
      const ratio = event.charIndex / Math.max(segment.text.length, 1);
      state.browserProgress = clamp(ratio, 0, 0.98);
      updateProgressUI();
    };

    utterance.onend = () => {
      if (token !== state.playToken) return;
      state.browserProgress = 1;
      updateProgressUI();
      if (state.mode === "continuous" && index < state.segments.length - 1) {
        state.currentIndex = index + 1;
        speakBrowserSegment(index + 1, token);
      } else {
        finishPlayback();
      }
    };

    utterance.onerror = (event) => {
      if (token !== state.playToken) return;
      if (event.error === "canceled" || event.error === "interrupted") return;
      state.playing = false;
      updatePlayUI();
      setActiveSentence(index, false);
      if (event.error === "not-allowed") {
        resetPlayerCopy("READY TO PLAY", "朗读稿已就绪，按播放键开始", state.accent);
        showToast("浏览器阻止了自动播放，请按播放键开始", "warn", 3200);
        return;
      }
      finishPlayback();
      showToast(`浏览器语音播放失败：${event.error || "未知错误"}`, "error");
    };

    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  }

  async function playServerSegment(index, token) {
    const segment = state.segments[index];
    if (!segment || !segment.url) {
      finishPlayback();
      return;
    }
    const audio = dom.audioPlayer;
    audio.onended = null;
    audio.src = segment.url;
    audio.playbackRate = state.speed;
    audio.volume = state.volume;
    audio.onended = () => {
      if (token !== state.playToken) return;
      if (state.mode === "continuous" && index < state.segments.length - 1) {
        state.currentIndex = index + 1;
        playServerSegment(index + 1, token);
      } else {
        finishPlayback();
      }
    };
    state.currentIndex = index;
    setNowPlaying(index);
    setActiveSentence(index, true);
    try {
      await audio.play();
      if (token !== state.playToken) return;
      state.playing = true;
      updatePlayUI();
    } catch (error) {
      if (token !== state.playToken) return;
      state.playing = false;
      updatePlayUI();
      if (error && error.name === "NotAllowedError") {
        showToast("浏览器阻止了自动播放，请按播放键开始", "warn");
      } else if (error && error.name !== "AbortError") {
        showToast("音频播放失败，请重试", "error");
      }
    }
  }

  async function playFrom(index, { autoplay = true } = {}) {
    if (!state.generated || state.stale) {
      showToast("请先点击「生成朗读」", "warn");
      return;
    }
    if (!state.segments.length) return;
    const target = clamp(index, 0, state.segments.length - 1);
    stopPlayback({ keepIndex: false, quiet: true });
    state.playToken += 1;
    const token = state.playToken;
    state.playing = autoplay;
    state.currentIndex = target;
    state.browserProgress = 0;
    state.lastScrollIndex = -1;
    setNowPlaying(target);
    setActiveSentence(target, autoplay);
    updatePlayUI();
    updateProgressUI();

    if (!autoplay) return;

    if (state.provider === "browser") {
      speakBrowserSegment(target, token);
    } else {
      await playServerSegment(target, token);
    }
  }

  function togglePlay() {
    if (!state.generated || state.stale) {
      if (dom.textInput.value.trim()) {
        showToast("还没有可播放的音频，正在为你生成…", "info", 2200);
        generate();
      } else {
        showToast("请先输入英文文本", "warn");
        dom.textInput.focus();
      }
      return;
    }

    if (state.playing) {
      if (state.provider === "browser") {
        stopPlayback();
      } else {
        dom.audioPlayer.pause();
        state.playing = false;
        updatePlayUI();
        setActiveSentence(state.currentIndex, false);
        dom.nowKicker.textContent = "PAUSED";
        dom.nowText.textContent = "已暂停";
      }
      return;
    }

    const index = state.currentIndex >= 0 ? state.currentIndex : 0;
    if (state.provider !== "browser") {
      const audio = dom.audioPlayer;
      if (audio.src && audio.currentTime > 0 && audio.paused && !audio.ended) {
        audio.playbackRate = state.speed;
        audio.play().then(() => {
          state.playing = true;
          setActiveSentence(state.currentIndex, true);
          updatePlayUI();
        }).catch(() => playFrom(index, { autoplay: true }));
        return;
      }
    }
    playFrom(index, { autoplay: true });
  }

  function moveSentence(delta) {
    if (!state.generated || state.stale) {
      showToast("请先点击「生成朗读」", "warn");
      return;
    }
    const current = state.currentIndex < 0 ? 0 : state.currentIndex;
    const next = clamp(current + delta, 0, state.segments.length - 1);
    playFrom(next, { autoplay: true });
  }

  function activateSentence(index) {
    if (!state.generated || state.stale) {
      showToast("请先点击「生成朗读」", "warn");
      return;
    }
    if (state.mode === "point") {
      playFrom(index, { autoplay: true });
    } else {
      playFrom(index, { autoplay: true });
    }
  }

  /* ------------------------------------------------------------------------
     Accent / mode
     ------------------------------------------------------------------------ */

  function updateVoiceHint() {
    if (!state.health) return;
    if (state.provider === "browser" || state.health.provider === "browser") {
      dom.voiceHint.textContent = browserVoiceHint(state.accent);
    } else {
      const voice = state.health.voices?.[state.accent];
      dom.voiceHint.textContent = voice
        ? `腾讯云音色：${voice.voiceName}（${voice.voiceId}）· 可在 .env 中替换音色 ID`
        : "腾讯云 TTS 已连接";
    }
  }

  function applyAccent(accent, { switchAudio = true } = {}) {
    if (!["uk", "us"].includes(accent)) return;
    const changed = state.accent !== accent;
    state.accent = accent;
    $$("button[data-accent]", dom.accentToggle).forEach((button) => {
      const active = button.dataset.accent === accent;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    updateVoiceHint();
    dom.nowMeta.textContent = `${state.mode === "point" ? "点读模式" : "连续模式"} · ${
      accent === "uk" ? "英式发音" : "美式发音"
    }`;
    if (changed && switchAudio && state.generated) {
      markStale();
      showToast(`已切换为${accent === "uk" ? "英式" : "美式"}发音，请重新生成音频`, "warn", 3000);
    }
    if (state.cardWord) {
      $$(".phonetic-box", dom.phoneticGrid).forEach((box) => {
        box.classList.toggle("is-active", box.dataset.accent === accent);
      });
    }
  }

  function applyMode(mode, { notify = true } = {}) {
    state.mode = mode === "continuous" ? "continuous" : "point";
    $$("button[data-mode]", dom.modeToggle).forEach((button) => {
      const active = button.dataset.mode === state.mode;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    dom.modeStat.textContent = state.mode === "point" ? "点读" : "连续";
    dom.nowMeta.textContent = `${state.mode === "point" ? "点读模式" : "连续模式"} · ${
      state.accent === "uk" ? "英式发音" : "美式发音"
    }`;
    if (notify) {
      showToast(
        state.mode === "point" ? "点读模式：点击句子只读这一句" : "连续模式：从当前句一直读到结尾",
        "info",
        2200
      );
    }
  }

  /* ------------------------------------------------------------------------
     Word card
     ------------------------------------------------------------------------ */

  function positionWordCard(anchor) {
    if (!anchor || !dom.wordCard) return;
    if (window.matchMedia("(max-width: 760px)").matches) {
      dom.wordCard.style.left = "";
      dom.wordCard.style.top = "";
      return;
    }
    const rect = anchor.getBoundingClientRect();
    const cardWidth = 396;
    const gap = 14;
    const viewportWidth = document.documentElement.clientWidth;
    let left = rect.right + gap;
    if (left + cardWidth > viewportWidth - 18) {
      left = rect.left - cardWidth - gap;
    }
    left = clamp(left, 18, viewportWidth - cardWidth - 18);
    const cardHeight = Math.min(720, window.innerHeight - 120);
    let top = rect.top - 16;
    top = clamp(top, 18, window.innerHeight - cardHeight - 18);
    dom.wordCard.style.left = `${Math.round(left)}px`;
    dom.wordCard.style.top = `${Math.round(top)}px`;
  }

  function highlightWord(anchor) {
    $$(".word-token.is-open", dom.readingBody).forEach((element) => element.classList.remove("is-open"));
    if (anchor) anchor.classList.add("is-open");
  }

  function closeWordCard() {
    state.wordRequestToken += 1;
    state.cardWord = "";
    state.cardAnchor = null;
    dom.wordOverlay.hidden = true;
    highlightWord(null);
  }

  function openWordCard(word, anchor) {
    const lookup = wordLookup(word);
    if (!lookup) return;
    state.cardWord = lookup;
    state.cardAnchor = anchor;
    state.wordRequestToken += 1;
    const token = state.wordRequestToken;
    highlightWord(anchor);

    dom.wordOverlay.hidden = false;
    dom.wordLoading.hidden = false;
    dom.wordContent.hidden = true;
    dom.wordTitle.textContent = word;
    dom.wordForms.textContent = "";
    dom.wordSource.textContent = "查询中";
    dom.phoneticGrid.replaceChildren();
    dom.meaningList.replaceChildren();
    dom.phraseList.replaceChildren();
    dom.exampleList.replaceChildren();
    dom.wordFootnote.textContent = "";
    positionWordCard(anchor);

    if (state.wordCache.has(lookup)) {
      renderWordCard(state.wordCache.get(lookup), token, word);
      return;
    }

    if (STATIC_MODE) {
      staticDictionaryEntry(lookup)
        .then((data) => {
          state.wordCache.set(lookup, data);
          if (token !== state.wordRequestToken) return;
          renderWordCard(data, token, word);
        })
        .catch((error) => {
          if (token !== state.wordRequestToken) return;
          renderWordFallback(word, error);
        });
      return;
    }

    api(`/api/dictionary?word=${encodeURIComponent(lookup)}`, { timeout: 15000 })
      .then((data) => {
        state.wordCache.set(lookup, data);
        if (token !== state.wordRequestToken) return;
        renderWordCard(data, token, word);
      })
      .catch((error) => {
        if (token !== state.wordRequestToken) return;
        renderWordFallback(word, error);
      });
  }

  function speakerIcon() {
    return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4z"></path><path d="M16 8.5a5 5 0 0 1 0 7"></path><path d="M18.5 6a8.5 8.5 0 0 1 0 12"></path></svg>';
  }

  function renderPhonetics(entry, token) {
    dom.phoneticGrid.replaceChildren();
    ["uk", "us"].forEach((accent) => {
      const box = document.createElement("div");
      box.className = `phonetic-box${accent === state.accent ? " is-active" : ""}`;
      box.dataset.accent = accent;

      const label = document.createElement("div");
      label.className = "phonetic-label";
      const title = document.createElement("b");
      title.textContent = accent === "uk" ? "英式 UK" : "美式 US";
      const phonetic = document.createElement("span");
      const value = entry.phonetics?.[accent] || entry.phonetics?.uk || entry.phonetics?.us || "—";
      phonetic.textContent = value;
      label.append(title, phonetic);

      const button = document.createElement("button");
      button.type = "button";
      button.className = "speak-btn";
      button.title = `试听${accent === "uk" ? "英式" : "美式"}发音`;
      button.setAttribute("aria-label", `试听 ${entry.word} 的${accent === "uk" ? "英式" : "美式"}发音`);
      button.dataset.accent = accent;
      button.innerHTML = speakerIcon();
      button.addEventListener("click", () => playWordAudio(entry.word, accent, button, token));

      box.append(label, button);
      dom.phoneticGrid.append(box);
    });
  }

  function renderWordCard(entry, token, requestedWord) {
    if (token !== state.wordRequestToken) return;
    dom.wordLoading.hidden = true;
    dom.wordContent.hidden = false;
    dom.wordTitle.textContent = entry.word || requestedWord;
    dom.wordForms.textContent = entry.matchedForm
      ? `查询 ${entry.matchedForm} · 原形 ${entry.word}`
      : entry.forms || "";
    dom.wordSource.textContent = entry.source || "词典";
    renderPhonetics(entry, token);

    dom.meaningList.replaceChildren();
    const meanings = Array.isArray(entry.meanings) ? entry.meanings : [];
    if (!meanings.length) {
      const row = document.createElement("div");
      row.className = "meaning-row";
      const pos = document.createElement("span");
      pos.className = "pos-badge";
      pos.textContent = "—";
      const text = document.createElement("p");
      text.textContent = "暂无释义";
      row.append(pos, text);
      dom.meaningList.append(row);
    } else {
      meanings.forEach((meaning) => {
        const row = document.createElement("div");
        row.className = "meaning-row";
        const pos = document.createElement("span");
        pos.className = "pos-badge";
        pos.textContent = meaning.pos || "—";
        const text = document.createElement("p");
        text.textContent = meaning.def || "";
        row.append(pos, text);
        dom.meaningList.append(row);
      });
    }

    dom.phraseList.replaceChildren();
    const phrases = Array.isArray(entry.phrases) ? entry.phrases : [];
    if (!phrases.length) {
      const empty = document.createElement("p");
      empty.className = "example-zh";
      empty.textContent = "暂无常用搭配。";
      dom.phraseList.append(empty);
    } else {
      phrases.forEach((phrase) => {
        const row = document.createElement("div");
        row.className = "phrase-row";
        const en = document.createElement("span");
        en.className = "phrase-en";
        en.textContent = phrase.en || "";
        const zh = document.createElement("span");
        zh.className = "phrase-zh";
        zh.textContent = phrase.zh || (phrase.auto ? "语料搭配" : "");
        row.append(en, zh);
        dom.phraseList.append(row);
      });
    }

    dom.exampleList.replaceChildren();
    const examples = Array.isArray(entry.examples) ? entry.examples : [];
    if (!examples.length) {
      const empty = document.createElement("p");
      empty.className = "example-zh";
      empty.textContent = "暂无例句。";
      dom.exampleList.append(empty);
    } else {
      examples.forEach((example) => {
        const item = document.createElement("div");
        item.className = "example-item";
        const en = document.createElement("p");
        en.className = "example-en";
        en.textContent = example.en || "";
        const zh = document.createElement("p");
        zh.className = "example-zh";
        zh.textContent = example.zh || "";
        item.append(en);
        if (example.zh) item.append(zh);
        dom.exampleList.append(item);
      });
    }

    const notes = [];
    if (entry.auto?.phrases) notes.push("搭配为语料统计或基础搭配");
    if (entry.auto?.examples) notes.push("例句为自动示例");
    if (entry.sourceKey === "lexicon") notes.push("释义来自本地常用词库");
    if (entry.sourceKey === "online") notes.push("部分内容来自在线词典");
    dom.wordFootnote.textContent = notes.length
      ? `${notes.join(" · ")}。建议结合上下文理解。`
      : "释义与例句来自本地精选词卡。";

    positionWordCard(state.cardAnchor);
    requestAnimationFrame(() => dom.wordCard.focus({ preventScroll: true }));
  }

  function renderWordFallback(word, error) {
    dom.wordLoading.hidden = true;
    dom.wordContent.hidden = false;
    dom.wordTitle.textContent = word;
    dom.wordForms.textContent = "";
    dom.wordSource.textContent = "离线";
    dom.phoneticGrid.replaceChildren();
    ["uk", "us"].forEach((accent) => {
      const box = document.createElement("div");
      box.className = `phonetic-box${accent === state.accent ? " is-active" : ""}`;
      const label = document.createElement("div");
      label.className = "phonetic-label";
      const title = document.createElement("b");
      title.textContent = accent === "uk" ? "英式 UK" : "美式 US";
      const phonetic = document.createElement("span");
      phonetic.textContent = "—";
      label.append(title, phonetic);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "speak-btn";
      button.title = "试听发音";
      button.innerHTML = speakerIcon();
      button.addEventListener("click", () => playWordAudio(word, accent, button, state.wordRequestToken));
      box.append(label, button);
      dom.phoneticGrid.append(box);
    });
    dom.meaningList.replaceChildren();
    const row = document.createElement("div");
    row.className = "meaning-row";
    const pos = document.createElement("span");
    pos.className = "pos-badge";
    pos.textContent = "!";
    const text = document.createElement("p");
    text.textContent = error?.message || "词卡暂时无法加载";
    row.append(pos, text);
    dom.meaningList.append(row);
    dom.phraseList.replaceChildren();
    dom.exampleList.replaceChildren();
    const empty = document.createElement("p");
    empty.className = "example-zh";
    empty.textContent = "仍可点击右上角发音按钮试听这个单词。";
    dom.exampleList.append(empty);
    dom.wordFootnote.textContent = STATIC_MODE
      ? "本地词典文件加载失败，请检查 data/ 目录是否已部署。"
      : "词典服务暂时不可用，请检查服务端网络。";
    positionWordCard(state.cardAnchor);
  }

  async function playWordAudio(word, accent, button, token) {
    if (!word) return;
    stopPlayback({ keepIndex: true, quiet: true });
    stopWordAudio();
    $$(".phonetic-box", dom.phoneticGrid).forEach((box) => {
      box.classList.toggle("is-active", box.dataset.accent === accent);
    });

    const provider = state.provider || state.health?.provider;
    if (STATIC_MODE || provider === "browser") {
      speakWordBrowser(word, accent);
      return;
    }

    const cacheKey = `${word}|${accent}`;
    if (state.wordAudioCache.has(cacheKey)) {
      const url = state.wordAudioCache.get(cacheKey);
      if (url) {
        playUrlAsWord(url);
      } else {
        speakWordBrowser(word, accent);
      }
      return;
    }

    button.classList.add("is-loading");
    button.disabled = true;
    try {
      const response = await api("/api/tts/word", {
        method: "POST",
        body: { word, accent },
        timeout: 30000,
      });
      const url = resolveAudioUrl(response.url);
      state.wordAudioCache.set(cacheKey, url);
      if (url) {
        playUrlAsWord(url);
      } else {
        speakWordBrowser(word, accent);
      }
    } catch (error) {
      state.wordAudioCache.set(cacheKey, null);
      showToast(`单词发音获取失败，改用浏览器语音`, "warn", 2600);
      speakWordBrowser(word, accent);
    } finally {
      button.classList.remove("is-loading");
      button.disabled = false;
    }
  }

  function playUrlAsWord(url) {
    if (!url) return;
    const audio = dom.wordAudio;
    audio.pause();
    audio.src = url;
    audio.volume = state.volume;
    audio.currentTime = 0;
    audio.play().catch(() => {
      showToast("单词发音播放失败，请重试", "error");
    });
  }

  function stopWordAudio() {
    const audio = dom.wordAudio;
    audio.pause();
    audio.currentTime = 0;
  }

  function speakWordBrowser(word, accent) {
    if (!hasSpeech) {
      showToast("当前浏览器不支持语音播放", "error");
      return;
    }
    const utterance = new SpeechSynthesisUtterance(word);
    utterance.lang = accent === "uk" ? "en-GB" : "en-US";
    const voice = chooseBrowserVoice(accent);
    if (voice) utterance.voice = voice;
    utterance.rate = 0.88;
    utterance.volume = state.volume;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  }

  /* ------------------------------------------------------------------------
     Provider / health
     ------------------------------------------------------------------------ */

  function renderProvider(data) {
    state.health = data;
    state.provider = data.provider;

    if (STATIC_MODE) {
      dom.providerBadge.classList.remove("is-loading", "is-ready", "is-error");
      dom.providerBadge.classList.add("is-demo");
      dom.providerLabel.textContent = "纯静态版 · 浏览器语音";
      dom.heroNote.hidden = false;
      dom.heroNoteText.textContent = "纯静态版：无需后端和密钥，朗读由浏览器实时合成。";
      if (dom.cacheNoteText) {
        dom.cacheNoteText.textContent = "纯静态版：所有内容在浏览器本地处理，不需要服务器缓存。";
      }
      dom.footerCache.textContent = "纯静态版 · 浏览器语音";
      updateVoiceHint();
      renderHelpStatus();
      setProseBadge();
      return;
    }

    const isTencent = data.provider === "tencent";
    dom.providerBadge.classList.remove("is-loading", "is-ready", "is-demo", "is-error");
    if (isTencent) {
      dom.providerBadge.classList.add(data.configured ? "is-ready" : "is-error");
      dom.providerLabel.textContent = data.configured ? "腾讯云 TTS · 已连接" : "腾讯云 TTS · 未配置";
    } else {
      dom.providerBadge.classList.add("is-demo");
      dom.providerLabel.textContent = "浏览器语音 · 演示模式";
    }

    if (isTencent && !data.configured) {
      dom.heroNote.hidden = false;
      dom.heroNoteText.textContent = "腾讯云密钥尚未配置，生成朗读前请先完成 .env 配置。";
    } else if (!isTencent) {
      dom.heroNote.hidden = false;
      dom.heroNoteText.textContent = "未配置腾讯云密钥，当前使用浏览器语音；配置后会自动切换到云端音色。";
    } else {
      dom.heroNote.hidden = true;
    }

    if (dom.cacheNoteText) {
      dom.cacheNoteText.textContent = isTencent
        ? "已合成的句子会写入本地缓存，同一句不重复合成。"
        : "浏览器语音模式：由本机实时合成，不写入服务端音频缓存。";
    }

    updateVoiceHint();
    renderHelpStatus();
    if (data.cache) {
      dom.footerCache.textContent =
        data.provider === "browser"
          ? "浏览器语音 · 不写入服务端音频"
          : `本地缓存 ${data.cache.audioFiles} 个音频 · ${data.cache.audioHuman}`;
    }
    setProseBadge();
  }

  function renderHealthFallback() {
    dom.providerBadge.classList.remove("is-loading", "is-ready", "is-demo");
    dom.providerBadge.classList.add("is-error");
    dom.providerLabel.textContent = "服务连接失败";
    dom.heroNote.hidden = false;
    dom.heroNoteText.textContent = "无法连接后端服务，请确认 server.py 正在运行。";
    dom.voiceHint.textContent = "无法读取音色信息";
    if (dom.cacheNoteText) {
      dom.cacheNoteText.textContent = "服务端未连接，暂时无法生成或缓存音频。";
    }
  }

  function renderHelpStatus() {
    if (!state.health) {
      dom.helpStatus.innerHTML = "<strong>服务状态：</strong>正在连接…";
      return;
    }
    const data = state.health;
    const mode = STATIC_MODE
      ? "纯静态版（无后端）"
      : data.provider === "tencent"
        ? "腾讯云 TTS"
        : "浏览器语音（演示）";
    const voice =
      data.provider === "tencent"
        ? `英式 ${data.voices?.uk?.voiceName || "—"} / 美式 ${data.voices?.us?.voiceName || "—"}`
        : browserVoiceHint(state.accent);
    const cached = STATIC_MODE
      ? "无（浏览器本地合成）"
      : data.cache
        ? `${data.cache.audioFiles} 个音频 · ${data.cache.audioHuman}`
        : "—";
    dom.helpStatus.innerHTML = `
      <div><strong>当前模式：</strong>${escapeHtml(mode)}</div>
      <div><strong>发音：</strong>${escapeHtml(voice)}</div>
      <div><strong>本地缓存：</strong>${escapeHtml(cached)}</div>
      <div><strong>文本上限：</strong>${escapeHtml(String(data.limits?.maxChars || 5000))} 字符</div>
    `;
  }

  async function loadHealth() {
    if (STATIC_MODE) {
      renderProvider({
        ok: true,
        provider: "browser",
        label: "纯静态版 · 浏览器语音",
        configured: true,
        voices: {},
        cache: { audioFiles: 0, audioBytes: 0, audioHuman: "0 B", dictionaryFiles: 0 },
        limits: { maxChars: 5000, maxSegmentChars: 420 },
        dictionary: { curatedEntries: 27, lexiconEntries: 5000, online: false },
      });
      return;
    }
    try {
      const data = await api("/api/health", { timeout: 8000 });
      renderProvider(data);
    } catch (error) {
      renderHealthFallback();
    }
  }

  function loadBrowserVoices() {
    if (!hasSpeech) return;
    const voices = window.speechSynthesis.getVoices();
    if (voices.length) {
      state.browserVoices = voices;
      updateVoiceHint();
      renderHelpStatus();
    }
    window.clearTimeout(state.voiceRefreshTimer);
    state.voiceRefreshTimer = window.setTimeout(() => {
      const later = window.speechSynthesis.getVoices();
      if (later.length) {
        state.browserVoices = later;
        updateVoiceHint();
        renderHelpStatus();
      }
    }, 600);
  }

  /* ------------------------------------------------------------------------
     Help / misc
     ------------------------------------------------------------------------ */

  function openHelp() {
    if (typeof dom.helpDialog.showModal === "function") {
      if (!dom.helpDialog.open) dom.helpDialog.showModal();
    } else {
      dom.helpDialog.setAttribute("open", "");
    }
    renderHelpStatus();
  }

  function closeHelp() {
    if (typeof dom.helpDialog.close === "function") dom.helpDialog.close();
    else dom.helpDialog.removeAttribute("open");
  }

  function setSample() {
    dom.textInput.value = SAMPLE_TEXT;
    updateCounts();
    if (state.generated) markStale();
    refreshSegments();
    dom.textInput.focus();
    showToast("已填入示例文本，点击「生成朗读」即可试听", "info", 2600);
  }

  function clearText() {
    stopPlayback({ keepIndex: false, quiet: true });
    closeWordCard();
    state.splitToken += 1;
    if (state.splitController) state.splitController.abort();
    window.clearTimeout(state.splitTimer);
    dom.textInput.value = "";
    state.segments = [];
    state.generated = false;
    state.stale = false;
    state.stats = null;
    state.currentIndex = -1;
    state.durations.clear();
    renderReading();
    updateCounts();
    updatePlayerStats();
    updateProgressUI();
    resetPlayerCopy("READY WHEN YOU ARE", "生成朗读稿后，从这里开始播放", state.accent);
    dom.textInput.focus();
  }

  async function pasteText() {
    try {
      const text = await navigator.clipboard.readText();
      if (!text.trim()) {
        showToast("剪贴板里没有文本", "warn");
        return;
      }
      dom.textInput.value = text.slice(0, 5000);
      updateCounts();
      if (state.generated) markStale();
      refreshSegments();
      dom.textInput.focus();
      showToast("已从剪贴板粘贴", "info", 1800);
    } catch (error) {
      showToast("无法读取剪贴板，请使用 Ctrl / Cmd + V 粘贴", "warn", 3200);
      dom.textInput.focus();
    }
  }

  /* ------------------------------------------------------------------------
     Event bindings
     ------------------------------------------------------------------------ */

  function bindEvents() {
    dom.textInput.addEventListener("input", handleInput);
    dom.sampleBtn.addEventListener("click", setSample);
    dom.clearBtn.addEventListener("click", clearText);
    dom.pasteBtn.addEventListener("click", pasteText);
    dom.generateBtn.addEventListener("click", generate);
    dom.playBtn.addEventListener("click", togglePlay);
    dom.prevBtn.addEventListener("click", () => moveSentence(-1));
    dom.nextBtn.addEventListener("click", () => moveSentence(1));
    dom.progressRange.addEventListener("change", (event) => seekOverall(event.target.value));
    dom.progressRange.addEventListener("input", (event) => {
      const value = Number(event.target.value);
      const ratio = value / 1000;
      dom.progressRange.style.setProperty("--progress", `${(ratio * 100).toFixed(2)}%`);
      dom.currentTime.textContent = formatTime(ratio * totalDuration());
    });

    dom.accentToggle.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-accent]");
      if (!button) return;
      applyAccent(button.dataset.accent);
    });

    dom.modeToggle.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-mode]");
      if (!button) return;
      if (button.dataset.mode !== state.mode) applyMode(button.dataset.mode);
    });

    dom.speedSelect.addEventListener("change", () => {
      state.speed = Number(dom.speedSelect.value) || 1;
      dom.audioPlayer.playbackRate = state.speed;
      if (state.playing) {
        if (state.provider === "browser") {
          const index = state.currentIndex;
          state.playToken += 1;
          const token = state.playToken;
          speakBrowserSegment(index, token);
        } else {
          dom.audioPlayer.playbackRate = state.speed;
        }
      }
    });

    dom.volumeRange.addEventListener("input", () => {
      state.volume = clamp(Number(dom.volumeRange.value) / 100, 0, 1);
      dom.audioPlayer.volume = state.volume;
      dom.wordAudio.volume = state.volume;
    });

    dom.readingBody.addEventListener("click", (event) => {
      const word = event.target.closest(".word-token");
      if (word) {
        event.preventDefault();
        event.stopPropagation();
        openWordCard(word.dataset.word, word);
        return;
      }
      const sentence = event.target.closest(".sentence");
      if (!sentence) return;
      const index = Number(sentence.dataset.index);
      if (Number.isFinite(index)) activateSentence(index);
    });

    dom.readingBody.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      if (event.target.closest(".word-token") || event.target.closest(".sentence-play")) return;
      const sentence = event.target.closest(".sentence");
      if (!sentence) return;
      event.preventDefault();
      const index = Number(sentence.dataset.index);
      if (Number.isFinite(index)) activateSentence(index);
    });

    dom.wordClose.addEventListener("click", closeWordCard);
    dom.wordOverlay.addEventListener("click", (event) => {
      if (event.target === dom.wordOverlay) closeWordCard();
    });

    dom.helpBtn.addEventListener("click", openHelp);
    dom.helpClose.addEventListener("click", closeHelp);
    dom.helpDone.addEventListener("click", closeHelp);
    dom.helpDialog.addEventListener("click", (event) => {
      if (event.target === dom.helpDialog) closeHelp();
    });

    dom.audioPlayer.addEventListener("timeupdate", updateProgressUI);
    dom.audioPlayer.addEventListener("durationchange", updateProgressUI);
    dom.audioPlayer.addEventListener("play", () => {
      state.playing = true;
      updatePlayUI();
    });
    dom.audioPlayer.addEventListener("pause", () => {
      if (state.playToken > 0 && !state.playing) return;
      if (!dom.audioPlayer.ended) {
        state.playing = false;
        updatePlayUI();
      }
    });
    dom.audioPlayer.addEventListener("error", () => {
      if (!state.generated || !dom.audioPlayer.src) return;
      if (dom.audioPlayer.error && dom.audioPlayer.error.code === 1) return;
      showToast("音频加载失败，请重新生成", "error", 3200);
    });

    window.addEventListener("resize", () => {
      if (state.cardWord && state.cardAnchor) positionWordCard(state.cardAnchor);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (!dom.wordOverlay.hidden) {
          closeWordCard();
          return;
        }
        if (dom.helpDialog.open) closeHelp();
      }
      if (
        event.code === "Space" &&
        !event.target.closest("input, textarea, select, button, [contenteditable]") &&
        !dom.helpDialog.open &&
        dom.wordOverlay.hidden
      ) {
        event.preventDefault();
        togglePlay();
      }
    });

    if (hasSpeech) {
      window.speechSynthesis.addEventListener?.("voiceschanged", loadBrowserVoices);
      window.speechSynthesis.onvoiceschanged = loadBrowserVoices;
    }

    window.addEventListener("beforeunload", () => {
      if (hasSpeech) window.speechSynthesis.cancel();
    });
  }

  /* ------------------------------------------------------------------------
     Init
     ------------------------------------------------------------------------ */

  function init() {
    dom.textInput.value = SAMPLE_TEXT;
    updateCounts();
    bindEvents();
    applyAccent("uk", { switchAudio: false });
    applyMode("point", { notify: false });
    updatePlayerStats();
    updateProgressUI();
    loadHealth();
    loadBrowserVoices();
    refreshSegments({ silent: true });
    setTimeout(() => {
      try {
        if (!state.helpShown && !window.localStorage.getItem("echoread-visited")) {
          state.helpShown = true;
          window.localStorage.setItem("echoread-visited", "1");
          showToast("示例文本已就绪。点击「生成朗读」开始", "info", 4200);
        }
      } catch {
        // 隐私模式下 localStorage 可能不可用，忽略即可
      }
    }, 900);
  }

  init();
})();
