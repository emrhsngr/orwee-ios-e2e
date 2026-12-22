// Expo Go's developer-menu settings written again after a clearState (prefs.py, started by run.sh)
const r = http.get('http://127.0.0.1:8798/prefs')
output.prefs = r.body
