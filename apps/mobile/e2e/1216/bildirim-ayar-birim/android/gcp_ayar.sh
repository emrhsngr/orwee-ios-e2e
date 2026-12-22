#!/usr/bin/env bash
# QA 1216 bildirim-ayar-birim on the GCP pool (docs/qa/1216/HAVUZ.md): run_ayar.py's steps on the VM, its own serial only.
#   bash gcp_ayar.sh <serial> <email> <mail-password> [shot] [part: all|1|2|3]
# Metro 8081 on the VM (emulator reaches it as 10.0.2.2). Flows from /home/qa/repo (pulled first).
set -u
SER="$1"; EMAIL="$2"; MAILPW="$3"; SHOT="${4:-a}"; PART="${5:-all}"
REPO=/home/qa/repo
# no git pull here: it reloads Metro for every agent on the VM (gcp-havuz 1216); this area's flows come from
# /tmp/k-ayar/flows (scp'd), laid over the VM repo's e2e copy
echo "repo: $(sudo -u qa git -C $REPO log --oneline -1)"
# qa-maestro copies only the flow's own folder unless it is under /tmp: the flows use ../../../1155 etc., so the whole
# e2e tree goes to /tmp/k-ayar-e2e (as qa, then opened for everyone)
W=/tmp/k-ayar-e2e
sudo -u qa bash -c "rm -rf $W; mkdir -p $W; cp -r $REPO/apps/mobile/e2e/. $W/; cp -r /tmp/k-ayar/flows/. $W/1216/bildirim-ayar-birim/ 2>/dev/null; chmod -R a+rwX $W"
D=$W/1216/bildirim-ayar-birim/android
A() { qa-adb "$SER" "$@"; }
if [ "$PART" = all ] || [ "$PART" = 1 ]; then
  A shell pm clear host.exp.exponent
  A shell cmd locale set-app-locales host.exp.exponent --locales tr-TR || true
  A shell settings put system font_scale 1.0
fi
Z=$(A shell date +%z | tr -d '\r')
S=${Z:0:1}; H=${Z:1:2}; M=${Z:3:2}
TZOFF=$(( 10#$H * 60 + 10#$M )); [ "$S" = "-" ] && TZOFF=$(( -TZOFF ))
echo "device tz $Z -> $TZOFF"
COMMON=(-e METRO=exp://10.0.2.2:8081 -e "EMAIL=$EMAIL" -e "MAILPW=$MAILPW" -e "SHOT=$SHOT" -e "TZOFF=$TZOFF" -e MAIL_PROVIDER=mailtm -e "DOMAIN=${EMAIL#*@}")
rc1=0; rc2=0; rc3=0
if [ "$PART" = all ] || [ "$PART" = 1 ]; then qa-maestro "$SER" "$D/ayar-birim.yaml" "${COMMON[@]}"; rc1=$?; fi
if [ "$PART" = all ] || [ "$PART" = 2 ]; then
  A shell settings put system font_scale 2.0
  qa-maestro "$SER" "$D/buyuk-yazi.yaml" "${COMMON[@]}"; rc2=$?
  A shell settings put system font_scale 1.0
fi
if [ "$PART" = all ] || [ "$PART" = 3 ]; then qa-maestro "$SER" "$W/1155/delete.yaml" "${COMMON[@]}"; rc3=$?; fi
echo "EXIT $rc1 $rc2 $rc3"
