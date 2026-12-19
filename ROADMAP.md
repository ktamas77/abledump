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

## Planned

- [x] **A reader that rebuilds the performance.** This is [ablebuild](https://github.com/ktamas77/ablebuild), a project of its own.
      It was made with a real log of 96 minutes and writes the performance into the Arrangement.
- [ ] **Where a playing clip is when the log begins.** The first snapshot says which clip plays on
      a track, not how far into its loop it is. ablebuild places such a clip from its start.
- [ ] **Parameters that a macro drives.** Turning a macro logs the macro and each of its targets:
      110 moves of one macro gave 110 more lines for its target. A target also moves when the
      macro follows automation, and is then logged though nobody moved it. To do: skip a
      parameter that Live reports as driven, once it is known which property says so.
- [ ] **Timing for `scenes` and `devices` events.** They rebind every clip slot or a track's
      devices and report no `bind_ms`, so the pause of adding a scene is not known.
- [ ] **The selection of a new track.** It is logged as `"track": null`, because the selection
      changes before the track has its id.
- [ ] **How many ticks a log had.** The `end` event should say, to show when Live stopped calling
      the script.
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
