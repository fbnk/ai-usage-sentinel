# Stream Deck integration

Experimental optional Linux display for AI Usage Sentinel. It reads exported
display JSON locally and makes no additional provider requests. It does not
perform usage resets or purchases.

The 15-key, 72 x 72 pixel Elgato Stream Deck Scissor Keys (USB ID
`0fd9:00a5`, reported as MK.2 by Linux) has been tested with the default
and optional two-page dashboards. Other devices are not yet verified. Connect only one Stream Deck.

## Dashboard gallery

Actual hardware photographs (left) and software-rendered previews (right).
All six images use synthetic demonstration data: 78% five-hour remaining,
64% weekly remaining, 120 credits and 2 reset credits. Reset countdowns and
data age can differ between the live photographs and the fixed-time previews.
The second hardware page also demonstrates the 65% brightness setting.

| Layout | Actual hardware | Digital preview |
| --- | --- | --- |
| Standard | ![Standard dashboard on Stream Deck hardware](assets/streamdeck-hardware-standard.webp) | ![Rendered standard dashboard](assets/streamdeck-preview.webp) |
| Multipage: usage | ![Usage page on Stream Deck hardware](assets/streamdeck-hardware-page-1.webp) | ![Rendered usage page](assets/streamdeck-page-1.webp) |
| Multipage: credits | ![Credits page on Stream Deck hardware](assets/streamdeck-hardware-page-2.webp) | ![Rendered credits page](assets/streamdeck-page-2.webp) |

The photographs show the OSS renderer at revision `9a1a476` on a Dell
test host with temporary network-isolated demonstration services. The
previews were rendered from the actual application without USB.
Neither constitutes full deployment acceptance; see the
[hardware acceptance record](../../deploy/systemd/streamdeck/acceptance.md)
for independent test evidence and remaining limits.

## Manual setup

Install the optional Python dependencies in a virtual environment using
`python -m pip install '.[streamdeck]'` from the repository root.
On Debian/Ubuntu, the runtime also needs HID libraries
(`libhidapi-libusb0`, `libhidapi-hidraw0`) and DejaVu fonts
(`fonts-dejavu-core`).

Export an existing collector snapshot as the account authorized to read it:

```sh
ai-usage-sentinel-display-export --source /path/to/snapshot.json --target /path/to/display.json
```

The destination directory must already exist. For a separate renderer account,
provision a dedicated shared group and directory, then use `--shared` for
group-readable output. The renderer does not need access to the private
collector snapshot or authentication files. Refresh the export periodically;
the command above is a one-shot export.

Start the renderer as a user authorized to read the exported file and access
the USB device:

```sh
ai-usage-sentinel-streamdeck --display /path/to/display.json
```

Experimental system-wide staging, dedicated accounts, udev rules and systemd
units are available in the [deployment guide](../../deploy/systemd/streamdeck/README.md).
Automated activation and in-place upgrades are not supported. Independent Dell testing at
`e9205e4` observed USB reconnect, sandbox and reboot behavior with documented
limits; target-host acceptance remains necessary. Do not run the renderer as root
or grant world-writable USB access.

## Configuration

Copy [config.example.toml](config.example.toml) for the default single page or
[config.multipage.example.toml](config.multipage.example.toml) for two pages.

```sh
ai-usage-sentinel-streamdeck --display /path/to/display.json --config ./streamdeck.toml
```

The configuration is separate from the collector TOML. It is read at startup;
restart the renderer to apply changes. Explicit `--brightness` and
`--stale-after` arguments override the file.

| Setting | Default | Accepted values |
| --- | --- | --- |
| brightness | 35 | 10, 35, 65, 100 |
| stale_after_seconds | 180 | Integer 1–86400 |
| page_key | 11 | Integer 1–15 |
| layout | Default dashboard | Known tile names and unique positions |
| pages | Not set | 1–16 explicit page tables |

Positions are numbered left to right, top to bottom:

```text
 1  2  3  4  5
 6  7  8  9 10
11 12 13 14 15
```

Available data tiles: `five_hour`, `weekly`, `credits`,
`reset_credits`, `data_status`. Global controls: `brightness`, `power`.

Without explicit pages, layout overrides are merged with the default layout.
With explicit pages, each page lists only its desired data tiles; omitted
tiles are blank. Global control positions come from the layout table.
The layout table is validated against the defaults even when explicit pages
are supplied; data-tile positions in that table do not determine explicit
page contents. Positions must be unique within each page and must not collide
with global controls or the navigation key when multiple pages are present.

PAGE cycles through the pages and wraps to the first. LIGHT cycles through
the four brightness levels. POWER toggles the display without stopping the
collector. Page and brightness state are retained during USB reconnects
within the same renderer process, but not across process restarts.
Navigation is hidden for a single page.

## Default dashboard

| Position | Tile |
| --- | --- |
| 1 | Five-hour remaining usage |
| 2 | Weekly remaining usage |
| 3 | Credits |
| 4 | Reset credits |
| 5 | Data status |
| 14 | Brightness |
| 15 | Display power |

Other positions are blank by default. Unknown values are not equivalent to zero.
The display is read-only with respect to the provider: reset credits are shown,
not redeemed. Display power does not stop the collector.

## USB troubleshooting

An illuminated Elgato logo confirms power, not a working data connection.
Use a data-capable USB cable and check whether Linux detects the device:

```sh
lsusb -d 0fd9:00a5
sudo journalctl -kf
```

Stop the live journal with Ctrl+C. If no device appears, try a known-good
data cable and port before changing software or permissions. A direct host
connection is useful for isolating hub issues. If the device is detected
but the renderer cannot connect, check device access and whether another
process is using it.

The renderer retries unavailable devices without requiring a manual restart.
Independent Dell testing observed a 141-second retry/reconnect window, not a
direct measurement of USB absence. A 300-second USB absence and broader
physical-port coverage are not established by that record.

## Documentation preview

With the optional dependencies and fonts installed, run from the repository root:

```sh
python integrations/streamdeck/render_preview.py streamdeck-preview.png
```

This produces a contact sheet from the actual renderer using fixed synthetic values. It requires no USB device, collector, credentials or provider requests. It is not a photograph or hardware acceptance test.

To render both pages of the supplied multi-page configuration:

```sh
python integrations/streamdeck/render_preview.py streamdeck-page.png --config integrations/streamdeck/config.multipage.example.toml
```

This writes `streamdeck-page-1.png` and `streamdeck-page-2.png`, using the actual controller for page navigation.
