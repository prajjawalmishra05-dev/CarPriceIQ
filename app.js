/* CarPriceIQ front end: form, result card and the AutoBot voice assistant. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const APP = JSON.parse($("#app-data").textContent);
  const FIELDS = ["year", "present_price", "kms_driven", "fuel_type", "seller_type", "transmission", "owner"];
  const NUMERIC = new Set(["year", "present_price", "kms_driven", "owner"]);
  const FIELD_LABELS = {
    year: "Year", present_price: "Showroom price", kms_driven: "Kilometres driven",
    fuel_type: "Fuel type", seller_type: "Seller type", transmission: "Transmission", owner: "Previous owners",
  };

  const form = $("#car-form");
  const resultEl = $("#result");
  const errorEl = $("#form-error");
  const submitBtn = $("#submit-btn");

  /* shared conversation state: the form and the bot always edit the same details */
  const state = { slots: {}, awaiting: null, result: null };

  /* ------------------------------------------------------------------ theme */
  $("#theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("carpriceiq-theme", next); } catch (e) { /* private mode */ }
  });

  /* ------------------------------------------------------------------- form */
  function getFormValues() {
    const out = {};
    FIELDS.forEach((name) => {
      if (name === "fuel_type" || name === "seller_type" || name === "transmission" || name === "owner") {
        const checked = form.querySelector(`input[name="${name}"]:checked`);
        if (checked) out[name] = NUMERIC.has(name) ? Number(checked.value) : checked.value;
      } else {
        const el = form.elements[name];
        if (el && el.value.trim() !== "" && !Number.isNaN(Number(el.value))) out[name] = Number(el.value);
      }
    });
    return out;
  }

  function flash(name) {
    const wrap = form.querySelector(`.field[data-field="${name}"]`);
    if (!wrap || reduceMotion) return;
    wrap.classList.remove("flash");
    void wrap.offsetWidth; // restart the animation
    wrap.classList.add("flash");
  }

  function setField(name, value) {
    if (value === undefined || value === null) return;
    if (name === "fuel_type" || name === "seller_type" || name === "transmission" || name === "owner") {
      const radio = form.querySelector(`input[name="${name}"][value="${String(value)}"]`);
      if (!radio || radio.checked) return;
      radio.checked = true;
    } else {
      const el = form.elements[name];
      if (!el || Number(el.value) === Number(value)) return;
      el.value = value;
    }
    flash(name);
    const wrap = form.querySelector(`.field[data-field="${name}"]`);
    if (wrap) wrap.classList.remove("invalid");
  }

  function fillForm(slots) { FIELDS.forEach((name) => setField(name, slots[name])); }

  function clearForm() {
    form.reset();
    $$("input[type=radio]", form).forEach((r) => { r.checked = false; });
    $$("input[type=number]", form).forEach((i) => { i.value = ""; });
    $$(".field", form).forEach((f) => f.classList.remove("invalid"));
    hideError();
    state.slots = {};
    state.awaiting = null;
    state.result = null;
    showEmpty();
  }

  function showError(msg) { errorEl.textContent = msg; errorEl.hidden = false; }
  function hideError() { errorEl.hidden = true; errorEl.textContent = ""; }

  form.addEventListener("input", () => { state.slots = getFormValues(); });
  form.addEventListener("change", () => { state.slots = getFormValues(); });
  $("#reset-form").addEventListener("click", clearForm);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideError();
    const values = getFormValues();
    const missing = FIELDS.filter((n) => values[n] === undefined);
    $$(".field", form).forEach((f) => f.classList.toggle("invalid", missing.includes(f.dataset.field)));
    if (missing.length) {
      showError("Please fill in: " + missing.map((n) => FIELD_LABELS[n]).join(", ") + ".");
      return;
    }
    submitBtn.classList.add("busy");
    try {
      const data = await postJSON("/api/predict", values);
      if (!data.ok) throw new Error(data.error || "Could not estimate the price.");
      renderResult(data.result);
      if (window.innerWidth <= 920) resultEl.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      showError(err.message || "Could not reach the server.");
    } finally {
      submitBtn.classList.remove("busy");
    }
  });

  async function postJSON(url, body, timeoutMs = 20000) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: ctrl.signal,
      });
      return await res.json();
    } finally {
      clearTimeout(timer);
    }
  }

  /* ----------------------------------------------------------------- result */
  const CAR_SVG = `<svg viewBox="0 0 220 96" aria-hidden="true"><path d="M12 70V58c0-6 4-10 10-11l26-5 22-22c3-3 7-5 11-5h40c5 0 9 2 12 5l21 22 33 6c6 1 10 5 10 11v11"/><path d="M12 70h28M80 70h66M186 70h22"/><path d="M70 42h40V22H88zM118 42h38L138 22h-20z"/><circle cx="62" cy="72" r="14"/><circle cx="166" cy="72" r="14"/></svg>`;

  function showEmpty() {
    resultEl.innerHTML = `
      <div class="empty">
        ${CAR_SVG}
        <h3>Your estimate appears here</h3>
        <p>Fill in the form, or tap the mic and say <q>2017 petrol manual, 8 lakh showroom, 45000 km, first owner</q>.</p>
      </div>`;
  }

  const ownerText = (n) => (n === 0 ? "First owner" : `${n}${n >= 3 ? "+" : ""} previous owner${n === 1 ? "" : "s"}`);

  function spokenResult(r) {
    let t = `The estimated selling price is about ${r.price_lakhs} lakh rupees.`;
    if (r.low_lakhs !== null && r.high_lakhs !== null && r.high_lakhs - r.low_lakhs >= 0.05) {
      t += ` A likely range is ${r.low_lakhs} to ${r.high_lakhs} lakh.`;
    }
    if (r.retained_pct !== null) t += ` That is about ${r.retained_pct} percent of the showroom price.`;
    return t;
  }

  function renderResult(r) {
    state.result = r;
    const i = r.inputs;
    const scaleMax = Math.max(i.present_price, r.high_lakhs || 0, r.price_lakhs, 0.01);
    const pct = (v) => Math.min(100, Math.max(0, (v / scaleMax) * 100));
    const hasRange = r.low_lakhs !== null && r.high_lakhs !== null;

    resultEl.innerHTML = `
      <div class="pop">
        <p class="res-label">Estimated selling price</p>
        <div class="res-price"><span class="res-big" id="count">${r.price_lakhs.toFixed(2)}</span><span class="res-unit">lakh</span></div>
        <p class="res-exact">≈ ${esc(r.price_text)}</p>

        <div class="meter" aria-hidden="${hasRange ? "false" : "true"}">
          <div class="meter-track">
            ${hasRange ? `<div class="meter-range" style="left:${pct(r.low_lakhs)}%;width:${Math.max(pct(r.high_lakhs) - pct(r.low_lakhs), 1.5)}%"></div>` : ""}
            <div class="meter-pin" style="left:${pct(r.price_lakhs)}%"></div>
          </div>
          <div class="meter-scale"><span>₹0</span><span>Showroom ${esc(r.present_text)}</span></div>
          ${hasRange ? `<p class="meter-range-text">Likely range <b>${esc(r.low_text)}</b> to <b>${esc(r.high_text)}</b></p>` : ""}
        </div>

        <div class="stats">
          <div class="stat"><b>${r.retained_pct}%</b><span>of showroom value kept</span></div>
          <div class="stat"><b>${Math.abs(r.loss_lakhs).toFixed(2)} L</b><span>${r.loss_lakhs >= 0 ? "lost to depreciation" : "above showroom price"}</span></div>
        </div>

        <ul class="tags">
          <li>${esc(i.year)}</li>
          <li>${Number(i.kms_driven).toLocaleString("en-IN")} km</li>
          <li>${esc(i.fuel_type)}</li>
          <li>${esc(i.transmission)}</li>
          <li>${esc(i.seller_type)} seller</li>
          <li>${esc(ownerText(i.owner))}</li>
        </ul>

        <div class="res-actions">
          <button class="btn ghost" id="speak-result" type="button">Read aloud</button>
          <button class="btn ghost" id="new-estimate" type="button">New estimate</button>
        </div>
      </div>`;

    $("#speak-result").addEventListener("click", () => speak(spokenResult(r), null, true));
    $("#new-estimate").addEventListener("click", () => { clearForm(); window.scrollTo({ top: 0, behavior: "smooth" }); });

    if (!reduceMotion) {
      const el = $("#count");
      const target = r.price_lakhs;
      const t0 = performance.now();
      const tick = (now) => {
        const p = Math.min(1, (now - t0) / 700);
        el.textContent = (target * (1 - Math.pow(1 - p, 3))).toFixed(2);
        if (p < 1 && el.isConnected) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }
  }

  /* ============================================================ AutoBot ==== */
  const bot = $("#bot");
  const fab = $("#bot-fab");
  const messages = $("#messages");
  const input = $("#bot-input");
  const mic = $("#mic");
  const orb = $("#orb");
  const statusEl = $("#bot-status");
  const liveEl = $("#live");
  const noteEl = $("#bot-note");
  const langSel = $("#bot-lang");
  const optSpeak = $("#opt-speak");
  const optHands = $("#opt-hands");

  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const canSpeak = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;

  let recognizer = null;
  let listening = false;
  let speaking = false;
  let busy = false;
  let speakToken = 0;
  let silentRounds = 0;
  let greeted = false;

  /* ---- panel open / close ---- */
  function openBot(startMic) {
    document.body.classList.add("bot-open");
    bot.setAttribute("aria-hidden", "false");
    fab.setAttribute("aria-expanded", "true");
    if (!greeted) {
      greeted = true;
      addMsg("bot", SpeechRec
        ? "Hi, I'm AutoBot. Tap the mic and tell me about your car, for example: 2017 petrol manual, 8 lakh showroom price, 45000 kilometres, individual, first owner."
        : "Hi, I'm AutoBot. Type the details of your car and I will fill the form and estimate the price.");
    }
    if (!SpeechRec) showNote("Voice input is not supported in this browser. Try Chrome, Edge or Safari, or type your message.");
    if (startMic && SpeechRec) startListening(); else mic.focus();
  }

  function closeBot() {
    stopListening();
    stopSpeaking();
    document.body.classList.remove("bot-open");
    bot.setAttribute("aria-hidden", "true");
    fab.setAttribute("aria-expanded", "false");
    fab.focus();
  }

  fab.addEventListener("click", () => openBot(false));
  $("#open-bot-top").addEventListener("click", () => openBot(false));
  $("#open-bot-hero").addEventListener("click", () => openBot(true));
  $("#bot-close").addEventListener("click", closeBot);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.body.classList.contains("bot-open")) closeBot();
  });

  /* ---- messages ---- */
  function addMsg(role, text) {
    const el = document.createElement("div");
    el.className = `msg m-${role}`;
    el.textContent = text;
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
    return el;
  }
  function addTyping() {
    const el = document.createElement("div");
    el.className = "msg m-bot typing";
    el.setAttribute("aria-label", "AutoBot is thinking");
    el.innerHTML = "<i></i><i></i><i></i>";
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
    return el;
  }
  function showNote(text) { noteEl.textContent = text; noteEl.hidden = false; }
  function hideNote() { noteEl.hidden = true; }

  function refreshStatus() {
    let label = "Ready", cls = "";
    if (listening) { label = "Listening…"; cls = "listening"; }
    else if (busy) { label = "Thinking…"; cls = "thinking"; }
    else if (speaking) { label = "Speaking…"; cls = "speaking"; }
    statusEl.textContent = label;
    orb.className = "orb " + cls;
    mic.classList.toggle("on", listening);
    mic.setAttribute("aria-pressed", String(listening));
    mic.setAttribute("aria-label", listening ? "Stop listening" : "Start speaking");
  }

  /* ---- sending a message to the server ---- */
  async function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    stopSpeaking();
    hideNote();
    addMsg("user", text);
    input.value = "";
    busy = true;
    refreshStatus();
    const typing = addTyping();

    let data = null;
    try {
      data = await postJSON("/chat", { message: text, slots: state.slots, awaiting: state.awaiting });
    } catch (err) {
      data = null;
    }
    typing.remove();
    busy = false;

    if (!data || typeof data.reply !== "string") {
      const msg = "Sorry, I could not reach the server. Please try again.";
      addMsg("bot", msg);
      refreshStatus();
      speak(msg, null);
      return;
    }

    state.slots = data.slots || {};
    state.awaiting = data.awaiting || null;
    if (data.reset) clearFormKeepBot();
    else fillForm(state.slots);
    if (data.result) {
      renderResult(data.result);
      if (window.innerWidth > 560 && window.innerWidth <= 920) resultEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    addMsg("bot", data.reply);
    if (data.end) optHands.checked = false;
    speak(data.reply, () => {
      if (optHands.checked && SpeechRec && document.body.classList.contains("bot-open")) startListening();
    });
    refreshStatus();
  }

  function clearFormKeepBot() {
    clearForm();
    state.awaiting = "year";
  }

  $("#composer").addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });
  $("#suggest").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-say]");
    if (b) send(b.dataset.say);
  });

  /* ---- text to speech ---- */
  function pickVoice(lang) {
    if (!canSpeak) return null;
    const voices = speechSynthesis.getVoices();
    return voices.find((v) => v.lang === lang) ||
           voices.find((v) => v.lang.replace("_", "-").startsWith(lang.slice(0, 2))) || null;
  }

  function speak(text, done, force) {
    const token = ++speakToken;
    if (!canSpeak || (!force && !optSpeak.checked)) {
      if (done) setTimeout(() => { if (token === speakToken) done(); }, 250);
      return;
    }
    try { speechSynthesis.cancel(); } catch (e) { /* ignore */ }
    const u = new SpeechSynthesisUtterance(text.replace(/[•·→]/g, " "));
    u.lang = langSel.value;
    const voice = pickVoice(u.lang);
    if (voice) u.voice = voice;
    const finish = () => {
      if (token !== speakToken) return;
      speaking = false;
      refreshStatus();
      if (done) done();
    };
    u.onend = finish;
    u.onerror = finish;
    speaking = true;
    refreshStatus();
    try {
      speechSynthesis.speak(u);
    } catch (err) {
      finish(); // never let a speech failure stall the conversation
    }
  }

  function stopSpeaking() {
    speakToken++;
    speaking = false;
    if (canSpeak) { try { speechSynthesis.cancel(); } catch (e) { /* ignore */ } }
    refreshStatus();
  }

  /* ---- speech to text ---- */
  function startListening() {
    if (!SpeechRec || listening || busy) return;
    stopSpeaking();
    hideNote();

    const rec = new SpeechRec();
    recognizer = rec;
    rec.lang = langSel.value;
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;

    let finalText = "";
    let failure = "";

    rec.onstart = () => { listening = true; refreshStatus(); };
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const piece = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += piece; else interim += piece;
      }
      liveEl.textContent = (finalText + " " + interim).trim();
    };
    rec.onerror = (e) => { failure = e.error || "error"; };
    rec.onend = () => {
      listening = false;
      liveEl.textContent = "";
      if (recognizer === rec) recognizer = null;
      refreshStatus();

      const heard = finalText.trim();
      if (heard) { silentRounds = 0; send(heard); return; }

      if (failure === "not-allowed" || failure === "service-not-allowed") {
        optHands.checked = false;
        showNote("The microphone is blocked. Allow microphone access for this site in your browser's address bar, then tap the mic again. (Voice needs https or localhost.)");
      } else if (failure === "audio-capture") {
        optHands.checked = false;
        showNote("I could not find a microphone on this device.");
      } else if (failure === "network") {
        showNote("Speech recognition needs an internet connection. You can still type.");
      } else if (failure === "aborted") {
        /* we stopped it on purpose */
      } else if (optHands.checked && bot.getAttribute("aria-hidden") === "false") {
        silentRounds += 1;
        if (silentRounds >= 2) {
          optHands.checked = false;
          silentRounds = 0;
          showNote("I did not hear anything, so hands-free is off. Tap the mic to continue.");
        } else {
          setTimeout(startListening, 400);
        }
      }
    };

    try { rec.start(); } catch (err) { listening = false; refreshStatus(); }
  }

  function stopListening() {
    if (recognizer) { try { recognizer.stop(); } catch (e) { /* ignore */ } }
  }

  mic.addEventListener("click", () => {
    if (!SpeechRec) {
      showNote("Voice input is not supported in this browser. Try Chrome, Edge or Safari, or type your message.");
      return;
    }
    if (listening) { optHands.checked = false; stopListening(); } else { silentRounds = 0; startListening(); }
  });
  if (!SpeechRec) mic.setAttribute("title", "Voice input is not supported in this browser");

  optHands.addEventListener("change", () => {
    if (optHands.checked && SpeechRec && !listening && !busy) startListening();
    if (!optHands.checked) silentRounds = 0;
  });
  langSel.addEventListener("change", () => { stopListening(); });

  /* ------------------------------------------------------------------ boot */
  if (APP.initialResult) {
    renderResult(APP.initialResult);
    state.slots = getFormValues();
  } else {
    showEmpty();
    state.slots = getFormValues();
  }
  refreshStatus();
})();
