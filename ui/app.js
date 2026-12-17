/* SPDX-License-Identifier: GPL-3.0-only */
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const viewIds = ["viewIdle", "viewRunning", "viewDone", "viewError"];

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
    errorKicker: $(".error-kicker"), errorMessage: $("#errorMessage"), errorDetail: $("#errorDetail"),
    retryBtn: $("#retryBtn"), errorBackBtn: $("#errorBackBtn"),
    dedupeToggle: $("#dedupeToggle"), mp3Toggle: $("#mp3Toggle"),
    toast: $("#toast"),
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

  const stageTitles = {
    1: ["听写日文", "WhisperJAV 正在本机分析音频，请让它安静地听完。"],
    2: ["翻译成中文", "DeepSeek 正在推敲每一句的语气与停顿。"],
    3: ["写入 LRC", "正在把中文和时间轴整理成幕读可读的字幕。"],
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
    if (openPicker) pickFolder();
  }

  async function pickFolder() {
    if (!api) return;
    if (busy) return;
    try {
      const result = await api.choose_folder();
      applyFolder(result);
    } catch (error) {
      showToast(`打开文件夹失败：${error && error.message ? error.message : error}`);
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
    el.doneDesc.textContent = `${stats.audio ?? 0} 个音频已处理，${stats.lrcCount ?? 0} 个 LRC 已放入作品文件夹下的「字幕」文件夹；中间文件已清理。`;
    document.body.dataset.state = "done";
    el.startBtn.hidden = true;
    el.cancelBtn.hidden = true;
    el.startHint.textContent = "字幕生成完成 · 作品文件夹已备好";
    setFooter("字幕已生成 · 可以导入幕读的作品字幕夹了");
    setView("viewDone");
    stopElapsedClock();
    refreshCapabilities();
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
    el.pickFolderBtn.addEventListener("click", pickFolder);
    el.changeFolderBtn.addEventListener("click", pickFolder);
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
