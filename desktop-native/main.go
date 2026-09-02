// Claude 2660 - klein native Windows-programma (geen browser, geen Electron).
// - Draait in de systeembalk (tray, rechtsonder bij de klok).
// - Druk op de Home-toets => codescherm. Voer 2660 in => chatten met Claude.
// - Vereist een Anthropic API-sleutel (wordt lokaal opgeslagen).
package main

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"fmt"
	"image"
	_ "image/png"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"

	"github.com/lxn/walk"
	. "github.com/lxn/walk/declarative"
	"golang.org/x/sys/windows"
)

// ---- Instellingen (mag je aanpassen) ----
const (
	unlockCode = "2660"          // de code die je moet intypen
	model      = "claude-opus-5" // goedkoper? "claude-sonnet-5" of "claude-haiku-4-5"
	vkHome     = 0x24            // de Home-toets
)

//go:embed icon.png
var iconPNG []byte

var (
	mw         *walk.MainWindow
	transcript *walk.TextEdit
	input      *walk.LineEdit
	appIcon    *walk.Icon
	history    []map[string]string
	unlocked   bool
	busy       bool
)

// ---------------- API-sleutel opslag ----------------

func configPath() string {
	dir, err := os.UserConfigDir()
	if err != nil {
		dir, _ = os.UserHomeDir()
	}
	d := filepath.Join(dir, "Claude2660")
	os.MkdirAll(d, 0700)
	return filepath.Join(d, "config.json")
}

func loadKey() string {
	if k := os.Getenv("ANTHROPIC_API_KEY"); k != "" {
		return k
	}
	b, err := os.ReadFile(configPath())
	if err != nil {
		return ""
	}
	var c struct {
		APIKey string `json:"apiKey"`
	}
	json.Unmarshal(b, &c)
	return c.APIKey
}

func saveKey(k string) {
	b, _ := json.MarshalIndent(map[string]string{"apiKey": strings.TrimSpace(k)}, "", "  ")
	os.WriteFile(configPath(), b, 0600)
}

// ---------------- Claude API ----------------

func askClaude(messages []map[string]string) (string, error) {
	key := loadKey()
	if key == "" {
		return "", fmt.Errorf("no-key")
	}
	body := map[string]interface{}{
		"model":      model,
		"max_tokens": 4096,
		"system":     "Je bent een behulpzame assistent. Antwoord in de taal van de gebruiker. Wees duidelijk en beknopt.",
		"messages":   messages,
	}
	buf, _ := json.Marshal(body)
	req, _ := http.NewRequest("POST", "https://api.anthropic.com/v1/messages", bytes.NewReader(buf))
	req.Header.Set("x-api-key", key)
	req.Header.Set("anthropic-version", "2023-06-01")
	req.Header.Set("content-type", "application/json")

	client := &http.Client{Timeout: 120 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		return "", fmt.Errorf("geen verbinding: %v", err)
	}
	defer resp.Body.Close()
	raw, _ := io.ReadAll(resp.Body)

	if resp.StatusCode == 401 {
		return "", fmt.Errorf("Ongeldige API-sleutel. Controleer je sleutel.")
	}
	if resp.StatusCode == 429 {
		return "", fmt.Errorf("Te veel verzoeken (rate limit). Probeer het zo opnieuw.")
	}
	if resp.StatusCode != 200 {
		var e struct {
			Error struct {
				Message string `json:"message"`
			} `json:"error"`
		}
		json.Unmarshal(raw, &e)
		if e.Error.Message != "" {
			return "", fmt.Errorf("API-fout (%d): %s", resp.StatusCode, e.Error.Message)
		}
		return "", fmt.Errorf("API-fout (%d)", resp.StatusCode)
	}

	var out struct {
		Content []struct {
			Type string `json:"type"`
			Text string `json:"text"`
		} `json:"content"`
		StopReason string `json:"stop_reason"`
	}
	if err := json.Unmarshal(raw, &out); err != nil {
		return "", fmt.Errorf("kon antwoord niet lezen")
	}
	if out.StopReason == "refusal" {
		return "", fmt.Errorf("Verzoek geweigerd om veiligheidsredenen.")
	}
	var sb strings.Builder
	for _, c := range out.Content {
		if c.Type == "text" {
			sb.WriteString(c.Text)
		}
	}
	return sb.String(), nil
}

// ---------------- UI helpers ----------------

func appendLine(who, text string) {
	transcript.AppendText(who + ": " + strings.ReplaceAll(text, "\n", "\r\n") + "\r\n\r\n")
}

func sendMessage() {
	if busy || !unlocked {
		return
	}
	text := strings.TrimSpace(input.Text())
	if text == "" {
		return
	}
	appendLine("Jij", text)
	history = append(history, map[string]string{"role": "user", "content": text})
	input.SetText("")
	busy = true
	transcript.AppendText("Claude denkt…\r\n\r\n")

	go func() {
		reply, err := askClaude(history)
		mw.Synchronize(func() {
			busy = false
			// verwijder de "denkt…" regel
			t := transcript.Text()
			t = strings.TrimSuffix(t, "Claude denkt…\r\n\r\n")
			transcript.SetText(t)
			if err != nil {
				if err.Error() == "no-key" {
					appendLine("Systeem", "Geen API-sleutel ingesteld.")
					promptForKey()
					return
				}
				appendLine("Fout", err.Error())
				return
			}
			appendLine("Claude", reply)
			history = append(history, map[string]string{"role": "assistant", "content": reply})
		})
	}()
}

// PIN-dialoog: geeft true terug als de juiste code is ingevoerd.
func askPin() bool {
	var dlg *walk.Dialog
	var pin *walk.LineEdit
	var ok, cancel *walk.PushButton
	result := false

	Dialog{
		AssignTo:      &dlg,
		Title:         "Claude 2660 — code",
		Icon:          appIcon,
		DefaultButton: &ok,
		CancelButton:  &cancel,
		MinSize:       Size{Width: 260, Height: 140},
		Layout:        VBox{},
		Children: []Widget{
			Label{Text: "Voer je code in:"},
			LineEdit{
				AssignTo:     &pin,
				PasswordMode: true,
				MaxLength:    8,
			},
			Composite{
				Layout: HBox{},
				Children: []Widget{
					HSpacer{},
					PushButton{
						AssignTo: &ok,
						Text:     "OK",
						OnClicked: func() {
							if pin.Text() == unlockCode {
								result = true
								dlg.Accept()
							} else {
								walk.MsgBox(dlg, "Onjuist", "Onjuiste code, probeer opnieuw.", walk.MsgBoxIconWarning)
								pin.SetText("")
								pin.SetFocus()
							}
						},
					},
					PushButton{
						AssignTo:  &cancel,
						Text:      "Annuleren",
						OnClicked: func() { dlg.Cancel() },
					},
				},
			},
		},
	}.Run(mw)

	return result
}

// Vraag om de API-sleutel (eerste keer).
func promptForKey() {
	var dlg *walk.Dialog
	var edit *walk.LineEdit
	var ok, cancel *walk.PushButton

	Dialog{
		AssignTo:      &dlg,
		Title:         "Eenmalige instelling — API-sleutel",
		Icon:          appIcon,
		DefaultButton: &ok,
		CancelButton:  &cancel,
		MinSize:       Size{Width: 420, Height: 180},
		Layout:        VBox{},
		Children: []Widget{
			Label{Text: "Plak je Anthropic API-sleutel (sk-ant-...).\nGratis aan te maken op console.anthropic.com → API Keys.\nWordt alleen lokaal op deze pc opgeslagen."},
			LineEdit{AssignTo: &edit, PasswordMode: true},
			Composite{
				Layout: HBox{},
				Children: []Widget{
					HSpacer{},
					PushButton{
						AssignTo: &ok,
						Text:     "Opslaan",
						OnClicked: func() {
							k := strings.TrimSpace(edit.Text())
							if !strings.HasPrefix(k, "sk-ant-") {
								walk.MsgBox(dlg, "Let op", "Dat lijkt geen geldige sleutel (begint met sk-ant-).", walk.MsgBoxIconWarning)
								return
							}
							saveKey(k)
							dlg.Accept()
						},
					},
					PushButton{AssignTo: &cancel, Text: "Later", OnClicked: func() { dlg.Cancel() }},
				},
			},
		},
	}.Run(mw)
}

// Wordt aangeroepen bij Home-toets of tray-dubbelklik.
func openLocked() {
	unlocked = false
	if !askPin() {
		return
	}
	unlocked = true
	if loadKey() == "" {
		promptForKey()
	}
	mw.Show()
	procSetForeground.Call(uintptr(mw.Handle()))
	input.SetFocus()
}

func lockNow() {
	unlocked = false
	mw.Hide()
}

// ---------------- Globale Home-sneltoets (low-level keyboard hook) ----------------

var (
	user32              = windows.NewLazySystemDLL("user32.dll")
	procSetWindowsHook  = user32.NewProc("SetWindowsHookExW")
	procCallNextHook    = user32.NewProc("CallNextHookEx")
	procGetMessageW     = user32.NewProc("GetMessageW")
	procSetForeground   = user32.NewProc("SetForegroundWindow")
)

const (
	whKeyboardLL = 13
	wmKeyDown    = 0x0100
	wmSysKeyDown = 0x0104
)

func startHotkey() {
	go func() {
		runtime.LockOSThread()
		var cb uintptr
		cb = syscall.NewCallback(func(nCode uintptr, wParam uintptr, lParam uintptr) uintptr {
			if int(nCode) == 0 && (wParam == wmKeyDown || wParam == wmSysKeyDown) {
				vk := *(*uint32)(unsafe.Pointer(lParam)) // KBDLLHOOKSTRUCT.vkCode
				if vk == vkHome {
					mw.Synchronize(openLocked)
				}
			}
			r, _, _ := procCallNextHook.Call(0, nCode, wParam, lParam)
			return r
		})
		procSetWindowsHook.Call(whKeyboardLL, cb, 0, 0)
		var msg [7]uintptr // MSG is groot genoeg; we lezen niets uit
		for {
			procGetMessageW.Call(uintptr(unsafe.Pointer(&msg[0])), 0, 0, 0)
		}
	}()
}

// ---------------- main ----------------

func main() {
	img, _, err := image.Decode(bytes.NewReader(iconPNG))
	if err == nil {
		appIcon, _ = walk.NewIconFromImageForDPI(img, 96)
	}

	err = (MainWindow{
		AssignTo: &mw,
		Title:    "Claude 2660",
		Icon:     appIcon,
		Visible:  false,
		Size:     Size{Width: 460, Height: 640},
		Layout:   VBox{},
		Children: []Widget{
			TextEdit{
				AssignTo: &transcript,
				ReadOnly: true,
				VScroll:  true,
			},
			Composite{
				Layout: HBox{},
				Children: []Widget{
					LineEdit{
						AssignTo: &input,
						OnKeyDown: func(key walk.Key) {
							if key == walk.KeyReturn {
								sendMessage()
							}
						},
					},
					PushButton{Text: "Verstuur", OnClicked: sendMessage},
					PushButton{Text: "Slot", OnClicked: lockNow},
					PushButton{Text: "Nieuw", OnClicked: func() {
						history = nil
						transcript.SetText("")
					}},
				},
			},
		},
	}).Create()
	if err != nil {
		panic(err)
	}

	// Sluiten = verbergen (blijft in de tray draaien).
	mw.Closing().Attach(func(canceled *bool, reason walk.CloseReason) {
		*canceled = true
		lockNow()
	})

	// Tray-icoon
	ni, err := walk.NewNotifyIcon(mw)
	if err == nil {
		defer ni.Dispose()
		if appIcon != nil {
			ni.SetIcon(appIcon)
		}
		ni.SetToolTip("Claude 2660 — druk op Home om te openen")
		ni.SetVisible(true)
		ni.ShowInfo("Claude 2660 draait", "Druk op de Home-toets om te openen. Rechtsklik dit icoon om af te sluiten.")
		ni.MouseDown().Attach(func(x, y int, button walk.MouseButton) {
			if button == walk.LeftButton {
				mw.Synchronize(openLocked)
			}
		})
		openAct := walk.NewAction()
		openAct.SetText("Openen (Home)")
		openAct.Triggered().Attach(func() { mw.Synchronize(openLocked) })
		ni.ContextMenu().Actions().Add(openAct)

		quitAct := walk.NewAction()
		quitAct.SetText("Afsluiten")
		quitAct.Triggered().Attach(func() { walk.App().Exit(0) })
		ni.ContextMenu().Actions().Add(quitAct)
	}

	startHotkey()

	mw.Run()
}
