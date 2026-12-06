# HUNGER Companion — private expedition rooms

Optional service, not part of the game and does not access game files. Python 3.10+ (standard library only).

Local test:

```sh
python3 server.py
```

Open the wiki at `http://localhost:8000` (serve the project with `python3 -m http.server 8000`) and use `http://127.0.0.1:8765` in Squad expedition.

For friends on other networks: deploy `server.py` on your own server, bind to localhost, put an HTTPS reverse proxy in front of it, and set `ALLOWED_ORIGINS` to the exact origin of the website. Example for the existing GitHub Pages site: `https://matorchik1.github.io`. Then use your HTTPS URL inside the wiki. GitHub Pages does not run Python. No service is pre-deployed. Do not expose the unencrypted HTTP port to the internet. A reverse proxy should enforce request/connection limits; use a single backend process. The in-memory implementation is suitable for a small private group, not a large public service. Room codes are secrets; share them only with your friends. No personal tokens or game saves are transmitted. Each participant gets a separate secret membership token. The service stores only display name, hero, explicit shared quest IDs, manual marks, route and timer, in memory. Rooms expire after inactivity, memberships after 10 minutes without requests. Reloading the page requires joining again (old membership expires). Server restart clears rooms. Timer sync uses device clock; no actual game-state verification. Keep server origin list narrow; static HTML opened via file:// is not supported for room API by default.
