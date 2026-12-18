"""Self-check: drives the remote script with a fake Live API.

Run with the Python that Live embeds:  python3.11 test_abledump.py
The fake accepts any listener name, so this checks the logic, not that Live has each property.
"""

import glob
import json
import os
import socket
import sys
import tempfile
import time
import types


class Obj:
    """A fake LOM object: attributes, add_/remove_<prop>_listener, and set() to change one and notify."""

    def __init__(self, **attrs):
        self.__dict__.update(attrs)
        self.listeners = {}

    def __getattr__(self, name):
        if name.startswith("add_") and name.endswith("_listener"):
            return lambda cb: self.listeners.setdefault(name[4:-9], []).append(cb)
        if name.startswith("remove_") and name.endswith("_listener"):
            return lambda cb: self.listeners[name[7:-9]].remove(cb)
        raise AttributeError(name)

    def set(self, prop, value):
        setattr(self, prop, value)
        self.fire(prop)

    def fire(self, prop):
        for cb in list(self.listeners.get(prop, [])):
            cb()

    def count(self):
        return sum(len(cbs) for cbs in self.listeners.values())


class FakeControlSurface:
    def __init__(self, c_instance):
        self._c_instance = c_instance

    def update_display(self):
        pass

    def build_midi_map(self, midi_map_handle):
        pass

    def disconnect(self):
        pass

    def show_message(self, message):
        pass


forwarded = []
live = types.ModuleType("Live")
live.Application = types.SimpleNamespace(
    get_application=lambda: types.SimpleNamespace(
        get_major_version=lambda: 12, get_minor_version=lambda: 4, get_bugfix_version=lambda: 17
    )
)
live.MidiMap = types.SimpleNamespace(forward_midi_note=lambda *args: forwarded.append(args))
surface = types.ModuleType("ableton.v2.control_surface")
surface.ControlSurface = FakeControlSurface
sys.modules.update(
    {
        "Live": live,
        "ableton": types.ModuleType("ableton"),
        "ableton.v2": types.ModuleType("ableton.v2"),
        "ableton.v2.control_surface": surface,
    }
)
import abledump  # noqa: E402


def param(name, value=0.5, automation_state=0):
    return Obj(name=name, value=value, min=0.0, max=1.0, automation_state=automation_state)


def clip(name, notes=()):
    c = Obj(
        name=name,
        is_midi_clip=True,
        is_recording=False,
        length=4.0,
        looping=True,
        loop_start=0.0,
        loop_end=4.0,
        start_marker=0.0,
        end_marker=4.0,
        muted=False,
        color=1,
        notes=list(notes),
    )
    c.get_notes_extended = lambda *args: [
        Obj(pitch=p, start_time=s, duration=d, velocity=v, mute=False) for p, s, d, v in c.notes
    ]
    return c


def slot(c=None):
    return Obj(has_clip=c is not None, clip=c)


def track(name, slots=(), devices=()):
    return Obj(
        name=name,
        color=0,
        has_midi_input=True,
        is_foldable=False,
        can_be_armed=True,
        arm=False,
        mute=False,
        solo=False,
        fired_slot_index=-1,
        playing_slot_index=-2,
        clip_slots=list(slots),
        devices=list(devices),
        mixer_device=Obj(volume=param("Volume", 0.85), panning=param("Pan"), sends=[]),
    )


def main():
    abledump.HOME = tempfile.mkdtemp()
    abledump.NOTES_QUIET_S = 0
    abledump.RETRY_S = 0
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    server.setblocking(False)
    with open(os.path.join(abledump.HOME, "config.json"), "w") as f:
        json.dump({"host": "127.0.0.1", "port": server.getsockname()[1]}, f)

    macro, inner, automated = param("Macro 1"), param("Decay"), param("Cutoff", automation_state=1)
    rack = Obj(
        name="Rack",
        class_name="InstrumentGroupDevice",
        parameters=[macro, automated],
        can_have_chains=True,
        chains=[Obj(name="Chain", devices=[Obj(name="Operator", class_name="Operator", parameters=[inner])])],
    )
    bass = track("Bass", [slot(clip("Bass A")), slot()], [rack])
    drums = track("Drums", [slot(), slot()])
    song = Obj(
        name="demo",
        file_path="/tmp/demo.als",
        current_song_time=0.0,
        tempo=120.0,
        is_playing=False,
        tracks=[bass, drums],
        return_tracks=[],
        master_track=track("Master"),
        scenes=[Obj(name="A", is_triggered=False), Obj(name="B", is_triggered=False)],
        view=Obj(selected_track=bass, selected_scene=None),
    )
    s = abledump.create_instance(Obj(song=lambda: song, handle=lambda: 7))

    def events(kind=None):
        if not s._log.file.closed:
            s.update_display()
        with open(s._log.path) as f:
            log = [json.loads(line) for line in f]
        return [e for e in log if kind in (None, e["e"])]

    # start: a session line, then a snapshot of the whole set
    assert [e["e"] for e in events()] == ["session", "snapshot"]
    assert events("session")[0]["version"] == abledump.__version__
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "CHANGELOG.md")) as f:
        assert "## [%s]" % abledump.__version__ in f.read()  # a release changes both
    snap = events("snapshot")[0]
    assert snap["scenes"] == ["A", "B"] and [t["id"] for t in snap["tracks"]] == ["t0", "t1", "master"]
    assert snap["tracks"][0]["clips"]["0"]["name"] == "Bass A"
    assert snap["tracks"][0]["devices"][0]["chains"][0]["devices"][0]["device"] == "0/0/0"
    assert snap["tracks"][0]["mixer"][0] == ["Volume", 0.85, 0.0, 1.0]

    # a clip launch is logged at once, with the song time and the clip's name
    song.current_song_time = 16.0
    bass.set("fired_slot_index", 0)
    bass.set("playing_slot_index", 0)
    fired, playing = events("track")
    assert (fired["prop"], fired["value"]) == ("fired_slot_index", 0)
    assert (playing["track"], playing["clip"], playing["beat"]) == ("t0", "Bass A", 16.0)
    song.set("is_playing", True)
    assert events("song")[-1] == {**events("song")[-1], "prop": "is_playing", "value": True}

    # a twisted macro is logged once per tick with its last value; a parameter that follows automation is not
    for value in (0.1, 0.2, 0.3):
        macro.set("value", value)
    inner.set("value", 0.9)
    automated.set("value", 0.7)
    params = events("param")
    assert [(e["device"], e["param"], e["value"]) for e in params] == [("0", "Macro 1", 0.3), ("0/0/0", "Decay", 0.9)]
    bass.mixer_device.volume.set("value", 0.5)
    assert events("param")[-1]["device"] == "mixer"

    # a clip recorded into an empty slot: clip_added, then its notes once recording is over
    take = clip("take", [(60, 0.0, 0.5, 100.0)])
    take.is_recording = True
    drums.clip_slots[0].clip = take
    drums.clip_slots[0].set("has_clip", True)
    take.notes.append((64, 1.0, 0.25, 90.0))
    take.set("is_recording", False)
    added = events("clip_added")[0]
    assert (added["track"], added["slot"], added["is_recording"]) == ("t1", 0, True)
    assert events("notes")[-1]["notes"] == [[60, 0.0, 0.5, 100, False], [64, 1.0, 0.25, 90, False]]
    assert events("clip")[-1]["is_recording"] is False
    take.fire("notes")  # a note dump is due, but the clip is deleted first: nothing is left to dump
    drums.clip_slots[0].set("has_clip", False)
    assert events()[-1]["e"] == "clip_removed" and events("clip_removed")[0]["slot"] == 0 and take.count() == 0

    # the set is saved under a name: logged, since nothing restarts
    song.name, song.file_path = "demo 2", "/tmp/demo 2.als"
    assert events("set") == [{**events("set")[0], "name": "demo 2", "path": "/tmp/demo 2.als"}]

    # a new scene: the clip grid is logged again and the new slots are watched
    song.scenes.append(Obj(name="C", is_triggered=False))
    for t in (bass, drums):
        t.clip_slots.append(slot())
    song.fire("scenes")
    assert events("scenes")[0]["scenes"] == ["A", "B", "C"]
    bass.clip_slots[2].clip = clip("Bass C")
    bass.clip_slots[2].set("has_clip", True)
    assert events("clip_added")[-1]["slot"] == 2
    song.scenes[2].set("is_triggered", True)
    assert events("scene")[-1] == {**events("scene")[-1], "scene": 2, "name": "C", "triggered": True}

    # a device added: that track's devices are logged again, old listeners replaced, not doubled
    wet = param("Dry/Wet")
    bass.devices.append(Obj(name="Reverb", class_name="Reverb", parameters=[wet]))
    bass.fire("devices")
    assert [d["name"] for d in events("devices")[0]["devices"]] == ["Rack", "Reverb"]
    assert macro.count() == 1 and wet.count() == 1
    wet.set("value", 0.25)
    assert events("param")[-1]["device_name"] == "Reverb"

    # a track added: everything is bound again and a new snapshot logged
    song.tracks.append(track("Lead"))
    song.fire("tracks")
    assert [t["name"] for t in events("snapshot")[-1]["tracks"]] == ["Bass", "Drums", "Lead", "Master"]
    assert macro.count() == 1

    # notes that arrive on the input port: note-off becomes velocity 0
    s.build_midi_map(1)
    assert len(forwarded) == 16 * 128 and forwarded[0] == (7, 1, 0, 0, False)
    s.receive_midi_chunk([(0x91, 60, 100), (0x81, 60, 64)])
    assert [(e["channel"], e["note"], e["velocity"]) for e in events("midi")] == [(1, 60, 100), (1, 60, 0)]

    # a failing object becomes an error event and the logging goes on
    broken = clip("broken")
    broken.get_notes_extended = lambda *args: 1 / 0
    s._notes_soon("t0", 9, broken)
    assert "ZeroDivisionError" in events("error")[0]["msg"]
    assert [e["seq"] for e in events()] == list(range(1, len(events()) + 1))

    # the TCP client gets the whole file; after a reconnect it gets it again from the first line.
    # The file is longer than one send, and the client closes its sending side at once, as `nc`
    # does when it has no terminal: that is not a hang-up.
    s._log.write({"e": "pad", "pad": "x" * 200000})

    def receive(want):
        conn, data, deadline = None, b"", time.time() + 5
        while len(data) < want and time.time() < deadline:
            s.update_display()
            try:
                if not conn:
                    conn = server.accept()[0]
                    conn.setblocking(False)
                    conn.shutdown(socket.SHUT_WR)
                data += conn.recv(1 << 20)
            except BlockingIOError:
                pass
        return conn, data

    conn, data = receive(s._log.size)
    assert data == open(s._log.path, "rb").read()
    conn.close()
    song.set("is_playing", False)
    conn, data = receive(s._log.size)
    assert data == open(s._log.path, "rb").read() and data.startswith(b'{"seq":1,')

    # disconnect removes every listener
    s.disconnect()
    everything = [song, song.view, bass, drums, rack, macro, inner, wet, *song.scenes, *bass.clip_slots]
    assert sum(o.count() for o in everything) == 0
    assert events("end")
    # the file carries the start time and the name the set had at the end
    assert (
        os.path.basename(s._log.path).endswith(" demo 2.jsonl")
        and os.listdir(abledump.HOME).count(os.path.basename(s._log.path)) == 1
        and len(glob.glob(os.path.join(abledump.HOME, "*.jsonl"))) == 1
    )
    print("ok: %d events" % len(events()))


if __name__ == "__main__":
    main()
