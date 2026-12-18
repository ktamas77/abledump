# Changelog

Changes to abledump, newest first. Versions follow [semantic versioning](https://semver.org).

## [0.2.1] - 2026-12-18

### Fixed

- A client that went away is noticed at the script's next send on every system. On Linux it took
  a second send when the client had closed its sending side first.

### Added

- Unit tests for the script, the log file and the stream, in `tests/`. They replace the single
  self-check file.
- CI: the tests on Linux, macOS and Windows, with `ruff`, `shellcheck` and `actionlint`.

## [0.2.0] - 2026-12-18

Changes after the first real set: 96 minutes, 14,928 events.

### Added

- `set` event: the set's name and path, logged when the set is saved under a new name.
- The log file carries the set's name: `<date>-<time> <set name>.jsonl`. It is renamed when the
  log ends if the name changed in the meantime.
- `version` in the `session` event: the abledump version that wrote the log.
- README: when a log starts and ends, and the measured cost of adding a track to a large set.

### Fixed

- The TCP stream sent only the first 64 KB of the log, again and again, to a client that closes
  its sending side. `nc` does that when it is started without a terminal. The local file was not
  affected.
- A note dump that was due for a clip deleted in the meantime was logged as an `error` event.

## [0.1.0] - 2026-12-18

First release.

- A Live remote script that logs what happens in a set as JSON lines: transport, clip and scene
  launches, clips added and removed, the notes of recorded and edited clips, device and mixer
  parameters, changes to tracks, scenes and devices, and the selection.
- A snapshot of the whole set at the start, and again when a track is added or removed.
- Optional TCP stream of the log that never blocks Live and is sent again from the first line
  on every new connection.
- Optional copy of the notes that arrive on the script's input port, as `midi` events.
- `install.sh` for macOS, and a self-check that runs the script against a fake Live API.

[0.2.1]: https://github.com/ktamas77/abledump/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ktamas77/abledump/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ktamas77/abledump/releases/tag/v0.1.0
