# Weather Underground Post for Home Assistant

Uploads your weather station's data to a Weather Underground personal weather
station, built from Home Assistant sensors. It posts on a fixed interval (every
minute by default), and also whenever a trigger sensor, normally wind
direction, changes, so wind shifts show up on Weather Underground as they
happen. A minimum gap
keeps the trigger from flooding Weather Underground.

This is an unofficial, community-made integration. It is not affiliated with or
endorsed by Weather Underground.

See the [project page](https://amaroq.com/ryan/wunderground/) for a write-up of how it works.

## Installation

1. Open **Settings → Marketplace** (Home Assistant 2026.11 or newer) or
   [HACS](https://hacs.xyz/) (older versions), search for **Weather Underground Post**,
   download it and restart Home Assistant.
2. If it doesn't show up, open the menu there, choose **Custom repositories**,
   add `https://github.com/amaroq74/hass-wunderground-post` with category
   **Integration**, and search again.
3. Go to **Settings → Devices & services → Add integration → Weather Underground Post**.

## Setup

**Station**

- **Station ID** and **Station key**, from your device's page under **My
  Devices** on Weather Underground. The ID is stored in uppercase; each station
  can be added once. Setup sends one upload with no weather values to check
  them.

**Timing and weather sensors**

- **Post interval.** Default 1 minute, 30 seconds to 60 minutes.
- **Minimum gap between posts.** Default 5 seconds, 3 to 60. No two posts go
  out closer together than this, whatever triggers them. Requests that arrive
  inside the gap are combined into one post when the gap ends, which reads the
  sensors at that moment, so the newest values are sent.
- **Trigger sensor.** Optional. A post is requested whenever its state changes
  (attribute-only changes, `unknown` and `unavailable` are ignored). Left
  empty, the wind direction sensor is used. With neither, only the interval posts.
  After a change, the post waits 1 second, so values that arrive together with
  the trigger (such as the rest of the same radio packet) are included. Changes
  within that second become one post.
- **Weather sensors**, one optional picker per field (below).

The key, timing and sensors can be changed later through **Configure** on the
entry. A changed key is checked again. Saving reloads the entry.

If Weather Underground rejects the key, uploads stop and Home Assistant asks for
a new one. Uploads start again once the new key is accepted.

## Fields and units

| Sensor | Sent as | Unit sent |
|---|---|---|
| Wind direction | `winddir` | degrees, whole, 0–360 |
| Wind speed (sustained) | `windspeedmph` | mph, 1 decimal |
| Wind gust | `windgustmph` | mph, 1 decimal |
| Outdoor temperature | `tempf` | °F, 1 decimal |
| Rain over the last hour | `rainin` | inches, 2 decimals |
| Rain since midnight | `dailyrainin` | inches, 2 decimals |
| Outdoor humidity | `humidity` | %, whole, 0–100 |
| Barometric pressure | `baromin` | inHg, 2 decimals |
| Dew point | `dewptf` | °F, 1 decimal |

Values are converted from the sensor's unit with Home Assistant's unit
converters, so °C, km/h, m/s, mm, hPa and so on all work. The rain-last-hour
picker also accepts a rain-rate sensor (`in/h`, `mm/h`): its rate is sent as
the rain over the last hour.

If a sensor's unit is missing or not one Home Assistant knows (for example
`Deg` or `INPH`), the value is assumed to already be in the unit sent, and a
warning is logged once.

A sensor that is `unknown`, `unavailable` or not a number is left out of the
post. If no sensor has a value, nothing is sent and the last-post sensor shows
`no weather data`.

## Entities

One device per station, `Weather Underground <STATION ID>`:

- **Uploads** (switch). On by default and kept across restarts. While off, the
  interval and the trigger sensor post nothing.
- **Last post** (sensor). Time of the last attempt, with attributes `result`
  (`ok` or the error), `trigger` (`interval`, `sensor` or `button`) and
  `fields` (the weather values sent). The station key is never shown or
  logged.
- **Post now** (button). Requests a post right away, subject to the minimum
  gap, even when Uploads is off. Shows an error if the key was rejected.

A failed post is logged as a warning once; repeats are logged at debug level
until posts work again. Failed posts are not retried: the next one carries
newer data.

## Replacing a pyscript uploader

If you post to Weather Underground from a pyscript or automation today:

1. Add this integration with the same station ID and key, and pick the same
   sensors.
2. Remove the old upload function and its triggers, so data is not sent twice.
3. Remove the station ID and key from the old configuration or secrets if
   nothing else uses them.
4. Check your station's page on Weather Underground to confirm that data is
   arriving.

## Compared with other software

- **The station's own console.** Many consoles upload to Weather Underground
  themselves, but only their own sensors. This integration sends whatever Home
  Assistant has, so readings from different devices can be combined, and a
  station with no console of its own can still upload.
- **Station software such as [WeeWX](https://weewx.com/) or Cumulus MX.** These
  read the station hardware directly, keep an archive and upload to many
  services. WeeWX posts once per archive record by default, or with rapidfire
  on every loop packet,
  [as often as every 2.5 seconds](https://weewx.com/docs/5.2/reference/weewx-options/stdrestful/).
  This integration sits between the two: it posts on an interval and when the
  wind direction changes, with a minimum gap. It needs nothing besides Home
  Assistant, but keeps no archive of its own.
- **The [WUnderground data uploader](https://community.home-assistant.io/t/wunderground-data-uploader/330332)
  blueprint.** An automation that builds the upload URL and runs `curl` through
  a `shell_command`, with the station key in `secrets.yaml`. This integration
  is set up in the UI with sensor pickers, makes the request itself, never
  logs the key, waits for the rest of a radio packet after a trigger, and has
  entities for the last result, turning uploads off and posting now.
- **[Weather data uploader](https://github.com/lancer73/ha-weather-uploader).**
  A Home Assistant integration that uploads to many networks, Weather
  Underground and CWOP among them. If you want one integration for many
  networks, use it. This one does only Weather Underground and is built around
  timing: posting as the wind changes, combining posts inside the minimum gap,
  and sending one matching set of values per radio packet.

## License

GPLv3. See [LICENSE](LICENSE).
