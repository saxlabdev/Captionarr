# 0022 · Posters from the operator's own services

Asked for by the owner · 29 December 2026 · Not reviewed yet

**Decision.** Posters and backdrops come from the operator's own Jellyfin, Sonarr and Radarr, in this order. The web process fetches them; a browser never talks to these services and never gets a key.

**Rules.**

- **Permission.** Each service is a share of its own on the page Access, off until allowed. It is looked up before every connection, which is a line in the record, and before every picture. Taking it back hides the pictures at once and forgets them.
- **Only reading.** Captionarr sends its key and asks for lists and pictures. It says nothing about the library.
- **Keys** are files named by a setting, as for speech and the repair. They go into a header and into no address or message. Plain `http` is refused outside the home network, link-local addresses always, and a redirect is not followed.
- **No guessing.** A picture needs the same public number, or the same title and year as the only one. A show without a year needs the number. TMDB and TVDB number films and series apart, so there the kind has to be the same too.
- **Pictures** are JPEG, PNG or WebP by their first bytes, with a largest size and a longest time. One that does not come is left out and holds up no other. An SVG is refused, because it can hold a script.
- **Memory only.** Nothing is stored, so there is no migration, no backup and nothing to clean up.

**Not chosen.** TMDB directly: another service, another key, and it would learn what is in the library. Image files beside the videos: the web process has no media, by [decision 0014](0014-administrator-access.md). Links from the browser to the services: the key would be in the page.

**Going back.** Remove `captionarr/artwork.py` and its two addresses. The pages show a tile where a poster is missing.
