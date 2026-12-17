// QA 1176 — Maestro runScript (GraalJS): the newest 6–8 digit sign-up / sign-in code in this run's throwaway inbox,
// on any of the providers of geciciposta.py (lider 1176: not only mail.tm). Sets output.code ('' while none yet).
// env: EMAIL, MAILPW (guerrilla: its sid_token), AFTER (unix ms), MAIL_PROVIDER (mailtm | mailgw | guerrilla; default
// mailtm, so the 1155 flows' behaviour is unchanged when it is not given)
const PROV = (typeof MAIL_PROVIDER !== 'undefined' && MAIL_PROVIDER && MAIL_PROVIDER.indexOf('$') < 0) ? MAIL_PROVIDER : 'mailtm'
output.code = ''
if (PROV === 'guerrilla') {
  const G = 'https://api.guerrillamail.com/ajax.php'
  const list = (json(http.get(G + '?f=check_email&seq=0&sid_token=' + MAILPW).body).list) || []
  for (let i = 0; i < list.length; i++) {
    const m = list[i]
    if (Number(m.mail_timestamp) * 1000 + 10000 < Number(AFTER)) continue
    const full = json(http.get(G + '?f=fetch_email&email_id=' + m.mail_id + '&sid_token=' + MAILPW).body)
    const found = ((m.mail_subject || '') + ' ' + String(full.mail_body || '').replace(/<[^>]+>/g, ' ')).match(/\b(\d{6,8})\b/)
    if (found) { output.code = found[1]; break }
  }
} else {
  const API = PROV === 'mailgw' ? 'https://api.mail.gw' : 'https://api.mail.tm'
  const tok = json(http.post(API + '/token', {
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ address: EMAIL, password: MAILPW }),
  }).body).token
  const auth = { headers: { Authorization: 'Bearer ' + tok } }
  const list = json(http.get(API + '/messages', auth).body)['hydra:member'] || []
  for (let i = 0; i < list.length; i++) {
    const m = list[i]
    if (Date.parse(m.createdAt) + 10000 < Number(AFTER)) continue
    const full = json(http.get(API + '/messages/' + m.id, auth).body)
    const found = ((full.subject || '') + ' ' + (full.text || '')).match(/\b(\d{6,8})\b/)
    if (found) { output.code = found[1]; break }
  }
}
