#!/usr/bin/env bash
# iOS simulator e2e run (macOS with Xcode + Maestro), used by .github/workflows/ios-sim-e2e.yml.
#   run-ios.sh <release.app> <tester.app> <out-dir> <runs>
# runs: comma list of <device>-<lang>, device = 16pro | se, lang = tr | en (e.g. "16pro-tr,se-en").
# For each run: a fresh simulator in that language; the store build walks sign-up -> paywall (release-paywall.yaml)
# and is looked at with the largest Dynamic Type + dark appearance; then the tester build walks the app
# (tester-journey.yaml, tester-settings.yaml) and gets the same look pass. Per flow: screenshots, a video, the
# app's log (and its crash / exception lines). Exit 1 when a flow failed or the app left a crash report.
set -o pipefail

RELEASE_APP="$1"; TESTER_APP="$2"; OUT="$3"; RUNS="${4:-16pro-tr,se-en}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PHOTO="$HERE/../../assets/dishes/adana-kebap.jpg"
BUNDLE=ai.orwee.app
mkdir -p "$OUT"
FAILED=()
SUMMARY="$OUT/summary.txt"
: > "$SUMMARY"
EXE="$(/usr/libexec/PlistBuddy -c 'Print CFBundleExecutable' "$RELEASE_APP/Info.plist")"
echo "executable: $EXE" | tee -a "$SUMMARY"
maestro --version 2>/dev/null | tail -1 | sed 's/^/maestro: /' | tee -a "$SUMMARY"


# the newest Xcode on the runner: its simulator runtime and Maestro's XCTest driver must come from the same Xcode
XCODE="$(python3 -c '
import glob,re
xs=[x for x in glob.glob("/Applications/Xcode_*.app") if re.fullmatch(r".*/Xcode_[0-9.]+\.app", x)]
xs.sort(key=lambda x: [int(n) for n in re.findall(r"[0-9]+", x.rsplit("/",1)[1])])
print(xs[-1] if xs else "")')"
[ -n "$XCODE" ] && sudo xcode-select -s "$XCODE/Contents/Developer"

# the software keyboard is shown (a hardware keyboard would hide it, and with it the overlap to look at)
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool false

xcodebuild -version | head -1 | tee -a "$SUMMARY"
export SDK="$(xcrun --sdk iphonesimulator --show-sdk-version)"
RUNTIME="$(xcrun simctl list runtimes -j | python3 -c '
import json,sys
rs=[r for r in json.load(sys.stdin)["runtimes"] if r.get("isAvailable") and r["identifier"].startswith("com.apple.CoreSimulator.SimRuntime.iOS")]
import os
rs.sort(key=lambda r: [int(x) for x in r["version"].split(".")])
same=[r for r in rs if r["version"].split(".")[:2]==os.environ["SDK"].split(".")[:2]]
print((same or rs)[-1]["identifier"])')"
echo "simulator SDK: $SDK, runtime: $RUNTIME" | tee -a "$SUMMARY"
[ -n "$RUNTIME" ] || { xcrun simctl list runtimes; echo "no iOS simulator runtime" >&2; exit 1; }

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
  # restart so every system process (alerts, the photo picker, the share sheet) speaks the language too
  xcrun simctl shutdown "$udid"
  xcrun simctl boot "$udid"
  xcrun simctl bootstatus "$udid" -b >/dev/null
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
  ( cd "$dir/$name" && maestro --device "$udid" test "$HERE/$file" --format junit --output "$dir/$name/report.xml" \
      --test-output-dir "$dir/$name/shots" --debug-output "$dir/$name/debug" "$@" ) > "$dir/$name/maestro.txt" 2>&1
  local rc=$?
  kill -INT "$vid" 2>/dev/null; wait "$vid" 2>/dev/null
  kill "$logp" 2>/dev/null; wait "$logp" 2>/dev/null
  # the app's own errors and faults, React Native's JS log, crash words; not the system's ATS / assertion chatter
  grep -E "^[0-9-]+ [0-9:.]+ (E|F) +$EXE\[|ReactNativeJS|com\.facebook\.react\.log|RCTFatal|Unhandled|SIGABRT|EXC_[A-Z]|[Cc]rash(ed)? |Terminating app" "$dir/$name/app.log"     | grep -vE "NSATSBuiltinOverride|runningboard:assertion" > "$dir/$name/app-errors.log" || true
  # Simulator videos are big; a low-quality copy is enough to follow a run
  if [ -s "$dir/$name/video.mp4" ] && avconvert --preset PresetLowQuality --source "$dir/$name/video.mp4" --output "$dir/$name/video-small.mp4" --replace >/dev/null 2>&1; then
    rm -f "$dir/$name/video.mp4"
  fi
  local result=PASS
  [ $rc -eq 0 ] || { result=FAIL; FAILED+=("$name"); }
  printf '%-40s %s  %4ss  shots=%s  error-lines=%s\n' "$name" "$result" "$((SECONDS - started))" \
    "$(find "$dir/$name/shots" -name '*.png' 2>/dev/null | wc -l | tr -d ' ')" "$(wc -l < "$dir/$name/app-errors.log" | tr -d ' ')" | tee -a "$SUMMARY"
  [ $rc -eq 0 ] || tail -25 "$dir/$name/maestro.txt"
}

look_pass() { # udid dir prefix build
  local udid="$1" dir="$2" prefix="$3" build="$4"
  xcrun simctl ui "$udid" content_size accessibility-extra-extra-extra-large
  flow "$udid" "$dir" "$prefix-look-xxxl" look.yaml -e SHOT="$prefix-xxxl" -e BUILD="$build"
  xcrun simctl ui "$udid" content_size large
  # the app keeps its light theme; dark mode only changes what the system draws (alerts, keyboard, sheets)
  [ "$build" = tester ] || return 0
  xcrun simctl ui "$udid" appearance dark
  flow "$udid" "$dir" "$prefix-look-dark" look.yaml -e SHOT="$prefix-dark" -e BUILD="$build"
  xcrun simctl ui "$udid" appearance light
}

# Lock screen with the Live Activity (and the lock-screen widget area). Best effort: simctl has no lock command, so the
# Simulator app gets Device > Lock (cmd-L) through System Events; on a runner without that permission the shot just shows
# the home screen, which the file name says. Never fails the run.
lock_screen() { # udid dir
  local udid="$1" dir="$2"
  mkdir -p "$dir/shots"
  open -a Simulator --args -CurrentDeviceUDID "$udid" >/dev/null 2>&1 || true
  sleep 3
  if osascript -e 'tell application "Simulator" to activate' -e 'delay 1' \
       -e 'tell application "System Events" to keystroke "l" using command down' >/dev/null 2>&1; then
    sleep 3
    xcrun simctl io "$udid" screenshot "$dir/shots/lock-screen.png" >/dev/null 2>&1 || true
    echo "lock screen: shot taken ($dir/shots/lock-screen.png)" | tee -a "$SUMMARY"
  else
    xcrun simctl io "$udid" screenshot "$dir/shots/lock-screen-NOT-LOCKED.png" >/dev/null 2>&1 || true
    echo "lock screen: could not lock the simulator (no System Events access)" | tee -a "$SUMMARY"
  fi
}

IFS=',' read -ra LIST <<< "$RUNS"
for run in "${LIST[@]}"; do
  dev="${run%-*}"; lang="${run##*-}"
  other=en; [ "$lang" = en ] && other=tr
  dir="$OUT/$run"; mkdir -p "$dir"
  udid="$(xcrun simctl create "e2e-$run" "$(device_type "$dev")" "$RUNTIME")"
  echo "== $run ($(device_type "$dev"), $lang) $udid" | tee -a "$SUMMARY"
  boot_in "$udid" "$lang"
  # the food photo, many times: the picker opens on the newest pictures, below the system's few samples
  for i in $(seq -w 1 15); do cp "$PHOTO" "$dir/dish-$i.jpg"; done
  xcrun simctl addmedia "$udid" "$dir"/dish-*.jpg
  rm -f "$dir"/dish-*.jpg

  # store build
  xcrun simctl install "$udid" "$RELEASE_APP"
  flow "$udid" "$dir" "$run-release" release-paywall.yaml -e SHOT="$run-release" -e NOTIFY=yes -e GLANCE=no
  # 3 launcher cold starts + cold starts through orwee://food-search (widget) and orwee://voice
  flow "$udid" "$dir" "$run-release-deeplinks" deeplinks.yaml -e SHOT="$run-release" -e BUILD=release
  look_pass "$udid" "$dir" "$run-release" release
  xcrun simctl uninstall "$udid" "$BUNDLE"

  # tester build
  xcrun simctl install "$udid" "$TESTER_APP"
  xcrun simctl privacy "$udid" grant photos "$BUNDLE" 2>/dev/null || true
  flow "$udid" "$dir" "$run-tester-journey" tester-journey.yaml -e SHOT="$run-tester" -e NOTIFY=yes -e GLANCE=yes -e BARCODE=5449000000996
  flow "$udid" "$dir" "$run-tester-settings" tester-settings.yaml -e SHOT="$run-settings" -e OTHER_LANG="$other"
  flow "$udid" "$dir" "$run-tester-deeplinks" deeplinks.yaml -e SHOT="$run-tester" -e BUILD=tester
  # the Live Activity started at sign-up: Dynamic Island from the home screen
  flow "$udid" "$dir" "$run-tester-glance" glance.yaml -e SHOT="$run-tester"
  look_pass "$udid" "$dir" "$run-tester" tester
  lock_screen "$udid" "$dir/$run-tester-glance"

  xcrun simctl shutdown "$udid" || true
  xcrun simctl delete "$udid" || true
done

# crash reports the app left behind (simulator apps write theirs to the Mac's DiagnosticReports)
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
