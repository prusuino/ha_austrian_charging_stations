# Changelog

## 1.9.4 — 2027-01-01

- **Reconfigure keeps the entities.** Changing the radius, the place or the favourite of an entry removed all its entities and created them anew. They now stay, with their entity ids, names, settings and history, so dashboards and automations go on working; an entity id that shows the old radius or the old name stays as it is, and the name of the device follows the change. Only the map markers of sites outside the new radius and the sensors of charge points the new site does not have are removed.

## 1.9.3 — 2027-01-01

- **Fixed: map markers of sites that are gone stayed for ever.** A site that left the radius stayed in Home Assistant as an unavailable entity. Such markers are now removed at the start. A site that is only hidden by a filter keeps its marker.
- **Fixed: *closed* for a site that is out of service.** A site with all charge points out of service was shown as closed whenever its opening hours were unknown, or although it was open. *Closed* now only comes from opening hours that say so; otherwise the site is *out of service*.
- Fixed: the triggers and conditions for favourites also took the sensors of the single charge points, so one change could fire twice and *all are available* on a device could never be true.

## 1.9.2 — 2026-12-30

- **Fixed: a dashboard with the card could jump back to the top while scrolling.** Every state change of any entity rebuilt the card, and for a moment it had no height. The card now stays in place, and its content is written only when it changes.

## 1.9.1 — 2026-12-27

- **Fixed: a failed request wrote the coordinates of a radius overview into the log**, and into the message at the entry. aiohttp puts the whole address of a request into some of its messages; now only what went wrong is said. If you have posted a log of an earlier version, look for `latitude=` in it. The API key was never part of it.

## 1.9.0 — 2026-12-27

- **Quality scale: Platinum** (before: Bronze). Entity names, icons and the messages of a failed update come from Home Assistant's translation files in German, English, French and Italian, the tests cover more than 95 % of the code, and the whole code is typed and checked by mypy in strict mode.
- **What you notice: next to nothing on an existing installation.** Entity ids, values, attributes and history are unchanged, and the names read as before. On a Home Assistant older than 2026.10 the device name is now put in front of the name of the sensors, the number and the selects. If you gave an entity a name of your own, Home Assistant 2026.11 and newer may show the device name in front of it.
- The entities whose icon never changes no longer carry an `icon` state attribute, because Home Assistant now takes their icon from `icons.json`. They look the same; only a template that read `state_attr(…, 'icon')` of one of them gets nothing. The status sensors and the map markers keep the attribute.
- On a **new** installation the two detail sensors *Charge Point n Operator* and *Charge Point n Station ID* of a favorite site start disabled: the site's summary sensor already carries the operator and every EvseID. Enable them on the device page if you want them; sensors you already have stay enabled.
- Fixed: the device page called the source "WFS", which ladestellen.at is not.

## 1.8.0 — 2026-12-22

- **Fixed: sites whose charge points report no status were shown as "0/14 available" on the map**, which reads as fully occupied. They now say "Unknown", and the sensors count such charge points in the new attributes `count_unknown` and `unknown_after_filter`.
- **Fixed: opening hours past midnight.** Such a site was shown as open or closed on the wrong night, and hours ending at 00:00 counted as closed.
- **Fixed: two charge points of a site could have the same number** when a site grew. Every charge point now keeps a number of its own; entity ids do not change.
- **Fixed: a favorite removed from the registry was reported as "service unreachable".** The notice now says that it is no longer listed.
- Fixed: a disabled sensor caused an error in the log when its charge point disappeared, and stayed behind when its plug type was deselected.
- The diagnostics download no longer contains addresses and station names.

## 1.7.8 — 2026-12-15

- **README rewritten.** Short highlights at the top, the features as chapters of their own before the installation, then automations and troubleshooting. All links are full links, so they also work where the README is shown outside GitHub.
- Nothing changes in how the integration works.

## 1.7.7 — 2026-11-30

- **The card updates itself.** The card file is now served so that the browser asks Home Assistant on every page load whether it has changed, and gets a short "not modified" until an update of the integration brings a new one. A new version of the card so arrives on its own, without a hard reload. The resource URL needs no `?v=…`; existing resource entries keep working.

## 1.7.6 — 2026-11-24

- **Diagnostics without distances.** The diagnostics download no longer contains distances: the state of the map markers (their distance from the home zone), distance sensors and every distance field are redacted, like the coordinates already were. The points they lead to are public, so a handful of distances was enough to work out where they were measured from. If you posted a diagnostics file publicly, consider removing it.

## 1.7.5 — 2026-11-23

- **Fixed: a favorite that changed during an outage did not fire the triggers.** While the status cannot be read the favorite's sensors are unavailable, and Home Assistant ignores every change out of "unavailable". A charge point that was occupied before the outage and available after it did not fire *Favorite became available* (and the other way round for *occupied*). Both triggers now compare with the status before the outage; a favorite that comes back unchanged does not fire.
- Tests for the triggers with real automations.

## 1.7.4 — 2026-11-19

- The Home Assistant Marketplace lists the integration under *Energy → EV charging* and *Vehicles & transport → Cars & EVs*. The repository is marked as made for Austria. Nothing changes in how the integration works.

## 1.7.3 — 2026-11-10

- **New icon and logo.** The integration has a new icon and a new logo, now with a variant for the dark theme. They appear under Settings → Devices & services and in the Marketplace. The README gained a header image.

## 1.7.2 — 2026-11-09

- **Card hardening.** The escaping helper also escapes quotes and the status lookups match own table keys only; attribute values are never trusted. Follow-up to the HACS review of Swiss Lottery by @frenck.

## 1.7.1 — 2026-11-09

- **Version on the service card.** The integration's version now appears on its service card under Settings → Devices & services, where the entities are listed.

## 1.7.0 — 2026-11-09

- **Quality scale Bronze.** The integration keeps its coordinator in the config entry's runtime data, the README gained removal instructions and a quality-scale section, and the manifest declares the **bronze** tier. A test suite (charge point parsing, plug families, opening hours, site grouping and status, filters, config flow with radius, favorite by EvseID, nearby pick, rejected API key, duplicate, reauthentication and reconfigure) runs on every push. No change to entities or configuration.

## 1.6.0 — 2026-11-08

- **New: repair notices.** A notice under **Settings → Repairs** when the ladestellen.at service has not answered for three refreshes in a row (it clears itself with the next successful refresh), and when a favorite charge point or site is no longer in its data, with a pointer to *Reconfigure*. In all four languages.
- **New: reconfigure an entry in place.** The entry's menu under **Settings → Devices & services** now offers *Reconfigure*, which runs the same steps as the setup: a new location or radius for an overview, another charge point or site for a favorite. The entry keeps its id and the user's options; entities of a selection that stays keep their ids and history, entities of one that is replaced are recreated. A change that would duplicate another entry is refused.
- **New: triggers and conditions in the automation editor** (Home Assistant 2026.10 / 2026.11 or newer). Triggers: *Favorite station became available*, *Favorite station became occupied* (both on the derived status of a favorite charge point or site, which also respects opening hours) and *Available count crossed a threshold* (radius overviews, plug-type sensors and favorite sites). Conditions: *Favorite station is available* and *Favorite station is occupied*. In all four languages; on older versions the entries are simply not offered.
- **New: a blueprint, *notify when a favorite station becomes available*.** One-click import from the README: picks your favorite stations and your phone, and sends name, street and city once when a favorite becomes available again; an action field takes your own steps with the text as `{{ message }}`.

## 1.5.1 — 2026-11-06

- **Fixed: the diagnostics download could contain private values.** The entry's unique id went out unredacted: depending on the integration it holds the coordinates of the entry or, for a VKF entry of Swiss Hail Protection, the device serial. The text of the last error could also repeat a request URL. The unique id, the entry title and the entry's name and location fields are now redacted, and only the type of the last error is reported. If you have shared a diagnostics file from the previous version, consider it exposed.

## 1.5.0 — 2026-11-06

- **New: diagnostics download.** The entry menu under **Settings → Devices & services** offers *Download diagnostics*: the entry's configuration, what was last fetched and the current state of its entities, with coordinates, credentials and other personal values redacted and long lists cut. Attach it to an issue report.

## 1.4.1 — 2026-11-05

- **Maintenance release for the Home Assistant Marketplace.** Home Assistant 2026.11 replaces HACS with the built-in Marketplace (Settings → Marketplace); the README now describes installation and updates through it. The release ships the integration as a zip asset, which the Marketplace (and HACS) download in one piece.
- Internal: `DeviceInfo` is imported from the device registry helper and config-flow results are typed as `ConfigFlowResult`, following current Home Assistant conventions. No behaviour changes.
- No functional changes. Existing entities, their ids and your configuration are unchanged.

## 1.4.0 — 2026-08-29

- **New: re-authentication when the API key stops working.** If ladestellen.at rejects the stored key (revoked, expired, re-registered for another domain), the entry no longer just keeps retrying: Home Assistant now shows a re-authentication notification under Settings → Devices & services asking for the new key. The key is checked with the same request the entry makes on every refresh, stored, and the entry reloaded — location, radius, favorite and filter settings are untouched. Until now a rejected key looked exactly like an outage ("ladestellen.at unreachable") and the entities simply stayed unavailable with no way to enter a new key short of deleting the entry.
- **Changed: the API key is entered through a masked password field** in every dialog that asks for it (radius overview, favorite, re-authentication). It was a plain text field until now, showing the key in cleartext. The key is also **no longer prefilled** from an existing entry: each new entry asks for it — previously the stored key was copied visibly into every further setup dialog.
- **Changed: suggested entity ids carry a short per-entry suffix** — the last four characters of the config entry id, lower-case — next to the radius or the favorite's name: `sensor.at_charging_stations_available_15km_k7qa`, `select.at_charging_stations_status_15km_k7qa`, `sensor.at_charging_station_favorite_hauptbahnhof_linz_k7qa_power_kw`. The radius alone did not tell two entries at different locations with the same radius apart, and two favorite sites can share a name; Home Assistant resolved either by appending `_2` to whichever entry loaded second, so an automation copied between entries silently targeted the wrong one. A suggested id only applies when an entity is first created, so **the entities of existing entries keep the ids they have** — unique ids are unchanged, nothing is renamed, only newly added entries get the new form. The README entity tables show the pattern.
- Documented in the code why a map marker whose site leaves the radius keeps its entity registry row (the site usually comes back, and the row is what brings the marker back with the same entity id, its history and your changes to it), while a per-plug-type sensor you deselect in the Configure dialog is removed from the registry as well. Behaviour is unchanged.
- Internal: the coordinators now pass their config entry to Home Assistant explicitly (required by the re-authentication above, and by Home Assistant from 2025.12 in any case).

Nothing to do on your side when upgrading.

## 1.3.0 — 2026-08-29

- **Fixed: the map markers of two overlapping radius entries no longer collide.** A marker's unique id was the site's id alone, so when a second radius entry covered some of the same sites (a home and a work radius that overlap, say), Home Assistant rejected that entry's markers for the shared sites as duplicates — they were silently missing from its map, with nothing but a log line. The unique id now includes the config entry. **Existing markers are migrated automatically on the first start**: each radius entry's registry entries are moved to the new unique id in place, so entity ids, history, and anything you changed on a marker (name, visibility, area) are kept. Nothing to do on your side.
- **Fixed: map markers go unavailable while the data source is unreachable**, as the sensors already did. Until now a marker kept showing its last known label ("6/7 available") indefinitely, however stale the data behind it was.
- **Changed: the filter entities' suggested entity ids now carry the radius**, matching the availability sensor: `number.at_charging_stations_min_power_kw_15km`, `select.at_charging_stations_plug_type_15km`, `select.at_charging_stations_status_15km` and `select.at_charging_stations_operator_15km` for a 15 km entry. The previous fixed ids were shared by every radius entry, which Home Assistant resolved by appending `_2` to the second — an automation copied from one entry silently targeted the other. A suggested id only applies when an entity is first created, so **the entities of existing entries keep the ids they have**; only newly added radius entries get the new form.
- **New: strategy options.** Keys under `strategy:` are now honoured — `map: false`, `title`, `max_columns`. Unknown keys are ignored, so a typo cannot break the dashboard.
- **New: view strategy.** Next to the dashboard strategy the card file now also registers `ll-strategy-view-...`, so a single view of your own dashboard can be filled by the strategy (`views: - strategy: {type: custom:...}`) while every other view stays hand-editable. Until now the only way to change anything was *Take control*, which permanently stops the dashboard from following your config entries.
- Documented: a map marker's entity id follows its localized name (`geo_location.ladestation_…` on a German instance, `geo_location.charging_station_…` on an English one), so it differs between installations. The README now shows how to address markers independently of the language — the map card's `geo_location_sources` and the `source` attribute in templates.
- README: the installation instructions now describe the HACS default listing, with a My Home Assistant button that opens the integration directly in HACS.
- Changed: the minimum Home Assistant version is now **2025.4.0**. The strategy labels each map marker with its live availability (`label_mode: attribute` on the map card's geo-location sources), and that option only exists in the map card since 2025.4; on an older release the markers render without labels. The integration itself still runs on 2024.12, the floor states what the generated dashboard needs.

## 1.2.0 — 2026-08-29

- **Changed: the integration no longer creates a dashboard or writes cards into your Lovelace configuration.** It previously created a "Charging Stations AT" dashboard on first setup, kept an entities card per favorite in sync with it, and registered its own Lovelace resource. Dashboards, cards and resources are the user's configuration, and an integration should not be writing into them — so all of that is gone.
- **New: a dashboard strategy** as the replacement. A strategy is a recipe Home Assistant renders in the browser: it stores nothing, overwrites nothing, and reflects your current setup on every page load — add a favorite and its section appears, delete one and it is gone, with no stale card left behind. It ships inside the card file, so no extra resource is needed. Setup is in the README; in short, a new dashboard with:

  ```yaml
  strategy:
    type: custom:austrian-charging-stations
  views: []
  ```

  It renders a full-screen map of the sites in range (markers labeled with live availability), then the radius search with its filter entities, then one section per favorite with the bundled card and that favorite's headline sensors.
- **Upgrading:** nothing breaks and nothing is removed from your configuration. The dashboard and cards created by earlier versions stay exactly as they are — they are now plain dashboards of yours, to keep, edit or delete as you like, and no longer touched or re-synced on restart. The card resource registered by earlier versions also stays and keeps working, so the card continues to render; you only need the manual resource step (see README) for a fresh installation. The strategy is entirely optional.
- **Fixed: map markers you made visible by hand are no longer hidden again on every restart.** The old code re-applied its "hidden" flag to any entity that had none — which is exactly what unhiding one leaves behind, so the choice never survived a restart. New markers are still hidden by default so they do not flood Home Assistant's auto-generated overview map; existing ones are left alone.
- Changed: the minimum Home Assistant version is now **2024.12.0** (previously 2024.1.0), matching the APIs actually in use.
- Added: `translations/en.json`, so the config and options dialogs show proper English text instead of raw translation keys.

## 1.1.4 — 2026-07-19

- New: the card's header badges now stack vertically at a uniform size. A new **hide badges** multi-select in the visual editor (`hidden_badges` in YAML) hides individual ones.
- New: sites and charge points whose operator declares **renewable energy** show a dark-green leaf badge in the bundled card's header, next to the availability badge. For a whole site the badge appears only when no charge point explicitly reports otherwise. The per-charge-point flag is also part of the overview sensor's `connectors` attribute (`renewable`).

## 1.1.0 — 2026-07-19

- New: **ad-hoc price sensors** — every favorite charge point gets a dedicated price sensor (`..._price_ct_kwh`, in cents per kWh; 0 for explicitly free chargers), for single favorites and per charge point at favorite sites, listed on the auto-generated dashboard cards below the charging power.
- New: the favorite search picker shows the **price next to the distance** — single charge points with their own price ("· 52.8 ct/kWh"), whole sites with the cheapest one ("· from 44 ct/kWh") when their charge points differ.

## 1.0.0 — 2026-07-19

Initial release.

- **Radius overview**: the nearest charging sites around a location as live map markers (`geo_location`, one per site with an availability label), an available-count sensor, and live-adjustable filters (minimum power, plug family, status, operator) via number/select entities. Optional per-plug-family availability sensors via the Configure dialog.
- **Favorites**: pin a single charge point (by EvseID or via location search) or a whole site — status/power/plug/operator sensors per charge point, a derived site status (available / occupied / closed / out of service, evaluated against the registry's opening hours), per-plug-family availability sensors, and auto-generated dashboard cards.
- **Bundled Lovelace card** `austrian-charging-stations-card` with colored per-connector status boxes, availability badge, opening hours, a visible-plug-families filter, and a visual editor.
- **Automatic dashboard** with a full-screen map view and a favorites view.
- Data from the official Austrian charging point directory **ladestellen.at** (E-Control) with real-time per-charge-point status and ad-hoc prices; requires a free personal API key.
- Localized in German, English, French, and Italian.
