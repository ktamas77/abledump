# abledump

[![CI](https://github.com/ktamas77/abledump/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ktamas77/abledump/actions/workflows/ci.yml)

**A flight recorder for Ableton Live.**

abledump is a remote script that writes down what happens in a Live Set while you perform: which
clips you launched and when, what you recorded, the notes in the new clips, every knob and macro
you moved, and on a Mac every pad, key and button you pressed. The log is plain JSON lines, made so that an AI agent or your own script can rebuild the
performance in Arrangement View from the set's clips plus the log.

```jsonl
{"seq":3,"t":1797625042.0,"beat":0.0,"e":"song","prop":"is_playing","value":true}
{"seq":4,"t":1797625049.1,"beat":14.67,"e":"track","track":"t0","name":"Bass","prop":"fired_slot_index","value":0,"clip":"Bass A"}
{"seq":5,"t":1797625049.74,"beat":16.0,"e":"track","track":"t0","name":"Bass","prop":"playing_slot_index","value":0,"clip":"Bass A"}
{"seq":7,"t":1797625053.04,"beat":22.82,"e":"param","track":"t0","device":"0","device_name":"Acid Bass","param":"Filter Sweep","value":0.41}
{"seq":8,"t":1797625053.14,"beat":23.03,"e":"param","track":"t0","device":"0","device_name":"Acid Bass","param":"Filter Sweep","value":0.57}
{"seq":9,"t":1797625057.44,"beat":31.7,"e":"track","track":"t1","name":"Keys","prop":"arm","value":true}
{"seq":10,"t":1797625057.59,"beat":32.0,"e":"clip_added","track":"t1","slot":0,"name":"","is_recording":true,"looping":true,"loop_start":0.0,"loop_end":4.0,"start_marker":0.0,"end_marker":4.0,"muted":false,"color":1,"is_midi_clip":true,"length":4.0}
{"seq":13,"t":1797625065.53,"beat":48.4,"e":"notes","track":"t1","slot":0,"clip":"","notes":[[57,0.0,0.5,96,false],[60,0.5,0.25,101,false],[64,1.0,1.0,88,false]]}
```

Read top to bottom: playback starts, the clip "Bass A" is launched late in bar 4 and starts on the
bar line at beat 16, a macro is swept, a track is armed, a new clip is recorded into an empty slot,
and its notes are dumped when the recording ends.

## Why

Live can record a Session View performance into the Arrangement, but only if you armed it first.
abledump needs no arming. Open a set and it is logging, to a file that a program can read, and
optionally to another machine while you play.

## How it works

```mermaid
flowchart LR
    P[Push, mouse, any controller] --> L[Ableton Live]
    L -- "Live Object Model listeners" --> A[abledump]
    P -- "MIDI ports, on macOS" --> H[midi-helper] --> A
    A --> F[("~/abledump/*.jsonl")]
    F -- "TCP, replayed on reconnect" --> C["ablesim, or your own client"]
    F --> R["ablebuild, or an AI agent, rebuilds the arrangement"]
```

The script listens to Live, not to the controller, so it logs an action whatever caused it. It
runs inside Live as a Control Surface: one Python file, standard library only, no threads, and
nothing else to start before a show.

On macOS it also listens to the controllers. Live shows a script what changed in the set, not
which pad or key was pressed, so the script starts a small helper program that reads the Mac's
MIDI ports beside Live. See [What you play, recorded or not](#what-you-play-recorded-or-not).

## What it logs

- Clip launches: when the launch was pressed and when the clip really started
- Scene launches
- Clips added and removed, with their loop and marker settings
- The notes of every MIDI clip that is recorded, added or edited
- The file path of recorded audio clips
- Transport, tempo, time signature, record and overdub state
- Arm, mute, solo
- Volume, pan, sends and every device parameter, rack macros included
- Tracks, scenes and devices that are added, removed or moved
- A full snapshot of the set at the start, so the log can be read on its own
- On macOS, what every MIDI port sends: the pads, keys, buttons and encoders of a Push or any
  other controller, recorded or not, each line with the name of its port
- Which pitches the pads of a Drum Rack play, and the key and scale of the set

## Install

macOS, with [Homebrew](https://brew.sh):

    brew install ktamas77/tap/abledump
    abledump-link

or from a clone:

    git clone https://github.com/ktamas77/abledump
    sh abledump/install.sh

Either way the script finds your User Library, wherever you keep it, and links itself into
`Remote Scripts`. The link points at Homebrew's `opt` folder or at your clone, not at one version,
so `brew upgrade` or `git pull` is all an update needs. Restart Live afterwards, to be sure it
loads the new version.

Both also build `midi-helper`, the program that reads the MIDI ports, from `midi.swift` on your
Mac. That needs Apple's developer tools, which Homebrew has installed already
(`xcode-select --install` otherwise). After a `git pull` that changed `midi.swift`, run
`install.sh` again. Without the helper everything else is still logged.
On Windows, copy the inner `abledump` folder (the one with `__init__.py`) into
`Documents\Ableton\User Library\Remote Scripts`.

Restart Live, then choose **abledump** as a Control Surface in Settings > Link, Tempo & MIDI.
Leave Input and Output at None. On Windows, where there is no helper, Input is the way to log
[what you play without recording](#without-the-helper-the-input-port).

From then on every set you open gets its own log: `~/abledump/<date>-<time> <set name>.jsonl`.

- **Opening a set, or a new one.** Live stops the script and starts it again for the new set. The
  old log ends with an `end` line and a new file begins.
- **Closing the set or quitting Live.** The log ends with `end`.
- **Saving.** The same log goes on. A new name (the first save, or Save As) is logged as a `set`
  event, and when the log ends the file is renamed to carry the name the set has then.
- **Starting and stopping playback.** The same log goes on, with `song` events for `is_playing`.
- **Changing a Control Surface setting.** Live restarts every control surface script, so the log
  ends and a new one begins for the same set.
- **Plugging in a Push.** Live restarts the scripts then too: the same happened when a Push 3 was
  unplugged and plugged in again during a set. Its pads were in the new log.
- **A crash.** The log has no `end` line. The file is written every 100 ms, so at most the last
  tick is missing.

Developed and tested on Live 12.4 on macOS. On Windows the tests pass, but the script has not been
run in Live there. Live 11 has not been tried.

## What you play, recorded or not

abledump reads clips, so it has every note you record, with its pitch and its place in the clip.
What it cannot get from Live is the playing itself: a part you play over the running clips without
recording it reaches no clip, and Live tells a script neither which pad was pressed nor how hard.

On macOS the script therefore starts `midi-helper` when a set opens. The helper reads every MIDI
port of the Mac beside Live, which keeps using them as before, and the script logs each message
as a `midi` event:

```jsonl
{"seq":41,"t":1797696215.545,"beat":96.42,"e":"midi","port":"Ableton Push 3 Live Port","at":1797696215.524,"channel":5,"note":53,"velocity":59}
{"seq":42,"t":1797696215.645,"beat":96.63,"e":"midi","port":"Ableton Push 3 Live Port","at":1797696215.631,"channel":5,"pressure":88,"n":6}
{"seq":43,"t":1797696215.645,"beat":96.63,"e":"midi","port":"Ableton Push 3 Live Port","at":1797696215.633,"channel":5,"cc":74,"value":32,"n":4}
{"seq":44,"t":1797696215.745,"beat":96.85,"e":"midi","port":"Ableton Push 3 Live Port","at":1797696215.702,"channel":5,"note":53,"velocity":0}
```

- `port` is the name of the port the message came from, so a Push, a keyboard and a virtual port
  are told apart. A `ports` event lists the ports that are read, at the start and again when one
  is plugged in.
- `at` is when the port sent the message. `t` and `beat` are when the script wrote the line, at
  its next tick: up to 100 ms later, and 0.4 s at most in three sessions.
- Every note-on and note-off is logged. Of a stream of values (a controller, pressure, pitch bend)
  only the last one of each tick is, with `n`: how many messages it stands for.
- Clock and sysex are left out.

Nothing has to be set in Live: leave Input at None.

**What a Push 3 sends**, on its `Live Port`, as seen with Live 12.4:

| What you do | In the log |
|---|---|
| Press a pad | `note` 36 to 99 with `velocity`, on a channel from 1 to 15 that the press keeps until it ends. Pad 36 is the lower left one, and a row is 8 pads. |
| Press harder, slide | `pressure`, `cc` 74 and `bend` on the channel of that press. |
| Touch an encoder | `note` 0 to 10 on channel 0. |
| Turn an encoder | `cc` 71 to 78 on channel 0 for the eight above the display. The `value` is a step, not a position: 1 and up to the right, 127 and down to the left. What it changed in Live is a `param` event. |
| Touch the touch strip | `note` 12 and `bend` on channel 0. |
| Press a button | a `cc` of its own on channel 0, 127 when pressed and 0 when let go: 85 is Play and 86 is Record. |

**These are pad numbers, not pitches.** And what the hands do is not what Live records: with
Repeat on, 11 presses became 20 notes. A recorded clip has the notes as Live played them, in its
`notes` event; the `midi` lines add how they were played.

When eight pads were recorded into a clip, the log had both. Each recorded note had the velocity
of its pad, and began 0.02 to 0.06 beats (9 to 30 ms at 128 bpm) after the time that
[rule 6](#rebuilding-a-performance) gives for the pad.

### From pads to pitches

What a pad plays depends on the instrument of the selected track, which the `select` events
name.

**A Drum Rack.** In the device tree a Drum Rack has `pads`: the pitches of the sixteen pads it
shows, lowest first.

```jsonl
{"device":"0","name":"Kit","class":"DrumGroupDevice","pads":[52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67],"chains":[{"name":"Kick","in_note":52,"devices":[]}]}
```

- The sixteen pads in the lower left of the Push play them, row by row from the bottom: pad
  `36 + 8 * row + column` plays `pads[4 * row + column]`, with rows and columns from 0 to 3. In a
  rack that showed the pads from 52, pad 36 played pitch 52, pad 39 played 55, pad 44 in the row
  above played 56, and pad 63 in the fourth row played 67.
- When the rack shows other pads, as after the octave buttons, a `pads` event has the new
  sixteen.
- Each chain of the rack has `in_note`, the pitch that plays it, so a pitch has the name of its
  sound. An `in_note` of -1 is a chain that takes every note. Live has `in_note` from 12.3 on.
- A Drum Rack inside a Drum Rack has no pads of its own: its `pads` is empty, and the pads of
  the outer rack play it.
- This is the Push's standard drum layout. With 64 Pads or 16 Velocities the pads play other
  pitches, and the log does not say which layout is on.

**Any other instrument.** The pads are a layout of a scale. The log has the key and the scale,
in the `song` of a snapshot and as `song` events when they change: `root_note` (0 is C),
`scale_name`, `scale_intervals` (the scale's steps in semitones) and `scale_mode`. It does not
have the layout (in fourths, in thirds or in a row, in key or chromatic) or the octave: a Push
keeps those to itself. So the pitch of a pad is not in the log until that pad is recorded once.
Its note in the clip then has the velocity of the press and the time of rule 6, and the pad keeps
that pitch until the layout, the scale or the octave changes.

`ports` in [`config.json`](#stream-it-to-another-machine) chooses the ports: `true` for all of
them, a list like `["Push"]` for those whose names contain one of its entries, `false` for none.

Seen with a Push 3. A keyboard on a port of its own should be logged the same way, and has not
been tried.

### Without the helper: the Input port

On Windows, or with `"ports": false`, the script has only what Live gives it, and that is the
notes of one port:

1. In Settings > Link, Tempo & MIDI, set **Input** on the abledump row to the port your notes
   arrive on. Leave Output at None.
   - A keyboard or pad controller: its own port.
   - Push 3: there is no such port. The list offers the Push's User Port and External Port, not
     `FromPush`, and neither sends anything while you play the pads.
2. Play a note on an armed track. You should still hear it, and the log should get `midi` lines.

The script asks Live for a copy of every note-on and note-off on that port without consuming
them, so the track should still get the notes. These `midi` lines have no `port` and no `at`,
and only notes are logged: no pressure, pitch bend or controllers.

**This part has not yet been run in Live with a keyboard. Do step 2 before a set you care
about.** With the helper running, leave Input at None: a port that is also the Input has its
notes in the log twice, once with `port` and once without.

## Stream it to another machine

The file is always written. To also send it somewhere while you play, create
`~/abledump/config.json`:

```json
{"host": "192.168.1.20", "port": 9100}
```

and run any TCP listener on that machine:

    nc -lk 9100 >> dump.jsonl

[ablesim](https://github.com/ktamas77/ablesim) is such a listener: it draws a Push in the
browser, lit the way the set is, while you play.

The local file is the buffer. If the client is down or the network drops, nothing is lost: on
every new connection the script sends the file again from the first line, so a line with
`"seq":1` starts a fresh, complete copy. The script notices that a client has gone when it next
has an event to send, so a restarted client gets its copy at the next event. The copy comes as fast
as the client reads it: 22 MB, the log of a five-hour session, took half a second on one machine.

| Key | Default | Meaning |
|---|---|---|
| `host` | none | IP address of the client. Use an IP: a host name would make Live wait for DNS. |
| `port` | `9100` | TCP port of the client. |
| `params` | `true` | `true`: listen to every device parameter. `"top"`: skip devices inside rack chains. `false`: mixer only. |
| `driven_params` | `false` | `false`: a parameter that a macro or a Max for Live device moves is not logged, only the macro. `true`: it is, with one more line for each target of a macro. |
| `loaded_snapshot` | `true` | `true`: write a second snapshot once the set has loaded its values. `false`: only the one at the start. See [The set as it was loaded](#the-set-as-it-was-loaded). |
| `ports` | `true` | macOS. `true`: log what every MIDI port sends. A list, like `["Push", "Keys"]`, or one name: only the ports whose names contain one of these. `false`: none, and no helper is started. See [What you play, recorded or not](#what-you-play-recorded-or-not). |

The config is read when the script starts, which is when a set is opened or the Control Surface is
chosen. The stream is plain text, so keep it on a network you trust.

## Events

Every line has `seq` (a counter), `t` (Unix time), `beat` (song time in beats) and `e` (the event).

| `e` | Fields | Meaning |
|---|---|---|
| `session` | `version`, `live`, `set`, `path`, `config` | First line of a log. `version` is the abledump version that wrote it. |
| `snapshot` | `tempo`, `song`, `selected`, `scenes`, `tracks`, `loaded` | The whole set: at the start, again with `"loaded": true` once the set has its saved values, and when a return track is added or removed. |
| `tracks` | `order`, `added`, `removed` | Tracks were added, removed or moved: the ids of all tracks in their new order, each new track as in a snapshot, and the ids that are gone. |
| `song` | `prop`, `value` | Transport and song settings: `is_playing`, `tempo`, `record_mode` (Arrangement record), `session_record`, `metronome`, the key and scale (`root_note`, `scale_name`, `scale_intervals`, `scale_mode`) and more. |
| `track` | `track`, `name`, `prop`, `value`, `clip` | `fired_slot_index`: a launch was pressed (-2 is the stop button, -1 none). `playing_slot_index`: the clip in that slot started (-2 stopped, -1 Arrangement recording with no Session clip). Also `arm`, `mute`, `solo`, `name`. |
| `scene` | `scene`, `name`, `triggered` | A scene was launched. |
| `clip_added`, `clip_removed` | `track`, `slot`, clip properties | A clip appeared in a slot (recorded, duplicated, pasted) or left it. |
| `clip` | `track`, `slot`, clip properties | A clip changed: loop, markers, name, `is_recording` and more. |
| `notes` | `track`, `slot`, `clip`, `notes` | All notes of a MIDI clip that was added, recorded or edited, as `[pitch, start, duration, velocity, muted]` with times in beats on the clip's own timeline. The last one for a clip is its current state. |
| `param` | `track`, `device`, `device_name`, `param`, `value` | A parameter moved. `device` is `mixer` or a path: `0` is the track's first device, `0/2/1` is device 0, chain 2, device 1. A parameter that a macro moves is not logged, only the macro: see `driven_params`. |
| `params` | `changes` | More than 32 parameters changed within 100 ms: a set or a preset that loads, not a hand. Each change has the fields of a `param` event. |
| `scenes` | `scenes`, `clips` | Scenes were added, removed or moved: the new scene names and clip grid. |
| `devices` | `track`, `devices` | A track's devices changed: its new device tree. |
| `pads` | `track`, `device`, `pads` | A Drum Rack shows other pads: the pitches of the sixteen it shows now. See [From pads to pitches](#from-pads-to-pitches). |
| `select` | `track` or `scene` | The selection moved. Where it was before the first of these is the `selected` of the snapshot. |
| `midi` | `port`, `at`, `channel`, and `note` with `velocity`, `cc` with `value`, `pressure` (with `note` if it is for one key), `bend` or `program`; `n` | A MIDI port sent a message. Velocity 0 is note-off, `bend` is -8192 to 8191, channels count from 0. `n` is on everything but notes: the messages of that tick this line stands for. A line without `port` is a note from the script's own Input port. See [What you play, recorded or not](#what-you-play-recorded-or-not). |
| `ports` | `ports`, `spawn_ms` | The names of the MIDI ports that are read from now on. The first one, when the helper is started, has none yet and says in `spawn_ms` what starting it took. |
| `error` | `where`, `msg` | Something the script could not read. Logging goes on. |
| `set` | `name`, `path` | The set was saved under a new name. A first save gives two lines: the name, then the path. |
| `end` | `ticks` | Last line of a log: the set was closed, Live quit, or the script was restarted. `ticks` is how often Live called the script: ten times a second, less while it is busy. |

Tracks are `t0`, `t1`..., returns are `r0`..., and there is `master`. An id is a name, not a
position: the first snapshot numbers the tracks in set order, a track then keeps its id wherever
it moves, a new track gets the next number, and the id of a deleted track is not used again. The
newest `snapshot` or `tracks` event has the current order. Slots and scenes count from 0. In a
snapshot each track has its `id`, state, `mixer` parameters, `devices` tree and `clips` by slot,
and each parameter is `[name, value, min, max]`. A Drum Rack in the tree has `pads`, and its
chains have `in_note`. A device has its `type` as Live gives it: `instrument`, `audio_effect` or
`midi_effect`. The instrument is the device that the notes of its track play. A snapshot also has `selected`: the `track` and the `scene` that were
selected when it was taken. The selected track is the one a Push plays.

### The set as it was loaded

Live starts the script before a set has its saved values, both when Live starts with its default
set and when you open a set. The first snapshot then has every track, device and clip, with
values that are not the set's yet: a tempo of 120, macros at zero and still called `Macro 1`. The
saved values follow within seconds as `song` and `params` events.

Twenty ticks after the last of them abledump writes a second snapshot with `"loaded": true`. That
is the set as it was loaded. It has the fields of the first one, and `ticks`: how many ticks
after the start it came. A tick is 100 ms, or longer while Live is busy loading: the snapshot
came 4 seconds after a small set was opened, and 13 seconds after one of 23 tracks.

Only this snapshot has the values of plug-in parameters. While a set loads, Live reports no change
for them: in the set of 23 tracks the first snapshot had placeholders for 343 values of one
plug-in, and no event followed.

abledump knows a load by its parameter changes, and only in the first 50 ticks of a log. It cannot
tell them from a hand: a parameter that you move in those five seconds belongs to the load, and
is in the snapshot.

A log has no loaded snapshot when the set was open already (the Control Surface was chosen in a
running set, so the first snapshot is right), when no parameter changed in those first ticks, or
with `"loaded_snapshot": false`. The first snapshot with the `song` and `params` events applied in
order then gives the values, but not those of plug-in parameters. It does not give every name
either: an event has a macro under the name the set gave it, and the first snapshot has it as
`Macro 1`.

Live can also restart the script before a load is over. It does so nine seconds after it starts
when a Push is connected. That log ends without a loaded snapshot, and the log that follows
begins with the loaded values.

Parameters, tempo and clip settings are logged at most ten times a second. A parameter that only
follows automation is not logged, because that automation is already in the set.

## Rebuilding a performance

abledump records; it does not rebuild. [ablebuild](https://github.com/ktamas77/ablebuild) does:
it reads a log and the set you saved afterwards, and writes a new set with the performance in
Arrangement View. It takes the clips from the set, so **save the set when you are done**, before
you change anything else. Pads of a Drum Rack that you played without recording are in the new
set too: on tracks of their own after the others, switched off until you want them.

To read a log with your own code, or to let an agent do it, these are the rules:

1. The first `snapshot` says what each track id is, and each `tracks` event adds the tracks that
   came later. The snapshot with `"loaded": true` is the set as it was loaded. In a log without
   one, apply the `params` events of the first seconds to the first snapshot.
2. Each `playing_slot_index` event places that slot's clip on that track at `beat`, until the
   next one on the same track. -2 ends it.
3. `clip_added` and `notes` give the clips that did not exist in the saved set.
4. `param` events are automation breakpoints for that parameter. A `params` event is a load.
5. `song` events give tempo changes and when the transport stopped and started. `beat` can jump
   back when playback is restarted, so use `t` to order the parts.
6. `midi` events are the playing itself. A note was played at `at`, which is `t - at` seconds
   before the `beat` of its line: at beat `beat - (t - at) * tempo / 60` while the set plays.
   They say which pad or key, not which pitch: for what Live made of them, read the `notes` of
   the clips. For the pads of a Drum Rack the pitch follows from its `pads`: see
   [From pads to pitches](#from-pads-to-pitches). A Push plays the selected track: the `selected`
   of the snapshot, then each `select` after it. Its notes go to the device of that track whose
   `type` is `instrument`.

## Limits

- **Notes that are played but not recorded** are logged as the pads or keys that were pressed,
  not as pitches, and on macOS only. For a Drum Rack the pitches follow from its `pads`. For a
  melodic layout they do not: see [From pads to pitches](#from-pads-to-pitches). On Windows
  played notes are logged only if abledump has an Input port, which a Push 3 cannot give it. See
  [What you play, recorded or not](#what-you-play-recorded-or-not).
- **MIDI ports.** Pressure, slide, pitch bend and controllers are logged once a tick, not every
  message. Sysex is not logged, so neither is what Live draws on the Push's display and pads.
- **The helper.** macOS only, and built on your Mac when you install. If it cannot be started or
  ends, the log gets an `error` line and everything else is logged as before.
- **Modulated parameters.** A parameter that Live reports as taken over is not logged. A macro's
  target is one, as seen in Live. One that a Max for Live device controls should be another, which
  has not been tried. A parameter that is only modulated may still be logged ten times a second
  for as long as it moves. Set `params` to `"top"` or `false` if that fills the log.
- **Audio.** Recorded audio is not copied. The log has the path of the recorded file.

## What it costs

On a set with 130 devices and 3,656 parameters the script attaches 4,217 listeners in 51 ms when
the set opens. A set of 23 tracks with 34,072 parameters took 725 ms for 42,616 listeners. Each
`snapshot` event reports `listeners` and `bind_ms` for your set. After that it
runs only when something changes, plus a tick every 100 ms that writes the file and feeds the
stream. Network sends never block: if the client is slow or gone, Live does not wait for it.

A client that connects late gets the log so far, and a tick begins no further send after 5 ms. In
Live, with a client on the same Mac and a log of 22 MB, that was 6 ticks of 2.4 ms at most.

The loaded snapshot reads the set once more, a few seconds after it opened, and attaches nothing.
Its `bind_ms` is the time that took: 32 ms in the first of those sets and 444 ms in the second.

Adding a track attaches listeners to that track only, and the `tracks` event reports `listeners`
and `bind_ms` for it: 9 ms for a track with 1,059 of them. Up to 0.2.1 the whole set was bound again each time, which took 580 ms in
a set that had grown to 15 tracks. Adding or removing a return track still binds the whole set,
because every track gets or loses a send. Set `params` to `"top"` or `false` if you notice it.

Adding a scene binds every clip slot again, and adding a device binds that track's devices again.
The `scenes` and `devices` events report `listeners` and `bind_ms` too: 2 ms and 34 ms in a set of
4 tracks and 101 scenes.

The helper for the MIDI ports was started in 1 to 3 ms, and Live did not wait for more: the
script reads what the helper has printed at each tick and never waits for it. The helper took
7 MB of memory and half a percent of one core while pads were played. It ends when the log ends,
and by itself if Live is gone. Pads are what fills a log: a press on a Push 3 wrote 2 to 3 KB,
most of it the `pressure` and slide lines of every tick it was held, and 34 presses in a minute
wrote 120 KB. A list in `ports` that leaves the port out, or `false`, stops that.

## What is in a log

Track, clip, scene and device names, the path of the set and of recorded audio files,
everything you played into clips, and on macOS the names of the Mac's MIDI ports and what they
sent, a virtual port that another program writes to included. It stays on your machine unless you set `host`. abledump
uploads nothing: to keep logs in a cloud, sync `~/abledump` with the tool you already use.

## Related projects

Two programs read what abledump writes:

- [ablebuild](https://github.com/ktamas77/ablebuild) rebuilds a performance in Arrangement View from a log and the saved set:
  every clip where it played, every control you moved as automation, and the pads of a Drum
  Rack that you played without recording. One Python file.
- [ablesim](https://github.com/ktamas77/ablesim) is a 3D Push in the browser that plays along with the set, live from the
  stream or replayed from a log. Its pads show the clip grid or the Drum Rack you play, as the
  Push does. Its background is transparent, for OBS.

Both run their tests on
[a sample log](https://github.com/ktamas77/ablesim/blob/main/samples/abledump-0.7.jsonl): a
session of five minutes with a Push 3 as abledump 0.7 wrote it, with every name made up. It
shows what a log looks like without recording one.

## Development

    python3.11 -m unittest discover -s tests

runs the tests: the script against a fake Live API, the stream against real TCP sockets, and the
MIDI ports with a small script in the helper's place. They need nothing but Python. On a Mac
where `install.sh` has built the helper, one more test starts the real one. Live 12 embeds Python 3.11. Changes are listed in
[CHANGELOG.md](CHANGELOG.md).

CI runs the tests on Linux, macOS and Windows, builds the helper on macOS, and lints with `ruff check`, `ruff format --check`,
`shellcheck` and `actionlint`.

A release is made by a pull request that raises `__version__` and adds the entry to
`CHANGELOG.md`. Once it is merged and the tests have passed on `main`, CI makes the tag and the
[GitHub release](https://github.com/ktamas77/abledump/releases), with the changelog entry as
its notes.

What is planned and what is still to be checked in Live is in [ROADMAP.md](ROADMAP.md).

Pull requests are welcome. The maintainer reviews and merges them by hand.

## License

[MIT](LICENSE)
