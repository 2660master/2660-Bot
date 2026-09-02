// UI logic: lock screen -> (first-run key setup) -> chat.

const $ = (id) => document.getElementById(id);
const screens = {
  lock: $("lock"),
  setup: $("setup"),
  chat: $("chat"),
};

function show(name) {
  for (const k of Object.keys(screens)) {
    screens[k].classList.toggle("hidden", k !== name);
  }
}

// ---------------- LOCK SCREEN ----------------
let entered = "";
const dotEls = document.querySelectorAll("#dots span");

function renderDots() {
  dotEls.forEach((d, i) => d.classList.toggle("filled", i < entered.length));
}

function resetLock() {
  entered = "";
  renderDots();
  $("lock-error").textContent = "";
  show("lock");
}

async function submitCode() {
  const ok = await window.api.unlock(entered);
  if (ok) {
    entered = "";
    renderDots();
    await afterUnlock();
  } else {
    $("lock-error").textContent = "Onjuiste code, probeer opnieuw";
    entered = "";
    renderDots();
  }
}

function pushDigit(d) {
  if (entered.length >= 4) return;
  entered += d;
  renderDots();
  if (entered.length === 4) setTimeout(submitCode, 120);
}

// keypad clicks
document.querySelectorAll(".keypad button").forEach((btn) => {
  btn.addEventListener("click", () => {
    const k = btn.dataset.k;
    if (k === "clear") {
      entered = "";
      renderDots();
    } else if (k === "back") {
      entered = entered.slice(0, -1);
      renderDots();
    } else {
      pushDigit(k);
    }
  });
});

// physical keyboard on the lock screen
document.addEventListener("keydown", (e) => {
  if (screens.lock.classList.contains("hidden")) return;
  if (e.key >= "0" && e.key <= "9") pushDigit(e.key);
  else if (e.key === "Backspace") {
    entered = entered.slice(0, -1);
    renderDots();
  } else if (e.key === "Enter" && entered.length > 0) {
    submitCode();
  }
});

// After a correct code: go to chat, or ask for the API key on first run.
async function afterUnlock() {
  const hasKey = await window.api.hasKey();
  if (hasKey) {
    show("chat");
    $("input").focus();
  } else {
    show("setup");
    $("key-input").focus();
  }
}

// ---------------- SETUP (API KEY) ----------------
$("key-save").addEventListener("click", async () => {
  const key = $("key-input").value.trim();
  if (!key.startsWith("sk-ant-")) {
    $("setup-error").textContent =
      "Dat lijkt geen geldige sleutel (begint met sk-ant-).";
    return;
  }
  await window.api.saveKey(key);
  $("key-input").value = "";
  $("setup-error").textContent = "";
  show("chat");
  $("input").focus();
});

// ---------------- CHAT ----------------
let history = []; // [{role, content}]
let streaming = false;

const messagesEl = $("messages");
const inputEl = $("input");

function showEmpty() {
  messagesEl.innerHTML =
    '<div class="empty">👋 Hoi! Stel gerust je vraag.</div>';
}
showEmpty();

function addBubble(role, text) {
  const empty = messagesEl.querySelector(".empty");
  if (empty) empty.remove();
  const div = document.createElement("div");
  div.className = "msg " + role;
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

let currentBotEl = null;
let currentBotText = "";

function startBot() {
  currentBotText = "";
  currentBotEl = addBubble("bot", "");
  const cursor = document.createElement("span");
  cursor.className = "cursor";
  currentBotEl.appendChild(cursor);
}

window.api.onChunk((text) => {
  if (!currentBotEl) startBot();
  currentBotText += text;
  currentBotEl.textContent = currentBotText;
  const cursor = document.createElement("span");
  cursor.className = "cursor";
  currentBotEl.appendChild(cursor);
  messagesEl.scrollTop = messagesEl.scrollHeight;
});

window.api.onDone(() => {
  if (currentBotEl) {
    currentBotEl.textContent = currentBotText; // drop the cursor
    history.push({ role: "assistant", content: currentBotText });
  }
  currentBotEl = null;
  streaming = false;
  setSending(false);
});

window.api.onError((msg) => {
  if (currentBotEl) currentBotEl.remove();
  currentBotEl = null;
  streaming = false;
  setSending(false);
  if (msg === "no-key") {
    show("setup");
    $("key-input").focus();
    return;
  }
  addBubble("error", "⚠ " + msg);
});

function setSending(on) {
  $("send").disabled = on;
  inputEl.disabled = on;
  if (!on) inputEl.focus();
}

async function sendMessage() {
  const text = inputEl.value.trim();
  if (!text || streaming) return;
  addBubble("user", text);
  history.push({ role: "user", content: text });
  inputEl.value = "";
  autoGrow();
  streaming = true;
  setSending(true);
  await window.api.chat(history);
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage();
});

// Enter = send, Shift+Enter = newline
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

function autoGrow() {
  inputEl.style.height = "auto";
  inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + "px";
}
inputEl.addEventListener("input", autoGrow);

$("new-chat").addEventListener("click", () => {
  history = [];
  showEmpty();
  inputEl.focus();
});

$("lock-btn").addEventListener("click", resetLock);

// Main process asks us to lock on every open.
window.api.onLock(() => {
  resetLock();
});

// Start locked.
resetLock();
