# Roadmap

What is planned, and what is written but has not yet been seen working in Live.

## To check in Live

These parts are covered by tests against a fake Live API. A ticked one has also been seen in Live,
on the date it gives.

- [ ] **Notes played without recording, with a keyboard.** Give the abledump Control Surface the
      keyboard's Input port, play, and see that the track still sounds and that `midi` events
      arrive. The README has the steps under
      [Notes you play without recording](README.md#notes-you-play-without-recording).
- [x] **Notes played without recording, with Push 3.** Not possible this way. Seen on 2026-12-19
      with 0.4.0 and Live 12.4: the Input list of a Control Surface offers the Push's User Port
      and External Port, not `FromPush`, and neither sent anything while pads were played. See
      "Everything done on the Push" below.
- [x] **The `set` event.** Seen on 2026-12-19 with 0.2.1: saving an unsaved set gave two `set`
      lines a second apart, first the name and then the path, and the file carried the new name
      once the log had ended. Opening another set ended that log and began a new one, named after
      the set.
- [x] **Adding a track (0.3.0).** Seen on 2026-12-19 with 0.4.0: the `tracks` event had a
      `bind_ms` of 9 for a track with 1,059 listeners, in a set of 5 tracks. In 0.2.1 it was
      580 ms in a set of 15 tracks. Not yet measured in a large set.
- [x] **A set that loads (0.3.0).** Seen on 2026-12-19 with 0.4.0: the load came as two `params`
      events, with 67 and 620 changes in a set of 5 tracks and 1,298 and 6,791 in one of 23. With
      0.2.1 that set wrote 12,005 `param` lines, and 3,874 of them repeated a value the log
      already had.
- [x] **The loaded snapshot (0.4.0).** Seen on 2026-12-19. It came 3.9 s after a set of 5 tracks
      was opened and 13.2 s after one of 23, each time with a `ticks` of 22: Live calls the script
      less often while it loads, so twenty quiet ticks took 2.0 s and 5.9 s. Reading the set took
      32 ms and 444 ms. What it has that the first snapshot and the events do not: the set's
      names for 24 and 435 macros, and 20 and 343 values of a plug-in, for which Live reported no
      change. When Live started with a Push connected, it restarted the script 9 s after the
      start, before a loaded snapshot; the log that followed began with the loaded values.
- [x] **Recording a clip from the Push.** Seen on 2026-12-19 with 0.4.0: the clip, its notes and
      its final length were logged.
- [x] **Parameters that a macro drives (0.5.0).** Seen on 2026-12-19: 80 moves of a macro gave 80
      lines, none for its target. With 0.4.0, 110 moves gave 110 more lines for the target. Live
      reports such a target as not enabled (`is_enabled`).
- [ ] **Parameters that a Max for Live device drives (0.5.0).** They should be skipped like a
      macro's targets. Not yet tried.
- [x] **Timing for `scenes` and `devices` events (0.5.0).** Seen on 2026-12-19 in a set of 4 tracks
      and 101 scenes: a `bind_ms` of 2 for a new scene and of 34 for a new device. Not yet
      measured in a large set.
- [x] **The selection of a new track (0.5.0).** Seen on 2026-12-19: logged with the track's id,
      after the `tracks` event. Before, it was `"track": null`.
- [x] **A load begins only in the first 50 ticks (0.5.0).** Seen on 2026-12-19: a macro turned
      20 s after the script was restarted in an open set gave no loaded snapshot, where the wait
      of 600 ticks had given one. A new set still got its loaded snapshot, on tick 22.
- [x] **Ticks in the `end` event (0.5.0).** Seen on 2026-12-19: 774 ticks in 84 s of a running
      set, and 6 ticks in the first 5.7 s after Live started. So Live hardly calls the script
      while it starts, and that is why a log that ends there has no loaded snapshot.

## Planned

- [x] **A reader that rebuilds the performance.** This is [ablebuild](https://github.com/ktamas77/ablebuild), a project of its own.
      It was made with a real log of 96 minutes and writes the performance into the Arrangement.
- [ ] **Where a playing clip is when the log begins.** The first snapshot says which clip plays on
      a track, not how far into its loop it is. ablebuild places such a clip from its start.
- [ ] **Reading a large set in parts.** The loaded snapshot reads the whole set in one tick:
      444 ms in a set of 23 tracks, 13 s after it was opened.
- [ ] **Everything done on the Push.** The Push 3's own MIDI port (`Ableton Push 3 Live Port`) can
      be read by another program while Live uses it. It carries every pad with its pad number,
      velocity, pressure and slide, each pad on a channel of its own, and the encoder touches,
      encoder turns and buttons. Pad numbers, not pitches: in a Drum Rack pads 36 to 39 were
      pitches 52 to 55 and pads 44 and 45 were 56 and 57. What the hands do is not what Live
      records: with Repeat on, 11 presses became 20 notes. The script cannot read the port,
      because Live's Python has no `ctypes`, so this needs a program beside Live.

## Not planned

- **Uploading logs.** abledump writes a file and can stream it to one TCP client. To keep logs in a
  cloud, sync `~/abledump` with the tool you already use.

## Related projects

- [ablebuild](https://github.com/ktamas77/ablebuild) rebuilds a performance in Arrangement View from a log and the saved set.
- [ablesim](https://github.com/ktamas77/ablesim) is a 3D Push in the browser that plays along with the set.
