# VCT Calendar

📅 **Subscribe to VCT matches in your calendar app.**

ICS calendar for the Valorant Champions Tour, generated from [vlr.gg](https://www.vlr.gg). It covers every stage the VCT index lists for the current season (Kickoff, Masters, Champions, Cups, qualifiers) and keeps rolling forward as vlr.gg adds new seasons.

## 🔗 Subscribe (Recommended)

Add this URL to your calendar app for automatic updates:

```
https://raw.githubusercontent.com/fadilhim/vct-calendar/main/vct-2026.ics
```

| App                 | How to Subscribe                    |
|---------------------|-------------------------------------|
| **Google Calendar** | Settings → Add calendar → From URL  |
| **Apple Calendar**  | File → New Calendar Subscription    |
| **Outlook**         | Add calendar → Subscribe from web   |

The filename is historical. The calendar itself is not tied to a year.

## 📋 Regions Included

- 🌎 Americas
- 🌍 EMEA
- 🌏 Pacific
- 🇨🇳 China

## 📅 Event Format

```
VCT 2027: America Kickoff - North America Qualifier Playoffs - Cloud9 vs QoR (Upper Quarterfinal)
```

## 🛠️ For Contributors

### Setup

```bash
pip install -r requirements.txt
```

### Update (Refresh Data)

Refresh the calendar from vlr.gg:

```bash
python3 update_calendar.py
```

This updates team names (TBD → actual teams), kickoff times (reschedules), and match status. Events are matched by match id, so a rescheduled match moves instead of duplicating, and nothing is ever removed from the calendar.

### Daily Updates

`scripts/daily-update.sh` pulls the latest code, regenerates the calendar, and pushes `vct-2026.ics` when it changed. It runs on cloudra from cron:

```cron
0 6 * * * /home/barnacleman/vct-calendar/scripts/daily-update.sh
```

Logs go to `logs/daily.log`. The job refuses to run twice at once and writes nothing when vlr.gg has no changes.

### One-time server setup

```bash
ssh cloudra
git clone https://github.com/fadilhim/vct-calendar.git
cd vct-calendar
curl -sS https://bootstrap.pypa.io/get-pip.py | python3 - --user
python3 -m pip install --user -r requirements.txt
chmod +x scripts/daily-update.sh
crontab -e   # add the line above
```

The script uses `.venv/bin/python` when a virtualenv exists and falls back to the system `python3`.

### Audit (Check Parity With vlr.gg)

Verify that every scheduled match on vlr.gg is in the calendar with the same kickoff time:

```bash
python3 scripts/audit.py
```

It prints missing events, missing matches, time mismatches, and event titles that still contain a timestamp, then exits non-zero if anything differs. Add `--archive-pages N` to also check the newest N pages of the VCT archive, which catches events that dropped off the index while the update job was not running.

### Backfill

Merge specific events that the index no longer lists, for example after downtime:

```bash
python3 scripts/backfill.py 2766 3166
python3 scripts/backfill.py https://www.vlr.gg/event/2766/valorant-champions-2026
```

### Tests

```bash
pip install -r requirements-dev.txt
python3 -m pytest tests
```

## ⚙️ How It Works

1. `update_calendar.py` reads `/vct/?region=all&stage=all`, which lists every stage of the current season. No stage ids or season years are configured.
2. Each event overview is scanned for match cards and links to other bracket stages. The overview already shows the active stage, so only the remaining linked stages are fetched, rather than guessing tab URLs. Requests share an HTTP connection pool and retain a one-second delay between fetches. Every card carries the kickoff time as a UTC epoch in `data-utc-ts` and the teams in its `title` attribute, so extraction does not depend on rendered text, timezones, or bracket widget markup.
3. Matches are upserted into the ICS by match id. Existing events are updated in place and never deleted.

Amateur open qualifiers and non-VCT events are kept out of the calendar. The list lives in `EXCLUDED_EVENT_NAME_FRAGMENTS` in `src/config.py`; the updater also prunes anything an earlier run already wrote for an excluded event.

## ⚠️ Disclaimer

This project is **not affiliated with or endorsed by Riot Games or vlr.gg**.

- VALORANT and VCT are trademarks of Riot Games, Inc.
- Match data is sourced from [vlr.gg](https://www.vlr.gg)
- This is an unofficial community project

## 📄 License

MIT License - see [LICENSE](LICENSE)
