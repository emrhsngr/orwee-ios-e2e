// QA 1176 Y-G153 (lead 1213): a notification of kind KIND on the booted simulator (ag_anahtari.py /push)
http.get("http://127.0.0.1:8799/push?kind=" + (typeof KIND !== "undefined" ? KIND : "weighIn"))
