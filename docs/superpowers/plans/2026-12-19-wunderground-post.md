# Weather Underground Post Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A HACS-installable Home Assistant integration that uploads weather sensor data to a Weather Underground personal weather station every minute and whenever the wind gust sensor changes, never more often than a minimum gap.

**Architecture:** `wu.py` (no Home Assistant imports) formats values into WU query parameters and performs one upload over a passed-in aiohttp session. `weather.py` reads and unit-converts the configured sensors into WU units. `poster.py` holds one `Poster` per config entry: interval timer, trigger-sensor listener, the minimum-gap throttle that coalesces requests, the uploads switch state and the last result. Three entities (uploads switch, last-post sensor, post-now button) sit on top. A two-step config flow and an options flow (`OptionsFlowWithReload`) store the station ID in `entry.data` and everything else in `entry.options`.

**Tech Stack:** Python 3.14, Home Assistant 2026.10.4+, aiohttp (HA's shared session), pytest + `pytest-homeassistant-custom-component==0.13.375` (`aioclient_mock`, `freezer`), ruff.

**Spec:** `docs/superpowers/specs/2026-12-19-wunderground-post-design.md`

## Global Constraints

- Repo root: `/amaroq/home/ryan/projects/hass-wunderground-post` (branch `main`). Paths are relative to it. Run commands from the root with `source .venv/bin/activate`.
- Domain `wunderground_post`; name `Weather Underground Post`; code in `custom_components/wunderground_post/`.
- Manifest: `config_flow: true`, `integration_type: service`, `iot_class: cloud_push`, no `requirements`, `version: 0.1.0`, codeowners `@amaroq74`, documentation `https://github.com/amaroq74/hass-wunderground-post`, issue tracker `https://github.com/amaroq74/hass-wunderground-post/issues`.
- `hacs.json`: `{"name": "Weather Underground Post", "homeassistant": "2026.10.4", "render_readme": true}`.
- Mirror `~/projects/hass-aprs-send` for tooling, test helpers, `entry.runtime_data`, `has_entity_name`, `OptionsFlowWithReload`, entity base class, translations. Copy from it when in doubt; GPLv3 `LICENSE` copied from it.
- `wu.py` must not import `homeassistant`.
- Tests never touch the real network: HTTP goes through `aioclient_mock`.
- Tests use made-up station `KTEST123` and key `secretkey`. Never commit the owner's station ID or key. The key must never appear in logs, error text, or entity attributes.
- No post at setup. No two posts start less than the minimum gap apart, whatever triggers them.
- Delivery ends at local commits. Do not push or tag.
- Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A gust sensor that updates every second**: must give one post per gap, not a queue of posts, and the post must carry the newest value. Tested in Task 4 (`test_burst_coalesces_to_one_post`).
2. **An HTTP error whose exception text includes the full URL** (aiohttp `ClientResponseError`, `InvalidURL`): must not leak `PASSWORD=` into the error, log or sensor. Tested in Task 2 (`test_errors_never_contain_key`).
3. **A sensor reporting `nan`, `inf`, or `"unavailable"`**: must be left out, not sent and not crash. Tested in Task 3 (`test_non_numeric_and_non_finite_omitted`).
4. **Clearing a sensor picker in the options flow**: must remove the field, not keep the old entity. Tested in Task 6 (`test_options_clear_sensor`).
5. **Re-adding the same station typed differently** (` ktest123 `): must abort `already_configured`. Tested in Task 6 (`test_duplicate_station_any_case`).

---

### Task 1: Tooling and the WU value module

**Files:**
- Create: `pyproject.toml`, `requirements_test.txt`, `.gitignore`, `LICENSE`, `hacs.json`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`
- Create: `custom_components/wunderground_post/__init__.py` (docstring only), `manifest.json`, `const.py`, `wu.py`
- Create: `tests/__init__.py`, `tests/conftest.py`, `tests/test_wu.py`

**Interfaces:**
- Produces (`const.py`):
  - `DOMAIN = "wunderground_post"`, `VERSION = "0.1.0"`.
  - `CONF_STATION_ID = "station_id"`, `CONF_STATION_KEY = "station_key"`, `CONF_INTERVAL = "interval"` (seconds), `CONF_MIN_GAP = "min_gap"` (seconds), `CONF_TRIGGER = "trigger_sensor"`.
  - `FIELDS: dict[str, str]` field → WU parameter, in this order: `wind_direction: winddir`, `wind_speed: windspeedmph`, `wind_gust: windgustmph`, `temperature: tempf`, `rain_hour: rainin`, `rain_day: dailyrainin`, `humidity: humidity`, `pressure: baromin`, `dew_point: dewptf`. Sensor option key: `f"sensor_{field}"`.
  - `DEFAULT_INTERVAL = 60`, `MIN_INTERVAL = 30`, `MAX_INTERVAL = 3600`, `DEFAULT_MIN_GAP = 5`, `MIN_MIN_GAP = 3`, `MAX_MIN_GAP = 60`, `UPLOAD_TIMEOUT = 15`.
- Produces (`wu.py`):
  - `URL = "https://rtupdate.wunderground.com/weatherstation/updateweatherstation.php"`.
  - `def normalize_station_id(value: str) -> str`: strip, uppercase, must match `^[A-Z0-9]{1,32}$`, else `ValueError`.
  - `def format_fields(values: Mapping[str, float]) -> dict[str, str]`: keys are field names from `FIELDS`, values in WU units; returns WU parameter → string, in `FIELDS` order, skipping fields absent from `values`. Rules: `wind_direction` round to int, clamp 0–360; `humidity` round to int, clamp 0–100; `wind_speed`, `wind_gust` 1 decimal, clamp ≥ 0; `temperature`, `dew_point` 1 decimal; `rain_hour`, `rain_day` 2 decimals, clamp ≥ 0; `pressure` 2 decimals. Normalize `-0.0` to `0.0` in output.
  - `def build_params(station_id: str, key: str, fields: Mapping[str, str], rtfreq: int, now: datetime) -> dict[str, str]`: `ID`, `PASSWORD`, `action=updateraw`, `dateutc` (`now` in UTC, `%Y-%m-%d %H:%M:%S`), `softwaretype=f"HomeAssistant-wunderground_post-{VERSION}"`, `realtime=1`, `rtfreq=str(rtfreq)`, then `fields`.
  (`const.py` may be imported by `wu.py`; it has no HA imports.)
- Produces (`tests/conftest.py`): autouse `_custom_integrations(enable_custom_integrations)`. Later tasks add to it.

- [ ] **Step 1: Tooling**: `python3.14 -m venv .venv`; copy `pyproject.toml`, `.gitignore`, `requirements_test.txt`, `LICENSE`, both workflows from `~/projects/hass-aprs-send`, replacing `aprs_beacon` with `wunderground_post`; write `hacs.json` and `manifest.json` from Global Constraints; `pip install -r requirements_test.txt`.

- [ ] **Step 2: Write the failing tests in `tests/test_wu.py`**

- `test_normalize_station_id`: `" ktest123 "` → `"KTEST123"`; `""`, `"K TEST"`, `"K-TEST"` raise `ValueError`.
- `test_format_fields_full`: `{wind_direction: 219.6, wind_speed: 4.44, wind_gust: 10.66, temperature: 58.43, rain_hour: 0.014, rain_day: 0.123, humidity: 87.4, pressure: 29.921, dew_point: 54.06}` → `{"winddir": "220", "windspeedmph": "4.4", "windgustmph": "10.7", "tempf": "58.4", "rainin": "0.01", "dailyrainin": "0.12", "humidity": "87", "baromin": "29.92", "dewptf": "54.1"}` and `list(result)` equals that order.
- `test_format_fields_clamps`: `wind_direction 361 → "360"`, `-1 → "0"`; `humidity 100.4 → "100"`, `-2 → "0"`; `wind_speed -0.3 → "0.0"`; `rain_day -0.01 → "0.00"`; `temperature -12.34 → "-12.3"`; `temperature -0.04 → "0.0"`.
- `test_format_fields_skips_missing`: `{"temperature": 50}` → `{"tempf": "50.0"}`; `{}` → `{}`.
- `test_build_params`: `build_params("KTEST123", "secretkey", {"tempf": "50.0"}, 5, datetime(2026, 12, 19, 20, 1, 2, tzinfo=UTC))` == `{"ID": "KTEST123", "PASSWORD": "secretkey", "action": "updateraw", "dateutc": "2026-12-19 20:01:02", "softwaretype": "HomeAssistant-wunderground_post-0.1.0", "realtime": "1", "rtfreq": "5", "tempf": "50.0"}`; a non-UTC `now` is converted to UTC.

- [ ] **Step 3: Run** `pytest tests/test_wu.py -v`. Expected: FAIL (import error).
- [ ] **Step 4: Implement** `const.py` and the three `wu.py` functions above.
- [ ] **Step 5: Run** `pytest tests/test_wu.py -v && ruff check . && ruff format --check .`. Expected: all pass.
- [ ] **Step 6: Commit** `feat: tooling and WU value formatting`.

### Task 2: The upload

**Files:**
- Modify: `custom_components/wunderground_post/wu.py`
- Test: `tests/test_upload.py`

**Interfaces:**
- Consumes: `build_params`, `URL`, `UPLOAD_TIMEOUT` (Task 1).
- Produces (`wu.py`):
  - `class WuError(Exception)`, `class WuAuthError(WuError)`. `str(err)` is safe to log and show.
  - `async def upload(session: aiohttp.ClientSession, params: Mapping[str, str], timeout: float = UPLOAD_TIMEOUT) -> None`: `GET URL` with `params`, inside `asyncio.timeout(timeout)`. Body stripped. `success` → return. Body containing `INVALIDPASSWORDID` → `WuAuthError("invalid station ID or key")`. HTTP status ≠ 200 → `WuError(f"HTTP {status}")`. Other body → `WuError(f"unexpected reply: {body[:100]}")`. `TimeoutError` → `WuError("timeout")`. `aiohttp.ClientError` → `WuError(f"connection error: {type(err).__name__}")`: the exception's own text is never used, since it can carry the URL. Raise with `from None`.
- Produces (`tests/conftest.py`): `STATION = "KTEST123"`, `KEY = "secretkey"`; `def mock_wu(aioclient_mock, text: str = "success", **kwargs) -> None` registering `aioclient_mock.get(URL, text=text, **kwargs)`; `def sent_params(aioclient_mock) -> list[dict[str, str]]` returning each call's query as a dict.

- [ ] **Step 1: Write the failing tests in `tests/test_upload.py`** (session from `async_get_clientsession(hass)`):
- `test_upload_success`: reply `"success\n"`; returns; one call whose query equals the params passed.
- `test_upload_invalid_key`: reply `"INVALIDPASSWORDID|Password or key and/or id are incorrect"` → `WuAuthError`.
- `test_upload_unexpected_reply`: reply `"x" * 300` → `WuError` whose text is `"unexpected reply: " + "x" * 100`.
- `test_upload_http_error`: status 500 → `WuError("HTTP 500")`.
- `test_upload_timeout`: `exc=TimeoutError()` → `WuError("timeout")`.
- `test_errors_never_contain_key`: for `exc=aiohttp.ClientResponseError(..., message=f"bad {URL}?PASSWORD=secretkey")` and `exc=aiohttp.InvalidURL(f"{URL}?PASSWORD=secretkey")`, the raised `WuError` text, its `__cause__`/`__context__` being `None`, and `caplog.text` contain no `secretkey`.
- [ ] **Step 2: Run** `pytest tests/test_upload.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `WuError`, `WuAuthError`, `upload`.
- [ ] **Step 4: Run** `pytest -v && ruff check .`. Expected: pass.
- [ ] **Step 5: Commit** `feat: WU upload`.

### Task 3: Reading sensors

**Files:**
- Create: `custom_components/wunderground_post/weather.py`
- Test: `tests/test_weather.py`

**Interfaces:**
- Consumes: `FIELDS` (Task 1).
- Produces: `def read_weather(hass: HomeAssistant, sensors: Mapping[str, str], warned: set[str]) -> dict[str, float]`: `sensors` maps field → entity ID (missing/empty = unconfigured). Returns field → value in WU units for fields with a usable value. Port `_converter`/`_read_field` from hass-aprs-send `weather.py` with WU targets: speeds mph, temperature and dew point °F, rain_day inches (`DistanceConverter`), rain_hour inches or a speed unit → `in/h` (as APRS), pressure `inHg`. `wind_direction` and `humidity` taken as is. Unknown unit → value as is, one warning per entity per `warned`.
- Produces (`tests/conftest.py`): `SENSOR_OPTIONS = {f"sensor_{f}": f"sensor.test_{f}" for f in FIELDS}`; `def set_weather(hass) -> None` setting each test sensor to a plain value in WU units (`wind_direction "180" °`, `wind_speed "5" mph`, `wind_gust "10" mph`, `temperature "68" °F`, `rain_hour "0" in/h`, `rain_day "0.2" in`, `humidity "50" %`, `pressure "29.92" inHg`, `dew_point "49" °F`).

- [ ] **Step 1: Write the failing tests**:
- `test_read_weather_plain`: after `set_weather`, returns all nine fields with those values.
- `test_conversions` (parametrized): `temperature 20 °C → 68.0`; `dew_point 10 °C → 50.0`; `wind_speed 10 km/h → 6.2137`; `wind_gust 5 m/s → 11.1847`; `rain_day 25.4 mm → 1.0`; `rain_hour 2.54 mm/h → 0.1`; `rain_hour 0.3 in → 0.3`; `pressure 1013.25 hPa → 29.9213`; `pressure 29.5 inHg → 29.5` (approx 1e-3).
- `test_unknown_unit_taken_as_is`: `rain_hour "0.12" INPH → 0.12`, `wind_direction "90" Deg → 90`; one warning per entity across two reads with the same `warned` set.
- `test_non_numeric_and_non_finite_omitted`: states `unavailable`, `unknown`, `abc`, `nan`, `inf`, and a missing entity each leave the field out.
- `test_unconfigured_fields_omitted`: `sensors={"temperature": "sensor.test_temperature"}` → only `temperature`.
- [ ] **Step 2: Run** `pytest tests/test_weather.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `read_weather`.
- [ ] **Step 4: Run** `pytest -v && ruff check .`. Expected: pass.
- [ ] **Step 5: Commit** `feat: read and convert weather sensors`.

### Task 4: The poster (timer, trigger, throttle)

**Files:**
- Create: `custom_components/wunderground_post/poster.py`
- Test: `tests/test_poster.py`

**Interfaces:**
- Consumes: `read_weather` (Task 3), `format_fields`, `build_params`, `upload`, `WuError` (Tasks 1–2).
- Produces:
  - `@dataclass(frozen=True) class PostResult`: `time: datetime`, `trigger: str` (`"interval"`, `"sensor"`, `"button"`), `ok: bool`, `error: str | None`, `fields: dict[str, str]`.
  - `class Poster(hass, station_id: str, options: Mapping[str, Any])`: attributes `station_id`, `enabled: bool = True` (set by the switch), `last_result: PostResult | None`. Methods: `start() -> None` (timer at `CONF_INTERVAL`, `async_track_state_change_event` on the trigger entity), `stop() -> None` (cancels timer, listener, pending call), `request(trigger: str) -> None` (callback, sync), `add_listener(cb: Callable[[], None]) -> Callable[[], None]` (called after each result; returns remover).
  - Trigger entity: `options[CONF_TRIGGER]` if set, else `options["sensor_wind_gust"]`, else none.
  - Rules: timer and sensor requests are dropped while `enabled` is False; button requests are not. A sensor event counts only if `old_state` and `new_state` exist, `new_state.state` differs from `old_state.state`, and the new state is not `unknown`/`unavailable`.
  - Throttle (`_last_start: float | None` from `time.monotonic()`, `_running: bool`, `_pending: str | None`, `_unsub_pending`):
    ```
    request(t): _pending = t (newest wins); _schedule()
    _schedule(): if _running or _unsub_pending: return
                 wait = 0 if _last_start is None else _last_start + gap - now
                 if wait <= 0: start _post(_pending) as a background task, clear _pending
                 else: _unsub_pending = async_call_later(wait, fire) where fire clears _unsub_pending and calls _schedule()
    _post(t): _running = True; _last_start = now; read, format; if no fields → result error "no weather data";
              else upload; record PostResult (dateutc and result time = dt_util.utcnow()); finally _running = False; notify listeners; if _pending: _schedule()
    ```
    Use `hass.async_create_background_task`; `stop()` cancels any running post task too.
  - Logging: first failure after success (or the first ever) at warning, repeats at debug, recovery at info. Messages carry `str(err)` only.
- Produces (`tests/conftest.py`): `DEFAULT_OPTIONS` = `{CONF_STATION_KEY: KEY, CONF_INTERVAL: 60, CONF_MIN_GAP: 5, CONF_TRIGGER: "", **SENSOR_OPTIONS}`; `make_entry(**overrides) -> MockConfigEntry` (data `{CONF_STATION_ID: STATION}`, unique_id `STATION`, title `Weather Underground KTEST123`); `setup_entry(hass, **overrides)`; `advance(hass, freezer, seconds: float)` (tick, `async_fire_time_changed`, `async_block_till_done(wait_background_tasks=True)`).

Tests construct `Poster` directly (or via `setup_entry` once Task 5 exists; until then construct it with `async_get_clientsession`). Throttle tests move time with `freezer`; patch `poster.time.monotonic` to follow `dt_util.utcnow()` if `freezer` does not move it.

- [ ] **Step 1: Write the failing tests in `tests/test_poster.py`**:
- `test_nothing_at_start`: after `start()` and `async_block_till_done`, 0 calls.
- `test_interval_posts`: advance 60 s → 1 call with fields from `set_weather`; advance 60 s → 2.
- `test_trigger_posts`: change `sensor.test_wind_gust` to `"12"` → 1 call, `windgustmph == "12.0"`, `last_result.trigger == "sensor"`.
- `test_attribute_only_and_unavailable_ignored`: re-set the gust with the same state and a new attribute, then set it `unavailable` → 0 calls.
- `test_burst_coalesces_to_one_post`: gust `"11"` (posts), then within 1 s set `"12"`, `"13"`, `"14"` → still 1 call; advance 5 s → 2 calls, the second has `windgustmph == "14.0"`; advance 10 s more → still 2.
- `test_gap_applies_to_interval_tick`: gust change at t=57 s posts; tick at t=60 is held until t=62 → exactly 2 calls by t=63, none between.
- `test_explicit_trigger_sensor`: `CONF_TRIGGER="sensor.other"` → gust changes don't post, `sensor.other` changes do.
- `test_disabled_blocks_timer_and_sensor_not_button`: `enabled=False`; tick and gust change → 0 calls; `request("button")` → 1 call.
- `test_no_weather_data`: all sensors unavailable; tick → 0 calls, `last_result.ok is False`, `error == "no weather data"`.
- `test_failure_recorded_and_logged_once`: reply `"bad"`; two ticks → `last_result.error == "unexpected reply: bad"`, exactly one WARNING record; reply `success` on the next tick → `last_result.ok`.
- `test_stop_cancels_pending`: post, then request inside the gap, then `stop()`; advance 10 s → 1 call.
- `test_listener_called`: listener called once per result.
- [ ] **Step 2: Run** `pytest tests/test_poster.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `poster.py`.
- [ ] **Step 4: Run** `pytest -v && ruff check .`. Expected: pass.
- [ ] **Step 5: Commit** `feat: poster with interval, gust trigger and minimum gap`.

### Task 5: Setup and entities

**Files:**
- Modify: `custom_components/wunderground_post/__init__.py`
- Create: `entity.py`, `switch.py`, `sensor.py`, `button.py`, `strings.json`, `translations/en.json`
- Test: `tests/test_init.py`, `tests/test_entities.py`

**Interfaces:**
- Consumes: `Poster`, `PostResult` (Task 4).
- Produces: `type WundergroundPostConfigEntry = ConfigEntry[Poster]`; `async_setup_entry` creates the `Poster`, forwards `SENSOR`, `SWITCH`, `BUTTON`, then `poster.start()`, `entry.async_on_unload(poster.stop)`; `async_unload_entry` unloads the platforms. `WundergroundPostEntity` base as in hass-aprs-send `entity.py`, device name `Weather Underground <STATION>`, entry type service, unique ID `<entry_id>_<key>`.
  - Switch key `uploads` (`RestoreEntity`; default on; sets `poster.enabled`). Restore runs in `async_added_to_hass`, before `start()`'s first tick can fire.
  - Sensor key `last_post`, device class `timestamp`, value `last_result.time`; attributes `result` (`"ok"` or error), `trigger`, `fields`; `_unrecorded_attributes = frozenset({"result", "trigger", "fields"})`; updates through `poster.add_listener`.
  - Button key `post_now` → `poster.request("button")`.
  - Translations: entity names `Uploads`, `Last post`, `Post now`.

- [ ] **Step 1: Write the failing tests**:
- `test_setup_and_unload` (`test_init.py`): `setup_entry` → state `LOADED`, three entities exist (`switch.weather_underground_ktest123_uploads`, `sensor.weather_underground_ktest123_last_post`, `button.weather_underground_ktest123_post_now`); 0 calls; unload → `NOT_LOADED`, advancing 120 s makes 0 calls.
- `test_switch_off_stops_posts` / `test_switch_restores_off` (`mock_restore_cache` with `off`) → ticks make 0 calls.
- `test_last_post_sensor`: after a tick, state is the post time (ISO), attributes `result == "ok"`, `trigger == "interval"`, `fields["tempf"] == "68.0"`; no attribute value contains `secretkey`.
- `test_button_posts`: press → 1 call, `trigger == "button"`.
- [ ] **Step 2: Run** `pytest tests/test_init.py tests/test_entities.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the files above.
- [ ] **Step 4: Run** `pytest -v && ruff check .`. Expected: pass.
- [ ] **Step 5: Commit** `feat: setup, uploads switch, last-post sensor, post-now button`.

### Task 6: Config flow and options flow

**Files:**
- Create: `custom_components/wunderground_post/config_flow.py`
- Modify: `strings.json`, `translations/en.json`
- Test: `tests/test_config_flow.py`

**Interfaces:**
- Consumes: `normalize_station_id`, `build_params`, `upload`, `WuError`, `WuAuthError` (Tasks 1–2).
- Produces:
  - `async def validate_credentials(hass, station_id: str, key: str) -> str | None`: uploads `build_params(station_id, key, {}, DEFAULT_MIN_GAP, dt_util.utcnow())`; returns `None`, `"invalid_auth"` or `"cannot_connect"`.
  - Step `user`: `station_id` (text), `station_key` (password `TextSelector`). Invalid ID → error `invalid_station_id`. `async_set_unique_id(normalized)` + `_abort_if_unique_id_configured()` before validating. Errors keyed on `base`.
  - Step `settings`: `interval` (`DurationSelector`, default 1 min, stored as seconds, error `invalid_interval` outside 30–3600), `min_gap` (`NumberSelector` 3–60 s, default 5), `trigger_sensor` and one `sensor_<field>` per field (`EntitySelector(domain="sensor")`, optional). Creates the entry: title `Weather Underground <ID>`, data `{station_id}`, options everything else (key included; empty pickers stored as `""`).
  - Options flow (`OptionsFlowWithReload`): one step, `station_key` plus the `settings` fields, prefilled with suggested values. A changed key is validated; an unchanged key is not. Cleared pickers are stored as `""`.
  - Strings: step titles/descriptions and labels for every field; errors `invalid_station_id`, `invalid_auth`, `cannot_connect`, `invalid_interval`; abort `already_configured`.

- [ ] **Step 1: Write the failing tests**:
- `test_full_flow`: user (`" ktest123 "`, `secretkey`) → settings (defaults + sensors) → `CREATE_ENTRY`, title `Weather Underground KTEST123`, `data == {"station_id": "KTEST123"}`, `options["interval"] == 60`, `options["station_key"] == "secretkey"`; one validation call with no weather fields.
- `test_invalid_auth` / `test_cannot_connect` (status 500 and `TimeoutError`) / `test_invalid_station_id`: form re-shown with the error; recovers on a good retry.
- `test_duplicate_station_any_case`: existing `KTEST123` entry; user `" ktest123 "` → abort `already_configured`, no HTTP call.
- `test_invalid_interval`: 10 s → `invalid_interval`.
- `test_options_flow_reloads`: change `min_gap` to 10 → entry reloaded with `options["min_gap"] == 10`, no HTTP call.
- `test_options_key_change_validated`: new key with reply `INVALIDPASSWORDID` → `invalid_auth`; with `success` → saved.
- `test_options_clear_sensor`: clearing `sensor_dew_point` → `options["sensor_dew_point"] == ""`, and the next post has no `dewptf`.
- [ ] **Step 2: Run** `pytest tests/test_config_flow.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `config_flow.py` and strings.
- [ ] **Step 4: Run** `pytest -v && ruff check . && ruff format --check .`. Expected: pass.
- [ ] **Step 5: Commit** `feat: config flow and options flow`.

### Task 7: README

**Files:** Create `README.md`.

- [ ] **Step 1:** Sections: what it does; install through HACS as a custom repository (`https://github.com/amaroq74/hass-wunderground-post`); setup and every option with its default and range; the WU fields and how units are converted, including the unknown-unit assumption and rain-rate handling; trigger sensor and minimum gap; entities; "Replacing a pyscript uploader" with the spec's switchover steps in general terms (no IDs or keys); license GPLv3.
- [ ] **Step 2: Run** `pytest -v && ruff check .`. Expected: pass.
- [ ] **Step 3: Commit** `docs: README`.

### Task 8: Live verification (gated, owner present)

Nothing here is committed except fixes the results call for.

- [ ] **Step 1:** Ask the owner for permission and wait for it. Do not read `secrets.yaml` or print the key. Ask the owner to provide the station ID and key through environment variables (`WU_ID`, `WU_KEY`) set with `! export …` in this session.
- [ ] **Step 2:** In a scratch script (outside the repo), call `upload(session, build_params(WU_ID, WU_KEY, {}, 5, now))` against the real URL. Expected: returns (WU replied `success` to a fields-free upload). If it does not, report the reply to the owner and agree with them how `validate_credentials` should check instead (for example sending current sensor values), then change it and its tests.
- [ ] **Step 3:** Same with a wrong key. Expected: `WuAuthError`.
- [ ] **Step 4:** If HTTPS failed in Step 2 with a connection or TLS error, retry over `http://`; if that works, switch `URL`, update tests and README, commit `fix: WU endpoint over HTTP`.
- [ ] **Step 5:** Report results to the owner. Remind them to check the station page.
