#!/usr/bin/env bash
# QA 1162 — the owner's A-to-Z walk on an iOS simulator (macOS + Xcode + Maestro), used by ios-sim-e2e.yml (suite=1162).
#   run-1162.sh <release.app> <tester.app> <out-dir> <runs>      runs: comma list of <device>-<lang> (16pro | se, tr | en)
#   env FLOWS: comma list of release | bireysel | isletme (default: all three, in that order)
#   env BUDGET_S: seconds this script may run (default 0 = no limit); a flow still running then is stopped, what it
#   left (frames, video, log) stays in the output, the flows after it are skipped and reported (macOS minutes, 1175)
# Per run: a fresh simulator in that language, the fixtures in its gallery and in Files ("On My iPhone"), three new
# mail.tm inboxes, then: store build (ios-sim) → release.yaml (sign-up + the real paywall); tester build
# (ios-sim-tester) → bireysel.yaml (personal path to sign-out) and isletme.yaml (business path to sign-out).
# Per flow: screenshots, a video, the app log (+ its error lines), Maestro's output. Exit 1 when a flow failed or the app
# left a crash report. Nothing here is a shortcut through the app: the codes come from real mails.
set -o pipefail

RELEASE_APP="$1"; TESTER_APP="$2"; OUT="$3"; RUNS="${4:-16pro-tr}"
FLOWS="${FLOWS:-release,bireysel,isletme}"
BUDGET_S="${BUDGET_S:-0}"
case "$FLOWS" in *[!a-z,]*) echo "bad FLOWS" >&2; exit 1 ;; esac
case "$BUDGET_S" in *[!0-9]*) echo "bad BUDGET_S" >&2; exit 1 ;; esac
want() { case ",$FLOWS," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }
over() { [ "$BUDGET_S" -gt 0 ] && [ "$SECONDS" -ge "$BUDGET_S" ]; }
HERE="$(cd "$(dirname "$0")" && pwd)"
MOBILE="$(cd "$HERE/../../.." && pwd)"
FIX="$MOBILE/e2e/1155-isletme/fixtures"
BUNDLE=ai.orwee.app
mkdir -p "$OUT"
FAILED=()
SUMMARY="$OUT/summary.txt"
: > "$SUMMARY"
EXE="$(/usr/libexec/PlistBuddy -c 'Print CFBundleExecutable' "$RELEASE_APP/Info.plist")"
echo "executable: $EXE" | tee -a "$SUMMARY"
echo "flows: $FLOWS, budget: ${BUDGET_S}s" | tee -a "$SUMMARY"
for app in "$RELEASE_APP" "$TESTER_APP"; do
  /usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' -c 'Print CFBundleVersion' "$app/Info.plist" | tr '\n' ' ' | sed "s|^|$(basename "$app"): |" | tee -a "$SUMMARY"; echo | tee -a "$SUMMARY"
done
maestro --version 2>/dev/null | tail -1 | sed 's/^/maestro: /' | tee -a "$SUMMARY"

XCODE="$(python3 -c '
import glob,re
xs=[x for x in glob.glob("/Applications/Xcode_*.app") if re.fullmatch(r".*/Xcode_[0-9.]+\.app", x)]
xs.sort(key=lambda x: [int(n) for n in re.findall(r"[0-9]+", x.rsplit("/",1)[1])])
print(xs[-1] if xs else "")')"
[ -n "$XCODE" ] && sudo xcode-select -s "$XCODE/Contents/Developer"
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool false
xcodebuild -version | head -1 | tee -a "$SUMMARY"
export SDK="$(xcrun --sdk iphonesimulator --show-sdk-version)"
RUNTIME="$(xcrun simctl list runtimes -j | python3 -c '
import json,sys,os
rs=[r for r in json.load(sys.stdin)["runtimes"] if r.get("isAvailable") and r["identifier"].startswith("com.apple.CoreSimulator.SimRuntime.iOS")]
rs.sort(key=lambda r: [int(x) for x in r["version"].split(".")])
same=[r for r in rs if r["version"].split(".")[:2]==os.environ["SDK"].split(".")[:2]]
print((same or rs)[-1]["identifier"])')"
echo "simulator SDK: $SDK, runtime: $RUNTIME" | tee -a "$SUMMARY"
[ -n "$RUNTIME" ] || { echo "no iOS simulator runtime" >&2; exit 1; }

DIAG="$HOME/Library/Logs/DiagnosticReports"
mkdir -p "$DIAG"
touch "$OUT/.start"

device_type() {
  case "$1" in
    16pro) echo "iPhone 16 Pro" ;;
    se) echo "iPhone SE (3rd generation)" ;;
    *) echo "unknown device $1" >&2; return 1 ;;
  esac
}

boot_in() { # udid lang
  local udid="$1" lang="$2" locale
  case "$lang" in tr) locale=tr_TR ;; en) locale=en_US ;; *) locale="$lang" ;; esac
  xcrun simctl boot "$udid"
  xcrun simctl bootstatus "$udid" -b >/dev/null
  xcrun simctl spawn "$udid" defaults write "Apple Global Domain" AppleLanguages -array "$lang"
  xcrun simctl spawn "$udid" defaults write "Apple Global Domain" AppleLocale -string "$locale"
  xcrun simctl shutdown "$udid"
  xcrun simctl boot "$udid"
  xcrun simctl bootstatus "$udid" -b >/dev/null
}

# a new mail.tm inbox: prints "address password" (curl: the runner's python may lack CA certificates). mail.tm limits
# requests per second and refuses at times (run 49995233826): retried with a pause, the reason kept in the summary.
inbox() {
  local domain addr pw try code
  for try in 1 2 3 4 5 6; do
    domain="$(curl -sS --retry 3 https://api.mail.tm/domains | python3 -c 'import json,sys; print(json.load(sys.stdin)["hydra:member"][0]["domain"])' 2>/dev/null)"
    if [ -n "$domain" ]; then
      addr="qa$(openssl rand -hex 5)@$domain"
      pw="$(openssl rand -hex 12)"
      code="$(curl -sS -o /tmp/mailtm.out -w '%{http_code}' -H 'Content-Type: application/json' -d "{\"address\":\"$addr\",\"password\":\"$pw\"}" https://api.mail.tm/accounts)"
      [ "$code" = 201 ] && { echo "$addr $pw"; return 0; }
      echo "mail.tm account try $try: HTTP $code $(head -c 200 /tmp/mailtm.out)" >> "$SUMMARY"
    else
      echo "mail.tm domains try $try: no answer" >> "$SUMMARY"
    fi
    sleep $((try * 10))
  done
  return 1
}

# maestro test, stopped when BUDGET_S is over (the frames it already took stay); rc 124 then
run_maestro() { # udid dir name flow.yaml [maestro -e args...]
  local udid="$1" dir="$2" name="$3" file="$4"; shift 4
  ( cd "$dir/$name" && exec maestro --device "$udid" test "$HERE/$file" --format junit --output "$dir/$name/report.xml" \
      --test-output-dir "$dir/$name/shots" --debug-output "$dir/$name/debug" "$@" ) > "$dir/$name/maestro.txt" 2>&1 &
  local mp=$!
  while kill -0 "$mp" 2>/dev/null; do
    if over; then
      echo "$name: STOPPED at ${SECONDS}s, budget ${BUDGET_S}s" | tee -a "$SUMMARY"
      pkill -TERM -f "maestro.*--device $udid" 2>/dev/null; kill -TERM "$mp" 2>/dev/null
      sleep 10; pkill -KILL -f "maestro.*--device $udid" 2>/dev/null
      wait "$mp" 2>/dev/null
      return 124
    fi
    sleep 5
  done
  wait "$mp"
}

flow() { # udid dir name flow.yaml [maestro -e args...]
  local udid="$1" dir="$2" name="$3" file="$4"; shift 4
  mkdir -p "$dir/$name"
  xcrun simctl io "$udid" recordVideo --codec=h264 --force "$dir/$name/video.mp4" >/dev/null 2>&1 &
  local vid=$!
  xcrun simctl spawn "$udid" log stream --level debug --style compact \
    --predicate "process == \"$EXE\" OR (eventMessage CONTAINS[c] \"$BUNDLE\" AND (eventMessage CONTAINS[c] \"crash\" OR eventMessage CONTAINS[c] \"terminat\"))" \
    > "$dir/$name/app.log" 2>&1 &
  local logp=$!
  sleep 1
  local started=$SECONDS
  if over; then
    echo "$name: SKIPPED, budget ${BUDGET_S}s used up" | tee -a "$SUMMARY"; FAILED+=("$name(skipped)")
    kill -INT "$vid" 2>/dev/null; wait "$vid" 2>/dev/null; kill "$logp" 2>/dev/null; wait "$logp" 2>/dev/null
    return
  fi
  run_maestro "$udid" "$dir" "$name" "$file" "$@"
  local rc=$?
  # Maestro's XCTest driver sometimes does not come up on a fresh simulator (run 49998189505): one more try
  if [ $rc -ne 0 ] && grep -q "LocalXCTestInstaller\|XCTestDriver" "$dir/$name/maestro.txt"; then
    echo "$name: Maestro driver did not start, trying again" | tee -a "$SUMMARY"
    mv "$dir/$name/maestro.txt" "$dir/$name/maestro-driver-fail.txt"
    run_maestro "$udid" "$dir" "$name" "$file" "$@"
    rc=$?
  fi
  kill -INT "$vid" 2>/dev/null; wait "$vid" 2>/dev/null
  kill "$logp" 2>/dev/null; wait "$logp" 2>/dev/null
  grep -E "^[0-9-]+ [0-9:.]+ (E|F) +$EXE\[|ReactNativeJS|com\.facebook\.react\.log|RCTFatal|Unhandled|SIGABRT|EXC_[A-Z]|[Cc]rash(ed)? |Terminating app" "$dir/$name/app.log" \
    | grep -vE "NSATSBuiltinOverride|runningboard:assertion" > "$dir/$name/app-errors.log" || true
  if [ -s "$dir/$name/video.mp4" ] && avconvert --preset PresetLowQuality --source "$dir/$name/video.mp4" --output "$dir/$name/video-small.mp4" --replace >/dev/null 2>&1; then
    rm -f "$dir/$name/video.mp4"
  fi
  # the full log is big; the error lines are kept
  gzip -f "$dir/$name/app.log" 2>/dev/null || true
  local result=PASS
  [ $rc -eq 0 ] || { result=FAIL; FAILED+=("$name"); }
  printf '%-34s %s  %4ss  shots=%s  error-lines=%s\n' "$name" "$result" "$((SECONDS - started))" \
    "$(find "$dir/$name/shots" -name '*.png' 2>/dev/null | wc -l | tr -d ' ')" "$(wc -l < "$dir/$name/app-errors.log" | tr -d ' ')" | tee -a "$SUMMARY"
  [ $rc -eq 0 ] || { echo "--- $name: last lines" >> "$SUMMARY"; tail -25 "$dir/$name/maestro.txt" | tee -a "$SUMMARY"; }
}

IFS=',' read -ra LIST <<< "$RUNS"
for run in "${LIST[@]}"; do
  dev="${run%-*}"; lang="${run##*-}"
  dir="$OUT/$run"; mkdir -p "$dir"
  udid="$(xcrun simctl create "q1162-$run" "$(device_type "$dev")" "$RUNTIME")"
  echo "== $run ($(device_type "$dev"), $lang) $udid" | tee -a "$SUMMARY"
  boot_in "$udid" "$lang"

  # gallery: a few food photos, then the menu photo many times (the picker opens on the newest)
  tmp="$(mktemp -d)"
  for i in 1 2 3; do cp "$MOBILE/assets/dishes/adana-kebap.jpg" "$tmp/dish-$i.jpg"; done
  xcrun simctl addmedia "$udid" "$tmp"/dish-*.jpg
  for i in $(seq -w 1 15); do cp "$FIX/menu.jpg" "$tmp/menu-$i.jpg"; done
  xcrun simctl addmedia "$udid" "$tmp"/menu-*.jpg
  rm -rf "$tmp"

  # Files > On My iPhone: the Files app is opened once so its local storage exists, then the fixtures go in
  xcrun simctl launch "$udid" com.apple.DocumentsApp >/dev/null 2>&1 || true
  sleep 8
  xcrun simctl terminate "$udid" com.apple.DocumentsApp >/dev/null 2>&1 || true
  local_store="$(xcrun simctl get_app_container "$udid" com.apple.DocumentsApp groups 2>/dev/null | awk -F'\t' '/FileProvider.LocalStorage/ {print $2}' | head -1)"
  if [ -n "$local_store" ]; then
    mkdir -p "$local_store/File Provider Storage"
    cp "$FIX/tahinli-corek.docx" "$FIX/kisir.txt" "$local_store/File Provider Storage/"
    echo "files: $(ls "$local_store/File Provider Storage" | tr '\n' ' ')" | tee -a "$SUMMARY"
  else
    echo "files: no File Provider local storage found (document picker will be empty)" | tee -a "$SUMMARY"
  fi

  read -r E1 P1 <<< "$(inbox)"; sleep 3; read -r E2 P2 <<< "$(inbox)"; sleep 3; read -r E3 P3 <<< "$(inbox)"
  [ -n "$E3" ] || { echo "mail.tm inbox could not be made" | tee -a "$SUMMARY"; exit 1; }
  echo "inboxes: 3 made on $(echo "$E1" | cut -d@ -f2)" | tee -a "$SUMMARY"

  # store build: sign-up + the real paywall
  if want release; then
    xcrun simctl install "$udid" "$RELEASE_APP"
    flow "$udid" "$dir" "$run-release" release.yaml -e SHOT="$run-r" -e EMAIL="$E1" -e MAILPW="$P1"
    xcrun simctl uninstall "$udid" "$BUNDLE"
  fi

  # tester build: personal path, then business path (each starts from a cleared app)
  if want bireysel || want isletme; then
    xcrun simctl install "$udid" "$TESTER_APP"
    xcrun simctl privacy "$udid" grant photos "$BUNDLE" 2>/dev/null || true
  fi
  want bireysel && flow "$udid" "$dir" "$run-bireysel" bireysel.yaml -e SHOT="$run-b" -e EMAIL="$E2" -e MAILPW="$P2"
  want isletme && flow "$udid" "$dir" "$run-isletme" isletme.yaml -e SHOT="$run-i" -e EMAIL="$E3" -e MAILPW="$P3"

  # over the budget the runner is thrown away anyway: no shutdown (run 50075382422 hung ~8 min after the stop)
  if ! over; then
    xcrun simctl shutdown "$udid" || true
    xcrun simctl delete "$udid" || true
  fi
done

mkdir -p "$OUT/crash-reports"
CRASHES=0
while IFS= read -r f; do
  if grep -qE "\"(app_name|procName|name)\" *: *\"$EXE\"|$BUNDLE" "$f"; then
    cp "$f" "$OUT/crash-reports/"; CRASHES=$((CRASHES + 1))
  fi
done < <(find "$DIAG" -name '*.ips' -newer "$OUT/.start" 2>/dev/null)
echo "crash reports: $CRASHES" | tee -a "$SUMMARY"
echo "failed flows: ${#FAILED[@]} ${FAILED[*]:-}" | tee -a "$SUMMARY"

[ "$CRASHES" -eq 0 ] && [ "${#FAILED[@]}" -eq 0 ]
