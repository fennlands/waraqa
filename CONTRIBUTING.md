# Helping out

**Found a problem?** Open an issue and paste the report from **Settings**, under **Report a problem**. That's the most
useful thing you can do.

**Have an idea?** Open an issue before writing code. This is a small, personal project, and I say no to
things I wouldn't use or couldn't look after.

**Sending code?** Please run `sh tests/run.sh` first. If I take your change, I'll credit you in the release
notes. By sending code, you agree to it being released under Waraqa's
licence, the GNU AGPL, version 3 or later.

**Speak another language?** The words Waraqa prints are in `waraqa/languages.py`. Open an issue if you'd
like yours added. A native speaker's help makes it quick, most easily for languages in the Latin alphabet.

## Finding your way around

| To change | Look in |
|---|---|
| Which stories are picked | `waraqa/plan.py`, `waraqa/events.py` |
| Fetching feeds and article text | `waraqa/feeds.py`, `waraqa/extract.py`, `waraqa/links.py` |
| Page layout | `waraqa/render.py` |
| The cover | `waraqa/cover.py` |
| Schedules, and gathering news between issues | `waraqa/schedule.py`, `waraqa/collect.py` |
| The pages | `waraqa/pages.py`, `waraqa/server.py`, and an `.html` and `.js` file for each, drawn by `waraqa/app.js` |
| Suggested sources | `waraqa/suggestions.py` |
| Every setting, explained | `config.example.toml` |

Without Docker you need Python 3.12 or later: `pip install -r requirements.txt`, then
`python -m waraqa serve`. To build the package yourself, see the top of `Dockerfile`. The tests work
offline, with sample feeds. To try the pages with made-up news, run `python tests/demo.py /tmp/demo 8500`.
