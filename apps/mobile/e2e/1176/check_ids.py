"""
QA 1176 — every testID the 1176 flows use must exist in the app code (lider: ios-testci found ids the code does not have).
Reads the ids from apps/mobile/src (testID / approveTestID / `testID: '…'`, string and template literals: `biz-output-${id}`
becomes the pattern biz-output-.+) and checks every `id:` of e2e/1176/**/*.yaml plus the ids the web scripts click.
A flow id may be a Maestro regex ("a|b", "entry-(?!sheet).+", "biz-output-[0-9]+"): its top-level alternatives are
checked one by one; a regex alternative passes when a code id (or a sample of a template id) matches it.
Not checked: ids that come from env (${…}) and the deliberate never-there-* waits, Android system dialog ids (android:id/…).

  python apps/mobile/e2e/1176/check_ids.py        → exit 1 and the list when an id is not in the code
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / 'src'

LIT = re.compile(r"""'([^'\n]+)'|"([^"\n]+)"|`([^`\n]+)`""")
SITE = re.compile(r"""(?:[A-Za-z]*TestID|testID)\s*(?:=|:)\s*(\{[^\n]*|'[^'\n]*'|"[^"\n]*")""")
META = set('[](){}*+?|\\^$.')
# ids a component composes from its parent's id and a value of its own (`${testID}-${d}`), written out with their source
KNOWN = {
    'components/account/AccountButtons.tsx': {f'account-legal-{d}' for d in ('privacy', 'kvkk', 'terms')}
    | {f'legal-accept-info-{d}' for d in ('privacy', 'kvkk')},  # LegalLine testID='account-legal', docs privacy|kvkk|terms
}


def code_ids() -> tuple[set[str], list[re.Pattern], list[str]]:
    """static ids, template patterns, template samples. A template that STARTS with a placeholder (`${testID}-waiver`,
    a component composing its parent's id) becomes the pattern (?:<a static id>)-waiver: the front part must itself be a
    real id, else `${a}-${b}` would let any word-dash-word through."""
    static, templates, samples, lead = set(), [], [], []
    for f in SRC.rglob('*.ts*'):
        if '__tests__' in f.parts or f.name.endswith('.test.tsx') or f.name.endswith('.test.ts'):
            continue
        for m in SITE.finditer(f.read_text(encoding='utf-8', errors='replace')):
            for a, b, c in LIT.findall(m.group(1)):
                s = a or b or c
                if not s or ' ' in re.sub(r'\$\{[^}]*\}', '', s):
                    continue
                # `${dir > 0 ? 'inc' : 'dec'}`: a placeholder that picks between quoted words → each word
                pick = re.search(r"\$\{([^}]*'[^}]*)\}", s)
                if pick:
                    for w in re.findall(r"'([^']*)'", pick.group(1)):
                        v = s[:pick.start()] + w + s[pick.end():]
                        if '${' not in v:
                            static.add(v)
                        elif v.startswith('${'):
                            lead.append(re.split(r'(\0)', re.sub(r'\$\{[^}]*\}', '\0', v)))
                        else:
                            templates.append(re.compile(''.join(re.escape(p) if p != '\0' else '.+' for p in re.split(r'(\0)', re.sub(r'\$\{[^}]*\}', '\0', v)))))
                    continue
                if '${' in s:
                    parts = re.split(r'(\0)', re.sub(r'\$\{[^}]*\}', '\0', s))
                    if s.startswith('${'):
                        lead.append(parts)
                        continue
                    rx = ''.join(re.escape(p) if p != '\0' else '.+' for p in parts)
                    templates.append(re.compile(rx))
                    samples.append(re.sub(r'\$\{[^}]*\}', '1', s))
                else:
                    static.add(s)
    front = '(?:' + '|'.join(re.escape(x) for x in sorted(static, key=len, reverse=True)) + ')'
    for parts in lead:
        rest = parts[2:]
        # `${testID}-${d}`: nothing literal after the parent's id but a dash → would pass any "<id>-<word>"; such ids are
        # listed in KNOWN with the file that makes them, everything else is checked strictly
        if not any(re.search(r'[A-Za-z0-9]', p) for p in rest if p != '\0'):
            continue
        rx = front + ''.join(re.escape(p) if p != '\0' else '.+' for p in rest)
        templates.append(re.compile(rx))
    for f, ids in KNOWN.items():
        assert (SRC / f).exists(), f
        static.update(ids)
    return static, templates, samples


def alternatives(p: str) -> list[str]:
    """top-level | split (not inside parentheses or brackets)"""
    out, depth, cur = [], 0, ''
    for ch in p:
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        if ch == '|' and depth == 0:
            out.append(cur)
            cur = ''
        else:
            cur += ch
    return out + [cur]


def expand(alt: str) -> list[str] | None:
    """prefix(a|b|c)suffix of plain words → the literal ids; None when it is a real regex"""
    m = re.fullmatch(r'([\w-]*)\(([\w|-]+)\)([\w-]*)', alt)
    if m:
        return [m.group(1) + x + m.group(3) for x in m.group(2).split('|')]
    return [alt] if not (set(alt) & META) else None


def flow_ids() -> list[tuple[str, str]]:
    out = []
    for f in sorted(HERE.rglob('*.yaml')):
        for n, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
            m = re.match(r'\s*(?:-\s*)?id:\s*(.+?)\s*$', line)
            if m:
                out.append((f'{f.relative_to(HERE)}:{n}', m.group(1).strip('"\'')))
    for f in sorted(HERE.rglob('*.py')):
        for n, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
            for m in re.finditer(r"""\b(?:tid|var|tikla|etkin)\(\s*'([^']+)'""", line):
                out.append((f'{f.relative_to(HERE)}:{n}', m.group(1)))
    return out


def main() -> int:
    static, templates, samples = code_ids()
    pool = sorted(static) + samples
    bad = []
    for where, fid in flow_ids():
        if '${' in fid or fid.startswith(('never-there', 'android:id/')):
            continue
        for alt in alternatives(fid):
            lits = expand(alt)
            if lits is None:
                rx = re.compile(alt)
                ok = any(rx.fullmatch(x) for x in pool)
            else:
                ok = all(x in static or any(t.fullmatch(x) for t in templates) for x in lits)
            if not ok:
                bad.append(f'{where}  {alt}')
    print(f'kod: {len(static)} sabit id, {len(templates)} kalıp; akış id kullanımı: {len(flow_ids())}')
    for b in bad:
        print('YOK', b)
    print('bulunamayan:', len(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
