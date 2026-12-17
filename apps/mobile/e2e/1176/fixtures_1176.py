"""
QA 1176 — the business upload files the earlier rounds never picked, made at run time (no binaries in git):
  recete.pdf     a real one-page PDF recipe (text layer), one product with grams
  bozuk.pdf      random bytes named .pdf (a broken file)
  buyuk.pdf      a valid PDF padded past the 15 MB server limit (lib/biz/errors.ts too_large)
  eski.doc       legacy Word name (not in the picker's MIME list, lib/biz/photos.ts: it must not be pickable)
The existing fixtures (e2e/1155-isletme/fixtures: docx, txt, xlsx, menu.jpg, okunamayan-satir.txt) are reused as they are.

  python apps/mobile/e2e/1176/fixtures_1176.py <out-dir>
"""
import os
import sys
from pathlib import Path

RECIPE = ['Mercimek corbasi', 'Kirmizi mercimek 200 g', 'Sogan 100 g', 'Havuc 80 g', 'Tereyagi 30 g', 'Su 1200 g', 'Tuz 8 g']


def pdf(lines: list[str], pad: int = 0) -> bytes:
    """a one-page PDF with the lines as real text (Helvetica, ASCII), xref offsets computed; pad = bytes of a comment
    stream added at the end of the page content (keeps the file valid, makes it big)"""
    text = 'BT /F1 14 Tf 60 760 Td 18 TL ' + ' '.join(f'({x}) Tj T*' for x in lines) + ' ET'
    content = text.encode('ascii') + (b'\n%' + b'0' * pad if pad else b'')
    objs = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out = bytearray(b'%PDF-1.4\n')
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f'{i} 0 obj\n'.encode() + o + b'\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n'.encode()
    for o in offs:
        out += f'{o:010d} 00000 n \n'.encode()
    out += f'trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(out)


def main(dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    (dst / 'recete.pdf').write_bytes(pdf(RECIPE))
    (dst / 'bozuk.pdf').write_bytes(os.urandom(40_000))
    (dst / 'buyuk.pdf').write_bytes(pdf(RECIPE, pad=16 * 1024 * 1024))
    (dst / 'eski.doc').write_bytes(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + os.urandom(20_000))
    for f in sorted(dst.iterdir()):
        print(f'{f.name}: {f.stat().st_size} bytes')


if __name__ == '__main__':
    main(Path(sys.argv[1] if len(sys.argv) > 1 else '.tmp/fixtures-1176'))
