// QA 1176 (sahip 1181: web kanıt değil) — "ikinci telefon": Maestro runScript (GraalJS) the SAME account signs in from
// another device straight against the live servers, the way a second phone's app does (same endpoints, its own device
// id). The phone under test is the other device. Called in a loop (like code.yaml); state lives in output.ik_*.
// MODE:
//   bireysel        e-mail code sign-in on api.orwee.ai (/v1/auth/email/start + /verify, X-App-Key = APP_KEY):
//                   a new session; the phone's session ends (KARARLAR §10 759/761). Sets output.ik_ok = 'ok' and
//                   output.ik_refresh (the second device's refresh token, for MODE=bireysel-yokla).
//   bireysel-yokla  the second device asks /v1/auth/refresh: output.ik_ok = 'acik' | 'kapandi' (401)
//   isletme         e-mail code sign-in on business.orwee.ai with a new device id. SAHİP 1192 (KARARLAR §11): no extra
//                   device code, the new sign-in ends the phone's session (one active session). 200 at once →
//                   output.ik_ok = 'ok'. A 409 device_confirm_required (the old extra code) is still walked through
//                   (device-confirm with the mailed code) so the run goes on, and marked: output.ik_kod = '1' (finding).
//   isletme-yokla   the second device's business refresh: 'acik' | 'kapandi'
// env: MODE, EMAIL, MAILPW, MAIL_PROVIDER (mailtm | mailgw), APP_KEY (bireysel only), AFTER (unix ms)
const PERS = 'https://api.orwee.ai'
const BIZ = 'https://business.orwee.ai'
const MAILAPI = (typeof MAIL_PROVIDER !== 'undefined' && MAIL_PROVIDER === 'mailgw') ? 'https://api.mail.gw' : 'https://api.mail.tm'

function post(url, body, headers) {
  const r = http.post(url, { headers: Object.assign({ 'Content-Type': 'application/json', Accept: 'application/json' }, headers || {}), body: JSON.stringify(body) })
  let j = null
  try { j = json(r.body) } catch (e) { j = null }
  return { status: r.status, body: j || {} }
}

// the newest 6–8 digit code mailed after `after` (ms), or ''
function code(after) {
  const tok = json(http.post(MAILAPI + '/token', { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ address: EMAIL, password: MAILPW }) }).body).token
  const auth = { headers: { Authorization: 'Bearer ' + tok } }
  const list = json(http.get(MAILAPI + '/messages', auth).body)['hydra:member'] || []
  for (let i = 0; i < list.length; i++) {
    if (Date.parse(list[i].createdAt) + 10000 < Number(after)) continue
    const full = json(http.get(MAILAPI + '/messages/' + list[i].id, auth).body)
    const m = ((full.subject || '') + ' ' + (full.text || '')).match(/\b(\d{6,8})\b/)
    if (m) return m[1]
  }
  return ''
}

function challengeOf(b) {
  return b.challenge || (b.detail && b.detail.challenge) || (b.error && b.error.challenge) || ''
}

if (MODE === 'bireysel') {
  const key = { 'X-App-Key': (typeof APP_KEY !== 'undefined' ? APP_KEY : '') }
  if (!output.ik_asked) {
    output.ik_t0 = String(Date.now())
    const r = post(PERS + '/v1/auth/email/start', { email: EMAIL, lang: 'tr' }, key)
    output.ik_asked = r.status === 200 || r.status === 204 ? '1' : ''
    output.ik_ok = output.ik_asked ? '' : 'istek-' + r.status
  } else {
    const c = code(output.ik_t0)
    if (c) {
      const r = post(PERS + '/v1/auth/email/verify', { email: EMAIL, code: c }, key)
      output.ik_ok = r.status === 200 ? 'ok' : 'dogrulama-' + r.status
      output.ik_refresh = (r.body && r.body.refreshToken) || ''
    }
  }
} else if (MODE === 'bireysel-yokla') {
  const r = post(PERS + '/v1/auth/refresh', { refreshToken: output.ik_refresh }, { 'X-App-Key': (typeof APP_KEY !== 'undefined' ? APP_KEY : '') })
  output.ik_ok = r.status === 401 ? 'kapandi' : r.status === 200 ? 'acik' : 'durum-' + r.status
  if (r.status === 200 && r.body.refreshToken) output.ik_refresh = r.body.refreshToken
} else if (MODE === 'isletme') {
  if (!output.ik_dev) { output.ik_dev = 'qa-ikinci-' + String(Date.now()); output.ik_kod = '' }
  if (!output.ik_step) {
    output.ik_t0 = String(Date.now())
    const r = post(BIZ + '/api/v1/auth/email-code/request', { email: EMAIL })
    output.ik_step = r.status === 200 ? 'kod' : ''
    output.ik_ok = output.ik_step ? '' : 'istek-' + r.status
  } else if (output.ik_step === 'kod') {
    const c = code(output.ik_t0)
    if (c) {
      const r = post(BIZ + '/api/v1/auth/email-code/verify', { email: EMAIL, code: c, device_id: output.ik_dev })
      if (r.status === 200) { output.ik_ok = 'ok'; output.ik_refresh = r.body.refresh_token || '' }
      else if (r.status === 409 && challengeOf(r.body)) {
        output.ik_kod = '1'
        output.ik_ch = challengeOf(r.body)
        output.ik_t1 = String(Date.now())
        const s = post(BIZ + '/api/v1/auth/device-confirm/send', { challenge: output.ik_ch })
        output.ik_step = s.status === 200 ? 'onay' : ''
        output.ik_ok = s.status === 200 ? '' : 'onay-istek-' + s.status
      } else output.ik_ok = 'dogrulama-' + r.status
    }
  } else if (output.ik_step === 'onay') {
    const c = code(output.ik_t1)
    if (c) {
      const r = post(BIZ + '/api/v1/auth/device-confirm', { challenge: output.ik_ch, code: c, device_id: output.ik_dev })
      output.ik_ok = r.status === 200 ? 'ok' : 'onay-' + r.status
      output.ik_refresh = (r.body && r.body.refresh_token) || ''
    }
  }
} else if (MODE === 'isletme-yokla') {
  const r = post(BIZ + '/api/v1/auth/refresh', { refresh_token: output.ik_refresh })
  output.ik_ok = r.status === 401 ? 'kapandi' : r.status === 200 ? 'acik' : 'durum-' + r.status
  if (r.status === 200 && r.body.refresh_token) output.ik_refresh = r.body.refresh_token
}
