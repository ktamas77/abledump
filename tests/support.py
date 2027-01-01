"""What the tests share: a fake Live API, builders for a fake set, and a base test case.

The fake accepts any listener name, so the tests check the script's logic, not that Live has
each property.
"""

import json
import os
import socket
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class Obj:
    """A fake LOM object: attributes, add_/remove_<prop>_listener, and set() to change one and notify."""

    def __init__(self, **attrs):
        self.__dict__.update(attrs)
        self.listeners = {}

    def __getattr__(self, name):  # only reached for a name that is not an attribute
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


class Deaf(Obj):
    """An object that refuses listeners, as the LOM does for a property that cannot be observed."""

    def __getattr__(self, name):
        if name.startswith("add_"):
            raise RuntimeError("this property cannot be listened to")
        return super().__getattr__(name)


class FakeControlSurface:
    def __init__(self, c_instance):
        self._c_instance = c_instance
        self.messages = []

    def update_display(self):
        pass

    def build_midi_map(self, midi_map_handle):
        pass

    def disconnect(self):
        pass

    def show_message(self, message):
        self.messages.append(message)


forwarded = []  # the arguments of every Live.MidiMap.forward_midi_note call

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

# --- builders for a fake set ----------------------------------------------


def param(name, value=0.5, automation_state=0):
    return Obj(name=name, value=value, min=0.0, max=1.0, automation_state=automation_state)


def clip(name="", notes=(), **attrs):
    """A MIDI clip. notes: (pitch, start, duration, velocity)."""
    c = Obj(
        **{
            "name": name,
            "is_midi_clip": True,
            "is_recording": False,
            "length": 4.0,
            "looping": True,
            "loop_start": 0.0,
            "loop_end": 4.0,
            "start_marker": 0.0,
            "end_marker": 4.0,
            "muted": False,
            "color": 1,
            "notes": list(notes),
            **attrs,
        }
    )
    c.get_notes_extended = lambda *args: [
        Obj(pitch=p, start_time=s, duration=d, velocity=v, mute=False) for p, s, d, v in c.notes
    ]
    return c


def audio_clip(name="", **attrs):
    return Obj(
        **{
            "name": name,
            "is_midi_clip": False,
            "is_recording": False,
            "length": 8.0,
            "looping": True,
            "loop_start": 0.0,
            "loop_end": 8.0,
            "start_marker": 0.0,
            "end_marker": 8.0,
            "muted": False,
            "color": 2,
            "pitch_coarse": 0,
            "gain": 0.4,
            "warping": True,
            "file_path": "/audio/take.wav",
            **attrs,
        }
    )


def slot(c=None):
    return Obj(has_clip=c is not None, clip=c)


def device(name, parameters=(), chains=None):
    """chains: a list of chains makes it a rack."""
    d = Obj(name=name, class_name=name, parameters=list(parameters), can_have_chains=chains is not None)
    if chains is not None:
        d.chains = list(chains)
    return d


def chain(name, devices=()):
    return Obj(name=name, devices=list(devices))


def pads(first):
    return [Obj(note=note) for note in range(first, first + 16)]


def drum_rack(name="Drum Rack", first=36, parameters=(), chains=()):
    """A Drum Rack whose pad view shows the sixteen pads from the pitch `first`."""
    d = device(name, parameters, chains=list(chains))
    d.can_have_drum_pads = True
    d.visible_drum_pads = pads(first)
    d.view = Obj(drum_pads_scroll_position=first // 4)
    return d


def scroll(rack, first):
    """The pad view moves to other pads. Live then calls both listeners."""
    rack.visible_drum_pads = pads(first)
    rack.fire("visible_drum_pads")
    rack.view.set("drum_pads_scroll_position", first // 4)


def track(name, slots=(), devices=(), sends=(), **attrs):
    return Obj(
        **{
            "name": name,
            "color": 0,
            "has_midi_input": True,
            "is_foldable": False,
            "can_be_armed": True,
            "arm": False,
            "mute": False,
            "solo": False,
            "fired_slot_index": -1,
            "playing_slot_index": -2,
            "clip_slots": list(slots),
            "devices": list(devices),
            "mixer_device": Obj(volume=param("Volume", 0.85), panning=param("Pan"), sends=list(sends)),
            **attrs,
        }
    )


def scene(name):
    return Obj(name=name, is_triggered=False)


def song(tracks=(), returns=(), scenes=("A", "B"), **attrs):
    return Obj(
        **{
            "name": "demo",
            "file_path": "/sets/demo.als",
            "current_song_time": 0.0,
            "tempo": 120.0,
            "is_playing": False,
            "tracks": list(tracks),
            "return_tracks": list(returns),
            "master_track": track("Master"),
            "scenes": [scene(name) for name in scenes],
            "view": Obj(selected_track=None, selected_scene=None),
            **attrs,
        }
    )


def demo():
    """A small set, with names for its parts.

    Bass: a rack (a macro, a parameter that follows automation, a chain with one device) and a
    clip in the first of two slots. Drums: two empty slots. One return track. Scenes A and B.
    """
    d = types.SimpleNamespace()
    d.macro, d.automated, d.inner = param("Macro 1"), param("Cutoff", automation_state=1), param("Decay")
    d.operator = device("Operator", [d.inner])
    d.chain = chain("Chain", [d.operator])
    d.rack = device("Rack", [d.macro, d.automated], chains=[d.chain])
    d.send = param("A Reverb", 0.0)
    d.bass_clip = clip("Bass A", [(36, 0.0, 0.5, 100.0)])
    d.bass = track("Bass", [slot(d.bass_clip), slot()], [d.rack], sends=[d.send])
    d.drums = track("Drums", [slot(), slot()])
    d.reverb = track("Reverb")
    d.song = song([d.bass, d.drums], [d.reverb])
    return d


def reachable(obj, seen=None):
    """Every fake object that can be reached from obj."""
    seen = {} if seen is None else seen
    if isinstance(obj, Obj) and id(obj) not in seen:
        seen[id(obj)] = obj
        for name, value in vars(obj).items():
            if name != "listeners":
                for item in value if isinstance(value, list) else [value]:
                    reachable(item, seen)
    return list(seen.values())


def listeners(obj):
    """How many listeners are attached to obj and to everything below it."""
    return sum(o.count() for o in reachable(obj))


# --- the clock and the stream's client -------------------------------------


class Clock:
    """Stands in for the time module inside the script, so that a test can move time."""

    def __init__(self):
        self.now = 1_800_000_000.0

    def time(self):
        return self.now

    perf_counter = time

    def strftime(self, fmt):
        return time.strftime(fmt, time.localtime(self.now))


def free_port():
    """A port that nothing listens on."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_until(condition, timeout=10):
    deadline = time.time() + timeout
    while not condition():
        if time.time() > deadline:
            raise AssertionError("timed out")
        time.sleep(0.001)


class Client:
    """The receiving end of the stream: listens, and reads what the script sends."""

    def __init__(self, port=0, half_close=False):
        self.half_close = half_close  # close our sending side at once, as `nc` does without a terminal
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", port))
        self.server.listen()
        self.server.setblocking(False)
        self.port = self.server.getsockname()[1]
        self.conn = None
        self.data = b""  # what the current connection has received

    def poll(self):
        try:
            if self.conn is None:
                self.conn = self.server.accept()[0]
                self.conn.setblocking(False)
                self.data = b""
                if self.half_close:
                    self.conn.shutdown(socket.SHUT_WR)
            self.data += self.conn.recv(1 << 20)
        except BlockingIOError:
            pass

    def read(self, pump, want, timeout=10):
        """Call pump until one connection has brought `want` bytes. Returns what it brought."""
        deadline = time.time() + timeout
        while len(self.data) < want and time.time() < deadline:
            pump()
            self.poll()
            time.sleep(0.001)
        return self.data

    def drop(self):
        """Hang up, as a client that was stopped. The next connection starts with nothing."""
        self.conn.close()
        self.conn, self.data = None, b""

    def close(self):
        if self.conn:
            self.conn.close()
        self.server.close()


# --- the base test case ----------------------------------------------------


REAL_HELPER = abledump.HELPER  # the helper as install.sh builds it, if this checkout has it


class FakePorts:
    """In place of the helper: each call of lines() gives the next batch of the lines it was made with."""

    def __init__(self, *batches):
        self.batches = list(batches)
        self.names = {}
        self.proc = Obj(poll=lambda: None, returncode=None)
        self.closed = False

    def lines(self):
        return [line.split(" ") for line in (self.batches.pop(0) if self.batches else [])]

    def close(self):
        self.closed = True


class Case(unittest.TestCase):
    """A temporary ~/abledump, a clock that stands still, and no waiting for notes or retries."""

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = home.name
        self.clock = Clock()
        self.set("HOME", self.home)
        self.set("HELPER", os.path.join(self.home, "no-helper"))  # no test starts the real one by chance
        self.set("NOTES_QUIET_S", 0)
        self.set("RETRY_S", 0)
        self.set("time", self.clock)
        forwarded.clear()

    def set(self, name, value):
        """Give a module-level name of the script another value for this test."""
        patcher = mock.patch.object(abledump, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def crowd(self):
        """Open files until the next one is numbered above 1023, as in a Live that has that many files open."""
        try:
            import resource
        except ImportError:
            self.skipTest("Windows gives sockets numbers of another kind")
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if soft < 2048:
            resource.setrlimit(resource.RLIMIT_NOFILE, (2048, hard))
            self.addCleanup(resource.setrlimit, resource.RLIMIT_NOFILE, (soft, hard))
        number = 0
        while number < 1023:
            number = os.open(os.devnull, os.O_RDONLY)
            self.addCleanup(os.close, number)

    def client(self, **kwargs):
        client = Client(**kwargs)
        self.addCleanup(client.close)
        return client

    def log(self, host=None, port=9100, name="log.jsonl"):
        """A Log on its own, without the script."""
        log = abledump.Log(os.path.join(self.home, name), host, port)
        self.addCleanup(lambda: log.file.closed or log.close())
        return log

    def start(self, set_=None, **config):
        """Start the script on a fake set. config goes into config.json."""
        if config:
            with open(os.path.join(self.home, "config.json"), "w") as f:
                json.dump(config, f)
        self.song = set_ if set_ is not None else song()
        self.script = abledump.create_instance(Obj(song=lambda: self.song, handle=lambda: 7))
        self.addCleanup(lambda: self.script._log.file.closed or self.script.disconnect())
        return self.script

    def tick(self):
        self.script.update_display()

    def events(self, kind=None):
        """The log after one more tick. kind: only the events of that type."""
        if not self.script._log.file.closed:
            self.tick()
        return self.logged(kind)

    def logged(self, kind=None):
        """The log as the last tick left it, for a test that counts its ticks."""
        with open(self.script._log.path) as f:
            log = [json.loads(line) for line in f]
        return [e for e in log if kind in (None, e["e"])]

    def last(self, kind):
        return self.events(kind)[-1]

    def assertFields(self, event, **fields):
        """The event has these fields with these values. It may have more."""
        self.assertEqual({name: event.get(name) for name in fields}, fields)
