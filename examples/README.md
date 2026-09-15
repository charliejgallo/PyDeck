# Examples

Four small scripts, standard library only, to try PyDeck without bringing your
own. Drag them onto the window (or use **Add script**) and press play.

| Script | What it shows |
|---|---|
| `api_server.py` | A JSON API. PyDeck finds the port it listens on and shows a `web :8000 ↗` badge that opens it. |
| `static_site.py` | Another server, on port 8080, so there is more than one badge. |
| `worker.py` | A job that never ends and prints as it goes — the kind you lose in a terminal tab. |
| `convert.py` | A CSV ↔ JSON converter that needs arguments. Start it bare: it fails, PyDeck notices and offers a form built from its `--help`. |

`people.csv` is there so `convert.py` has something to convert.
