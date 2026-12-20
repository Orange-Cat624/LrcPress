/* SPDX-License-Identifier: GPL-3.0-only */
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const viewIds = ["viewIdle", "viewRunning", "viewWaiting", "viewDone", "viewError"];

  const el = {
    views: Object.fromEntries(viewIds.map((id) => [id, document.getElementById(id)])),
    heroWave: $("#heroWave"), runWave: $("#runWave"),
    pickFolderBtn: $("#pickFolderBtn"), projectLoaded: $("#projectLoaded"),
    changeFolderBtn: $("#changeFolderBtn"), folderName: $("#folderName"),
    folderPath: $("#folderPath"), audioCount: $("#audioCount"), stemCount: $("#stemCount"),
    formatList: $("#formatList"), fileSample: $("#fileSample"),
    startBtn: $("#startBtn"), cancelBtn: $("#cancelBtn"), startHint: $("#startHint"),
    editKeyBtn: $("#editKeyBtn"), keyStatus: $("#keyStatus"), keyDialog: $("#keyDialog"),
    keyInput: $("#keyInput"), keyError: $("#keyError"), keyCancelBtn: $("#keyCancelBtn"),
    keySaveBtn: $("#keySaveBtn"), modelState: $("#modelState"), modeDesc: $("#modeDesc"),
    modeButtons: Array.from(document.querySelectorAll(".mode-btn")), topVersion: $("#topVersion"),
    footerText: $("#footerText"), statusDot: $("#statusDot"),
    runTitle: $("#runTitle"), runSub: $("#runSub"), runStages: $("#runStages"),
    runLog: $("#runLog"), runElapsed: $("#runElapsed"),
    doneAudio: $("#doneAudio"), doneFiles: $("#doneFiles"), doneLines: $("#doneLines"),
    doneDesc: $("#doneDesc"), openFolderBtn: $("#openFolderBtn"), againBtn: $("#againBtn"),
    waitingDesc: $("#waitingDesc"), waitingAudio: $("#waitingAudio"), waitingFiles: $("#waitingFiles"),
    waitingLines: $("#waitingLines"), waitingNote: $("#waitingNote"), retryUploadBtn: $("#retryUploadBtn"),
    openWaitingFolderBtn: $("#openWaitingFolderBtn"), dismissWaitingBtn: $("#dismissWaitingBtn"),
    errorKicker: $(".error-kicker"), errorMessage: $("#errorMessage"), errorDetail: $("#errorDetail"),
    retryBtn: $("#retryBtn"), errorBackBtn: $("#errorBackBtn"),
    dedupeToggle: $("#dedupeToggle"), mp3Toggle: $("#mp3Toggle"),
    toast: $("#toast"),
    phoneDialog: $("#phoneDialog"),
    phoneModeButtons: Array.from(document.querySelectorAll(".phone-mode")),
    phoneInstructions: $("#phoneInstructions"), phoneUpBtn: $("#phoneUpBtn"),
    phoneRefreshBtn: $("#phoneRefreshBtn"), phoneCrumbs: $("#phoneCrumbs"),
    phoneFilter: $("#phoneFilter"), phoneImportBtn: $("#phoneImportBtn"),
    phoneStatus: $("#phoneStatus"), phoneError: $("#phoneError"),
    phoneList: $("#phoneList"), phoneProgress: $("#phoneProgress"),
    phoneProgressTitle: $("#phoneProgressTitle"), phoneProgressFill: $("#phoneProgressFill"),
    phoneProgressDetail: $("#phoneProgressDetail"), phoneCancelBtn: $("#phoneCancelBtn"),
  };

  let api = null;
  let chromeReady = false;
  let apiReady = false;
  let booting = false;
  let folder = null;
  let hasKey = false;
  let modelReady = false;
  let fidelityReady = false;
  let selectedMode = "balanced";
  let busy = false;
  let lastConfig = null;
  let pollTimer = null;
  let elapsedTimer = null;
  let startedAt = 0;
  let lastLogText = "";
  let toastTimer = null;
  let phoneMethod = "pc";
  let phonePath = [];
  let localPath = null;
  let localParent = null;
  let phoneEntries = [];
  let phoneCanImport = false;
  let phoneLoading = false;
  let phoneImportActive = false;
  let phoneCancelRequested = false;
  let phoneListGeneration = 0;
  let phoneImportPoll = null;
  let waitingLrcFolder = "";

  const stageTitles = {
    1: ["听写日文", "WhisperJAV 正在本机分析音频，请让它安静地听完。"],
    2: ["翻译成中文", "DeepSeek 正在推敲每一句的语气与停顿。"],
    3: ["写入 LRC", "正在把中文和时间轴整理成幕读可读的字幕。"],
  };

  const phoneInstructionsHtml = {
    pc: [
      "<strong>此电脑 · 本机磁盘和 USB 手机</strong>",
      "<p>点本机磁盘进入电脑文件夹；点 USB 手机（例如 iQOO Neo10）进入「内部存储设备 → 作品文件夹」。</p>",
      "<small>普通 MTP 不需要 USB 调试。没看到手机时：解锁手机，把通知栏 USB 用途设为「传输文件 / MTP」，允许访问数据，再点「刷新」。</small>",
    ].join(""),
    local: [
      "<strong>本机文件夹</strong>",
      "<p>进入包含音频的作品文件夹，再点「选择这个文件夹」。会递归读取子文件夹里的音频。</p>",
      "<small>点上方「此电脑」可以返回磁盘和 USB 手机的列表。</small>",
    ].join(""),
    mtp: [
      "<strong>默认方式 · 不需要开启 USB 调试</strong>",
      "<ol class=\"phone-steps\">",
      "<li>解锁手机，用能传数据的 USB 线连接电脑。</li>",
      "<li>手机通知栏点「USB 用途」→ 选「传输文件 / MTP」；若手机询问是否允许访问数据，点「允许」。</li>",
      "<li>点下面「刷新」，进入具体作品文件夹（例如：内部存储 / ASMR / 作品名），再点「选择这个文件夹」。</li>",
      "</ol>",
      "<small>只能看到设备名时，换一根数据线，并确认手机没有停在“仅充电”。</small>",
    ].join(""),
    adb: [
      "<strong>高级方式 · 适合已开启 USB 调试的手机</strong>",
      "<ol class=\"phone-steps\">",
      "<li><b>开启开发者选项：</b>设置 → 关于手机 → 连续点「版本号」7 次（部分手机叫「软件版本号」），按提示输入锁屏密码。</li>",
      "<li><b>开启 USB 调试：</b>设置 → 系统管理 / 更多设置 → 开发人员选项 → 打开「USB 调试」。</li>",
      "<li><b>授权这台电脑：</b>用数据线连接手机并解锁；手机弹出「允许 USB 调试吗？」时勾选「始终允许使用这台计算机进行调试」→「允许」。没有弹窗，就在开发人员选项里点「撤销 USB 调试授权」后重新插线。</li>",
      "<li>点下面「刷新」，进入作品文件夹后点「选择这个文件夹」。</li>",
      "</ol>",
      "<small>电脑还需要 adb.exe：可安装 Android SDK Platform-Tools 并加入 PATH，或把 ADB_PATH 环境变量设为 adb.exe 的完整路径。不同品牌的菜单名称可能略有不同。</small>",
    ].join(""),
  };

  function buildWave(target, count, seed, maxHeight) {
    if (!target) return;
    const fragment = document.createDocumentFragment();
    for (let i = 0; i < count; i += 1) {
      const span = document.createElement("span");
      const a = Math.abs(Math.sin((i + seed) * 0.57));
      const b = Math.abs(Math.sin((i + seed) * 0.19 + 1.3));
      const envelope = 0.32 + 0.68 * Math.abs(Math.sin((i / count) * Math.PI + seed));
      const value = Math.round((26 + a * 36 + b * 22) * envelope * (maxHeight / 100));
      span.style.setProperty("--h", `${Math.max(9, Math.min(maxHeight, value))}px`);
      span.style.setProperty("--i", i);
      fragment.appendChild(span);
    }
    target.replaceChildren(fragment);
  }

  function installChrome() {
    buildWave(el.heroWave, 38, 1.8, 104);
    buildWave(el.runWave, 54, 3.1, 62);
  }

  function setView(id) {
    for (const viewId of viewIds) el.views[viewId].hidden = viewId !== id;
  }

  function showToast(message) {
    if (!el.toast) return;
    window.clearTimeout(toastTimer);
    el.toast.textContent = message;
    el.toast.hidden = false;
    el.toast.style.animation = "none";
    void el.toast.offsetWidth;
    el.toast.style.animation = "";
    toastTimer = window.setTimeout(() => { el.toast.hidden = true; }, 2800);
  }

  function setFooter(text) {
    if (el.footerText) el.footerText.textContent = text;
  }

  function updateStartState() {
    const ready = Boolean(folder && hasKey && !busy);
    el.startBtn.disabled = !ready;
    if (busy) {
      el.startHint.textContent = "正在制作字幕，请稍候。";
      return;
    }
    if (!folder && !hasKey) el.startHint.textContent = "先选择作品文件夹，再设置 DeepSeek API Key";
    else if (!folder) el.startHint.textContent = "先选择作品文件夹";
    else if (!hasKey) el.startHint.textContent = "还需要设置 DeepSeek API Key";
    else if (folder.phoneReturn && folder.phoneReturn.enabled) el.startHint.textContent = "准备就绪 · 完成后会把字幕写回手机";
    else el.startHint.textContent = "准备就绪 · 音频只在本机处理";
  }

  function applyHasKey(value) {
    hasKey = Boolean(value);
    el.keyStatus.classList.toggle("is-saved", hasKey);
    el.keyStatus.textContent = hasKey ? "API Key 已保存在本机" : "尚未设置 API Key";
    el.editKeyBtn.textContent = hasKey ? "更换 Key" : "设置 Key";
    updateStartState();
  }

  function updateModeUI() {
    for (const button of el.modeButtons) {
      const active = button.dataset.mode === selectedMode;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-checked", String(active));
    }
    if (selectedMode === "fidelity") {
      el.modeDesc.textContent = fidelityReady
        ? "OpenAI Whisper + FireRedVAD · 更细致"
        : "更细致更慢 · 首次约需下载 3.1GB";
      el.modelState.textContent = fidelityReady ? "已就绪" : "首次将下载";
      el.modelState.classList.toggle("is-missing", !fidelityReady);
    } else {
      el.modeDesc.textContent = "更快、更稳 · faster-whisper large-v2";
      el.modelState.textContent = modelReady ? "已就绪" : "首次将下载";
      el.modelState.classList.toggle("is-missing", !modelReady);
    }
  }

  function chooseMode(mode) {
    if (busy || (mode !== "balanced" && mode !== "fidelity")) return;
    selectedMode = mode;
    updateModeUI();
  }

  async function refreshCapabilities() {
    if (!api) return;
    try {
      const initial = await api.get_initial_state();
      modelReady = Boolean(initial.modelReady);
      fidelityReady = Boolean(initial.fidelityReady);
      updateModeUI();
    } catch (error) {
      // A failed capability refresh should not hide the current success state.
    }
  }

  function fillFormats(formats) {
    el.formatList.replaceChildren();
    for (const format of formats || []) {
      const span = document.createElement("span");
      span.textContent = String(format).toUpperCase();
      el.formatList.appendChild(span);
    }
  }

  function applyFolder(result) {
    if (!result || result.cancelled) return;
    if (!result.ok) {
      showToast(result.error || "这个文件夹无法读取。");
      return;
    }
    folder = result;
    el.folderName.textContent = result.name || result.path || "作品";
    el.folderPath.textContent = result.path || "";
    el.folderPath.title = result.path || "";
    el.audioCount.textContent = String(result.audioCount ?? 0);
    el.stemCount.textContent = String(result.stemCount ?? 0);
    fillFormats(result.formats || []);
    el.fileSample.textContent = (result.preview || []).length
      ? `收录  ${result.preview.join("  ·  ")}${result.audioCount > result.preview.length ? "  ·  …" : ""}`
      : "未找到可处理的音频文件";
    el.pickFolderBtn.hidden = true;
    el.projectLoaded.hidden = false;
    document.body.dataset.state = "folder";
    setFooter("已选择作品 · 等待开始");
    setView("viewIdle");
    updateStartState();
  }

  function hideFolder() {
    folder = null;
    el.projectLoaded.hidden = true;
    el.pickFolderBtn.hidden = false;
    el.fileSample.textContent = "";
    fillFormats([]);
    document.body.dataset.state = "idle";
    setFooter("等待作品");
    updateStartState();
  }

  function resetToIdle(clearFolder, openPicker) {
    window.clearTimeout(pollTimer);
    pollTimer = null;
    window.clearInterval(elapsedTimer);
    elapsedTimer = null;
    busy = false;
    lastLogText = "";
    el.startBtn.hidden = false;
    el.cancelBtn.hidden = true;
    el.startHint.textContent = "";
    if (clearFolder) hideFolder();
    setView("viewIdle");
    if (folder) {
      document.body.dataset.state = "folder";
      setFooter("已选择作品 · 等待开始");
    }
    el.startBtn.disabled = false;
    updateStartState();
    if (openPicker) openPhoneDialog();
  }

  function formatBytes(value) {
    const bytes = Number(value) || 0;
    if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
    if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
    if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${bytes} B`;
  }

  function setPhoneError(message) {
    el.phoneError.hidden = !message;
    el.phoneError.textContent = message || "";
  }

  function stopPhoneImportPoll() {
    if (phoneImportPoll) {
      window.clearInterval(phoneImportPoll);
      phoneImportPoll = null;
    }
  }

  function updatePhoneInstructions() {
    let context = "pc";
    if (phoneMethod === "adb") context = "adb";
    else if (phoneMethod === "mtp") context = "mtp";
    else if (localPath) context = "local";
    el.phoneInstructions.innerHTML = phoneInstructionsHtml[context] || "";
  }

  function renderPhoneCrumbs() {
    el.phoneCrumbs.replaceChildren();
    const crumbs = [];
    if (phoneMethod === "adb") {
      crumbs.push({ label: "ADB 调试", go: () => loadPhoneFolder([]) });
      if (phonePath.length) {
        const devicePath = [phonePath[0]];
        crumbs.push({ label: "内部存储", go: () => loadPhoneFolder(devicePath) });
        for (let index = 1; index < phonePath.length; index += 1) {
          const slice = phonePath.slice(0, index + 1);
          crumbs.push({ label: phonePath[index], go: () => loadPhoneFolder(slice) });
        }
      }
    } else {
      crumbs.push({ label: "此电脑", go: () => loadPcRoot() });
      if (phoneMethod === "mtp") {
        phonePath.forEach((name, index) => {
          const slice = phonePath.slice(0, index + 1);
          crumbs.push({ label: name, go: () => loadPhoneFolder(slice) });
        });
      } else if (localPath) {
        const parts = String(localPath).split(/[\\/]+/).filter(Boolean);
        let current = "";
        for (let index = 0; index < parts.length; index += 1) {
          const part = parts[index];
          current = index === 0 ? `${part}\\` : `${current.replace(/\\+$/, "")}\\${part}`;
          const targetPath = current;
          crumbs.push({ label: part, go: () => loadLocalFolder(targetPath) });
        }
      }
    }
    crumbs.forEach((crumb, index) => {
      if (index > 0) {
        const separator = document.createElement("span");
        separator.className = "phone__sep";
        separator.textContent = "›";
        el.phoneCrumbs.appendChild(separator);
      }
      const last = index === crumbs.length - 1;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "phone__crumb";
      button.textContent = crumb.label;
      button.disabled = last || phoneImportActive || phoneLoading;
      if (last) button.setAttribute("aria-current", "page");
      else button.title = `返回 ${crumb.label}`;
      button.addEventListener("click", () => {
        if (!last && !phoneImportActive && !phoneLoading && typeof crumb.go === "function") crumb.go();
      });
      el.phoneCrumbs.appendChild(button);
    });
  }

  function renderPhoneChrome() {
    const locked = phoneImportActive || phoneLoading;
    const activeTab = phoneMethod === "adb" ? "adb" : "pc";
    for (const button of el.phoneModeButtons) {
      button.disabled = locked;
      const active = button.dataset.browserTab === activeTab;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-selected", String(active));
    }
    const canGoUp = phoneMethod === "pc" ? Boolean(localPath) : phonePath.length > 0;
    el.phoneUpBtn.disabled = locked || !canGoUp;
    el.phoneRefreshBtn.disabled = locked;
    el.phoneFilter.disabled = locked;
    el.phoneImportBtn.disabled = locked || !phoneCanImport;
    el.phoneImportBtn.textContent = phoneImportActive ? "正在准备…" : "选择这个文件夹";
    el.phoneImportBtn.title = !phoneImportActive && !phoneLoading && !phoneCanImport
      ? "先进入具体的作品文件夹再选择"
      : "";
    el.phoneCancelBtn.textContent = phoneImportActive
      ? (phoneCancelRequested ? "正在取消…" : "取消导入")
      : "关闭";
    el.phoneCancelBtn.disabled = phoneImportActive && phoneCancelRequested;
  }

  function renderPhone() {
    renderPhoneCrumbs();
    renderPhoneChrome();
    if (phoneImportActive) {
      el.phoneProgress.hidden = false;
      el.phoneList.hidden = true;
      return;
    }
    el.phoneProgress.hidden = true;
    el.phoneList.hidden = false;
    el.phoneList.replaceChildren();
    if (phoneLoading) {
      const loading = document.createElement("div");
      loading.className = "phone-empty";
      loading.textContent = "正在读取文件夹…";
      el.phoneList.appendChild(loading);
      return;
    }
    const query = el.phoneFilter.value.trim().normalize("NFKC").toLowerCase();
    const matches = query
      ? phoneEntries.filter((entry) => String(entry.name).normalize("NFKC").toLowerCase().includes(query))
      : phoneEntries;
    if (!matches.length) {
      const empty = document.createElement("div");
      empty.className = "phone-empty";
      if (phoneEntries.length) empty.textContent = "没有匹配的文件夹，换一个筛选词试试。";
      else if (phoneCanImport) empty.textContent = "这里没有子文件夹。如果音频直接放在当前文件夹，可以点“选择这个文件夹”。";
      else if (phoneMethod === "pc") empty.textContent = "没有可显示的位置。请确认手机已解锁并选择“传输文件（MTP）”，再点“刷新”。";
      else empty.textContent = "这里没有可显示的项目。请按上方说明授权手机后点“刷新”，或返回上一层。";
      el.phoneList.appendChild(empty);
      return;
    }
    for (const entry of matches) {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "phone-entry";
      row.setAttribute("role", "option");
      row.title = `进入 ${entry.name}`;
      const name = document.createElement("span");
      name.className = "phone-entry__name";
      name.textContent = entry.name;
      row.appendChild(name);
      if (entry.detail) {
        const detail = document.createElement("span");
        detail.className = "phone-entry__detail";
        detail.textContent = entry.detail;
        row.appendChild(detail);
      }
      row.addEventListener("click", () => {
        if (!phoneImportActive && !phoneLoading) openPhoneEntry(entry);
      });
      el.phoneList.appendChild(row);
    }
  }

  function openPhoneEntry(entry) {
    if (!entry || phoneImportActive || phoneLoading) return;
    if (entry.kind === "drive" || entry.kind === "local") {
      loadLocalFolder(entry.path);
    } else if (entry.kind === "mtp") {
      phoneMethod = "mtp";
      phonePath = [];
      loadPhoneFolder([entry.name]);
    } else if (entry.kind === "adb") {
      phoneMethod = "adb";
      phonePath = [];
      loadPhoneFolder([entry.name]);
    } else {
      loadPhoneFolder([...phonePath, entry.name]);
    }
  }

  async function loadPcRoot() {
    if (!api || phoneImportActive) return;
    const generation = ++phoneListGeneration;
    phoneMethod = "pc";
    localPath = null;
    localParent = null;
    phonePath = [];
    phoneEntries = [];
    phoneCanImport = false;
    phoneLoading = true;
    el.phoneFilter.value = "";
    setPhoneError("");
    el.phoneStatus.textContent = "正在读取此电脑…";
    updatePhoneInstructions();
    renderPhone();
    let roots;
    let phones;
    try {
      [roots, phones] = await Promise.all([api.local_roots(), api.phone_list("mtp", [])]);
    } catch (error) {
      if (generation !== phoneListGeneration) return;
      phoneLoading = false;
      el.phoneStatus.textContent = "";
      setPhoneError(`读取此电脑失败：${error && error.message ? error.message : error}`);
      renderPhone();
      return;
    }
    if (generation !== phoneListGeneration || phoneImportActive) return;
    phoneLoading = false;
    const drives = roots && roots.ok && Array.isArray(roots.entries) ? roots.entries : [];
    const devices = phones && phones.ok && Array.isArray(phones.entries) ? phones.entries : [];
    phoneEntries = [
      ...drives.map((drive) => ({ ...drive, kind: "drive" })),
      ...devices.map((device) => ({ name: device.name, detail: "USB 手机 · MTP", kind: "mtp" })),
    ];
    const parts = [];
    if (roots && roots.ok) parts.push(`本机 ${drives.length} 个磁盘`);
    else parts.push((roots && roots.error) || "无法读取本机磁盘");
    if (devices.length) parts.push(`USB 手机 ${devices.length} 台`);
    else if (phones && phones.ok && phones.note) parts.push(phones.note);
    else if (phones && !phones.ok) parts.push(phones.error || "无法读取 USB 手机");
    else parts.push("未发现 USB 手机");
    el.phoneStatus.textContent = parts.join(" · ");
    renderPhone();
  }

  async function loadLocalFolder(path) {
    if (!api || phoneImportActive) return;
    const generation = ++phoneListGeneration;
    phoneMethod = "pc";
    localPath = path;
    localParent = null;
    phonePath = [];
    phoneEntries = [];
    phoneCanImport = false;
    phoneLoading = true;
    el.phoneFilter.value = "";
    setPhoneError("");
    el.phoneStatus.textContent = "正在读取文件夹…";
    updatePhoneInstructions();
    renderPhone();
    let result;
    try {
      result = await api.local_list(path);
    } catch (error) {
      if (generation !== phoneListGeneration) return;
      phoneLoading = false;
      el.phoneStatus.textContent = "";
      setPhoneError(`读取本机文件夹失败：${error && error.message ? error.message : error}`);
      renderPhone();
      return;
    }
    if (generation !== phoneListGeneration || phoneImportActive) return;
    phoneLoading = false;
    if (!result || !result.ok) {
      el.phoneStatus.textContent = "请换一个文件夹，或返回上一层。";
      setPhoneError((result && result.error) || "无法读取这个本机文件夹。");
      renderPhone();
      return;
    }
    localPath = result.path || path;
    localParent = result.parent || null;
    phoneEntries = (Array.isArray(result.entries) ? result.entries : []).map((entry) => ({ ...entry, kind: "local" }));
    phoneCanImport = true;
    el.phoneStatus.textContent = phoneEntries.length
      ? `找到 ${phoneEntries.length} 个子文件夹`
      : "这个文件夹没有子文件夹，可以直接选择它。";
    renderPhone();
  }

  async function loadPhoneFolder(path) {
    if (!api || phoneImportActive) return;
    const generation = ++phoneListGeneration;
    phoneLoading = true;
    localPath = null;
    localParent = null;
    phonePath = Array.isArray(path) ? path.slice() : [];
    phoneEntries = [];
    phoneCanImport = false;
    el.phoneFilter.value = "";
    setPhoneError("");
    el.phoneStatus.textContent = "正在读取手机文件夹…";
    updatePhoneInstructions();
    renderPhone();
    let result;
    try {
      result = await api.phone_list(phoneMethod, phonePath);
    } catch (error) {
      if (generation !== phoneListGeneration) return;
      phoneLoading = false;
      el.phoneStatus.textContent = "";
      setPhoneError(`读取手机文件夹失败：${error && error.message ? error.message : error}`);
      renderPhone();
      return;
    }
    if (generation !== phoneListGeneration || phoneImportActive) return;
    phoneLoading = false;
    if (!result || !result.ok) {
      el.phoneStatus.textContent = "请检查手机连接，或换一种连接方式。";
      setPhoneError((result && result.error) || "无法读取手机文件夹。");
      renderPhone();
      return;
    }
    phonePath = Array.isArray(result.segments) ? result.segments.slice() : phonePath;
    phoneEntries = Array.isArray(result.entries) ? result.entries : [];
    phoneCanImport = Boolean(result.canImport);
    el.phoneStatus.textContent = result.note || (phoneEntries.length ? `找到 ${phoneEntries.length} 个子文件夹` : "");
    const autoEnter = phoneEntries.length === 1
      && (phonePath.length === 0 || (phoneMethod === "mtp" && phonePath.length === 1));
    if (autoEnter) {
      await loadPhoneFolder([...phonePath, phoneEntries[0].name]);
      return;
    }
    renderPhone();
  }

  function chooseBrowserTab(tab) {
    if (phoneImportActive || phoneLoading) return;
    if (tab === "adb") {
      phoneMethod = "adb";
      localPath = null;
      phonePath = [];
      phoneEntries = [];
      phoneCanImport = false;
      el.phoneFilter.value = "";
      setPhoneError("");
      el.phoneStatus.textContent = "";
      updatePhoneInstructions();
      renderPhone();
      loadPhoneFolder([]);
    } else if (tab === "pc") {
      loadPcRoot();
    }
  }

  function openPhoneDialog() {
    if (!api || busy || phoneImportActive) return;
    stopPhoneImportPoll();
    phoneMethod = "pc";
    localPath = null;
    localParent = null;
    phonePath = [];
    phoneEntries = [];
    phoneCanImport = false;
    phoneLoading = false;
    phoneCancelRequested = false;
    phoneListGeneration += 1;
    el.phoneFilter.value = "";
    updatePhoneInstructions();
    setPhoneError("");
    el.phoneStatus.textContent = "";
    el.phoneProgress.hidden = true;
    el.phoneList.hidden = false;
    renderPhone();
    if (!el.phoneDialog.open) el.phoneDialog.showModal();
    loadPcRoot();
  }

  function resetPhoneDialog() {
    stopPhoneImportPoll();
    phoneListGeneration += 1;
    phoneLoading = false;
    phoneImportActive = false;
    phoneCancelRequested = false;
    phoneMethod = "pc";
    phonePath = [];
    localPath = null;
    localParent = null;
    el.phoneProgress.hidden = true;
    el.phoneList.hidden = false;
    setPhoneError("");
    renderPhoneChrome();
  }

  function updatePhoneProgress(state) {
    let title = "正在准备手机作品";
    if (state.phase === "scanning") title = "正在手机上查找音频";
    else if (state.phase === "copying") title = "正在临时复制音频到电脑";
    else if (state.phase === "scanning_local") title = "正在检查选择的作品";
    el.phoneProgressTitle.textContent = title;
    const total = Number(state.filesTotal) || 0;
    const done = Number(state.filesDone) || 0;
    const percent = total > 0 ? Math.max(3, Math.min(100, Math.round((done / total) * 100))) : 0;
    el.phoneProgressFill.style.width = `${percent}%`;
    const details = [];
    if (total > 0) details.push(`${done} / ${total} 个音频`);
    if (Number(state.bytesDone)) details.push(formatBytes(state.bytesDone));
    else if (Number(state.bytesTotal)) details.push(`共 ${formatBytes(state.bytesTotal)}`);
    const message = state.message || "";
    el.phoneProgressDetail.textContent = details.length ? `${message} · ${details.join(" · ")}` : message;
  }

  async function pollPhoneImport() {
    if (!api || !phoneImportActive) return;
    let state;
    try {
      state = await api.get_phone_import_state();
    } catch (error) {
      stopPhoneImportPoll();
      phoneImportActive = false;
      phoneCancelRequested = false;
      setPhoneError("和手机导入进程失去了联系，请重新打开导入窗口。");
      renderPhone();
      return;
    }
    if (!phoneImportActive) return;
    if (state && state.state === "running") {
      updatePhoneProgress(state);
      return;
    }
    stopPhoneImportPoll();
    if (state && state.state === "done" && state.result && state.result.ok) {
      phoneImportActive = false;
      phoneCancelRequested = false;
      el.phoneDialog.close();
      applyFolder(state.result);
      showToast("已选好手机作品，音频已准备好。");
      return;
    }
    phoneImportActive = false;
    phoneCancelRequested = false;
    if (state && state.state === "cancelled") {
      setPhoneError(state.error || "已取消导入。");
    } else {
      setPhoneError((state && state.error) || "准备手机作品失败。");
    }
    el.phoneProgress.hidden = true;
    el.phoneList.hidden = false;
    renderPhone();
  }

  async function startPhoneImport() {
    if (!api || phoneImportActive || phoneLoading || !phoneCanImport) return;
    const method = phoneMethod;
    const path = phonePath.slice();
    phoneImportActive = true;
    phoneCancelRequested = false;
    setPhoneError("");
    el.phoneProgressTitle.textContent = "正在准备手机作品";
    el.phoneProgressFill.style.width = "0%";
    el.phoneProgressDetail.textContent = "正在准备读取手机文件夹…";
    renderPhone();
    let reply;
    try {
      reply = await api.start_phone_import(method, path);
    } catch (error) {
      reply = { ok: false, error: error && error.message ? error.message : String(error) };
    }
    if (!reply || !reply.ok) {
      phoneImportActive = false;
      setPhoneError((reply && reply.error) || "无法开始手机导入。");
      renderPhone();
      return;
    }
    phoneImportPoll = window.setInterval(pollPhoneImport, 300);
    await pollPhoneImport();
  }

  async function confirmPhoneSelection() {
    if (!api || phoneImportActive || phoneLoading) return;
    if (phoneMethod === "pc") {
      if (!localPath || !phoneCanImport) return;
      await confirmLocalFolder(localPath);
      return;
    }
    if (!phoneCanImport) return;
    await startPhoneImport();
  }

  async function confirmLocalFolder(path) {
    if (!api || phoneImportActive || phoneLoading) return;
    const generation = ++phoneListGeneration;
    phoneLoading = true;
    setPhoneError("");
    el.phoneStatus.textContent = "正在检查这个文件夹里的音频…";
    renderPhone();
    let result;
    try {
      result = await api.scan_folder(path);
    } catch (error) {
      result = { ok: false, error: error && error.message ? error.message : String(error) };
    }
    if (generation !== phoneListGeneration) return;
    phoneLoading = false;
    if (!result || !result.ok) {
      setPhoneError((result && result.error) || "这个文件夹无法读取。");
      el.phoneStatus.textContent = "换一个文件夹，或进入包含音频的作品文件夹。";
      renderPhone();
      return;
    }
    el.phoneDialog.close();
    applyFolder(result);
  }

  async function requestPhoneCancelImport() {
    if (!api || !phoneImportActive || phoneCancelRequested) return;
    phoneCancelRequested = true;
    renderPhoneChrome();
    try {
      const reply = await api.cancel_phone_import();
      if (reply && reply.ok === false) {
        phoneCancelRequested = false;
        setPhoneError(reply.error || "无法取消手机导入。");
        renderPhoneChrome();
      }
    } catch (error) {
      phoneCancelRequested = false;
      setPhoneError(`无法取消手机导入：${error && error.message ? error.message : error}`);
      renderPhoneChrome();
    }
  }

  function openKeyDialog() {
    el.keyError.hidden = true;
    el.keyError.textContent = "";
    el.keyInput.value = "";
    if (typeof el.keyDialog.showModal === "function") {
      el.keyDialog.showModal();
      window.setTimeout(() => el.keyInput.focus(), 60);
    } else {
      el.keyDialog.setAttribute("open", "");
    }
  }

  function closeKeyDialog() {
    if (typeof el.keyDialog.close === "function") el.keyDialog.close();
    else el.keyDialog.removeAttribute("open");
  }

  async function saveKey() {
    const value = el.keyInput.value.trim();
    if (!value) {
      el.keyError.textContent = "请先填入你的 DeepSeek API Key。";
      el.keyError.hidden = false;
      el.keyInput.focus();
      return;
    }
    if (!api) return;
    el.keySaveBtn.disabled = true;
    try {
      const result = await api.save_api_key(value);
      if (!result || !result.ok) {
        el.keyError.textContent = (result && result.error) || "这个 Key 没有保存成功，请再试一次。";
        el.keyError.hidden = false;
        return;
      }
      applyHasKey(true);
      el.keyInput.value = "";
      closeKeyDialog();
      showToast("API Key 已保存在本机");
    } catch (error) {
      el.keyError.textContent = `保存失败：${error && error.message ? error.message : error}`;
      el.keyError.hidden = false;
    } finally {
      el.keySaveBtn.disabled = false;
    }
  }

  function formatElapsed(seconds) {
    const value = Math.max(0, Math.floor(Number(seconds) || 0));
    return `${String(Math.floor(value / 60)).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}`;
  }

  function tickElapsed() {
    if (!startedAt) return;
    el.runElapsed.textContent = formatElapsed((Date.now() - startedAt) / 1000);
  }

  function startElapsedClock() {
    startedAt = Date.now();
    tickElapsed();
    window.clearInterval(elapsedTimer);
    elapsedTimer = window.setInterval(tickElapsed, 500);
  }

  function stopElapsedClock() {
    window.clearInterval(elapsedTimer);
    elapsedTimer = null;
  }

  function renderRunState(state) {
    if (!state) return;
    if (state.elapsedSec != null) el.runElapsed.textContent = formatElapsed(state.elapsedSec);
    const logs = Array.isArray(state.logs) ? state.logs : [];
    const text = logs.join("\n");
    if (text !== lastLogText) {
      lastLogText = text;
      el.runLog.textContent = text;
      el.runLog.scrollTop = el.runLog.scrollHeight;
    }
    const stage = Number(state.stage) || 1;
    const title = state.stageTitle || (stageTitles[stage] ? stageTitles[stage][0] : "正在制作");
    const sub = state.stageDetail || (stageTitles[stage] ? stageTitles[stage][1] : "");
    el.runTitle.textContent = title;
    el.runSub.textContent = sub;
    for (const node of el.runStages.querySelectorAll(".run-stage")) {
      const n = Number(node.dataset.stage);
      node.classList.toggle("is-done", n < stage || state.state === "done");
      node.classList.toggle("is-active", n === stage && state.state === "running");
    }
  }

  function showDone(result) {
    const stats = result || {};
    el.doneAudio.textContent = String(stats.audio ?? 0);
    el.doneFiles.textContent = String(stats.lrcCount ?? 0);
    el.doneLines.textContent = String(stats.lrcLines ?? 0);
    let doneDesc = `${stats.audio ?? 0} 个音频已处理，${stats.lrcCount ?? 0} 个 LRC 已放入作品文件夹下的「字幕」文件夹；中间文件已清理。`;
    let doneFooter = "字幕已生成 · 可以导入幕读的作品字幕夹了";
    let localCopyCleaned = false;
    const upload = stats.phoneUpload;
    if (upload && upload.ok) {
      if (stats.localCopyCleaned) {
        doneDesc = `${stats.audio ?? 0} 个音频已处理，${stats.lrcCount ?? 0} 个 LRC 已生成并写回手机原作品的「字幕」文件夹；电脑上的临时音频副本已清理。`;
        localCopyCleaned = true;
      } else {
        doneDesc = `${stats.audio ?? 0} 个音频已处理，${stats.lrcCount ?? 0} 个 LRC 已生成并写回手机原作品的「字幕」文件夹；但电脑上的临时音频副本未能清理：${stats.localCleanupError || "请稍后手动删除 imports 中的副本"}。`;
      }
      doneFooter = "字幕已写回手机 · 打开手机的「字幕」文件夹即可";
      showToast("已把字幕写回手机的「字幕」文件夹。");
    } else if (upload && !upload.ok) {
      doneDesc = `${stats.audio ?? 0} 个音频已处理，${stats.lrcCount ?? 0} 个 LRC 已生成在电脑的「字幕」文件夹，但写回手机失败：${upload.error || "请检查手机连接"}。本机副本仍在，请检查连接后再把「字幕」文件夹复制回手机。`;
      doneFooter = "本地字幕已生成 · 手机回传失败";
      showToast("字幕已生成在电脑，但没能写回手机。");
    }
    el.doneDesc.textContent = doneDesc;
    el.openFolderBtn.hidden = localCopyCleaned;
    document.body.dataset.state = "done";
    el.startBtn.hidden = true;
    el.cancelBtn.hidden = true;
    el.startHint.textContent = "字幕生成完成 · 作品文件夹已备好";
    setFooter(doneFooter);
    setView("viewDone");
    stopElapsedClock();
    refreshCapabilities();
  }

  function showWaitingPhone(state) {
    const stats = (state && state.result) || {};
    const retrying = Boolean(state && state.returnRetrying);
    const error = (stats.phoneUpload && stats.phoneUpload.error) || (state && state.returnLastError) || "";
    waitingLrcFolder = stats.lrcFolder || "";
    el.waitingAudio.textContent = String(stats.audio ?? 0);
    el.waitingFiles.textContent = String(stats.lrcCount ?? 0);
    el.waitingLines.textContent = String(stats.lrcLines ?? 0);
    const produced = `${stats.audio ?? 0} 个音频已经处理完，${stats.lrcCount ?? 0} 个 LRC 已生成在电脑的「字幕」文件夹。`;
    el.waitingDesc.textContent = retrying
      ? `${produced}电脑副本仍保留，正在尝试把字幕写回手机，请不要断开 USB。`
      : `${produced}电脑副本和字幕都已保留；把手机重新接上后即可继续写回，不需要重新听写或翻译。`;
    el.waitingNote.textContent = retrying
      ? ((state && state.stageDetail) || "正在检查手机连接并回传字幕…")
      : (error ? `上次没有检测到可写回的手机：${error}　请解锁手机并连接 USB，选择「传输文件 / MTP」。连接后会自动重试，也可以点「立即重试回传」。`
               : "保持手机解锁，连接 USB 并选择「传输文件 / MTP」。连接后会自动重试回传，不需要重新听写或翻译。");
    el.retryUploadBtn.disabled = retrying;
    el.retryUploadBtn.textContent = retrying ? "正在回传…" : "立即重试回传";
    el.openWaitingFolderBtn.disabled = !waitingLrcFolder;
    el.dismissWaitingBtn.disabled = retrying;
    busy = false;
    document.body.dataset.state = "waiting_phone";
    el.startBtn.hidden = true;
    el.cancelBtn.hidden = true;
    el.startHint.textContent = "字幕已生成 · 等待写回手机";
    setFooter(retrying ? "正在回传字幕到手机…" : "字幕已生成 · 等待手机重新连接回传");
    setView("viewWaiting");
  }

  async function retryPhoneUpload() {
    if (!api) return;
    el.retryUploadBtn.disabled = true;
    try {
      const reply = await api.retry_phone_return();
      if (reply && reply.ok === false) {
        showToast(reply.error || "现在没有等待回传的字幕。");
      }
    } catch (error) {
      showToast(`重试回传失败：${error}`);
    }
    pollRun();
  }

  async function openWaitingFolder() {
    if (!api || !waitingLrcFolder) return;
    const result = await api.open_folder(waitingLrcFolder);
    if (!result || !result.ok) showToast((result && result.error) || "打不开电脑字幕文件夹。");
  }

  async function dismissWaiting() {
    if (!api) return;
    if (!window.confirm("字幕和电脑副本会保留，但不再自动等待手机回传。之后可以在 imports 文件夹里找到字幕。确定吗？")) return;
    await api.dismiss_phone_return();
    resetToIdle(true, false);
    showToast("字幕和电脑副本已保留，可在 imports 文件夹中找到。");
  }

  function showError(message, detail, state) {
    el.errorKicker.textContent = state === "cancelled" ? "已停止" : "未完成";
    el.errorMessage.textContent = message || "这次没有完成。请再试一次。";
    el.errorDetail.textContent = detail || "";
    el.errorDetail.hidden = !detail;
    document.body.dataset.state = "error";
    el.startBtn.hidden = true;
    el.cancelBtn.hidden = true;
    el.startHint.textContent = "这次没有完成 · 可以重试或更换作品";
    setFooter("这次没有完成");
    setView("viewError");
    stopElapsedClock();
  }

  async function pollRun() {
    if (!api) return;
    let state;
    try {
      state = await api.get_run_state();
    } catch (error) {
      busy = false;
      stopElapsedClock();
      showError("和制作进程失去了联系。请重新打开字幕工坊再试。", String(error), "error");
      return;
    }
    renderRunState(state);
    if (state && state.state === "running") {
      pollTimer = window.setTimeout(pollRun, 550);
      return;
    }
    if (state && state.state === "waiting_phone") {
      stopElapsedClock();
      showWaitingPhone(state);
      pollTimer = window.setTimeout(pollRun, 750);
      return;
    }
    busy = false;
    pollTimer = null;
    stopElapsedClock();
    if (state && state.state === "done") {
      showDone(state.result || {});
    } else if (state && state.state === "cancelled") {
      showError("任务已取消，没有生成新的字幕。", (state.logs || []).slice(-5).join("\n"), "cancelled");
    } else {
      const detail = state && state.error ? state.error : "";
      const tail = (state && state.logs ? state.logs.slice(-6).join("\n") : "");
      showError(
        "这次没有做完。可以看下面的线索再试一次；常见原因是翻译 API Key、网络或模型缓存。",
        [detail, tail].filter(Boolean).join("\n\n"),
        "error"
      );
    }
  }

  async function beginRun(config) {
    if (!api || busy) return;
    if (!config || !config.folder) return;
    if (!hasKey) {
      openKeyDialog();
      return;
    }
    busy = true;
    lastConfig = { ...config };
    lastLogText = "";
    el.runLog.textContent = "正在准备制作…";
    el.runTitle.textContent = "准备制作";
    el.runSub.textContent = "正在验收作品文件夹与翻译服务。";
    for (const node of el.runStages.querySelectorAll(".run-stage")) {
      node.classList.remove("is-done", "is-active");
    }
    el.runElapsed.textContent = "00:00";
    document.body.dataset.state = "running";
    el.startBtn.hidden = true;
    el.cancelBtn.hidden = false;
    el.startHint.textContent = "正在制作字幕，请稍候。";
    setFooter("正在制作字幕…");
    setView("viewRunning");
    startElapsedClock();

    let reply;
    try {
      reply = await api.start_run(config);
    } catch (error) {
      reply = { ok: false, error: String(error) };
    }
    if (!reply || !reply.ok) {
      busy = false;
      stopElapsedClock();
      showError((reply && reply.error) || "任务没有启动成功。", "", "error");
      return;
    }
    pollRun();
  }

  function currentConfig() {
    if (!folder) return null;
    return {
      folder: folder.path,
      dedupe: Boolean(el.dedupeToggle.checked),
      only_mp3: Boolean(el.mp3Toggle.checked),
      mode: selectedMode,
    };
  }

  async function cancelRun() {
    if (!api || !busy) return;
    el.cancelBtn.disabled = true;
    try {
      await api.cancel_run();
    } catch (error) {
      showToast(`取消失败：${error}`);
    } finally {
      el.cancelBtn.disabled = false;
    }
  }

  async function openResultFolder() {
    if (!api || !folder) return;
    try {
      const result = await api.open_folder(folder.path);
      if (!result || !result.ok) showToast((result && result.error) || "打不开作品文件夹。");
    } catch (error) {
      showToast(`打不开作品文件夹：${error}`);
    }
  }

  function bindEvents() {
    el.pickFolderBtn.addEventListener("click", openPhoneDialog);
    el.changeFolderBtn.addEventListener("click", openPhoneDialog);
    el.editKeyBtn.addEventListener("click", openKeyDialog);
    el.keyCancelBtn.addEventListener("click", closeKeyDialog);
    el.keySaveBtn.addEventListener("click", saveKey);
    el.keyInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") { event.preventDefault(); saveKey(); }
    });
    el.keyDialog.addEventListener("click", (event) => {
      if (event.target === el.keyDialog) closeKeyDialog();
    });
    el.startBtn.addEventListener("click", () => beginRun(currentConfig()));
    el.cancelBtn.addEventListener("click", cancelRun);
    el.openFolderBtn.addEventListener("click", openResultFolder);
    el.retryUploadBtn.addEventListener("click", retryPhoneUpload);
    el.openWaitingFolderBtn.addEventListener("click", openWaitingFolder);
    el.dismissWaitingBtn.addEventListener("click", dismissWaiting);
    el.againBtn.addEventListener("click", () => resetToIdle(true, true));
    el.errorBackBtn.addEventListener("click", () => resetToIdle(true, true));
    el.retryBtn.addEventListener("click", () => {
      if (!lastConfig) { resetToIdle(false, true); return; }
      busy = false;
      beginRun(lastConfig);
    });
    for (const button of el.modeButtons) {
      button.addEventListener("click", () => chooseMode(button.dataset.mode));
    }
    for (const button of el.phoneModeButtons) {
      button.addEventListener("click", () => chooseBrowserTab(button.dataset.browserTab));
    }
    el.phoneUpBtn.addEventListener("click", () => {
      if (phoneImportActive || phoneLoading) return;
      if (phoneMethod === "pc") {
        if (!localPath) return;
        if (localParent) loadLocalFolder(localParent);
        else loadPcRoot();
      } else if (phonePath.length > 0) {
        loadPhoneFolder(phonePath.slice(0, -1));
      }
    });
    el.phoneRefreshBtn.addEventListener("click", () => {
      if (phoneImportActive || phoneLoading) return;
      if (phoneMethod === "pc") {
        if (localPath) loadLocalFolder(localPath);
        else loadPcRoot();
      } else {
        loadPhoneFolder(phonePath);
      }
    });
    el.phoneFilter.addEventListener("input", () => {
      if (!phoneImportActive && !phoneLoading) renderPhone();
    });
    el.phoneImportBtn.addEventListener("click", confirmPhoneSelection);
    el.phoneCancelBtn.addEventListener("click", () => {
      if (phoneImportActive) requestPhoneCancelImport();
      else el.phoneDialog.close();
    });
    el.phoneDialog.addEventListener("cancel", (event) => {
      if (phoneImportActive) {
        event.preventDefault();
        requestPhoneCancelImport();
      }
    });
    el.phoneDialog.addEventListener("close", resetPhoneDialog);
    el.phoneDialog.addEventListener("click", (event) => {
      if (event.target === el.phoneDialog && !phoneImportActive) el.phoneDialog.close();
    });
  }

  async function boot() {
    if (apiReady || booting) return;
    if (!chromeReady) {
      installChrome();
      bindEvents();
      chromeReady = true;
    }
    // DOMContentLoaded normally arrives before pywebview injects its bridge.
    // Stay ready for the later pywebviewready event instead of latching early.
    if (!window.pywebview || !window.pywebview.api) return;
    booting = true;
    api = window.pywebview.api;
    try {
      const initial = await api.get_initial_state();
      if (initial.version) {
        el.topVersion.textContent = `WhisperJAV ${initial.version}`;
      }
      modelReady = Boolean(initial.modelReady);
      fidelityReady = Boolean(initial.fidelityReady);
      updateModeUI();
      applyHasKey(Boolean(initial.hasKey));
      el.startBtn.hidden = false;
      el.cancelBtn.hidden = true;
      updateStartState();
      apiReady = true;
      const pendingState = await api.get_run_state();
      if (pendingState && pendingState.state === "waiting_phone") {
        showWaitingPhone(pendingState);
        pollTimer = window.setTimeout(pollRun, 750);
      }
      document.documentElement.dataset.ready = "true";
    } catch (error) {
      showToast("界面初始化失败，请重新打开字幕工坊。");
    } finally {
      booting = false;
    }
  }

  window.addEventListener("pywebviewready", boot);
  if (document.readyState === "loading") {
    window.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }

  // Small hook for local UI smoke tests; never touches the API key.
  window.__hudPreview = { applyFolder, resetToIdle };
})();
