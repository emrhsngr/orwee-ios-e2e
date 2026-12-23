#!/usr/bin/env bash
# iOS simulator + Expo Go (the owner's path, HANDOFF-2026-12-22 §5): the app's JS comes from a Metro on the owner's PC
# through a quick tunnel (METRO_URL, a masked secret; never written to a file, log or artifact). The flows run as
# written, on an adapted copy (adapt.py: appId -> Expo Go, launchApp -> open the project, orwee:// -> Expo Go links).
#   run.sh <out-dir> <runs> <flows>     runs: <device>-<lang> (16pro | se, tr | en); flows: comma list of flow paths
#   under apps/mobile/e2e without .yaml, run IN ORDER on one simulator (e.g. 1176/ios/kayit-kenar,1176/ios/isletme-kenar)
# Per flow: a fresh mail.tm inbox pair (EMAIL/MAILPW, EMAIL2/MAILPW2), screenshots, video, app log, Maestro output.
set -o pipefail
OUT="$1"; RUNS="${2:-16pro-tr}"; FLOWS="$3"
[ -n "${METRO_URL:-}" ] || { echo "METRO_URL secret is empty" >&2; exit 1; }
HOST="${METRO_URL#https://}"; HOST="${HOST%%/*}"
export METRO_EXP="exps://$HOST"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$(cd "$HERE/.." && pwd)"            # apps/mobile/e2e
MOBILE="$(cd "$SRC/.." && pwd)"
BUNDLE=host.exp.Exponent
mkdir -p "$OUT"; SUMMARY="$OUT/summary.txt"; : > "$SUMMARY"; FAILED=()
maestro --version 2>/dev/null | tail -1 | sed 's/^/maestro: /' | tee -a "$SUMMARY"

# Metro reachable through the tunnel (the iOS manifest; its bundle URL must say dev=false)
code="$(curl -sS -o "$RUNNER_TEMP/manifest.json" -w '%{http_code}' -H 'expo-platform: ios' -H 'accept: application/expo+json,application/json' "$METRO_URL/")"
echo "metro manifest: HTTP $code, dev=false: $(grep -c 'dev=false' "$RUNNER_TEMP/manifest.json")" | tee -a "$SUMMARY"
[ "$code" = 200 ] || exit 1
SDK="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["extra"]["expoClient"]["sdkVersion"])' "$RUNNER_TEMP/manifest.json")"
rm -f "$RUNNER_TEMP/manifest.json"

# Expo Go for that SDK (simulator build, Expo's own release)
EGURL="$(curl -fsSL https://api.expo.dev/v2/versions/latest | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["sdkVersions"][sys.argv[1]]["iosClientUrl"])' "$SDK")"
mkdir -p "$RUNNER_TEMP/expogo/ExpoGo.app"
curl -fsSL --retry 3 "$EGURL" | tar -xzf - -C "$RUNNER_TEMP/expogo/ExpoGo.app"
EGAPP="$RUNNER_TEMP/expogo/ExpoGo.app"
[ -f "$EGAPP/Info.plist" ] || EGAPP="$(find "$RUNNER_TEMP/expogo" -name '*.app' -type d -mindepth 2 | head -1)"
echo "expo go: SDK $SDK, $(basename "$EGURL"), $(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$EGAPP/Info.plist")" | tee -a "$SUMMARY"
EXE="$(/usr/libexec/PlistBuddy -c 'Print CFBundleExecutable' "$EGAPP/Info.plist")"

# the adapted copy of the flows
E2E="$RUNNER_TEMP/m/e2e"; rm -rf "$RUNNER_TEMP/m"; mkdir -p "$RUNNER_TEMP/m"; cp -R "$SRC" "$E2E"
ln -s "$MOBILE/assets" "$RUNNER_TEMP/m/assets"   # flows reach ../../../assets (addMedia)
python3 "$HERE/adapt.py" "$E2E" | tee -a "$SUMMARY"
# the mailbox readers: maestro/1162/getcode.js reads mail.tm only (no domains today) -> both get the provider-aware copy
cp "$HERE/getcode.js" "$E2E/1176/getcode.js"; cp "$HERE/getcode.js" "$E2E/maestro/1162/getcode.js"
GEN="$OUT/fixtures-1176"; python3 "$SRC/1176/fixtures_1176.py" "$GEN" >> "$SUMMARY"
FIX="$SRC/1155-isletme/fixtures"

defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool false
SDKV="$(xcrun --sdk iphonesimulator --show-sdk-version)"; export SDKV
RUNTIME="$(xcrun simctl list runtimes -j | python3 -c '
import json,sys,os
rs=[r for r in json.load(sys.stdin)["runtimes"] if r.get("isAvailable") and r["identifier"].startswith("com.apple.CoreSimulator.SimRuntime.iOS")]
rs.sort(key=lambda r: [int(x) for x in r["version"].split(".")])
same=[r for r in rs if r["version"].split(".")[:2]==os.environ["SDKV"].split(".")[:2]]
print((same or rs)[-1]["identifier"])')"
DIAG="$HOME/Library/Logs/DiagnosticReports"; mkdir -p "$DIAG"; touch "$OUT/.start"

device_type() { case "$1" in 16pro) echo "iPhone 16 Pro" ;; se) echo "iPhone SE (3rd generation)" ;; *) return 1 ;; esac; }
boot_in() {
  local udid="$1" lang="$2" locale
  case "$lang" in tr) locale=tr_TR ;; en) locale=en_US ;; *) locale="$lang" ;; esac
  xcrun simctl boot "$udid"; xcrun simctl bootstatus "$udid" -b >/dev/null
  xcrun simctl spawn "$udid" defaults write "Apple Global Domain" AppleLanguages -array "$lang"
  xcrun simctl spawn "$udid" defaults write "Apple Global Domain" AppleLocale -string "$locale"
  # typed text lost letters on the Intel runners: no prediction / autocorrection / smart punctuation between the keys
  for k in KeyboardPrediction KeyboardAutocorrection KeyboardAutocapitalization KeyboardCheckSpelling SmartQuotesEnabled SmartDashesEnabled KeyboardShowPredictionBar; do
    xcrun simctl spawn "$udid" defaults write com.apple.Preferences "$k" -bool NO 2>/dev/null || true
  done
  xcrun simctl shutdown "$udid"; xcrun simctl boot "$udid"; xcrun simctl bootstatus "$udid" -b >/dev/null
}
inbox() {
  local domain addr pw try code
  for try in 1 2 3 4 5 6; do
    domain="$(curl -sS --retry 3 https://api.mail.tm/domains | python3 -c 'import json,sys; print(json.load(sys.stdin)["hydra:member"][0]["domain"])' 2>/dev/null)"
    if [ -n "$domain" ]; then
      addr="qa$(openssl rand -hex 5)@$domain"; pw="$(openssl rand -hex 12)"
      code="$(curl -sS -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d "{\"address\":\"$addr\",\"password\":\"$pw\"}" https://api.mail.tm/accounts)"
      [ "$code" = 201 ] && { echo "$addr $pw"; return 0; }
    fi
    sleep $((try * 10))
  done
  return 1
}
extra_env() { # per-flow parameters the old runners / flow headers ask for, one "-e" "KEY=VALUE" pair per line
  local tag; tag="$(openssl rand -hex 4)"
  case "$1" in
    1176/ios/g148-yasal) printf '%s\n' -e KOD=mail ;;
    1216/topluluk/ios/topluluk) printf '%s\n' -e KOD=mail -e K35=0 -e "KADI=qa$tag" -e "METIN=Bugun 2 litre su ictim ve yulaf yedim $tag" ;;
    1216/abonelik-aile/ios/01-odeme)  # trial: reminder today+2, bill today+3 (the simulator's day), AY = the bill month (regex)
      local ay; ay="$(LC_ALL=C date -v+3d +%m)"
      ay="$(echo "Oca.k Şubat Mart Nisan May.s Haziran Temmuz A.ustos Eyl.l Ekim Kas.m Aral.k" | cut -d' ' -f$((10#$ay)))"
      printf '%s\n' -e "REMIND_D=$(date -v+2d +%-d)" -e "BILL_D=$(date -v+3d +%-d)" -e "AY=$ay" ;;
  esac
}
E1=; P1=; M1=; E2=; P2=; M2=
flow() { # udid dir name path same-inbox(0|1)
  local udid="$1" dir="$2" name="$3" path="$4" rc started=$SECONDS
  mkdir -p "$dir/$name"
  # "~" before a flow path in the list: the same account as the flow before it (e.g. sign-in again after kayıt)
  if [ "$5" != 1 ] || [ -z "$E1" ]; then
    read -r E1 P1 M1 <<< "$(python3 "$HERE/kutu.py" 2>>"$SUMMARY")"; sleep 2
    read -r E2 P2 M2 <<< "$(python3 "$HERE/kutu.py" 2>>"$SUMMARY")"
  fi
  [ -n "$E1" ] && [ -n "$E2" ] || { echo "$name: no throwaway inbox could be made, flow not run" | tee -a "$SUMMARY"; FAILED+=("$name"); return; }
  echo "$name: inbox provider $M1" >> "$SUMMARY"
  xcrun simctl io "$udid" recordVideo --codec=h264 --force "$dir/$name/video.mp4" >/dev/null 2>&1 &
  local vid=$!
  xcrun simctl spawn "$udid" log stream --level debug --style compact --predicate "process == \"$EXE\"" > "$dir/$name/app.log" 2>&1 &
  local logp=$!
  sleep 1
  # shellcheck disable=SC2046
  local try l XE=()
  while IFS= read -r l; do XE+=("$l"); done < <(extra_env "$path")   # (bash 3.2: no mapfile)
  for try in 1 2 3; do
    ( cd "$dir/$name" && maestro --device "$udid" test "$E2E/$path.yaml" --format junit --output "$dir/$name/report.xml" \
        --test-output-dir "$dir/$name/shots" --debug-output "$dir/$name/debug" \
        -e SHOT="$name" -e EMAIL="$E1" -e MAILPW="$P1" -e EMAIL2="$E2" -e MAILPW2="$P2" -e MAIL_PROVIDER="$M1" \
        -e METRO_EXP="$METRO_EXP" -e METRO="$METRO_EXP" "${XE[@]}" ) > "$dir/$name/maestro.txt" 2>&1
    rc=$?
    # the Maestro iOS driver did not start (seen on the Intel runners): the same flow again, nothing of it ran
    # or it failed while opening Expo Go, before the app showed anything (no frame of its own yet): the same again
    [ $rc -ne 0 ] || break
    if grep -q "LocalXCTestInstaller\|XCTestDriver" "$dir/$name/maestro.txt"; then why="Maestro driver did not start"
    elif ! find "$dir/$name/shots" -name "$name-*.png" 2>/dev/null | grep -q . && [ $((SECONDS - started)) -lt 900 ]; then why="failed before the app's first frame"
    else break; fi
    echo "$name: $why (try $try), again" | tee -a "$SUMMARY"; rm -rf "$dir/$name/shots" "$dir/$name/debug"; sleep 20
  done
  kill -INT "$vid" 2>/dev/null; wait "$vid" 2>/dev/null
  kill "$logp" 2>/dev/null; wait "$logp" 2>/dev/null
  grep -E "ReactNativeJS|RCTFatal|Unhandled|SIGABRT|EXC_[A-Z]|Terminating app" "$dir/$name/app.log" > "$dir/$name/app-errors.log" || true
  if [ -s "$dir/$name/video.mp4" ] && avconvert --preset PresetLowQuality --source "$dir/$name/video.mp4" --output "$dir/$name/video-small.mp4" --replace >/dev/null 2>&1; then
    rm -f "$dir/$name/video.mp4"
  fi
  local result=PASS; [ $rc -eq 0 ] || { result=FAIL; FAILED+=("$name"); }
  printf '%-40s %s  %4ss  shots=%s  sapma(X-)=%s  error-lines=%s\n' "$name" "$result" "$((SECONDS - started))" \
    "$(find "$dir/$name/shots" -name '*.png' 2>/dev/null | wc -l | tr -d ' ')" \
    "$(find "$dir/$name/shots" -name '*-X-*.png' 2>/dev/null | wc -l | tr -d ' ')" "$(wc -l < "$dir/$name/app-errors.log" | tr -d ' ')" | tee -a "$SUMMARY"
  find "$dir/$name/shots" -name '*-X-*.png' -exec basename {} \; 2>/dev/null | sed 's/^/    /' | tee -a "$SUMMARY"
  [ $rc -eq 0 ] || { echo "--- $name: last lines" >> "$SUMMARY"; tail -25 "$dir/$name/maestro.txt" >> "$SUMMARY"; }
}

# the network switch / notification helper some flows call (ag-kes.js / ag-ac.js / bildirim.js)
sudo -n BUNDLE="$BUNDLE" python3 "$SRC/1176/ios/ag_anahtari.py" > "$OUT/ag-anahtari.log" 2>&1 &
HELPER=$!; sleep 1
trap 'sudo -n kill "$HELPER" 2>/dev/null; true' EXIT

IFS=',' read -ra LIST <<< "$RUNS"
IFS=',' read -ra FL <<< "$FLOWS"
for run in "${LIST[@]}"; do
  dev="${run%-*}"; lang="${run##*-}"; dir="$OUT/$run"; mkdir -p "$dir"
  udid="$(xcrun simctl create "eg-$run" "$(device_type "$dev")" "$RUNTIME")"
  echo "== $run" | tee -a "$SUMMARY"
  boot_in "$udid" "$lang"
  tmp="$(mktemp -d)"; for i in 1 2 3; do cp "$MOBILE/assets/dishes/adana-kebap.jpg" "$tmp/dish-$i.jpg"; done
  [ -d "$SRC/expogo/media" ] && cp "$SRC"/expogo/media/* "$tmp/" 2>/dev/null
  xcrun simctl addmedia "$udid" "$tmp"/*; rm -rf "$tmp"
  xcrun simctl launch "$udid" com.apple.DocumentsApp >/dev/null 2>&1 || true
  sleep 8; xcrun simctl terminate "$udid" com.apple.DocumentsApp >/dev/null 2>&1 || true
  store="$(xcrun simctl get_app_container "$udid" com.apple.DocumentsApp groups 2>/dev/null | awk -F'\t' '/FileProvider.LocalStorage/ {print $2}' | head -1)"
  if [ -n "$store" ]; then
    mkdir -p "$store/File Provider Storage"
    cp "$GEN/recete.pdf" "$GEN/bozuk.pdf" "$GEN/buyuk.pdf" "$GEN/eski.doc" "$FIX/tahinli-corek.docx" "$FIX/uc-recete.xlsx" \
      "$FIX/okunamayan-satir.txt" "$store/File Provider Storage/"
    [ -d "$SRC/expogo/files" ] && cp "$SRC"/expogo/files/* "$store/File Provider Storage/" 2>/dev/null
  fi
  xcrun simctl install "$udid" "$EGAPP"
  python3 "$HERE/prefs.py" "$udid" > "$dir/prefs.log" 2>&1 &
  PREFS=$!
  for path in "${FL[@]}"; do
    same=0; case "$path" in '~'*) same=1; path="${path#\~}" ;; esac
    case "$path" in *[!a-z0-9/_-]*|*..*) echo "bad flow path" | tee -a "$SUMMARY"; continue ;; esac
    [ -f "$E2E/$path.yaml" ] || { echo "no flow $path" | tee -a "$SUMMARY"; FAILED+=("$path"); continue; }
    flow "$udid" "$dir" "$run-$(echo "$path" | tr '/' '_')" "$path" "$same"
  done
  kill "$PREFS" 2>/dev/null
  xcrun simctl shutdown "$udid" || true; xcrun simctl delete "$udid" || true
done

mkdir -p "$OUT/crash-reports"; CRASHES=0
while IFS= read -r f; do
  if grep -qE "\"(app_name|procName|name)\" *: *\"$EXE\"|$BUNDLE" "$f"; then cp "$f" "$OUT/crash-reports/"; CRASHES=$((CRASHES + 1)); fi
done < <(find "$DIAG" -name '*.ips' -newer "$OUT/.start" 2>/dev/null)
echo "crash reports: $CRASHES" | tee -a "$SUMMARY"
echo "failed flows: ${#FAILED[@]} ${FAILED[*]:-}" | tee -a "$SUMMARY"
# the tunnel address never leaves the runner: scrubbed from every text file of the artifact, then the logs packed
grep -rlI -F "$HOST" "$OUT" 2>/dev/null | while IFS= read -r f; do LC_ALL=C sed -i '' "s/$(printf '%s' "$HOST" | sed 's/[.]/\\./g')/METRO-HOST/g" "$f"; done
left="$(grep -rlI -F "$HOST" "$OUT" 2>/dev/null | wc -l | tr -d ' ')"
echo "scrub: files still naming the tunnel: $left" | tee -a "$SUMMARY"
[ "$left" = 0 ] || { grep -rlI -F "$HOST" "$OUT" | xargs rm -f; }
find "$OUT" -name app.log -exec gzip -f {} \; 2>/dev/null || true
[ "$CRASHES" -eq 0 ] && [ "${#FAILED[@]}" -eq 0 ]
