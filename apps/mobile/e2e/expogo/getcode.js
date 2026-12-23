// Expo Go runner copy of 1176/getcode.js (run.sh puts it over the original in the adapted copy only): the same reading,
// plus a User-Agent on every mailbox call (guerrillamail answers 403 without one), the code taken from the subject
// "Orwee: 123456" first, the newest mail first, and one log line per read (status, mails seen) in Maestro's log.
// env: EMAIL, MAILPW (guerrilla: its sid_token), AFTER (unix ms), MAIL_PROVIDER (mailtm | mailgw | guerrilla)
const PROV = (typeof MAIL_PROVIDER !== 'undefined' && MAIL_PROVIDER && MAIL_PROVIDER.indexOf('$') < 0) ? MAIL_PROVIDER : 'mailtm'
const UA = { 'User-Agent': 'Mozilla/5.0 (qa-client)' }
output.code = ''
function pick(subject, body) {
  const s = String(subject || '').match(/:\s*(\d{6,8})\b/)
  if (s) return s[1]
  const b = (String(subject || '') + ' ' + String(body || '').replace(/<[^>]+>/g, ' ')).match(/\b(\d{6,8})\b/)
  return b ? b[1] : ''
}
if (PROV === 'guerrilla') {
  const G = 'https://api.guerrillamail.com/ajax.php'
  // get_email_list, not check_email: check_email hands every mail out only once per session, so a read that skipped
  // it (older than AFTER at that moment) lost the code for good
  const r = http.get(G + '?f=get_email_list&offset=0&sid_token=' + MAILPW, { headers: UA })
  let list = []
  try { list = (json(r.body).list) || [] } catch (e) { list = [] }
  list.sort(function (a, b) { return Number(b.mail_timestamp) - Number(a.mail_timestamp) })
  console.log('getcode guerrilla HTTP ' + r.status + ' mails ' + list.length)
  for (let i = 0; i < list.length; i++) {
    const m = list[i]
    // the newest code mail wins (the server's latest code); a flow that waited out a rate answer sets AFTER again after
    // the mail already came, so mails up to 15 min before AFTER still count
    if (Number(m.mail_timestamp) * 1000 + 900000 < Number(AFTER)) continue
    let code = pick(m.mail_subject, '')
    if (!code) {
      const full = json(http.get(G + '?f=fetch_email&email_id=' + m.mail_id + '&sid_token=' + MAILPW, { headers: UA }).body)
      code = pick(m.mail_subject, full.mail_body)
    }
    if (code) { output.code = code; break }
  }
} else {
  const API = PROV === 'mailgw' ? 'https://api.mail.gw' : 'https://api.mail.tm'
  const tok = json(http.post(API + '/token', {
    headers: { 'Content-Type': 'application/json', 'User-Agent': UA['User-Agent'] },
    body: JSON.stringify({ address: EMAIL, password: MAILPW }),
  }).body).token
  const auth = { headers: { Authorization: 'Bearer ' + tok, 'User-Agent': UA['User-Agent'] } }
  const list = json(http.get(API + '/messages', auth).body)['hydra:member'] || []
  console.log('getcode ' + PROV + ' mails ' + list.length)
  for (let i = 0; i < list.length; i++) {
    const m = list[i]
    if (Date.parse(m.createdAt) + 10000 < Number(AFTER)) continue
    let code = pick(m.subject, '')
    if (!code) {
      const full = json(http.get(API + '/messages/' + m.id, auth).body)
      code = pick(full.subject, full.text)
    }
    if (code) { output.code = code; break }
  }
}
