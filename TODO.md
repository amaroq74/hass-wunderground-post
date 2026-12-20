# TODO

Deferred work, not scheduled. Noted 2026-12-20.

## More Weather Underground fields

Fields the WU upload protocol accepts that this integration does not send yet.
Each would be one more optional sensor picker (a new entry in `FIELDS`, a
format rule in `wu.py`, a unit conversion in `weather.py`, strings and tests).

- [ ] `monthlyrainin`: rain since the start of the month (inches).
- [ ] `yearlyrainin`: rain since the start of the year (inches). Before using
      it, check the source sensor resets each year: the owner's yearly rain
      meter read 105 inches when last checked, which looks wrong.
- [ ] `weeklyrainin`: rain since the start of the week (inches). Needs a weekly
      utility meter on the rain total sensor first.
- [ ] `AqPM2.5` and `AqPM10`: particulate matter (µg/m³), from the outdoor air
      quality sensor. Check whether WU shows them on the station page.
- [ ] `indoortempf` and `indoorhumidity`: indoor temperature (°F) and humidity
      (%). Optional; check whether WU shows indoor readings publicly first.

Not to send: `UV`, `visibility`, `weather` and `clouds` are available only from
OpenWeatherMap, not measured by the station, and WU expects station readings.
`windchillf` is calculated by WU itself.

## Rain over the last hour

- [ ] `rainin` means rain over the past hour (an amount). Today a rain-rate
      sensor is sent as an approximation, as the old pyscript did. A statistics
      sensor on the rain total (change over the last hour) would give the real
      amount.

## From the v0.1.0 review

- [ ] Saving options reloads the entry and resets the minimum gap, so one post
      can follow the previous one immediately.
- [ ] A post already waiting out the gap still goes out up to one gap after
      Uploads is switched off.
- [ ] The options form pre-fills the station key (masked) in the form data sent
      to the browser. Make it optional and keep the stored key when left empty.
- [ ] Add a comment in `Poster._schedule`: `_task` may hold a finished task
      under eager tasks, so the `.done()` check must stay.
- [ ] Stale-sensor check: a sensor that stops updating without going
      `unavailable` keeps sending its last value.

## Sources

- openHAB WU receiver (parameter list):
  https://www.openhab.org/addons/bindings/wundergroundupdatereceiver/
- pywws WU uploader:
  https://pywws.readthedocs.io/en/21.4.0/_modules/pywws/service/underground.html
