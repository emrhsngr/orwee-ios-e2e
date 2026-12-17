#!/usr/bin/env bash
# QA 1176 — iOS KRİTİK PAKET (tek koşuya sığar, ≤ 50 dk macOS; tek cihaz önerilir: 16pro-tr). The side paths of the
# owner's A-to-Z walk on an iOS simulator: kayit-kenar.yaml (tester build), odeme-kenar.yaml (store build: the real
# paywall), isletme-kenar.yaml (tester build). Same machinery as e2e/maestro/1162/run-1162.sh (fresh simulator in the
# language, gallery + Files fixtures, new mail.tm inboxes, per flow: screenshots, video, app log + error lines,
# Maestro output; crash reports collected) — kept separate so the 1162 suite stays as it is.
#   run-1176.sh <release.app> <tester.app> <out-dir> <runs>      runs: <device>-<lang> (16pro | se, tr | en)
# Estimate per device: setup ~6 min, kayit-kenar ~18, odeme-kenar ~12, isletme-kenar ~14 = ~50 min.
# ios-sim-e2e.yml needs one line in its "Run" case to start it (left to the lead, the workflow is shared):
#   1176) bash apps/mobile/e2e/1176/ios/run-1176.sh "$RELEASE_APP" "$TESTER_APP" "$RUNNER_TEMP/out" "$RUNS" ;;
set -o pipefail

RELEASE_APP="$1"; TESTER_APP="$2"; OUT="$3"; RUNS="${4:-16pro-tr}"
# PAKET=kritik (default, the three flows above, ~50 min) | ek (second wave: bireysel-ek.yaml + isletme-ek.yaml on the
# tester build, ~65 min: a second run, after the critical one)
# | iki-cihaz (oturum-iki-cihaz.yaml + isletme-iki-cihaz.yaml: the second phone is ../ikinci-cihaz.js; the personal
# one needs the app key the build carries, given as ORWEE_APP_KEY, never printed; ~35 min)
PAKET="${PAKET:-kritik}"
HERE="$(cd "$(dirname "$0")" && pwd)"
MOBILE="$(cd "$HERE/../../.." && pwd)"
FIX="$MOBILE/e2e/1155-isletme/fixtures"
BUNDLE=ai.orwee.app
mkdir -p "$OUT"
FAILED=()
SUMMARY="$OUT/summary.txt"
: > "$SUMMARY"
EXE="$(/usr/libexec/PlistBuddy -c 'Print CFBundleExecutable' "$RELEASE_APP/Info.plist")"
maestro --version 2>/dev/null | tail -1 | sed 's/^/maestro: /' | tee -a "$SUMMARY"
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool false
SDK="$(xcrun --sdk iphonesimulator --show-sdk-version)"; export SDK
RUNTIME="$(xcrun simctl list runtimes -j | python3 -c '
import json,sys,os
rs=[r for r in json.load(sys.stdin)["runtimes"] if r.get("isAvailable") and r["identifier"].startswith("com.apple.CoreSimulator.SimRuntime.iOS")]
rs.sort(key=lambda r: [int(x) for x in r["version"].split(".")])
same=[r for r in rs if r["version"].split(".")[:2]==os.environ["SDK"].split(".")[:2]]
print((same or rs)[-1]["identifier"])')"
[ -n "$RUNTIME" ] || { echo "no iOS simulator runtime" >&2; exit 1; }
DIAG="$HOME/Library/Logs/DiagnosticReports"; mkdir -p "$DIAG"; touch "$OUT/.start"

# the upload files the earlier suites never picked (real PDF, broken PDF), made at run time
GEN="$OUT/fixtures-1176"
python3 "$MOBILE/e2e/1176/fixtures_1176.py" "$GEN" | tee -a "$SUMMARY"

device_type() { case "$1" in 16pro) echo "iPhone 16 Pro" ;; se) echo "iPhone SE (3rd generation)" ;; *) return 1 ;; esac; }

boot_in() { # udid lang
  local udid="$1" lang="$2" locale
  case "$lang" in tr) locale=tr_TR ;; en) locale=en_US ;; *) locale="$lang" ;; esac
  xcrun simctl boot "$udid"; xcrun simctl bootstatus "$udid" -b >/dev/null
  xcrun simctl spawn "$udid" defaults write "Apple Global Domain" AppleLanguages -array "$lang"
  xcrun simctl spawn "$udid" defaults write "Apple Global Domain" AppleLocale -string "$locale"
  xcrun simctl shutdown "$udid"; xcrun simctl boot "$udid"; xcrun simctl bootstatus "$udid" -b >/dev/null
}

inbox() { # prints "address password"; mail.tm refuses at times: retried with a pause
  local domain addr pw try code
  for try in 1 2 3 4 5 6; do
    domain="$(curl -sS --retry 3 https://api.mail.tm/domains | python3 -c 'import json,sys; print(json.load(sys.stdin)["hydra:member"][0]["domain"])' 2>/dev/null)"
    if [ -n "$domain" ]; then
      addr="qa$(openssl rand -hex 5)@$domain"; pw="$(openssl rand -hex 12)"
      code="$(curl -sS -o /tmp/mailtm.out -w '%{http_code}' -H 'Content-Type: application/json' -d "{\"address\":\"$addr\",\"password\":\"$pw\"}" https://api.mail.tm/accounts)"
      [ "$code" = 201 ] && { echo "$addr $pw"; return 0; }
      echo "mail.tm try $try: HTTP $code" >> "$SUMMARY"
    fi
    sleep $((try * 10))
  done
  return 1
}

flow() { # udid dir name flow.yaml [maestro -e args...]
  local udid="$1" dir="$2" name="$3" file="$4"; shift 4
  mkdir -p "$dir/$name"
  xcrun simctl io "$udid" recordVideo --codec=h264 --force "$dir/$name/video.mp4" >/dev/null 2>&1 &
  local vid=$!
  xcrun simctl spawn "$udid" log stream --level debug --style compact --predicate "process == \"$EXE\"" > "$dir/$name/app.log" 2>&1 &
  local logp=$! started=$SECONDS rc
  sleep 1
  ( cd "$dir/$name" && maestro --device "$udid" test "$HERE/$file" --format junit --output "$dir/$name/report.xml" \
      --test-output-dir "$dir/$name/shots" --debug-output "$dir/$name/debug" "$@" ) > "$dir/$name/maestro.txt" 2>&1
  rc=$?
  if [ $rc -ne 0 ] && grep -q "LocalXCTestInstaller\|XCTestDriver" "$dir/$name/maestro.txt"; then
    echo "$name: Maestro driver did not start, trying again" | tee -a "$SUMMARY"
    ( cd "$dir/$name" && maestro --device "$udid" test "$HERE/$file" --format junit --output "$dir/$name/report.xml" \
        --test-output-dir "$dir/$name/shots" --debug-output "$dir/$name/debug" "$@" ) > "$dir/$name/maestro.txt" 2>&1
    rc=$?
  fi
  kill -INT "$vid" 2>/dev/null; wait "$vid" 2>/dev/null
  kill "$logp" 2>/dev/null; wait "$logp" 2>/dev/null
  grep -E "ReactNativeJS|RCTFatal|Unhandled|SIGABRT|EXC_[A-Z]|[Cc]rash(ed)? |Terminating app" "$dir/$name/app.log" > "$dir/$name/app-errors.log" || true
  if [ -s "$dir/$name/video.mp4" ] && avconvert --preset PresetLowQuality --source "$dir/$name/video.mp4" --output "$dir/$name/video-small.mp4" --replace >/dev/null 2>&1; then
    rm -f "$dir/$name/video.mp4"
  fi
  gzip -f "$dir/$name/app.log" 2>/dev/null || true
  local result=PASS
  [ $rc -eq 0 ] || { result=FAIL; FAILED+=("$name"); }
  # "X-" screenshots: a step that did not behave as the code says (the flow goes on; the matrix row is open)
  local flags
  flags="$(find "$dir/$name/shots" -name '*-X-*.png' 2>/dev/null | wc -l | tr -d ' ')"
  printf '%-30s %s  %4ss  shots=%s  sapma(X-)=%s  error-lines=%s\n' "$name" "$result" "$((SECONDS - started))" \
    "$(find "$dir/$name/shots" -name '*.png' 2>/dev/null | wc -l | tr -d ' ')" "$flags" "$(wc -l < "$dir/$name/app-errors.log" | tr -d ' ')" | tee -a "$SUMMARY"
  find "$dir/$name/shots" -name '*-X-*.png' -exec basename {} \; 2>/dev/null | sed 's/^/    /' | tee -a "$SUMMARY"
  [ $rc -eq 0 ] || { echo "--- $name: last lines" >> "$SUMMARY"; tail -25 "$dir/$name/maestro.txt" >> "$SUMMARY"; }
}

IFS=',' read -ra LIST <<< "$RUNS"
for run in "${LIST[@]}"; do
  dev="${run%-*}"; lang="${run##*-}"; dir="$OUT/$run"; mkdir -p "$dir"
  udid="$(xcrun simctl create "q1176-$run" "$(device_type "$dev")" "$RUNTIME")"
  echo "== $run $udid" | tee -a "$SUMMARY"
  boot_in "$udid" "$lang"
  tmp="$(mktemp -d)"; for i in 1 2 3; do cp "$MOBILE/assets/dishes/adana-kebap.jpg" "$tmp/dish-$i.jpg"; done
  xcrun simctl addmedia "$udid" "$tmp"/dish-*.jpg; rm -rf "$tmp"
  xcrun simctl launch "$udid" com.apple.DocumentsApp >/dev/null 2>&1 || true
  sleep 8
  xcrun simctl terminate "$udid" com.apple.DocumentsApp >/dev/null 2>&1 || true
  store="$(xcrun simctl get_app_container "$udid" com.apple.DocumentsApp groups 2>/dev/null | awk -F'\t' '/FileProvider.LocalStorage/ {print $2}' | head -1)"
  if [ -n "$store" ]; then
    mkdir -p "$store/File Provider Storage"
    cp "$GEN/recete.pdf" "$GEN/bozuk.pdf" "$GEN/buyuk.pdf" "$GEN/eski.doc" "$FIX/tahinli-corek.docx" "$FIX/uc-recete.xlsx" \
      "$FIX/okunamayan-satir.txt" "$store/File Provider Storage/"
    echo "files: $(ls "$store/File Provider Storage" | tr '\n' ' ')" | tee -a "$SUMMARY"
  else
    echo "files: no File Provider local storage (the document picker will be empty)" | tee -a "$SUMMARY"
  fi
  read -r E1 P1 <<< "$(inbox)"; sleep 3; read -r E2 P2 <<< "$(inbox)"; sleep 3; read -r E3 P3 <<< "$(inbox)"
  [ -n "$E3" ] || { echo "mail.tm inbox could not be made" | tee -a "$SUMMARY"; exit 1; }

  if [ "$PAKET" = iki-cihaz ]; then
    xcrun simctl install "$udid" "$TESTER_APP"
    flow "$udid" "$dir" "$run-oturum-iki-cihaz" oturum-iki-cihaz.yaml -e SHOT="$run-oc" -e EMAIL="$E1" -e MAILPW="$P1" \
      -e EMAIL2="$E3" -e MAILPW2="$P3" -e MAIL_PROVIDER=mailtm -e APP_KEY="${ORWEE_APP_KEY:-}"
    flow "$udid" "$dir" "$run-isletme-iki-cihaz" isletme-iki-cihaz.yaml -e SHOT="$run-ic" -e EMAIL="$E2" -e MAILPW="$P2" -e MAIL_PROVIDER=mailtm
  elif [ "$PAKET" = ek ]; then
    xcrun simctl install "$udid" "$TESTER_APP"
    flow "$udid" "$dir" "$run-bireysel-ek" bireysel-ek.yaml -e SHOT="$run-be" -e EMAIL="$E1" -e MAILPW="$P1"
    flow "$udid" "$dir" "$run-isletme-ek" isletme-ek.yaml -e SHOT="$run-ie" -e EMAIL="$E2" -e MAILPW="$P2"
  else
    xcrun simctl install "$udid" "$RELEASE_APP"
    flow "$udid" "$dir" "$run-odeme-kenar" odeme-kenar.yaml -e SHOT="$run-o" -e EMAIL="$E1" -e MAILPW="$P1"
    xcrun simctl uninstall "$udid" "$BUNDLE"
    xcrun simctl install "$udid" "$TESTER_APP"
    flow "$udid" "$dir" "$run-kayit-kenar" kayit-kenar.yaml -e SHOT="$run-k" -e EMAIL="$E2" -e MAILPW="$P2"
    flow "$udid" "$dir" "$run-isletme-kenar" isletme-kenar.yaml -e SHOT="$run-i" -e EMAIL="$E3" -e MAILPW="$P3"
  fi
  xcrun simctl shutdown "$udid" || true; xcrun simctl delete "$udid" || true
done

mkdir -p "$OUT/crash-reports"; CRASHES=0
while IFS= read -r f; do
  if grep -qE "\"(app_name|procName|name)\" *: *\"$EXE\"|$BUNDLE" "$f"; then cp "$f" "$OUT/crash-reports/"; CRASHES=$((CRASHES + 1)); fi
done < <(find "$DIAG" -name '*.ips' -newer "$OUT/.start" 2>/dev/null)
echo "crash reports: $CRASHES" | tee -a "$SUMMARY"
echo "failed flows: ${#FAILED[@]} ${FAILED[*]:-}" | tee -a "$SUMMARY"
[ "$CRASHES" -eq 0 ] && [ "${#FAILED[@]}" -eq 0 ]
