# Claude 2660 — kleine native Windows-versie (work in progress)

Een lichte variant van de desktop-app **zonder Electron**, geschreven in Go met
[walk](https://github.com/lxn/walk). Doel: één klein `.exe`-bestand (~10 MB) in
plaats van de ~110 MB grote Electron-map.

Zelfde gedrag: draait in de systeembalk, opent met de **Home-toets**, vraagt de
code **2660**, en laat je daarna met Claude chatten via de Anthropic API.

> Status: de Electron-versie in `../desktop/` is de volledig geteste variant.
> Deze native versie is compacter maar nog niet op Windows getest.

## Bouwen (op Linux of Windows, met Go 1.21+)

De Windows-resources (manifest + icoon) moeten eerst in een `.syso` gebakken
worden, daarna cross-compileer je:

```bash
# 1. maak een .ico van icon.png (eenmalig) en genereer de resource
go run github.com/akavel/rsrc@latest -manifest app.manifest -ico icon.ico -arch amd64 -o rsrc_windows_amd64.syso

# 2. bouw de Windows .exe (GUI-app, geen console-venster)
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -ldflags="-H windowsgui -s -w" -o Claude-2660.exe .
```

De `.exe` heeft geen extra bestanden nodig — icoon en manifest zitten erin.

## Instellingen

Bovenaan in `main.go`: `unlockCode` (de code), `model` (AI-model), `vkHome`
(de toets die opent).
