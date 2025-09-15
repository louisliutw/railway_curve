# Railway Curve Generator

A QGIS plugin for generating circular arc curves for railway lines.

## Features

- Automatic calculation of appropriate curve radius
- Smooth connection between two straight line segments
- Automatic handling of line drawing errors
- Support for tangential connections ensuring smooth curve transitions

## Installation

1. Copy the entire `railway-curve` folder to your QGIS plugins directory:
   - Windows: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\`
   - macOS: `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/`
   - Linux: `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/`

2. Restart QGIS or reload plugins

3. Enable "Railway Curve Generator" in the Plugin Manager

## Usage

1. Create or open a line layer in QGIS
2. Draw straight line segments of the railway route (straight sections before and after the curve)
3. Select the two line segments that need to be connected
4. Click the Railway Curve Generator icon in the toolbar
5. The plugin will automatically:
   - Calculate the intersection point and deflection angle of the two lines
   - Calculate the appropriate curve radius
   - Generate a smooth circular arc curve
   - Extend lines to tangent points if necessary to ensure smooth connection

## Technical Details

### Curve Radius Calculation
The plugin uses the following formulas to automatically calculate the curve radius:
- Based on the angle between two lines and available space
- Uses the tangent length formula: `T = R × tan(θ/2)`
- Automatically adjusts radius to fit line segment length constraints

### Smooth Connection
- Calculates correct tangent point positions
- Automatically extends short line segments to tangent points
- Ensures curves connect tangentially to lines without angular discontinuities

### Supported Geometry Types
- Single line segments (LineString)
- Multi-line segments (MultiLineString)
- Automatic detection of closest endpoints for connection

## Error Handling

The plugin handles the following common situations:
- Parallel line segments (cannot create curve)
- Line segments too short to calculate radius
- Drawing errors causing endpoint offsets
- Correct endpoint determination for multi-segment geometries

## Output

Generated curves will include the following attributes (if layer fields exist):
- `radius`: Curve radius
- `angle`: Deflection angle (degrees)

## Requirements

- QGIS 3.x
- PyQt5
- Vector layer (line geometry type)
