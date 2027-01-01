"""abledump: a Live remote script that logs what happens in a set, as JSON lines.

It listens to the Live Object Model, so it sees an action whatever caused it
(Push, mouse, another controller). Every event is appended to
~/abledump/<start time> <set name>.jsonl. With "host" set in ~/abledump/config.json the
same file is also streamed over TCP: the file is the buffer, and every new
connection gets it again from the first line.
"""

import json
import os
import select
import socket
import time

import Live
from ableton.v2.control_surface import ControlSurface

__version__ = "0.8.1"  # also in CHANGELOG.md

HOME = os.path.expanduser("~/abledump")
DEFAULTS = {
    "host": None,  # IP of the machine that collects the stream. An IP: a name would block Live on DNS.
    "port": 9100,
    "params": True,  # True: every device parameter. "top": not inside rack chains. False: mixer only.
    "loaded_snapshot": True,  # log the set again once it has loaded its values: see LOAD_WAIT
    "driven_params": False,  # also log a parameter that a macro or a Max for Live device moves
    "ports": True,  # MIDI ports to read with the helper: True for all, a list of parts of their names, or False
}
RETRY_S = 3  # seconds between connection attempts
SEND_S = 0.005  # a tick begins no further send after this long: Live waits for it, and a new client for the log so far
# The program that reads MIDI ports for us, built from midi.swift by install.sh. Live gives a
# script one input port and no Push, and its Python cannot open a port itself.
HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "midi-helper")
NOTES_QUIET_S = 1.0  # a clip's notes are dumped once they have not changed for this long
# More parameter changes than this in one tick are logged as one "params" event: a set or a preset
# that loads, not a hand. ponytail: a fixed count. In a 96-minute set a hand moved 22 at most (a
# macro with many targets), and a set that loaded moved 88 and 768. Count per device if one
# control ever drives more than this.
BURST = 32
# Live starts the script before a set has its saved values: the first snapshot has every track and
# device, with values that are not the set's yet (a tempo of 120, macros at 0). The values come
# seconds later as parameter changes, in parts. Once they have been quiet for LOAD_QUIET ticks the
# set is logged again, as it was loaded.
# ponytail: a load is known by its parameter changes, so a set that loads without one (an empty
# set) keeps its first snapshot, and a hand that moves a parameter in the first LOAD_WAIT ticks of
# a log looks like a load. The numbers are from Live, which does not call the script while a set
# loads: in three loads (5 and 23 tracks, 1.2 to 6.5 s after the start) the first tick already had
# the first part, and the second tick the rest. With a wait of 600 ticks, a macro that was turned
# 40 s after the script had been restarted in an open set gave a loaded snapshot. The snapshot
# says how many ticks it came after, to set these by if a set ever needs more.
LOAD_WAIT = 50  # ticks in which a load can begin
LOAD_QUIET = 20  # ticks without a parameter change that end a load: two seconds, more while Live is busy

# Changes of these are logged the moment they happen.
SONG_PROPS = (
    "is_playing",
    "record_mode",
    "session_record",
    "overdub",
    "arrangement_overdub",
    "back_to_arranger",
    "metronome",
    "loop",
    "signature_numerator",
    "signature_denominator",
    "clip_trigger_quantization",
    "root_note",
    "scale_name",
    "scale_mode",
    "scale_intervals",
    "groove_amount",
)
TRACK_PROPS = {  # by kind of track: t = track, r = return, m = master
    "t": ("name", "mute", "solo", "arm", "fired_slot_index", "playing_slot_index"),
    "r": ("name", "mute", "solo"),
    "m": ("name",),
}
CLIP_PROPS = ("name", "is_recording", "looping", "loop_start", "loop_end", "start_marker", "end_marker", "muted")
AUDIO_CLIP_PROPS = ("pitch_coarse", "gain", "warping")
CLIP_INFO = CLIP_PROPS + AUDIO_CLIP_PROPS + ("color", "is_midi_clip", "length", "file_path")


def get(obj, name, default=None):
    """An LOM property that may not exist for this object (arm on a group track, gain on a MIDI clip)."""
    try:
        return getattr(obj, name)
    except Exception:
        return default


TYPES = {1: "instrument", 2: "audio_effect", 4: "midi_effect"}  # Device.type, as the Live Object Model numbers it


def device_type(device):
    """What Live says a device is: instrument, audio_effect or midi_effect. None if it does not say."""
    try:
        return TYPES.get(int(device.type))
    except Exception:
        return None


def same(a, b):
    """Are these the same Live object? Live compares them by what they stand for, deleted ones too."""
    try:
        return a == b
    except Exception:  # an object that refuses is no object of ours
        return False


def props(obj, names):
    return {name: value for name in names if (value := get(obj, name)) is not None}


def song_props(song):
    """The song's properties, for the log. Live gives scale_intervals as a vector: a list here."""
    found = props(song, SONG_PROPS)
    if "scale_intervals" in found:
        found["scale_intervals"] = list(found["scale_intervals"])
    return found


def load_config(path):
    config = dict(DEFAULTS)
    try:
        with open(path) as f:
            config.update(json.load(f))
    except FileNotFoundError:
        pass
    except ValueError as e:  # a broken config must not stop the logging
        config["config_error"] = str(e)
    return config


def log_path(stamp, set_name):
    """~/abledump/<start time>.jsonl, with the set's name after the time once the set has one."""
    return os.path.join(HOME, stamp + (" " + set_name.replace("/", "-") if set_name else "") + ".jsonl")


def ready(sock):
    """Can the socket be read, and can it be written? Never waits."""
    if not hasattr(select, "poll"):  # Windows, where select() takes a socket of any number
        readable, writable, _ = select.select([sock], [sock], [], 0)
        return bool(readable), bool(writable)
    # Elsewhere select() refuses a socket numbered above 1023, and Live can have that many files open.
    poll = select.poll()
    poll.register(sock, select.POLLIN | select.POLLOUT)
    events = sum(event for _, event in poll.poll(0))
    # Once the client has closed its sending side macOS reports POLLHUP in place of POLLOUT. Sending still works.
    hup = select.POLLHUP | select.POLLERR
    return bool(events & (select.POLLIN | hup)), bool(events & (select.POLLOUT | hup))


class Log:
    """The JSONL file, and the optional TCP stream of that file."""

    def __init__(self, path, host=None, port=9100):
        self.path = path
        self.file = open(path, "ab")
        self.size = self.file.tell()  # bytes in the file
        self.seq = 0
        self.addr = (host, port) if host else None
        self.sock = None
        self.sent = 0  # bytes of the file that the current connection has got
        self.retry_at = 0.0

    def write(self, event):
        self.seq += 1
        line = json.dumps({"seq": self.seq, **event}, separators=(",", ":"), default=str).encode() + b"\n"
        self.file.write(line)
        self.size += len(line)

    def pump(self):
        """Flush the file and send the client what it has not got yet. Never blocks: Live's main thread calls it."""
        self.file.flush()
        if not self.addr:
            return
        try:
            if self.sock is None:
                if time.time() < self.retry_at:
                    return
                self.retry_at = time.time() + RETRY_S
                self.sent = 0
                self.sock = socket.socket()
                self.sock.setblocking(False)
                if hasattr(socket, "SO_NOSIGPIPE"):  # writing to a closed peer must not signal Live
                    self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_NOSIGPIPE, 1)
                self.sock.connect_ex(self.addr)
            error = self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            if error:  # refused, reset, broken pipe: where every system reports a dead connection
                raise OSError(error, os.strerror(error))
            readable, writable = ready(self.sock)
            if readable:
                # Drop what the client sends. An empty read is no hang-up: it only says that the client
                # will send nothing, and `nc` started without a terminal says so at once.
                self.sock.recv(4096)
            if writable and self.sent < self.size:
                with open(self.path, "rb") as f:
                    f.seek(self.sent)
                    until = time.perf_counter() + SEND_S
                    while data := f.read(65536):
                        sent = self.sock.send(data, getattr(socket, "MSG_NOSIGNAL", 0))
                        self.sent += sent
                        if sent < len(data) or time.perf_counter() >= until:
                            break
        except BlockingIOError:  # its buffer is full: the next tick goes on from here
            pass
        except OSError:  # refused, reset, unreachable: reconnect later and replay from the first line
            if self.sock:
                self.sock.close()
            self.sock = None

    def close(self):
        self.pump()
        self.file.close()
        if self.sock:
            self.sock.close()


class Ports:
    """The helper that reads MIDI ports, and what it has printed. See midi.swift for the lines."""

    def __init__(self, names):
        import subprocess  # here: a Live whose Python lacks it still logs everything else

        self.proc = subprocess.Popen(
            [HELPER, *names],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            close_fds=False,  # Python then starts it without forking Live. The helper closes what it inherits.
        )
        self.fd = self.proc.stdout.fileno()
        os.set_blocking(self.fd, False)
        self.rest = b""  # the start of a line that has not ended yet
        self.names = {}  # the helper's number for a port -> the port's name

    def lines(self):
        """The lines printed since the last call, each as its words. Never blocks."""
        try:
            while data := os.read(self.fd, 65536):
                self.rest += data
        except BlockingIOError:
            pass  # that was all for now
        *lines, self.rest = self.rest.split(b"\n")
        return [line.decode(errors="replace").split(" ") for line in lines]

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(0.5)
        except Exception:
            pass  # it also ends by itself once Live is gone
        self.proc.stdout.close()


class Abledump(ControlSurface):
    def __init__(self, c_instance):
        super().__init__(c_instance)
        self._song = c_instance.song()
        self._subs = {}  # group -> [(object, property, callback)]: the LOM listeners we added
        # track id -> track, in the set's order. Ids: t0.. tracks, r0.. returns, master. A track keeps
        # its id for the whole log, wherever it moves, and the id of a deleted track is not used again.
        self._tracks = {}
        self._made = {"t": 0, "r": 0}  # how many ids of each kind were given out
        # What the next tick looks at again: "all", "tracks", "scenes", a track id (its devices), or
        # "select" (the selected track).
        self._dirty = set()
        self._pending = {}  # readers of chatty properties, held back so each is logged once per tick
        self._notes_due = {}  # (track id, slot) -> (time, clip): clips whose notes are to be dumped
        self._reading = False  # a snapshot is being read from a set that is listened to already
        self._ports = None  # the helper that reads MIDI ports, while it runs
        self._ticks = 0
        os.makedirs(HOME, exist_ok=True)
        config = load_config(os.path.join(HOME, "config.json"))
        self._params = config["params"]
        self._driven = config["driven_params"]
        self._load_wait = LOAD_WAIT if config["loaded_snapshot"] else 0  # ticks left for a load to begin
        self._load_quiet = 0  # ticks left until the load that began is over
        self._set = (get(self._song, "name"), get(self._song, "file_path"))  # both "" until the set is saved
        self._stamp = time.strftime("%Y%m%d-%H%M%S")
        self._log = Log(log_path(self._stamp, self._set[0]), config["host"], config["port"])
        app = Live.Application.get_application()
        self.emit(
            "session",
            version=__version__,
            started=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            live="%d.%d.%d" % (app.get_major_version(), app.get_minor_version(), app.get_bugfix_version()),
            set=self._set[0],
            path=self._set[1],
            config=config,
        )
        self._try("bind", self._bind_all)
        self._try("ports", self._start_ports, config["ports"])
        self.show_message("abledump: logging to " + self._log.path)

    def disconnect(self):
        self._unwatch()
        if self._ports:
            self._try("ports", self._ports.close)
        self._try("set", self._check_set)
        self.emit("end", ticks=self._ticks)
        self._log.close()
        path = log_path(self._stamp, self._set[0])
        if path != self._log.path:  # the set got its name, or a new one, while we logged
            try:
                os.rename(self._log.path, path)
                self._log.path = path
            except OSError:
                pass
        super().disconnect()

    def emit(self, event, **fields):
        self._log.write(
            {
                "t": round(time.time(), 3),
                "beat": round(get(self._song, "current_song_time", 0.0), 4),
                "e": event,
                **fields,
            }
        )

    def _check_set(self):
        """Log the set's name when it changes. Polled every tick: saving a set restarts nothing."""
        named = (get(self._song, "name"), get(self._song, "file_path"))
        if named != self._set and named[0] is not None:
            self._set = named
            self.emit("set", name=named[0], path=named[1])

    def _try(self, where, fn, *args):
        """Run fn. A failure becomes an "error" event, so one bad object cannot stop the logging."""
        try:
            return fn(*args)
        except Exception as e:
            self.emit("error", where=where, msg=repr(e))

    # --- listeners ---------------------------------------------------------

    def _watch(self, group, obj, prop, fn):
        """Call fn when obj.prop changes. The listener is filed under group, for _unwatch."""

        def callback():
            self._try(prop, fn)

        if self._reading:
            return
        try:
            getattr(obj, "add_%s_listener" % prop)(callback)
            self._subs.setdefault(group, []).append((obj, prop, callback))
        except Exception as e:
            self.emit("error", where="watch " + prop, msg=repr(e))

    def _unwatch(self, group=""):
        """Remove the listeners of a group and of the groups below it. "" removes all."""
        if self._reading:
            return
        for key in [k for k in self._subs if not group or k == group or k.startswith(group + "/")]:
            for obj, prop, callback in self._subs.pop(key):
                try:
                    getattr(obj, "remove_%s_listener" % prop)(callback)
                except Exception:
                    pass  # the object is gone, and its listeners with it

    def _later(self, read):
        """For a property that changes many times a second: read() runs once, on the next tick.

        It logs the property itself, or returns a parameter change for the tick to log.
        """
        self._pending[id(read)] = read

    # --- the set -----------------------------------------------------------

    def _bind_all(self):
        """Listen to everything in the set, and log a snapshot of it."""
        started = time.time()
        self._unwatch()
        song = self._song
        last = song_props(song)

        def changed(prop):
            value = song_props(song).get(prop)
            if value != last.get(prop):  # Live calls scale_intervals for every new clip, the scale unchanged
                last[prop] = value
                self.emit("song", prop=prop, value=value)

        for prop in SONG_PROPS:
            self._watch("song", song, prop, lambda prop=prop: changed(prop))
        tempo = lambda: self.emit("song", prop="tempo", value=round(song.tempo, 3))
        self._watch("song", song, "tempo", lambda: self._later(tempo))
        self._watch("song", song, "tracks", lambda: self._dirty.add("tracks"))
        # ponytail: a return added or removed binds the whole set again, because every track gets or
        # loses a send. Bind only the mixers if that ever shows in bind_ms.
        self._watch("song", song, "return_tracks", lambda: self._dirty.add("all"))
        self._watch("song", song, "scenes", lambda: self._dirty.add("scenes"))
        # On the tick, after the tracks: Live selects a new track before the script has given it an id.
        self._watch("song", song.view, "selected_track", lambda: self._dirty.add("select"))
        self._watch(
            "song",
            song.view,
            "selected_scene",
            lambda: self.emit("select", scene=list(song.scenes).index(song.view.selected_scene)),
        )
        self._name_tracks()
        self._snapshot(started)

    def _snapshot(self, started, **mark):
        self.emit(
            "snapshot",
            **mark,
            tempo=self._song.tempo,
            song=song_props(self._song),
            selected=self._selected(),
            scenes=self._bind_scenes(),
            tracks=[self._bind_track(tid) for tid in self._tracks],
            **self._cost(started),
        )

    def _selected(self):
        """The selected track and scene, for a snapshot: a `select` event only tells of a change."""
        view = self._song.view
        scene = get(view, "selected_scene")
        found = {
            "track": self._track_id(get(view, "selected_track")),
            "scene": next((i for i, other in enumerate(self._song.scenes) if same(other, scene)), None),
        }
        return {key: value for key, value in found.items() if value is not None}

    def _cost(self, started):
        """What a binding took, for its event: the listeners we now hold, and the time since started."""
        return {
            "listeners": sum(len(subs) for subs in self._subs.values()),
            "bind_ms": round((time.time() - started) * 1000),
        }

    def _snapshot_loaded(self):
        """Log the set as it was loaded. It is only read: the listeners stay as they are."""
        self._reading = True
        try:
            self._snapshot(time.time(), loaded=True, ticks=self._ticks)
        finally:
            self._reading = False

    def _name_tracks(self):
        """Give each track of the set its id: the one it has, or the next that was never used.

        Returns the tracks as they were before.
        """
        old, named = self._tracks, {}
        for kind, tracks in (("t", self._song.tracks), ("r", self._song.return_tracks)):
            for track in tracks:
                tid = next((tid for tid, known in old.items() if same(known, track)), None)
                if tid is None:
                    tid = "%s%d" % (kind, self._made[kind])
                    self._made[kind] += 1
                named[tid] = track
        named["master"] = self._song.master_track
        self._tracks = named  # only now: a failure above leaves the ids as they were
        return old

    def _tracks_changed(self):
        """Tracks were added, removed or moved. Only the new ones are bound: the others keep their
        ids and their listeners, so the cost does not grow with the set."""
        started = time.time()
        old = self._name_tracks()
        removed = [tid for tid in old if tid not in self._tracks]
        for tid in removed:
            self._unwatch(tid)
        self._notes_due = {key: due for key, due in self._notes_due.items() if key[0] in self._tracks}
        self.emit(
            "tracks",
            order=[tid for tid in self._tracks if tid[0] == "t"],
            added=[self._bind_track(tid) for tid in self._tracks if tid not in old],
            removed=removed,
            **self._cost(started),
        )

    def _track_id(self, track):
        return next((tid for tid, t in self._tracks.items() if same(t, track)), None)

    def _bind_scenes(self):
        self._unwatch("scenes")
        for i, scene in enumerate(self._song.scenes):
            self._watch(
                "scenes",
                scene,
                "is_triggered",
                lambda i=i, scene=scene: self.emit("scene", scene=i, name=scene.name, triggered=scene.is_triggered),
            )
        return [scene.name for scene in self._song.scenes]

    def _bind_track(self, tid):
        track, group = self._tracks[tid], tid + "/track"
        for prop in TRACK_PROPS[tid[0]]:
            if prop != "arm" or get(track, "can_be_armed"):
                self._watch(group, track, prop, lambda prop=prop: self._track_changed(tid, prop))
        self._watch(group, track, "devices", lambda: self._dirty.add(tid))
        mixer = track.mixer_device
        return {
            "id": tid,
            **props(track, TRACK_PROPS["t"] + ("color", "has_midi_input", "is_foldable")),
            "mixer": [
                self._watch_param(group, p, track=tid, device="mixer")
                for p in [mixer.volume, mixer.panning] + list(mixer.sends)
            ],
            "devices": self._bind_devices(tid),
            "clips": self._bind_slots(tid),
        }

    def _track_changed(self, tid, prop):
        track = self._tracks[tid]
        value = getattr(track, prop)
        fields = {"track": tid, "name": track.name, "prop": prop, "value": value}
        if prop.endswith("slot_index") and value >= 0:
            fields["clip"] = get(track.clip_slots[value].clip, "name")
        self.emit("track", **fields)

    def _watch_param(self, group, param, **where):
        """Log the changes of one parameter. Returns its [name, value, min, max] for the snapshot."""
        seen = [round(param.value, 4)]  # the value when we last looked

        def read():
            value = round(param.value, 4)
            if value != seen[0]:  # Live also calls a listener when the value is what it was
                seen[0] = value
                if get(param, "automation_state", 0) == 1:  # it follows automation, which is in the set already
                    return None
                # Not enabled: a macro or a Max for Live device moves it, not a hand. The macro's own
                # move is logged, and a target would only repeat it, also when the macro follows
                # automation.
                if self._driven or get(param, "is_enabled", True):
                    return {**where, "param": param.name, "value": value}

        self._watch(group, param, "value", lambda: self._later(read))
        return [param.name, seen[0], param.min, param.max]

    def _watch_pads(self, group, rack, tid, here):
        """Log when a Drum Rack shows other pads. Returns the pitches of the pads it shows now.

        These are the sixteen pads of the rack's pad view, which a Push plays with its lower left
        4 x 4 pads.
        """
        pads = lambda: [pad.note for pad in rack.visible_drum_pads]
        seen = [pads()]

        def read():
            now = pads()
            if now != seen[0]:  # one scroll calls both listeners
                seen[0] = now
                self.emit("pads", track=tid, device=here, pads=now)

        self._watch(group, rack, "visible_drum_pads", lambda: self._later(read))
        self._watch(group, rack.view, "drum_pads_scroll_position", lambda: self._later(read))
        return seen[0]

    def _bind_devices(self, tid):
        """Listen to a track's devices, and to those inside rack chains. Returns the device tree."""
        group = tid + "/devices"
        self._unwatch(group)
        changed = lambda: self._dirty.add(tid)

        def walk(devices, path):
            tree = []
            for i, device in enumerate(devices):
                here = "%s%d" % (path, i)
                info = {"device": here, "name": device.name, "class": get(device, "class_name")}
                if device_type(device):  # the instrument of a track is the device that its notes play
                    info["type"] = device_type(device)
                if self._params is True or (self._params == "top" and not path):
                    info["params"] = [
                        self._watch_param(group, p, track=tid, device=here, device_name=device.name)
                        for p in device.parameters
                    ]
                if get(device, "can_have_drum_pads"):
                    info["pads"] = self._try("pads", self._watch_pads, group, device, tid, here)
                if get(device, "can_have_chains"):
                    self._watch(group, device, "chains", changed)
                    info["chains"] = []
                    for c, chain in enumerate(device.chains):
                        self._watch(group, chain, "devices", changed)
                        # in_note: the pitch that plays a chain of a Drum Rack
                        info["chains"].append(
                            {
                                "name": chain.name,
                                **props(chain, ("in_note",)),
                                "devices": walk(chain.devices, "%s/%d/" % (here, c)),
                            }
                        )
                tree.append(info)
            return tree

        return walk(self._tracks[tid].devices, "")

    def _bind_slots(self, tid):
        """Listen to a track's clip slots and clips. Returns {slot: clip info}."""
        self._unwatch(tid + "/slots")
        clips = {}
        for i, slot in enumerate(get(self._tracks[tid], "clip_slots", ())):
            self._watch(tid + "/slots", slot, "has_clip", lambda i=i, slot=slot: self._slot_changed(tid, i, slot))
            if slot.has_clip:
                clips[i] = self._bind_clip(tid, i, slot.clip)
        return clips

    def _slot_changed(self, tid, i, slot):
        self._unwatch("%s/slots/%d" % (tid, i))
        if not slot.has_clip:
            self._notes_due.pop((tid, i), None)  # its notes went with it
            return self.emit("clip_removed", track=tid, slot=i)
        self.emit("clip_added", **self._bind_clip(tid, i, slot.clip))
        if get(slot.clip, "is_midi_clip"):
            self._notes_soon(tid, i, slot.clip)

    def _bind_clip(self, tid, i, clip):
        group = "%s/slots/%d" % (tid, i)
        midi = get(clip, "is_midi_clip")
        info = lambda: {"track": tid, "slot": i, **props(clip, CLIP_INFO)}
        emit = lambda: self.emit("clip", **info())
        for prop in CLIP_PROPS + (() if midi else AUDIO_CLIP_PROPS):
            self._watch(group, clip, prop, lambda: self._later(emit))
        if midi:
            for prop in ("notes", "is_recording"):
                self._watch(group, clip, prop, lambda: self._notes_soon(tid, i, clip))
        return info()

    def _notes_soon(self, tid, i, clip):
        self._notes_due[(tid, i)] = (time.time() + NOTES_QUIET_S, clip)

    def _dump_notes(self, tid, i, clip):
        notes = clip.get_notes_extended(0, 128, -8192, 16384)  # every pitch, 2048 bars either side of 0
        self.emit(
            "notes",
            track=tid,
            slot=i,
            clip=clip.name,
            notes=[[n.pitch, round(n.start_time, 4), round(n.duration, 4), round(n.velocity), n.mute] for n in notes],
        )

    # --- MIDI ports --------------------------------------------------------

    def _start_ports(self, wanted):
        """Start the helper, if this install has one and the config wants ports read."""
        if isinstance(wanted, str):
            wanted = [wanted]  # one name
        if wanted in (False, []) or not os.path.exists(HELPER):
            return
        if wanted is True:
            names = []  # the helper reads every port when it gets no name
        elif isinstance(wanted, list) and all(isinstance(name, str) and name for name in wanted):
            names = wanted
        else:  # an empty name would be part of every port's name
            raise ValueError("ports in config.json must be true, false or a list of names: %r" % (wanted,))
        started = time.time()
        self._ports = Ports(names)
        self.emit("ports", ports=[], spawn_ms=round((time.time() - started) * 1000))

    def _read_ports(self):
        """Log what the MIDI ports sent since the last tick.

        A note is logged each time. Of a stream of values (a controller, pressure, pitch bend)
        only the last of the tick is, with n: how many messages it stands for. "at" is when the
        port sent it, which is up to a tick before the line's "t".
        """
        ports = self._ports
        notes, held, new = [], {}, False
        for kind, *words in ports.lines():
            if kind == "P" and words:
                ports.names[words[0]] = " ".join(words[1:])
                new = True
            elif kind == "M":
                try:
                    at, (status, d1, d2) = float(words[0]), (int(word) for word in words[2:5])
                except (ValueError, IndexError):
                    continue  # not a whole line: the helper was cut off
                what, channel = status & 0xF0, status & 15
                where = {"port": ports.names.get(words[1]), "at": at, "channel": channel}
                if what in (0x80, 0x90):
                    notes.append({**where, "note": d1, "velocity": d2 if what == 0x90 else 0})
                    continue
                if what == 0xB0:
                    key, value = ("cc", d1), {"cc": d1, "value": d2}
                elif what == 0xA0:
                    key, value = ("pressure", d1), {"note": d1, "pressure": d2}
                elif what == 0xD0:
                    key, value = ("pressure",), {"pressure": d1}
                elif what == 0xE0:
                    key, value = ("bend",), {"bend": (d2 << 7 | d1) - 8192}
                else:
                    key, value = ("program",), {"program": d1}
                key = (words[1], channel, *key)
                held[key] = {**where, **value, "n": held[key]["n"] + 1 if key in held else 1}
        if new:
            self.emit("ports", ports=list(dict.fromkeys(ports.names.values())))  # a name once
        for event in sorted(notes + list(held.values()), key=lambda event: event["at"]):
            self.emit("midi", **event)
        if ports.proc.poll() is not None:
            self._ports = None
            self.emit("error", where="ports", msg="the helper ended: %r" % ports.proc.returncode)

    # --- called by Live ----------------------------------------------------

    def update_display(self):
        """Live calls this every 100 ms."""
        super().update_display()
        self._try("tick", self._tick)
        self._try("pump", self._log.pump)

    def _tick(self):
        self._check_set()
        if self._ports:
            self._try("ports", self._read_ports)
        pending, self._pending = self._pending, {}
        changes = [change for read in pending.values() if (change := self._try("pending", read))]
        if len(changes) > BURST:
            self.emit("params", changes=changes)
        else:
            for change in changes:
                self.emit("param", **change)
        now = time.time()
        for key in [k for k, (due, _) in self._notes_due.items() if due <= now]:
            self._try("notes", self._dump_notes, *key, self._notes_due.pop(key)[1])
        dirty, self._dirty = self._dirty, set()
        select = "select" in dirty
        if "all" in dirty:
            self._bind_all()
            dirty = ()  # all of it is bound now
        if "tracks" in dirty:
            self._tracks_changed()
        if select:
            self.emit("select", track=self._track_id(self._song.view.selected_track))
        if "scenes" in dirty:  # slots moved, and a duplicated scene brings clips that no has_clip announced
            started = time.time()
            self.emit(
                "scenes",
                scenes=self._bind_scenes(),
                clips={tid: self._bind_slots(tid) for tid in self._tracks if tid[0] == "t"},
                **self._cost(started),
            )
        for tid in dirty:
            if tid in self._tracks:  # a track that is still there, and none of the other marks
                started = time.time()
                self.emit("devices", track=tid, devices=self._bind_devices(tid), **self._cost(started))
        # Last in the tick, so that it has the tracks and devices that came with this tick.
        self._ticks += 1
        if changes and (self._load_wait or self._load_quiet):
            self._load_quiet = LOAD_QUIET  # a load begins, or one that began goes on
        elif self._load_quiet:
            self._load_quiet -= 1
            if not self._load_quiet:
                self._load_wait = 0  # one load for each log
                self._try("loaded", self._snapshot_loaded)
        self._load_wait = max(self._load_wait - 1, 0)

    def build_midi_map(self, midi_map_handle):
        """Ask for a copy of every note that arrives on our input port. The track still gets the note."""
        super().build_midi_map(midi_map_handle)
        handle = self._c_instance.handle()
        for channel in range(16):
            for note in range(128):
                Live.MidiMap.forward_midi_note(handle, midi_map_handle, channel, note, False)

    def receive_midi(self, midi_bytes):
        status, note, velocity = midi_bytes[:3]
        self.emit("midi", channel=status & 15, note=note, velocity=velocity if status & 0xF0 == 0x90 else 0)

    def receive_midi_chunk(self, midi_chunk):
        for midi_bytes in midi_chunk:
            self._try("midi", self.receive_midi, midi_bytes)


def create_instance(c_instance):
    return Abledump(c_instance)
