# TimestampFix 2.0 — Windows desktop application

Repairs existing photo/video metadata from timestamps embedded in filenames. It does not capture media or rename files.

## Version 2.0
- User-defined filename patterns in the GUI.
- Multiple custom patterns, comma-separated.
- Millisecond token support (`fff`).
- Recursive scanning and timestamp preview.
- EXIF photo date fields and common QuickTime video date fields.
- Optional original backups in `_TimestampFix_Backup`.
- Read-back verification of the main date tag.
- Skips missing, invalid, and ambiguous timestamps instead of guessing.

## Built-in patterns
Examples: `IMG_20241115_143025.jpg`, `DSC20241115143025.JPG`,
`VID_20241115-14-30-25.mp4`, `2024.11.15_14.30.25.jpg`,
`15-11-2024 14-30-25.jpg` (only when day/month order is unambiguous).

## Custom filename patterns
Enter one or more comma-separated formats:
- `yyyy` = four-digit year
- `MM` = month
- `dd` = day
- `HH` = 24-hour hour
- `mm` = minute
- `ss` = second
- `fff` = milliseconds

Examples:
- `yyyyMMdd_HHmmss` matches `20241115_143025`
- `dd-MM-yyyy_HH-mm-ss` matches `15-11-2024_14-30-25`
- `yyyyMMdd-HHmmss-fff` matches `20241115-143025-125`

Other characters are treated literally. Custom formats run after built-in patterns.
A filename such as `DSC_1234.jpg` contains no timestamp and is skipped.

## Timezone
The default “Unspecified” option writes the filename's wall-clock time without inventing a timezone. Choose UTC or Local offset only if you know the intended interpretation.

## ExifTool setup
Download the official Windows package from https://exiftool.org/.
Place `exiftool.exe` and its `exiftool_files` folder in `vendor/exiftool/`.
Rename `exiftool(-k).exe` to `exiftool.exe` if necessary.

## Build on Windows
Install 64-bit Python 3.11+, open PowerShell in this folder, then run:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\build_windows.ps1
```
Output: `dist\TimestampFix.exe`. Build on Windows to create a Windows executable.

## Important
Test on copies first and keep backups enabled. EXIF/QuickTime tag support varies by format, codec, and manufacturer. This version writes common date fields; it cannot guarantee every proprietary vendor tag or every media player's display behaviour. ExifTool is a separate dependency with its own licence. The locally built executable is unsigned and may trigger SmartScreen.
