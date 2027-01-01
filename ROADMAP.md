# Roadmap

What is planned, and what is written but has not yet been seen working in Live.

## To check in Live

These parts are covered by tests against a fake Live API. A ticked one has also been seen in Live,
on the date it gives.

- [ ] **Notes played without recording, through the Input port, with a keyboard.** Give the
      abledump Control Surface the keyboard's Input port, play, and see that the track still
      sounds and that `midi` events arrive. The README has the steps under
      [Without the helper: the Input port](README.md#without-the-helper-the-input-port).
- [x] **Notes played without recording, through the Input port, with Push 3.** Not possible this
      way. Seen on 2026-12-19 with 0.4.0 and Live 12.4: the Input list of a Control Surface offers
      the Push's User Port and External Port, not `FromPush`, and neither sent anything while pads
      were played. The MIDI ports of 0.6.0 are the way.
- [x] **The MIDI ports, with a Push 3 (0.6.0).** Seen on 2026-12-19 with Live 12.4 on macOS. Live's
      Python started the helper in 1 to 3 ms, five times, and Live went on as before: the Push
      played, and a clip was recorded from it. The `ports` event named five ports half a second
      to three seconds later. Pads, pressure, slide, encoders, the touch strip and buttons came
      as `midi` lines of the Push's Live Port: more than 800 lines in a minute. A line was written at most
      0.4 s after its message, and no line was out of order.
      Eight pads that were recorded were in the log twice, as `midi` lines and as the clip's
      `notes`: the velocities were the same, pads 60, 53, 46, 39, 63, 54, 45 and 36 were pitches
      64, 61, 58, 55, 67, 62, 57 and 52 of a Drum Rack, and each note began 0.02 to 0.06 beats
      after the time worked out for its pad.
      When Live restarted the script, the old helper ended and one new helper ran.
- [x] **The stream with more than 1,023 files open (0.8.1).** Seen on 2027-01-01 with Live 12.4 on
      macOS, started with 1,100 files open, so that the stream's socket was number 1295 and 1294.
      0.8.0 sent 0 bytes and logged ten errors a second. 0.8.1 sent the whole log, 338,008 bytes
      of 338,008, and logged no error. The client had each line, the ones for playing, stopping
      and a new track too. The client was then stopped twice while the song played, once by SIGTERM
      and once by SIGKILL, and came back: the script was connected again within 3.6 s and 1.5 s, on
      sockets numbered 1130, and sent the whole log again, with the track that was added while the
      client was gone.
- [x] **Sending the log so far to a client that connects late (0.8.1).** Seen on 2027-01-01 with
      Live 12.4 on macOS, with a log of 22 MB, the client restarted while the song played. With the
      limit of 5 ms the log was sent in 0.5 s: 6 ticks, 2.4 ms at most for each. With one send a
      tick, as in 0.8.0, it took 35.5 s: 337 ticks, 0.4 ms at most. The song went on evenly both
      times: its beats stayed within 20 ms of a straight line. Not tried: a client on another machine.
- [x] **A Push that is unplugged and plugged in again (0.6.0).** Seen on 2026-12-19: Live
      restarted the script when the Push was back, so a new log began, and pads played after
      that were in it. The helper of the old log had the first messages of the returning Push
      before it ended.
- [x] **The pads of a Drum Rack (0.7.0).** Seen on 2026-12-19 with a Push 3: a rack that showed
      the pads from 68 recorded 68, 71, 80 and 83 for pads 36, 39, 60 and 63. Octave Up gave one
      `pads` event, from 84, in the tick of the button, and the same pads then recorded 84, 87,
      96 and 99. Octave Down gave one `pads` event too, a tenth of a second after the button.
      A Drum Rack inside a Drum Rack had empty `pads`. The outer rack had them, its one chain had
      an `in_note` of -1, and its pads recorded 36, 39, 48 and 51, then 52 after Octave Up and 36
      after Octave Down. There was no `error` line. Not tried: a Drum Rack inside an Instrument
      Rack, and the layouts 64 Pads and 16 Velocities.
- [x] **The scale (0.7.0).** Seen on 2026-12-19: the first snapshot had `scale_intervals` as a
      list and `scale_mode`. Choosing Minor on the Push gave a `song` event for `scale_name` and
      one for `scale_intervals`, and Major gave both again. Live also called the listener of
      `scale_intervals` when a clip began to record and when it ended, the scale unchanged. A
      `song` event is now logged only when the value changed, and those lines were gone.
- [x] **The selection and the device types in a snapshot (0.8.0).** Seen on 2026-12-19 with Live
      12.4: the snapshot of a new set had the main track and scene 0 as `selected`, and the
      snapshot of a set that was opened had the track that its file marks as selected. Two Drum
      Racks had the `type` `instrument`, a MIDI Effect Rack `midi_effect` and four Audio Effect
      Racks `audio_effect`. No `error` line.
- [ ] **The MIDI ports, with a keyboard or another controller (0.6.0).** It should be logged like
      the Push, under the name of its port. Not yet tried.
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
      Since its 0.2.0 it also places what was played on the pads of a Drum Rack without
      recording, from the `midi` and `pads` events, the `selected` track and the `type` of a
      device.
- [ ] **Where a playing clip is when the log begins.** The first snapshot says which clip plays on
      a track, not how far into its loop it is. ablebuild places such a clip from its start.
- [ ] **Reading a large set in parts.** The loaded snapshot reads the whole set in one tick:
      444 ms in a set of 23 tracks, 13 s after it was opened.
- [ ] **The notes of the clips that are already in the set.** Today `notes` come only for a clip
      that is recorded, added or edited while the log runs. In a log of 2026-12-24 none of the 111
      MIDI clips that were in the set at the start had notes, and all 25 that were added later
      did. So a visualizer that draws the notes of a playing clip has none for most clips.
      **Important: weigh the pros and cons before building it, above all with large sets.**
  - *For:* a reader has the notes of every clip from the start. By its code, ablebuild would also
    know what a clip held before its first edit. Today that edit's notes stand for all of it.
  - *Against, Live's time:* the script runs inside Live, and Live waits for it. A set with 435
    MIDI clips already takes 0.7 to 0.9 s to bind (`bind_ms`), and this comes on top. How long
    `get_notes_extended` takes for one clip has not been measured.
  - *Against, in the middle of a set:* Live restarts the script when a Push is plugged in again,
    so the whole set would be read again while it plays. Seen on 2026-12-24: the script started
    again three times within 18 minutes of one session, with a `bind_ms` of 148 to 326 in a set
    of up to 112 MIDI clips.
  - *Against, the log:* about 180 KB for 435 clips, beside a snapshot of 1.2 MB. That is an
    estimate from the 1,378 `notes` lines logged so far (428 bytes on average, 8.9 KB at most).
    Every new connection gets it again. A set with long, dense clips has more.
  - *Ways to do it:* all clips after the loaded snapshot, a few per tick, the playing ones first;
    or a clip's notes when it is first launched, which costs nothing for clips that are never
    played but reads at the moment of the launch; and a setting to turn it off.
  - *Measure first, not during a show:* the time per clip and the longest tick, in a small set, in
    the one with 435 clips and in a larger one.
- [x] **Everything done on the Push.** In 0.6.0, on macOS: a helper program reads the Push's own
      MIDI port (`Ableton Push 3 Live Port`) beside Live, and every other port. The script cannot
      read a port itself, because Live's Python has no `ctypes`, but it can start a program.
- [x] **Pitches for the pads of a Drum Rack.** In 0.7.0: the rack's `pads` are the pitches of
      the sixteen pads it shows.
- [ ] **Pitches for the pads of a melodic layout.** A `midi` line has the pad, and the pitch
      depends on the scale, the layout and the octave chosen on the Push. The log has the scale.
      The layout and the octave are the Push's own, and no script can read them: Live 12 runs a
      Push 3 from a program of its own (`Push3.app`), not from a script. A reader can
      learn them from pads that were recorded: each gives one pad and its pitch. Or the pitches
      can be had as played: a track that sends its MIDI to a virtual port, which the helper
      reads like any other. Neither has been tried.
- [ ] **The MIDI ports on Windows.** The helper is written for macOS.

## Possible later

Ideas, not decided and not promised. **Each needs a closer look before it is built:** what it is
good for, and what it costs Live in a large set. Live 12.4.17 has the names of these properties in
its program. None of them has been read from abledump yet.

- [ ] **Where a clip is in its loop, each time the log describes a clip that plays**
      (`playing_position`). This is the planned item about the start of a log, and more: a clip
      that is copied to a new scene while it plays may go on in the middle of its loop, and the log
      does not say where.
  - *To find out:* what Live gives for an unwarped clip, and for a clip on a stopped song.
- [ ] **All of a note:** its chance to play (`probability`), velocity range (`velocity_deviation`)
      and `release_velocity`. Today a note has its pitch, start, length, velocity and mute. The
      saved set has the rest, except for a clip that was deleted before the set was saved: 10 and
      11 of the clips that were played in two long logs.
  - *To find out:* how much longer the `notes` lines get. A value could be left out when it is
    the default.
- [ ] **The mixer inside racks:** volume, pan, mute and solo of each chain, which includes the
      single pads of a Drum Rack. Today only the devices in a chain are logged.
  - *To find out:* how many listeners that adds and what it does to `bind_ms`. A Drum Rack can
    have a chain for each of its pads.
- [ ] **The crossfader**, and the side each track is on (`crossfade_assign`).
  - *To find out:* whether anyone who uses abledump uses it.
- [ ] **How loud each track is** (`output_meter_level`), for a visualizer that follows the sound
      and not only the notes. Off unless the config asks for it.
  - *To find out:* what reading it costs Live at every tick, and how much it adds to a log. One
    line a tick for all tracks would be 36,000 lines an hour.
- [ ] **Live's CPU load** (`average_process_usage`, `peak_process_usage`), to tell whether a crackle
      came from overload. Read once a second, and logged as one line every five seconds with the
      average and the highest peak of those seconds, so that a short peak is not missed. That is 720
      lines or some 60 KB an hour, where a long log grew by 8 MB an hour.
  - *To find out:* how often Live renews these numbers, and whether they rise when the audio really
    drops out.

### For ablebuild

What the log has already, and ablebuild does not use. Found with five long logs on 2027-01-01.

- [x] **Clips that start in a new scene.** In ablebuild 0.2.1. When a scene is captured, the log has
      the launch first and the clip up to 0.4 s later, in the `scenes` event (once, 3 s later).
      ablebuild dropped such a launch, and the track was silent until its next one: 1 to 10 % of
      what played in six of eight logs. All of it is back. One launch is still without a clip: that
      clip was gone again before the log had the new scene.
  - *Where in its loop such a clip starts:* it plays on from where it was. Checked on 2027-01-01 in
    Live 12.4.17: after a scene was captured, captured again, and one above it deleted, Live's own
    playing position still counted from the first launch, as it does in ablebuild.
- [ ] **Pitches of melodic pads, learned from the log.** See the planned item above. Two long logs
      had 1,163 and 1,544 such notes, the largest part of what a rebuilt set lacks.
  - *To find out:* for how many of them a recorded pad gives the layout and the octave of that
    moment.
- [ ] **Automation that was recorded into Session clips.** The saved set has it.

## Not planned

- **Uploading logs.** abledump writes a file and can stream it to one TCP client. To keep logs in a
  cloud, sync `~/abledump` with the tool you already use.

## Related projects

- [ablebuild](https://github.com/ktamas77/ablebuild) rebuilds a performance in Arrangement View from a log and the saved set,
  with the pads of a Drum Rack that were played without recording.
- [ablesim](https://github.com/ktamas77/ablesim) is a 3D Push in the browser that plays along with the set, in Session and
  in Note mode.
