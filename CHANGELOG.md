# Changelog

Changes to abledump, newest first. Versions follow [semantic versioning](https://semver.org).

## [0.8.1] - 2027-01-01

### Fixed

- The stream works in a Live that has more than a thousand files open. There the log was written
  and the client got nothing, and each tick logged an `error` event with `filedescriptor out of
  range in select()`, ten a second. It was seen in 8 logs of one day on which many sets were
  opened one after another.
  The script now asks the system with `poll()`, which takes a socket of any number. Windows still
  uses `select()`, which has no such limit there.

### Changed

- A client that connects gets the log so far much sooner. A tick sent 64 KB and no more, so a
  client that restarted late in a long set was half a minute behind: 35.5 s for a log of 22 MB,
  measured in Live. A tick now goes on until the client's buffer is full or 5 ms are over, and the
  same log takes 0.5 s.

## [0.8.0] - 2026-12-19

### Added

- A snapshot has `selected`: the `track` and the `scene` that were selected when it was taken.
  Until now a log only had the selection once it moved, so a reader did not know which track the
  first notes of a set were played on.
- A device in the tree has its `type`: `instrument`, `audio_effect` or `midi_effect`, as Live
  gives it. A reader can now tell which device of a track its notes play.

## [0.7.0] - 2026-12-19

What the pads of a Push play.

### Added

- A Drum Rack in a snapshot or in a `devices` event has `pads`: the pitches of the sixteen pads it
  shows. A `pads` event follows when it shows other pads. With the `midi` events of 0.6.0 this
  gives the pitch of a pad that was played on a Drum Rack and not recorded: the sixteen pads in
  the lower left of a Push play them row by row.
- Each chain of a Drum Rack has `in_note`, the pitch that plays it, so a pitch has the name of its
  sound.
- `scale_intervals` and `scale_mode` in the `song` of a snapshot and as `song` events, beside
  `root_note` and `scale_name`: the key and the scale that a melodic layout of the pads follows.

### Changed

- A `song` event is logged only when the value changed. Live reports the scale again for every
  clip that begins or ends recording, which gave `scale_intervals` lines with nothing changed.

## [0.6.0] - 2026-12-19

What is played on a Push 3 or any other controller, recorded or not. macOS only.

### Added

- On macOS the script reads the Mac's MIDI ports beside Live and logs what they send as `midi`
  events: notes, controllers, pressure, pitch bend and program changes. Each has `port`, the name
  of the port it came from, and `at`, when the port sent it. This is how the pads, buttons and
  encoders of a Push 3 get into the log: Live gives a Control Surface no port that carries them.
  A note is logged each time. A stream of values is logged once a tick, with its last value and
  `n`, the number of messages.
- `midi-helper`, the program that reads the ports. The script starts it when a set opens and stops
  it when the log ends. `install.sh` builds it from `abledump/midi.swift`, which needs Apple's
  developer tools. Without it, everything else is logged as before.
- A `ports` event with the names of the ports that are read: when the helper has started, and
  when a port is plugged in.
- `ports` in `config.json`: `true` for every port (the default), a list of parts of port names,
  or `false` to start no helper.

### Changed

- With the helper running, the Input of the abledump Control Surface should stay at None. A
  `midi` line from that port still has only `channel`, `note` and `velocity`, and no `port`.

## [0.5.0] - 2026-12-19

Found in a session in Live with a Push 3.

### Added

- `driven_params` in `config.json`. Set it to `true` to log parameters that a macro or a Max for
  Live device moves, as every version before this one did.
- `scenes` and `devices` events report `listeners` and `bind_ms`, as `snapshot` and `tracks` do:
  what adding a scene or a device cost.
- The `end` event reports `ticks`: how often Live called the script while the log ran. Live calls
  it less often while it is busy.

### Changed

- A parameter that a macro or a Max for Live device moves is no longer logged. Turning a macro
  wrote a line for the macro and one more for each of its targets, and a target was also logged
  when its macro only followed automation. The macro's own move is still logged, and snapshots
  have every value.
- The selected track is logged on the next tick, at most 100 ms later, and once if it changed
  several times in that tick.
- A load can begin only in the first 50 ticks of a log, where it was 600. Live does not call the
  script while a set loads, so every load seen in Live was there on the first tick. With 600, a
  macro turned in the first minute after the script was restarted in an open set counted as a
  load, and gave a snapshot marked `"loaded": true`.

### Fixed

- The selection of a track that was just added was logged as `"track": null`. Live selects a new
  track before the script has given it an id.

## [0.4.0] - 2026-12-19

### Added

- The set as it was loaded. Live starts the script before a set has its saved values, so the
  first `snapshot` has every track and device with values that are not the set's yet: a tempo of
  120, macros at zero and under their default names. The values arrive seconds later as `params`
  events. Two seconds after the last of them abledump now writes a second `snapshot`, marked
  `"loaded": true`, with the set as it was loaded: the default set when Live starts, or the set
  you open. It only reads the set, and the listeners stay as they are.
- `loaded_snapshot` in `config.json`, `true` by default. `false` gives the log of 0.3.0.

### Changed

- A return track that is added or removed no longer skips the rest of that tick.

## [0.3.0] - 2026-12-18

The log format changes in two places, so a reader should look at `version` in the `session` line.

### Changed

- A track keeps its id for the whole log. `t3` is the same track wherever it moves, and the id of
  a deleted track is not used again. Before, ids were positions, and they shifted when a track
  was added or removed.
- Adding, removing or moving a track is logged as a `tracks` event: the new order, the new tracks
  in full, and the ids that are gone. Before, it wrote a new `snapshot` of the whole set. A
  return track that is added or removed still does.
- More than 32 parameter changes in one tick are logged as one `params` event with a list of
  changes. That many at once is a set or a preset that loads, not a hand.

### Fixed

- Live froze for a moment each time a track was added, and longer the larger the set was: 42 ms
  with 3 tracks, 580 ms with 15. The script took its listeners off the whole set and put them
  back. It now attaches to the new track only.
- A parameter whose listener is called while its value stays the same is not logged. That was 448
  of 10,106 parameter lines in a 96-minute set.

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

[0.8.1]: https://github.com/ktamas77/abledump/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/ktamas77/abledump/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/ktamas77/abledump/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/ktamas77/abledump/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/ktamas77/abledump/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ktamas77/abledump/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/ktamas77/abledump/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/ktamas77/abledump/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ktamas77/abledump/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ktamas77/abledump/releases/tag/v0.1.0
