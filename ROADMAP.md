# Roadmap

What is planned, and what is written but has not yet been seen working in Live.

## To check in Live

These parts are covered by tests against a fake Live API. They have not yet run in Live itself.

- [ ] **Notes played without recording.** Give the abledump Control Surface an Input port, play,
      and see that the track still sounds and that `midi` events arrive. With Push 3 the port to
      try is `FromPush`. Open questions: does the Input list offer that port, do the pads still
      sound, and are the logged notes pitches or pad numbers. The README has the steps under
      [Notes you play without recording](README.md#notes-you-play-without-recording).
- [x] **The `set` event.** Seen on 2026-12-19 with 0.2.1: saving an unsaved set gave two `set`
      lines a second apart, first the name and then the path, and the file carried the new name
      once the log had ended. Opening another set ended that log and began a new one, named after
      the set.
- [ ] **Adding a track (0.3.0).** The `tracks` event reports `bind_ms`. It should stay about the
      same however large the set is. In 0.2.1 it was 580 ms in a set of 15 tracks.
- [ ] **A set that loads (0.3.0).** Open a set. The changes of the first seconds should come as a
      few `params` events. With 0.2.1 a set of 23 tracks wrote 12,005 `param` lines in one second,
      six seconds after it was opened, and 3,874 of them repeated a value the log already had.

- [ ] **The loaded snapshot (0.4.0).** Open a set, and start Live with its default set. A second
      `snapshot` with `"loaded": true` should follow the `params` events, with the set's own tempo
      and values. Its `ticks` and `bind_ms` say whether the wait of two seconds and the window of
      a minute fit, and what the reading costs in a large set. Compare it with the first snapshot
      to see what else a loading set changes without an event.

## Planned

- [x] **A reader that rebuilds the performance.** This is [ablebuild](https://github.com/ktamas77/ablebuild), a project of its own.
      It was made with a real log of 96 minutes and writes the performance into the Arrangement.
- [ ] **Where a playing clip is when the log begins.** The first snapshot says which clip plays on
      a track, not how far into its loop it is. ablebuild places such a clip from its start.

## Not planned

- **Uploading logs.** abledump writes a file and can stream it to one TCP client. To keep logs in a
  cloud, sync `~/abledump` with the tool you already use.

## Related projects

- [ablebuild](https://github.com/ktamas77/ablebuild) rebuilds a performance in Arrangement View from a log and the saved set.
- [ablesim](https://github.com/ktamas77/ablesim) is a 3D Push in the browser that plays along with the set.
