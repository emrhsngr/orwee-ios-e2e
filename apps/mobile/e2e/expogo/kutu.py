"""One throwaway inbox for run.sh: prints "address password provider" (1176/geciciposta.py: mail.tm, then mail.gw,
then guerrilla), or nothing (exit 1) when every provider refuses. Never a personal address."""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / '1176'))
from geciciposta import Kutu, adaylar  # noqa: E402

ORDER = {'mailtm': 0, 'mailgw': 1, 'guerrilla': 2}
for attempt in range(4):
    for prov, dom in sorted(adaylar(), key=lambda x: ORDER.get(x[0], 9)):
        try:
            k = Kutu.ac(prov, dom)
            print(k.address, k.password, k.provider)
            sys.exit(0)
        except Exception as e:  # noqa: BLE001
            print(f'inbox {prov}: {type(e).__name__}', file=sys.stderr)
    time.sleep(15 * (attempt + 1))
sys.exit(1)
