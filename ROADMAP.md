# Roadmap

What is planned, and what is written but has not yet been seen working in Live.

## To check in Live

These parts are covered by tests against a fake Live API. They have not yet run in Live itself.

- [ ] **Notes played without recording.** Give the abledump Control Surface an Input port, play,
      and see that the track still sounds and that `midi` events arrive. With Push 3 the port to
      try is `FromPush`. Open questions: does the Input list offer that port, do the pads still
      sound, and are the logged notes pitches or pad numbers. The README has the steps under
      [Notes you play without recording](README.md#notes-you-play-without-recording).
- [ ] **The `set` event.** Save a set under a new name while abledump runs. The log should get a
      `set` line, and the file should carry the new name once the log has ended.
- [ ] **Adding a track (0.3.0).** The `tracks` event reports `bind_ms`. It should stay about the
      same however large the set is. In 0.2.1 it was 580 ms in a set of 15 tracks.
- [ ] **A set that loads (0.3.0).** Start Live with a set. The changes of the first seconds should
      come as a few `params` events, not as hundreds of `param` lines.

## Planned

- [ ] **A reader that rebuilds the performance.** Turn a log into a timeline: which clip played on
      which track, from which beat to which. That is what the log is for, and it is the only real
      test that the log is complete. A second step writes the timeline into the Arrangement. The
      rules are in the README under
      [Rebuilding a performance](README.md#rebuilding-a-performance).

## Not planned

- **Uploading logs.** abledump writes a file and can stream it to one TCP client. To keep logs in a
  cloud, sync `~/abledump` with the tool you already use.

## Related projects

Both are in progress:

- [ablebuild](https://github.com/ktamas77/ablebuild)
- [ablesim](https://github.com/ktamas77/ablesim)
