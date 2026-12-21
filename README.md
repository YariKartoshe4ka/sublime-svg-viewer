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
