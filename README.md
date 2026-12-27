## SVG Viewer

#### About

SVG Viewer is a Sublime Text 3 and 4 plugin for viewing SVG files as pictures.<br>
It is an improved version of the original [SVG Preview](https://github.com/chunqiuyiyu/sublime-svg-preview)


#### Installation

###### Plugin

1. Make sure you already have [Package Control](https://packagecontrol.io/) installed
2. Open command palette by pressing <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd>
3. Choose "**Package Control: Install Package**" and then press <kbd>Enter</kbd>
4. Select "**SVG Viewer**" and press <kbd>Enter</kbd>

###### Converter

Install [resvg](https://github.com/linebender/resvg) locally (on macOS, `brew install resvg`).
SVG Viewer runs offline by default. It also searches Homebrew and Cargo bin directories.
To use another installed renderer, run **SVG Viewer: Change Offline Converter**.

Other supported converters include

- [CairoSVG](https://cairosvg.org/)
- [Inkscape](https://inkscape.org/)
- [ImageMagick](https://imagemagick.org/)
- [SVGExport](https://github.com/shakiba/svgexport/) (DPI not supported)

But you can [add](#adding-converter) another converter


#### Using

1. Open SVG file
2. Open command palette and select "**SVG Viewer: View SVG**"

To opt into online conversion, set `force_offline_mode` to `false`. This uploads the saved
SVG to CloudConvert and requires the requests dependency and valid API keys.
Only enable it for files you are willing to share.

#### Settings

If you want edit settings, key bindings or converters, do:<br>
Preferences &#8594; Package Settings &#8594; Settings / Key Bindings / Converters - Edit


#### Adding converter

If you want to use another SVG to PNG converter, do:

1. Generate command and name of your converter, such as this
```json
{
    "converter": "converter --input-file \"{name}\" --output-file \"{out}\" --dpi {dpi}"
}
```
2. Open converters.json file (Preferences &#8594; Package Settings &#8594; Converters - Edit) and add this string
3. Reopen Sublime Text, open command palette, choose "**SVG Viewer: Change Offline Converter**" and choose your converter
Commands run without a shell. Quote paths with spaces and use forward slashes on Windows.

#### Live previews in Sublime Text 4

Run **SVG Viewer: Toggle Text Source / Image Preview** from an SVG or its preview.
The source stays open, preserving selections and undo history. For a persistent tab alongside
the source, set `"open_picture_in_preview_mode": false`. You can drag the tab to a
second group. Set `"always_view_svg_as_picture": true` to preview on opening an SVG.

To bind the toggle, add an entry to your user key bindings, for example

```json
{ "keys": ["ctrl+alt+v"], "command": "svg_viewer_toggle_preview" }
```

Offline previews refresh after external saves. With resvg they also follow unsaved
edits, using the file's directory for relative resources. A failed refresh leaves the
last good image visible and reports the error in the status bar and console.
Set `"live_preview": false` to refresh manually with **SVG Viewer: View SVG**.
Online mode only renders saved files on request. Automatic preview and live refresh are disabled.
Other plugins can read the original SVG path from the preview view with
`view.settings().get("svg_viewer_path")`. The preview itself is a read-only scratch tab.
Sublime Text 3 continues to open a PNG snapshot.

Run converter tests with `python3 -m unittest discover -s tests` from the checkout.

Local resvg previews show transparency on a checkerboard bounded by the SVG canvas.
Set `"checkerboard": false` to see the editor background instead. The preview is centered
in its pane. With resvg, click to zoom in or Shift-click to zoom out. On Linux, use
**SVG Viewer: Zoom Out** for clicks inside the image, where Sublime does not
pass modifier keys to the plugin.
The status bar shows the current zoom. Each step renders the SVG again at twice
the display dimensions, keeping checks at 8 logical pixels. Zoom stops are 25%,
50%, 75%, 100%, 150%, 200%, 300%, 500%, 800% and 1000%. Zooming in stops early
if the next bitmap would exceed 32 megapixels.
