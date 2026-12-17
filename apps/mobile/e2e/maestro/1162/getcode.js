// Maestro runScript (GraalJS): reads the newest sign-up / sign-in code that the live business server mailed to the
// disposable mail.tm inbox of this run. Sets output.code ('' while no mail newer than AFTER has come yet).
// env: EMAIL, MAILPW (the inbox, made by run_android.py), AFTER (unix ms; mails older than this are ignored)
const API = 'https://api.mail.tm'
const tok = json(http.post(API + '/token', {
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ address: EMAIL, password: MAILPW }),
}).body).token
const auth = { headers: { Authorization: 'Bearer ' + tok } }
const list = json(http.get(API + '/messages', auth).body)['hydra:member'] || []
output.code = ''
for (let i = 0; i < list.length; i++) {
  const m = list[i]
  if (Date.parse(m.createdAt) + 10000 < Number(AFTER)) continue
  const full = json(http.get(API + '/messages/' + m.id, auth).body)
  const found = ((full.subject || '') + ' ' + (full.text || '')).match(/\b(\d{6,8})\b/)
  if (found) { output.code = found[1]; break }
}
