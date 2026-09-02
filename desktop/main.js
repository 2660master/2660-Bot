// Claude 2660 - Electron main process
// - Runs in the background with a tray icon.
// - Press the Home key anywhere to open the window.
// - The window is always locked on open: you must enter the code (2660) first.
// - After unlocking you can chat with Claude.

const {
  app,
  BrowserWindow,
  globalShortcut,
  ipcMain,
  Tray,
  Menu,
  nativeImage,
} = require("electron");
const path = require("node:path");
const fs = require("node:fs");
const Anthropic = require("@anthropic-ai/sdk");

// ---- Settings you can change ----
const UNLOCK_CODE = "2660"; // the code you must type to get in
const OPEN_HOTKEY = "Home"; // key that opens the app from anywhere
const MODEL = "claude-opus-5"; // change to "claude-sonnet-5" or "claude-haiku-4-5" for lower cost
// ---------------------------------

const ICON_PATH = path.join(__dirname, "assets", "icon.png");
const CONFIG_PATH = path.join(app.getPath("userData"), "config.json");

let win = null;
let tray = null;

function readConfig() {
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf8"));
  } catch {
    return {};
  }
}

function writeConfig(cfg) {
  try {
    fs.writeFileSync(CONFIG_PATH, JSON.stringify(cfg, null, 2), "utf8");
    return true;
  } catch (e) {
    console.error("Kon config niet opslaan:", e);
    return false;
  }
}

// Prefer an environment variable; otherwise use the key saved in the app.
function getApiKey() {
  return process.env.ANTHROPIC_API_KEY || readConfig().apiKey || "";
}

function createWindow() {
  win = new BrowserWindow({
    width: 460,
    height: 640,
    show: false,
    resizable: true,
    minWidth: 380,
    minHeight: 480,
    title: "Claude 2660",
    icon: ICON_PATH,
    backgroundColor: "#1e1b2e",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  win.loadFile(path.join(__dirname, "renderer", "index.html"));

  // Hide instead of closing so it keeps running in the tray.
  win.on("close", (e) => {
    if (!app.isQuitting) {
      e.preventDefault();
      win.hide();
    }
  });
}

// Show the window and force it back to the lock screen every time.
function openLocked() {
  if (!win) createWindow();
  win.webContents.send("lock"); // tell the UI to show the code screen
  win.show();
  win.focus();
}

function createTray() {
  let image = nativeImage.createFromPath(ICON_PATH);
  if (!image.isEmpty()) {
    image = image.resize({ width: 18, height: 18 });
  }
  tray = new Tray(image);
  tray.setToolTip("Claude 2660 - druk op Home om te openen");
  const menu = Menu.buildFromTemplate([
    { label: "Openen (Home)", click: openLocked },
    { type: "separator" },
    {
      label: "Afsluiten",
      click: () => {
        app.isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
  tray.on("double-click", openLocked);
}

// Only one instance may run (so the hotkey isn't registered twice).
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", openLocked);

  app.whenReady().then(() => {
    createWindow();
    createTray();

    const ok = globalShortcut.register(OPEN_HOTKEY, openLocked);
    if (!ok) {
      console.warn(
        `Kon de sneltoets "${OPEN_HOTKEY}" niet registreren (mogelijk al in gebruik).`,
      );
    }

    // Start hidden; the user opens with Home or the tray.
    app.on("activate", openLocked);
  });
}

app.on("will-quit", () => globalShortcut.unregisterAll());
// Keep running in the tray when all windows are closed.
app.on("window-all-closed", (e) => {
  /* do nothing: stay alive in tray */
});

// ---------- IPC: talk to the renderer ----------

// Check the unlock code.
ipcMain.handle("unlock", (_e, code) => {
  return String(code) === UNLOCK_CODE;
});

// Does the app have an API key yet?
ipcMain.handle("has-key", () => Boolean(getApiKey()));

// Save an API key the user pasted in.
ipcMain.handle("save-key", (_e, key) => {
  const cfg = readConfig();
  cfg.apiKey = String(key || "").trim();
  return writeConfig(cfg);
});

// Stream a chat reply from Claude.
// `messages` is the full conversation: [{role:"user"|"assistant", content:"..."}]
ipcMain.handle("chat", async (event, messages) => {
  const apiKey = getApiKey();
  if (!apiKey) {
    event.sender.send("chat-error", "no-key");
    return;
  }

  const client = new Anthropic({ apiKey });

  try {
    const stream = client.messages.stream({
      model: MODEL,
      max_tokens: 4096,
      output_config: { effort: "low" }, // snappy + cheaper; thinking stays adaptive
      system:
        "Je bent een behulpzame assistent. Antwoord in de taal van de gebruiker. Wees duidelijk en beknopt.",
      messages,
    });

    stream.on("text", (delta) => {
      event.sender.send("chat-chunk", delta);
    });

    const final = await stream.finalMessage();
    if (final.stop_reason === "refusal") {
      event.sender.send("chat-error", "Verzoek geweigerd om veiligheidsredenen.");
      return;
    }
    event.sender.send("chat-done");
  } catch (err) {
    let msg = "Er ging iets mis bij het praten met Claude.";
    if (err instanceof Anthropic.AuthenticationError) {
      msg = "Ongeldige API-sleutel. Controleer je sleutel in de instellingen.";
    } else if (err instanceof Anthropic.RateLimitError) {
      msg = "Te veel verzoeken (rate limit). Probeer het zo opnieuw.";
    } else if (err instanceof Anthropic.APIError) {
      msg = `API-fout (${err.status ?? "?"}): ${err.message}`;
    }
    console.error(err);
    event.sender.send("chat-error", msg);
  }
});
