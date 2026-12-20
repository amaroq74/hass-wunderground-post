# Weather Underground Post for Home Assistant: Design

Status: approved 2026-12-19. Items marked **(call)** were decided by the author,
not requested by the owner.

## Intent

A Home Assistant custom integration that uploads the owner's weather station
data to Weather Underground (WU) as a personal weather station, built from Home
Assistant sensors. It replaces `post_wunderground` and its trigger
`log_wunderground` in the owner's pyscript
(`/amaroq/hass/config/pyscript/post_weather.py`).

Why: the same reason as the sibling integration APRS Beacon
(`~/projects/hass-aprs-send`): move the upload out of pyscript into something
configured in the UI, that handles bad sensor states, and that installs from
HACS.

## Goals

- Post to WU every 1 minute (configurable).
- Post additionally whenever the wind direction sensor changes (changed from
  wind gust by the owner on 2026-12-20), with a minimum gap
  between posts (default 5 s, configurable). A change inside the gap is held
  and posted when the gap ends, so the newest value is never lost.
- Every WU field comes from a sensor chosen in the UI.
- Station ID and station key entered in the UI and checked with one upload.
- Set up in the UI (config flow), no YAML. Installable through HACS as a custom
  repository at `github.com/amaroq74/hass-wunderground-post` **(call)**.

## Non-goals

- APRS (done by APRS Beacon).
- Reading data back from WU, or WU's newer PWS API keys / JSON API.
- WU fields the pyscript does not send today (solar, UV, indoor, soil, etc.).
- Retrying a failed post. The next post carries newer data anyway.

## Anti-goals

- Sending non-numeric values (`unavailable`, `unknown`) to WU, as the pyscript
  does today.
- Posting more often than the minimum gap, whatever triggers the posts.
- Logging or exposing the station key (in logs, entity attributes, or
  diagnostics).
- Committing the owner's station ID, key, or coordinates. Tests use made-up
  values.

## Today's code (for reference)

`post_wunderground` builds
`http://rtupdate.wunderground.com/weatherstation/updateweatherstation.php`
with `action=updateraw&ID=…&PASSWORD=…&realtime=1&rtfreq=5&dateutc=…&softwaretype=Home_Assistant`
and one parameter per sensor, sends it with blocking `urllib` in an executor,
and logs a warning if the reply is not `success`. It runs every minute and on
every change of `sensor.wind_direction`. Defects this design fixes: the trigger
sensor is wind direction, not gust; unavailable sensors are sent as text;
`rtfreq=5` does not match the real rate; plain HTTP with the key in the URL;
no throttle on trigger-driven posts.

The owner's sensors map to WU parameters as follows:

| WU parameter | Meaning | WU unit | Owner's sensor |
|---|---|---|---|
| `winddir` | wind direction | degrees | `sensor.wind_direction` (`Deg`) |
| `windspeedmph` | wind speed | mph | `sensor.wind_average` |
| `windgustmph` | wind gust | mph | `sensor.wind_gust` |
| `tempf` | outdoor temperature | °F | `sensor.outdoor_temperature` |
| `rainin` | rain over the last hour | in | `sensor.rain_rate` (`INPH`) |
| `dailyrainin` | rain since local midnight | in | `sensor.rain_day` |
| `humidity` | outdoor humidity | % | `sensor.outdoor_humidity` |
| `baromin` | barometric pressure | inHg | `sensor.family_pressure` |
| `dewptf` | outdoor dew point | °F | `sensor.outdoor_dewpoint` |

## Approaches considered

1. **A new integration modeled on APRS Beacon (chosen).** Config flow, one
   scheduler per entry, HA's shared aiohttp session, sensor reading and unit
   conversion as in APRS Beacon's `weather.py`.
2. **Fix the pyscript in place.** Smallest change, but keeps credentials in
   pyscript config, no UI, no tests, and does not match the direction taken
   with APRS.
3. **Add WU to APRS Beacon.** One install, shared sensor pickers, but mixes
   two unrelated services with different schedules into one integration and
   breaks APRS Beacon's single purpose. Ruled out.

## Design

### Packaging and tooling

Mirror `~/projects/hass-aprs-send`:

- `custom_components/wunderground_post/`. Domain `wunderground_post`, name
  `Weather Underground Post` **(call)**: `wunderground` was a core
  integration's domain and is avoided.
- `manifest.json`: `config_flow: true`, `integration_type: service`,
  `iot_class: cloud_push`, no `requirements`, `version: 0.1.0`, codeowners
  `@amaroq74`, documentation and issue tracker on the GitHub repo.
- `hacs.json`, `pyproject.toml`, `requirements_test.txt`, `.gitignore`, GPLv3
  `LICENSE`, `README.md`, `.github/workflows/ci.yml` and `release.yml`: copied
  from hass-aprs-send with names changed.
- Translations in `strings.json` / `translations/en.json`.

### Configuration

**Config flow** (unique ID = station ID, uppercase; a second entry for the same
station aborts with `already_configured`). Entry title
`Weather Underground <STATION ID>`.

Step 1, station:

- **Station ID**, required, letters and digits, stored uppercase.
- **Station key** (password field), required.
- Check with one upload carrying only the credentials, `action=updateraw` and
  `dateutc=now` **(call; builder to verify WU replies `success` to this)**.
  A reply containing `INVALIDPASSWORDID` → `invalid_auth`; network error,
  timeout or any other reply → `cannot_connect`.

Step 2, schedule and sensors:

- **Post interval**, duration, default 1 min, range 30 s – 60 min **(call)**.
- **Minimum gap**, seconds, default 5, range 3–60 **(call)**.
- **Trigger sensor**, optional entity picker. If left empty, the wind
  direction sensor is used (owner's decision, 2026-12-20, matching the
  pyscript); if neither is set, only the interval posts.
- **Sensors**, one optional entity picker per WU field in the table above.
  Any `sensor` entity is accepted, not filtered by device class.

**Options flow**: every field of step 2, plus the station key (so a rotated
key can be entered; checked the same way). Saving reloads the entry.

### Values

Each value is read from its sensor at post time and converted from the
sensor's unit to the WU unit with Home Assistant's converters, the same way as
APRS Beacon's `weather.py` (temperature and dew point by
`TemperatureConverter`, speeds by `SpeedConverter`, rain by
`DistanceConverter`, pressure by `PressureConverter`). The rain-last-hour
picker also accepts a rain-rate sensor: a value in a speed unit (`in/h`,
`mm/h`) is converted to inches per hour and taken as inches in the last hour,
as the pyscript does today. A unit the converter does not know (including
none, `Deg`, `INPH`) is taken to be the WU unit, with a warning logged once per
sensor per setup.

- A sensor that is unconfigured, `unknown`, `unavailable`, not a number, or
  not finite is left out of the post.
- If every configured field is unknown (or none is configured), the post is
  skipped and recorded as `no weather data`.
- Formatting **(call)**: `winddir` integer, clamped 0–360; `humidity` integer,
  clamped 0–100; speeds, temperatures and dew point 1 decimal; speeds and rain
  clamped at 0 from below; rain 2 decimals; `baromin` 2 decimals.

### Upload

- `GET https://rtupdate.wunderground.com/weatherstation/updateweatherstation.php`
  **(call: HTTPS; builder to verify it works against WU and fall back to HTTP
  only if it does not, noting it in the README)** with parameters `ID`,
  `PASSWORD`, `action=updateraw`, `dateutc` (UTC, `YYYY-MM-DD HH:MM:SS`),
  `softwaretype=HomeAssistant-wunderground_post-<version>`, `realtime=1`,
  `rtfreq=<minimum gap in seconds>`, then the fields. Parameters URL-encoded
  by aiohttp.
- Uses HA's shared aiohttp session, timeout 15 s **(call)**.
- Reply body stripped; `success` → ok. Anything else → error with the body
  (truncated to 100 chars) as the error text. HTTP errors and timeouts →
  error.
- The station key never appears in logs, errors, or entity attributes. Error
  text from aiohttp that may include the URL is replaced by the exception type
  and a short message without the query string.

### Scheduling

One poster per entry. Every post request goes through one path:

- Sources: the interval timer (`async_track_time_interval`), a state change of
  the trigger sensor, requested 1 s after the change so values published in the
  same burst are read too (added 2026-12-20; changes within the second become
  one request) (new state differs from old; attribute-only changes and
  changes to `unknown`/`unavailable` are ignored), and the "Post now" button.
- If no post is running and the last post started at least the minimum gap
  ago, post now. Otherwise mark a post pending and schedule it for when the
  gap ends (or when the running post finishes, whichever is later). Several
  requests inside one gap become one post, which reads the sensors at post
  time.
- Nothing is posted at setup; the first post is the first interval tick or
  the first trigger change.
- Unloading the entry cancels the timer, the listener, and any pending post.
- Failures are logged as warnings (once per change from ok to failing, then at
  debug level until it recovers **(call)**) and recorded on the last-post
  sensor.

### Entities

One device per entry: `Weather Underground <STATION ID>`, entry type service.
`has_entity_name = True`; unique IDs `<entry_id>_<key>`.

- **Switch `Uploads`**: on by default, restores its last state. While off,
  timer and trigger posts are not sent **(call)**.
- **Sensor `Last post`**: timestamp of the last attempt. Attributes: `result`
  (`ok` or the error text), `trigger` (`interval`, `sensor`, or `button`),
  `fields` (the field parameters sent, without ID or key). Attributes excluded
  from the recorder.
- **Button `Post now`**: requests a post through the same path, subject to the
  minimum gap. Posts even when the switch is off **(call: it is an explicit
  request)**.

### Tests

pytest with `pytest-homeassistant-custom-component`, network replaced by
`aioclient_mock`. Cover at least:

- Values: each field's conversion (°C, km/h, m/s, mm, mm/h, hPa, inHg),
  unknown-unit fallback, formatting, clamping, unavailable/non-numeric
  omitted, all-unknown skip.
- Upload: exact query parameters; `success`; error reply; `INVALIDPASSWORDID`;
  HTTP error; timeout; key absent from logs and errors.
- Scheduling: interval post; trigger post; requests inside the gap coalesce
  into one post at the gap's end; attribute-only change ignored; nothing at
  setup; switch off stops timer and trigger posts; button posts; unload
  cancels pending.
- Config flow: success, `invalid_auth`, `cannot_connect`,
  `already_configured`; options flow reload and key change.
- Entities: switch restore, last-post sensor, button.

### Owner's switchover (hass repo, not this repo)

With the owner's go-ahead, after install:

1. Install through HACS, add the entry with the current station ID and key and
   the sensors in the table above.
2. In `post_weather.py`, remove `post_wunderground`, `log_wunderground`,
   `WunderKey`, and `current_data` if nothing else uses it, so nothing posts
   twice.
3. Remove `wunder_id` and `wunder_pass` from the pyscript `global` config and
   secrets if nothing else uses them.
4. Check on the WU station page that data arrives.

The README describes these steps in general terms (no owner IDs or keys).

### Live verification

After the mocked tests pass, one gated task checks the upload and the
credential check against the real WU endpoint, using the owner's station (WU
has no test station). The builder asks the owner before the live send and
waits for confirmation, and must not print or commit the key.

### Delivery

Local commits in this repo. Pushing to GitHub and tagging `v0.1.0` are left to
the owner, or done only after asking.

## Left to the builder

File and class layout, wording of config steps, logs and README, and anything
else not specified above, following hass-aprs-send's conventions where in
doubt.
