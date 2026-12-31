#!/bin/sh
# Crea OverRam.app nella cartella Applicazioni. Serve il compilatore di Apple: se manca, macOS propone di installarlo.
#   sh strumenti/app_mac.sh            la mette in /Applications
#   sh strumenti/app_mac.sh ~/Desktop  la mette altrove
# L'app usa i file di questa cartella: se la sposti, rilancia questo comando.
set -e
qui="$(cd "$(dirname "$0")/.." && pwd)"
dove="${1:-/Applications}/OverRam.app"
xcrun --find swiftc >/dev/null 2>&1 || { xcode-select --install; echo "Installa gli strumenti di Apple, poi rilancia questo comando."; exit 1; }
if [ -e "$dove" ] && [ "$(defaults read "$dove/Contents/Info" CFBundleIdentifier 2>/dev/null)" != "it.overram.app" ]; then
  echo "In $dove c'è già un'altra app con questo nome: non la tocco."; exit 1
fi
if pgrep -f "$dove/Contents/MacOS/OverRam" >/dev/null; then echo "OverRam è aperta: chiudila, poi rilancia questo comando."; exit 1; fi

lavoro="$(mktemp -d)"
trap 'rm -rf "$lavoro"' EXIT
app="$lavoro/OverRam.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources" "$lavoro/icona.iconset"

xcrun swiftc -O -swift-version 6 -default-isolation MainActor -parse-as-library -target "$(uname -m)-apple-macos14.0" "$qui/strumenti/Finestra.swift" "$qui/strumenti/Voce.swift" -o "$app/MacOS/OverRam"

# l'icona e' quella della pagina, con il margine delle icone del Mac
python3 - "$qui/pagina.html" "$lavoro/icona.svg" <<'PY'
import re, sys, urllib.parse
svg = urllib.parse.unquote(re.search(r'rel="icon" href="data:image/svg\+xml,([^"]+)"', open(sys.argv[1], encoding="utf-8").read())[1])
open(sys.argv[2], "w").write(svg.replace("viewBox='0 0 64 64'", "width='1024' height='1024' viewBox='-7.77 -7.77 79.54 79.54'"))
PY
for n in 16 32 128 256 512; do
  sips -s format png -z $n $n "$lavoro/icona.svg" --out "$lavoro/icona.iconset/icon_${n}x$n.png" >/dev/null
  sips -s format png -z $((n * 2)) $((n * 2)) "$lavoro/icona.svg" --out "$lavoro/icona.iconset/icon_${n}x$n@2x.png" >/dev/null
done
iconutil -c icns "$lavoro/icona.iconset" -o "$app/Resources/OverRam.icns"

versione="$(sed -n 's/^VERSIONE = "\(.*\)"$/\1/p' "$qui/app.py")"
plutil -create xml1 "$app/Info.plist"
metti() { plutil -insert "$1" "-$2" "$3" "$app/Info.plist"; }
metti CFBundleIdentifier string it.overram.app
metti CFBundleName string OverRam
metti CFBundleExecutable string OverRam
metti CFBundleIconFile string OverRam
metti CFBundlePackageType string APPL
metti CFBundleShortVersionString string "$versione"
metti CFBundleDevelopmentRegion string it
metti LSMinimumSystemVersion string 14.0
metti NSHighResolutionCapable bool true
metti NSAppTransportSecurity json '{"NSAllowsLocalNetworking": true}'
metti NSMicrophoneUsageDescription string "Per dettare le domande invece di scriverle. La voce resta su questo Mac."
metti NSSpeechRecognitionUsageDescription string "Per trasformare in testo quello che detti. Lo fa questo Mac, senza internet."
# le due richieste di permesso, nella lingua del Mac
frasi() { mkdir -p "$app/Resources/$1.lproj"; printf 'NSMicrophoneUsageDescription = "%s";\nNSSpeechRecognitionUsageDescription = "%s";\n' "$2" "$3" > "$app/Resources/$1.lproj/InfoPlist.strings"; }
frasi it "Per dettare le domande invece di scriverle. La voce resta su questo Mac." "Per trasformare in testo quello che detti. Lo fa questo Mac, senza internet."
frasi en "To dictate questions instead of typing them. Your voice stays on this Mac." "To turn what you dictate into text. This Mac does it, without the internet."
frasi fr "Pour dicter les questions au lieu de les écrire. La voix reste sur ce Mac." "Pour transformer en texte ce que vous dictez. Ce Mac le fait, sans internet."
frasi es "Para dictar las preguntas en lugar de escribirlas. La voz se queda en este Mac." "Para convertir en texto lo que dictas. Lo hace este Mac, sin internet."
metti OverRamCartella string "$qui"

codesign --force --sign - "$lavoro/OverRam.app" 2>/dev/null
rm -rf "$dove"
ditto "$lavoro/OverRam.app" "$dove"
echo "Fatto: OverRam è in $dove"
