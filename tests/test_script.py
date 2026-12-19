"""The remote script on a fake set: what it logs, and which listeners it keeps."""

import os
import re
import unittest

from support import (
    ROOT,
    Case,
    Deaf,
    abledump,
    audio_clip,
    chain,
    clip,
    demo,
    device,
    forwarded,
    listeners,
    param,
    scene,
    slot,
    song,
    track,
)


class DemoCase(Case):
    """Starts the script on the demo set: self.d has the set's parts by name."""

    config = {}

    def setUp(self):
        super().setUp()
        self.d = demo()
        self.start(self.d.song, **self.config)


class StartTest(DemoCase):
    def test_the_log_starts_with_a_session_line_and_a_snapshot(self):
        self.assertEqual([e["e"] for e in self.events()], ["session", "snapshot"])

    def test_the_session_line_says_who_wrote_the_log_and_for_which_set(self):
        self.assertFields(
            self.last("session"),
            version=abledump.__version__,
            live="12.4.17",
            set="demo",
            path="/sets/demo.als",
            config={
                "host": None,
                "port": 9100,
                "params": True,
                "loaded_snapshot": True,
                "driven_params": False,
                "ports": True,
            },
        )

    def test_the_file_is_named_after_the_start_time_and_the_set(self):
        name = self.clock.strftime("%Y%m%d-%H%M%S") + " demo.jsonl"
        self.assertEqual(self.script._log.path, os.path.join(self.home, name))

    def test_live_shows_where_the_log_is(self):
        self.assertIn(self.script._log.path, self.script.messages[-1])

    def test_the_snapshot_lists_tracks_returns_and_master_in_order(self):
        snapshot = self.last("snapshot")
        self.assertEqual([t["id"] for t in snapshot["tracks"]], ["t0", "t1", "r0", "master"])
        self.assertEqual([t["name"] for t in snapshot["tracks"]], ["Bass", "Drums", "Reverb", "Master"])
        self.assertEqual(snapshot["scenes"], ["A", "B"])
        self.assertEqual(snapshot["tempo"], 120.0)
        self.assertEqual(snapshot["song"], {"is_playing": False})

    def test_the_snapshot_has_each_clip_by_slot(self):
        bass, drums = self.last("snapshot")["tracks"][:2]
        self.assertEqual(list(bass["clips"]), ["0"])
        self.assertFields(bass["clips"]["0"], track="t0", slot=0, name="Bass A", is_midi_clip=True, length=4.0)
        self.assertEqual(drums["clips"], {})

    def test_the_snapshot_has_the_device_tree_with_parameter_ranges(self):
        rack = self.last("snapshot")["tracks"][0]["devices"][0]
        self.assertFields(rack, device="0", name="Rack", **{"class": "Rack"})
        self.assertEqual(rack["params"], [["Macro 1", 0.5, 0.0, 1.0], ["Cutoff", 0.5, 0.0, 1.0]])
        inner = rack["chains"][0]["devices"][0]
        self.assertEqual(rack["chains"][0]["name"], "Chain")
        self.assertFields(inner, device="0/0/0", name="Operator", params=[["Decay", 0.5, 0.0, 1.0]])

    def test_the_snapshot_has_the_mixer_with_its_sends(self):
        mixer = self.last("snapshot")["tracks"][0]["mixer"]
        self.assertEqual(mixer, [["Volume", 0.85, 0.0, 1.0], ["Pan", 0.5, 0.0, 1.0], ["A Reverb", 0.0, 0.0, 1.0]])

    def test_the_snapshot_counts_the_listeners_it_attached(self):
        self.assertEqual(self.last("snapshot")["listeners"], listeners(self.d.song))
        self.assertGreaterEqual(self.last("snapshot")["bind_ms"], 0)


class StartOnOtherSetsTest(Case):
    def test_an_unsaved_set_has_no_name_in_the_session_line_or_the_file(self):
        self.start(song(name="", file_path=""))
        self.assertFields(self.last("session"), set="", path="")
        self.assertEqual(os.path.basename(self.script._log.path), self.clock.strftime("%Y%m%d-%H%M%S") + ".jsonl")

    def test_a_broken_config_is_reported_and_the_logging_starts(self):
        with open(os.path.join(self.home, "config.json"), "w") as f:
            f.write("{nonsense")
        self.start()
        self.assertIn("config_error", self.last("session")["config"])
        self.assertEqual(self.last("session")["config"]["params"], True)
        self.assertEqual([e["e"] for e in self.events()], ["session", "snapshot"])

    def test_an_empty_set_is_logged(self):
        self.start(song(scenes=()))
        self.assertEqual([t["id"] for t in self.last("snapshot")["tracks"]], ["master"])
        self.assertEqual(self.last("snapshot")["scenes"], [])


class EventTest(DemoCase):
    def test_each_event_has_the_time_and_the_song_position(self):
        self.clock.now = 1_800_000_123.4567
        self.d.song.current_song_time = 16.123456
        self.d.song.set("is_playing", True)
        self.assertFields(self.last("song"), t=1_800_000_123.457, beat=16.1235)

    def test_events_are_numbered_without_gaps(self):
        self.d.song.set("is_playing", True)
        self.d.bass.set("mute", True)
        self.d.macro.set("value", 0.9)
        events = self.events()
        self.assertEqual([e["seq"] for e in events], list(range(1, len(events) + 1)))


class SongTest(DemoCase):
    def test_a_transport_change_is_logged_at_once(self):
        self.d.song.set("is_playing", True)
        self.assertFields(self.last("song"), prop="is_playing", value=True)
        self.d.song.set("session_record", True)
        self.assertFields(self.last("song"), prop="session_record", value=True)

    def test_tempo_is_logged_once_a_tick_with_its_last_value(self):
        for tempo in (121.0, 122.5, 123.4567):
            self.d.song.set("tempo", tempo)
        self.assertEqual([e["value"] for e in self.events("song")], [123.457])

    def test_the_selected_track_and_scene_are_logged(self):
        self.d.song.view.set("selected_track", self.d.drums)
        self.assertFields(self.last("select"), track="t1")
        self.d.song.view.set("selected_track", self.d.reverb)
        self.assertFields(self.last("select"), track="r0")
        self.d.song.view.set("selected_scene", self.d.song.scenes[1])
        self.assertFields(self.last("select"), scene=1)

    def test_a_snapshot_of_a_set_with_nothing_selected_says_so(self):
        self.assertEqual(self.last("snapshot")["selected"], {})  # the demo set starts with nothing selected

    def test_tracks_selected_within_one_tick_are_logged_once_with_the_last(self):
        for selected in (self.d.drums, self.d.reverb, self.d.bass):
            self.d.song.view.set("selected_track", selected)
        self.assertEqual([e["track"] for e in self.events("select")], ["t0"])


class TrackTest(DemoCase):
    def test_a_clip_launch_is_logged_when_pressed_and_when_it_starts(self):
        self.d.song.current_song_time = 14.67
        self.d.bass.set("fired_slot_index", 0)
        self.d.song.current_song_time = 16.0
        self.d.bass.set("playing_slot_index", 0)
        fired, playing = self.events("track")
        self.assertFields(fired, track="t0", name="Bass", prop="fired_slot_index", value=0, clip="Bass A", beat=14.67)
        self.assertFields(playing, track="t0", prop="playing_slot_index", value=0, clip="Bass A", beat=16.0)

    def test_stopping_a_track_names_no_clip(self):
        self.d.bass.set("fired_slot_index", -2)
        self.d.bass.set("playing_slot_index", -2)
        for event in self.events("track"):
            self.assertEqual(event["value"], -2)
            self.assertNotIn("clip", event)

    def test_launching_an_empty_slot_has_no_clip_name(self):
        self.d.bass.set("fired_slot_index", 1)
        self.assertFields(self.last("track"), value=1, clip=None)

    def test_mute_solo_arm_and_name_are_logged(self):
        for prop, value in (("mute", True), ("solo", True), ("arm", True), ("name", "Sub")):
            self.d.bass.set(prop, value)
            self.assertFields(self.last("track"), track="t0", prop=prop, value=value)

    def test_a_return_track_and_the_master_have_their_own_ids(self):
        self.d.reverb.set("mute", True)
        self.assertFields(self.last("track"), track="r0", name="Reverb", prop="mute")
        self.d.song.master_track.set("name", "Main")
        self.assertFields(self.last("track"), track="master", prop="name", value="Main")

    def test_a_return_track_is_not_watched_for_arming_or_launches(self):
        self.assertEqual(sorted(p for p in self.d.reverb.listeners if p != "devices"), ["mute", "name", "solo"])

    def test_a_track_that_cannot_be_armed_is_not_watched_for_arming(self):
        group = track("Group", can_be_armed=False)
        self.d.song.tracks.append(group)
        self.d.song.fire("tracks")
        self.tick()
        self.assertNotIn("arm", group.listeners)
        self.assertIn("mute", group.listeners)


class ParamTest(DemoCase):
    def test_a_parameter_is_logged_once_a_tick_with_its_last_value(self):
        for value in (0.1, 0.2, 0.33333333):
            self.d.macro.set("value", value)
        self.assertEqual(len(self.events("param")), 1)
        self.assertFields(self.last("param"), track="t0", device="0", device_name="Rack", param="Macro 1", value=0.3333)

    def test_it_is_logged_again_on_a_later_tick(self):
        self.d.macro.set("value", 0.1)
        self.tick()
        self.d.macro.set("value", 0.2)
        self.assertEqual([e["value"] for e in self.events("param")], [0.1, 0.2])

    def test_a_parameter_that_follows_automation_is_not_logged(self):
        self.d.automated.set("value", 0.7)
        self.assertEqual(self.events("param"), [])

    def test_a_listener_call_without_a_new_value_is_not_logged(self):
        self.d.macro.fire("value")
        self.assertEqual(self.events("param"), [])

    def test_a_value_that_went_away_and_came_back_within_a_tick_is_not_logged(self):
        self.d.macro.set("value", 0.9)
        self.d.macro.set("value", 0.5)
        self.assertEqual(self.events("param"), [])

    def test_a_value_that_comes_back_on_a_later_tick_is_logged(self):
        self.d.macro.set("value", 0.9)
        self.tick()
        self.d.macro.set("value", 0.5)
        self.assertEqual([e["value"] for e in self.events("param")], [0.9, 0.5])

    def test_a_change_too_small_to_show_in_the_log_is_not_logged(self):
        self.d.macro.set("value", 0.50001)
        self.assertEqual(self.events("param"), [])

    def test_the_first_hand_move_after_automation_is_logged_even_at_an_old_value(self):
        self.d.automated.set("value", 0.7)  # automation moves it: not logged
        self.tick()
        self.d.automated.automation_state = 0
        self.d.automated.set("value", 0.5)  # the value the log had last
        self.assertFields(self.last("param"), param="Cutoff", value=0.5)

    def test_a_parameter_that_a_macro_drives_is_not_logged(self):
        self.d.inner.is_enabled = False  # Live says so of a macro's target
        self.d.macro.set("value", 0.9)
        self.d.inner.set("value", 0.9)
        self.assertEqual([e["param"] for e in self.events("param")], ["Macro 1"])

    def test_the_first_hand_move_after_a_macro_let_go_is_logged_even_at_an_old_value(self):
        self.d.inner.is_enabled = False
        self.d.inner.set("value", 0.7)  # the macro moves it: not logged
        self.tick()
        self.d.inner.is_enabled = True  # the mapping is gone
        self.d.inner.set("value", 0.5)  # the value the log had last
        self.assertFields(self.last("param"), param="Decay", value=0.5)

    def test_a_device_in_a_rack_chain_has_a_path(self):
        self.d.inner.set("value", 0.9)
        self.assertFields(self.last("param"), device="0/0/0", device_name="Operator", param="Decay")

    def test_volume_pan_and_sends_are_mixer_parameters(self):
        mixer = self.d.bass.mixer_device
        for parameter in (mixer.volume, mixer.panning, self.d.send):
            parameter.set("value", 0.25)
            self.assertFields(self.last("param"), track="t0", device="mixer", param=parameter.name, value=0.25)

    def test_the_master_volume_is_logged(self):
        self.d.song.master_track.mixer_device.volume.set("value", 0.5)
        self.assertFields(self.last("param"), track="master", device="mixer", param="Volume")


class SelectedTest(Case):
    def test_a_snapshot_has_what_is_selected_when_it_is_taken(self):
        d = demo()
        d.song.view.set("selected_track", d.drums)
        d.song.view.set("selected_scene", d.song.scenes[1])
        self.start(d.song)
        self.assertEqual(self.last("snapshot")["selected"], {"track": "t1", "scene": 1})


class DeviceTypeTest(Case):
    def test_a_device_has_the_type_that_live_gives_it(self):
        arp, synth, echo, odd = device("Arp"), device("Synth"), device("Echo"), device("Odd")
        arp.type, synth.type, echo.type, odd.type = 4, 1, 2, 0
        self.start(song([track("Lead", devices=[arp, synth, echo, odd, device("Old")])]))
        (lead,) = [t for t in self.last("snapshot")["tracks"] if t["id"] == "t0"]
        self.assertEqual(
            [d.get("type") for d in lead["devices"]], ["midi_effect", "instrument", "audio_effect", None, None]
        )


class ParamBurstTest(Case):
    """More parameters than a hand moves, changing in one tick: a set or a preset that loads."""

    def setUp(self):
        super().setUp()
        self.params = [param("P%d" % i) for i in range(abledump.BURST + 8)]
        self.start(song([track("Lead", devices=[device("Synth", self.params)])]))

    def move(self, count, value=0.9):
        for p in self.params[:count]:
            p.set("value", value)

    def test_more_changes_in_one_tick_than_a_hand_makes_are_one_event(self):
        self.move(abledump.BURST + 1)
        (burst,) = self.events("params")
        self.assertEqual(len(burst["changes"]), abledump.BURST + 1)
        self.assertEqual(
            burst["changes"][0], {"track": "t0", "device": "0", "device_name": "Synth", "param": "P0", "value": 0.9}
        )
        self.assertEqual([c["param"] for c in burst["changes"]], [p.name for p in self.params[: abledump.BURST + 1]])
        self.assertEqual(self.events("param"), [])

    def test_as_many_as_a_hand_can_make_are_single_events(self):
        self.move(abledump.BURST)
        self.assertEqual(len(self.events("param")), abledump.BURST)
        self.assertEqual(self.events("params"), [])

    def test_changes_are_counted_by_tick(self):
        self.move(abledump.BURST)
        self.tick()
        self.move(abledump.BURST, 0.1)
        self.assertEqual(len(self.events("param")), 2 * abledump.BURST)
        self.assertEqual(self.events("params"), [])

    def test_listener_calls_without_a_new_value_do_not_count(self):
        self.move(abledump.BURST)
        for p in self.params[abledump.BURST :]:
            p.fire("value")
        self.assertEqual(len(self.events("param")), abledump.BURST)
        self.assertEqual(self.events("params"), [])

    def test_a_parameter_that_fails_in_a_burst_is_an_error_and_the_rest_is_logged(self):
        del self.params[0].name
        self.move(abledump.BURST + 2)
        self.assertFields(self.last("error"), where="pending")
        self.assertEqual(len(self.last("params")["changes"]), abledump.BURST + 1)

    def test_tempo_in_the_same_tick_is_logged_on_its_own(self):
        self.move(abledump.BURST + 1)
        self.song.set("tempo", 128.0)
        self.assertFields(self.last("song"), prop="tempo", value=128.0)
        self.assertEqual(len(self.events("params")), 1)


class LoadedCase(Case):
    """A set whose values arrive after the script has started, as Live does it when a set opens."""

    config = {}

    def setUp(self):
        super().setUp()
        self.params = [param("P%d" % i, 0.0) for i in range(abledump.BURST + 8)]
        self.lead = track("Lead", [slot(clip("A")), slot()], [device("Synth", self.params)])
        self.start(song([self.lead], [track("Reverb")]), **self.config)

    def load(self, count=None, value=0.9):
        """Parameters get their values, and a tick sees it."""
        for p in self.params[:count]:
            p.set("value", value)
        self.tick()

    def quiet(self, ticks):
        for _ in range(ticks):
            self.tick()

    def loaded(self):
        return [snapshot for snapshot in self.logged("snapshot") if snapshot.get("loaded")]

    @staticmethod
    def value(snapshot, i=0):
        """The value of parameter i of the Synth in a snapshot."""
        return snapshot["tracks"][0]["devices"][0]["params"][i][1]


class LoadedSnapshotTest(LoadedCase):
    def test_a_set_that_gets_its_values_is_logged_again_with_them(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        first, second = self.logged("snapshot")
        self.assertEqual((self.value(first), self.value(second)), (0.0, 0.9))
        self.assertEqual(second["tracks"][0]["devices"][0]["params"][0], ["P0", 0.9, 0.0, 1.0])
        self.assertIs(second["loaded"], True)

    def test_the_first_snapshot_is_not_marked(self):
        self.assertNotIn("loaded", self.last("snapshot"))

    def test_it_comes_once_the_values_have_been_quiet_for_long_enough(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET - 1)
        self.assertEqual(self.loaded(), [])
        self.quiet(1)
        self.assertEqual(len(self.loaded()), 1)

    def test_values_that_come_in_parts_put_it_off(self):
        self.load(4)
        self.quiet(abledump.LOAD_QUIET - 1)
        self.load(8, 0.7)
        self.quiet(abledump.LOAD_QUIET - 1)
        self.assertEqual(self.loaded(), [])
        self.quiet(1)
        (snapshot,) = self.loaded()
        self.assertEqual((self.value(snapshot, 0), self.value(snapshot, 7), self.value(snapshot, 8)), (0.7, 0.7, 0.0))

    def test_a_set_is_logged_as_loaded_once(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        self.load(value=0.2)
        self.quiet(3 * abledump.LOAD_QUIET)
        self.assertEqual(len(self.loaded()), 1)
        self.assertEqual(len(self.logged("snapshot")), 2)

    def test_a_listener_call_without_a_new_value_is_no_load(self):
        for p in self.params:
            p.fire("value")
        self.tick()
        self.quiet(3 * abledump.LOAD_QUIET)
        self.assertEqual(len(self.logged("snapshot")), 1)

    def test_a_few_values_are_a_load_too(self):
        self.load(1)
        self.quiet(abledump.LOAD_QUIET)
        self.assertEqual(len(self.logged("param")), 1)
        self.assertEqual(self.value(self.loaded()[0]), 0.9)

    def test_it_follows_the_changes_in_the_log(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        self.assertEqual([e["e"] for e in self.logged()], ["session", "snapshot", "params", "snapshot"])

    def test_it_has_the_form_of_the_first_snapshot(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        first, second = self.logged("snapshot")
        self.assertEqual(set(second), set(first) | {"loaded", "ticks"})
        self.assertEqual([t["id"] for t in second["tracks"]], ["t0", "r0", "master"])
        self.assertEqual([set(t) for t in second["tracks"]], [set(t) for t in first["tracks"]])
        self.assertEqual(second["tracks"][0]["clips"], first["tracks"][0]["clips"])
        self.assertEqual(second["scenes"], first["scenes"])

    def test_it_says_after_how_many_ticks_it_came(self):
        self.quiet(5)
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        self.assertEqual(self.loaded()[0]["ticks"], 5 + 1 + abledump.LOAD_QUIET)

    def test_it_only_reads_and_every_listener_stays_as_it_was(self):
        watched = [self.song, self.song.view, self.lead, self.lead.clip_slots[0], self.lead.clip_slots[0].clip]
        watched += [self.params[0], self.lead.mixer_device.volume, self.song.scenes[0], self.song.return_tracks[0]]
        before = [{prop: list(cbs) for prop, cbs in o.listeners.items()} for o in watched]
        count = listeners(self.song)
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        self.assertEqual(len(self.loaded()), 1)
        for o, had in zip(watched, before, strict=True):
            self.assertEqual({prop: len(cbs) for prop, cbs in o.listeners.items()}, {p: len(c) for p, c in had.items()})
            for prop, cbs in had.items():
                for now, then in zip(o.listeners[prop], cbs, strict=True):
                    self.assertIs(now, then)  # not removed and added again
        self.assertEqual(listeners(self.song), count)
        first, second = self.logged("snapshot")
        self.assertEqual(second["listeners"], first["listeners"])

    def test_what_happens_after_it_is_logged_as_before(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        self.params[0].set("value", 0.3)
        self.assertFields(self.last("param"), track="t0", device="0", param="P0", value=0.3)
        self.params[0].fire("value")  # Live calls a listener again with the same value: not a change
        self.assertEqual(len(self.events("param")), 1)
        self.lead.set("mute", True)
        self.assertFields(self.last("track"), track="t0", prop="mute", value=True)
        self.lead.clip_slots[1].clip = clip("Take")
        self.lead.clip_slots[1].set("has_clip", True)
        self.assertFields(self.last("clip_added"), track="t0", slot=1, name="Take")

    def test_a_set_that_was_loaded_already_keeps_its_first_snapshot(self):
        # the Control Surface was chosen while the set was open: nothing loads, and later a hand moves
        self.quiet(abledump.LOAD_WAIT)
        self.load()
        self.quiet(3 * abledump.LOAD_QUIET)
        self.assertEqual(len(self.logged("snapshot")), 1)

    def test_a_load_that_begins_in_the_last_tick_of_the_wait_is_logged(self):
        self.quiet(abledump.LOAD_WAIT - 1)
        self.load()
        self.quiet(abledump.LOAD_QUIET - 1)
        self.assertEqual(self.loaded(), [])
        self.quiet(1)
        self.assertEqual(len(self.loaded()), 1)

    def test_a_load_that_began_goes_on_after_the_wait_is_over(self):
        self.quiet(abledump.LOAD_WAIT - 1)
        self.load(4)
        self.quiet(abledump.LOAD_QUIET - 1)
        self.load(8, 0.7)  # the wait ended long ago: this part still belongs to the load
        self.quiet(abledump.LOAD_QUIET - 1)
        self.assertEqual(self.loaded(), [])
        self.quiet(1)
        (snapshot,) = self.loaded()
        self.assertEqual((self.value(snapshot, 0), self.value(snapshot, 7)), (0.7, 0.7))
        self.load(value=0.2)  # and after it, nothing is a load
        self.quiet(3 * abledump.LOAD_QUIET)
        self.assertEqual(len(self.loaded()), 1)

    def test_a_track_that_comes_in_the_same_tick_is_in_it_and_is_watched(self):
        self.load()
        self.quiet(abledump.LOAD_QUIET - 1)
        cutoff = param("Cutoff")
        new = track("Pad", [slot()], [device("Synth", [cutoff])])
        self.song.tracks.append(new)
        self.song.fire("tracks")
        self.tick()
        (snapshot,) = self.loaded()
        self.assertEqual([t["id"] for t in snapshot["tracks"]], ["t0", "t1", "r0", "master"])
        self.assertEqual([e["e"] for e in self.logged()][-2:], ["tracks", "snapshot"])
        cutoff.set("value", 0.9)
        self.assertFields(self.last("param"), track="t1", param="Cutoff")

    def test_a_return_track_that_comes_while_the_set_loads_does_not_stop_it(self):
        self.load()
        self.song.return_tracks.append(track("Delay"))
        self.song.fire("return_tracks")
        self.quiet(abledump.LOAD_QUIET)
        self.assertEqual([bool(s.get("loaded")) for s in self.logged("snapshot")], [False, False, True])
        self.assertEqual([t["id"] for t in self.loaded()[0]["tracks"]], ["t0", "r0", "r1", "master"])

    def test_a_set_that_cannot_be_read_is_an_error_and_the_listening_goes_on(self):
        del self.params[3].min
        self.load()
        self.quiet(abledump.LOAD_QUIET)
        self.assertFields(self.logged("error")[-1], where="loaded")
        self.assertEqual(self.loaded(), [])
        new = track("Pad", [slot()])
        self.song.tracks.append(new)
        self.song.fire("tracks")
        self.tick()
        self.assertGreater(listeners(new), 0)  # the script listens again: it is not left reading
        new.set("mute", True)
        self.assertFields(self.last("track"), track="t1", prop="mute")


class LoadedSnapshotOffTest(LoadedCase):
    config = {"loaded_snapshot": False}

    def test_with_the_toggle_off_the_set_is_logged_once(self):
        self.assertIs(self.last("session")["config"]["loaded_snapshot"], False)
        self.load()
        self.quiet(3 * abledump.LOAD_QUIET)
        self.assertEqual(len(self.logged("snapshot")), 1)
        self.assertEqual(len(self.logged("params")), 1)  # the values are in the log all the same


class LoadedSnapshotMixerOnlyTest(LoadedCase):
    config = {"params": False}

    def test_with_only_the_mixer_watched_its_values_tell_of_a_load(self):
        self.load()  # device parameters: not watched, so no load is seen
        self.quiet(abledump.LOAD_QUIET)
        self.assertEqual(self.loaded(), [])
        self.lead.mixer_device.volume.set("value", 0.5)
        self.tick()
        self.quiet(abledump.LOAD_QUIET)
        (snapshot,) = self.loaded()
        self.assertEqual(snapshot["tracks"][0]["mixer"][0][:2], ["Volume", 0.5])


class DrivenParamsTest(DemoCase):
    config = {"driven_params": True}

    def test_a_parameter_that_a_macro_drives_is_logged_when_the_config_asks_for_it(self):
        self.d.inner.is_enabled = False
        self.d.inner.set("value", 0.9)
        self.assertFields(self.last("param"), param="Decay", value=0.9)

    def test_a_parameter_that_follows_automation_is_still_not_logged(self):
        self.d.automated.set("value", 0.7)
        self.assertEqual(self.events("param"), [])


class ParamsTopTest(DemoCase):
    config = {"params": "top"}

    def test_devices_inside_racks_are_not_watched(self):
        self.assertEqual((self.d.macro.count(), self.d.inner.count()), (1, 0))
        operator = self.last("snapshot")["tracks"][0]["devices"][0]["chains"][0]["devices"][0]
        self.assertEqual(operator["name"], "Operator")
        self.assertNotIn("params", operator)


class ParamsOffTest(DemoCase):
    config = {"params": False}

    def test_only_the_mixer_is_watched(self):
        self.assertEqual((self.d.macro.count(), self.d.inner.count()), (0, 0))
        self.assertEqual(self.d.bass.mixer_device.volume.count(), 1)
        self.assertNotIn("params", self.last("snapshot")["tracks"][0]["devices"][0])


class DeviceTest(DemoCase):
    def test_an_added_device_is_logged_and_watched(self):
        wet = param("Dry/Wet")
        self.d.bass.devices.append(device("Reverb", [wet]))
        self.d.bass.fire("devices")
        self.assertFields(self.last("devices"), track="t0")
        self.assertEqual(self.last("devices")["listeners"], listeners(self.d.song))
        self.assertGreaterEqual(self.last("devices")["bind_ms"], 0)
        self.assertEqual([d["name"] for d in self.last("devices")["devices"]], ["Rack", "Reverb"])
        wet.set("value", 0.25)
        self.assertFields(self.last("param"), device="1", device_name="Reverb", value=0.25)

    def test_the_devices_that_stay_are_not_watched_twice(self):
        self.d.bass.devices.append(device("Reverb"))
        self.d.bass.fire("devices")
        self.tick()
        self.assertEqual((self.d.macro.count(), self.d.inner.count(), self.d.rack.count()), (1, 1, 1))
        self.d.macro.set("value", 0.9)
        self.assertEqual(len(self.events("param")), 1)

    def test_a_removed_device_is_no_longer_watched(self):
        self.d.bass.devices.remove(self.d.rack)
        self.d.bass.fire("devices")
        self.assertEqual(self.last("devices")["devices"], [])
        self.assertEqual(listeners(self.d.rack), 0)

    def test_a_device_added_inside_a_rack_chain_is_logged_with_its_path(self):
        gain = param("Gain")
        self.d.chain.devices.append(device("Utility", [gain]))
        self.d.chain.fire("devices")
        tree = self.last("devices")["devices"]
        self.assertEqual([d["device"] for d in tree[0]["chains"][0]["devices"]], ["0/0/0", "0/0/1"])
        gain.set("value", 0.1)
        self.assertFields(self.last("param"), device="0/0/1", device_name="Utility")

    def test_a_new_chain_in_a_rack_is_logged(self):
        self.d.rack.chains.append(chain("Second", [device("Simpler")]))
        self.d.rack.fire("chains")
        chains = self.last("devices")["devices"][0]["chains"]
        self.assertEqual([c["name"] for c in chains], ["Chain", "Second"])
        self.assertEqual(chains[1]["devices"][0]["device"], "0/1/0")

    def test_another_tracks_devices_are_left_alone(self):
        self.d.drums.devices.append(device("Drum Rack", chains=[]))
        self.d.drums.fire("devices")
        self.assertEqual([e["track"] for e in self.events("devices")], ["t1"])
        self.assertEqual(self.d.macro.count(), 1)


class ClipTest(DemoCase):
    def add(self, track_, index, new):
        track_.clip_slots[index].clip = new
        track_.clip_slots[index].set("has_clip", True)
        return new

    def test_a_new_midi_clip_is_logged_with_its_notes(self):
        self.add(self.d.drums, 0, clip("Beat", [(36, 0.0, 0.25, 100.0), (38, 1.0, 0.25, 90.0)]))
        self.assertFields(self.last("clip_added"), track="t1", slot=0, name="Beat", is_midi_clip=True, loop_end=4.0)
        self.assertFields(
            self.last("notes"),
            track="t1",
            slot=0,
            clip="Beat",
            notes=[[36, 0.0, 0.25, 100, False], [38, 1.0, 0.25, 90, False]],
        )

    def test_note_times_and_velocities_are_rounded(self):
        self.add(self.d.drums, 0, clip("Beat", [(60, 0.33333333, 0.12345678, 99.6)]))
        self.assertEqual(self.last("notes")["notes"], [[60, 0.3333, 0.1235, 100, False]])

    def test_a_recording_clip_is_marked_and_its_notes_come_when_it_ends(self):
        take = self.add(self.d.drums, 0, clip("", [(60, 0.0, 0.5, 100.0)], is_recording=True))
        self.assertFields(self.last("clip_added"), track="t1", slot=0, is_recording=True)
        take.notes.append((64, 1.0, 0.25, 90.0))
        take.set("is_recording", False)
        self.assertFields(self.last("clip"), track="t1", slot=0, is_recording=False)
        self.assertEqual(self.last("notes")["notes"], [[60, 0.0, 0.5, 100, False], [64, 1.0, 0.25, 90, False]])

    def test_notes_are_dumped_once_they_have_been_quiet_for_a_while(self):
        self.set("NOTES_QUIET_S", 1.0)
        take = self.add(self.d.drums, 0, clip("take"))
        self.assertEqual(self.events("notes"), [])  # too early
        self.clock.now += 0.6
        take.notes.append((60, 0.0, 0.5, 100.0))
        take.fire("notes")  # an edit: the wait starts again
        self.clock.now += 0.6
        self.assertEqual(self.events("notes"), [])
        self.clock.now += 0.5
        self.assertEqual([len(e["notes"]) for e in self.events("notes")], [1])
        self.clock.now += 5
        self.assertEqual(len(self.events("notes")), 1)  # and only once

    def test_editing_an_existing_clip_dumps_its_notes(self):
        self.d.bass_clip.notes.append((48, 2.0, 0.5, 80.0))
        self.d.bass_clip.fire("notes")
        self.assertFields(self.last("notes"), track="t0", slot=0, clip="Bass A")
        self.assertEqual(len(self.last("notes")["notes"]), 2)

    def test_a_clip_deleted_before_its_notes_are_dumped_logs_no_notes_and_no_error(self):
        self.set("NOTES_QUIET_S", 1.0)
        take = self.add(self.d.drums, 0, clip("take"))
        take.get_notes_extended = lambda *args: 1 / 0  # as a deleted clip: it cannot be read any more
        self.d.drums.clip_slots[0].set("has_clip", False)
        self.clock.now += 5
        self.assertEqual(self.events()[-1]["e"], "clip_removed")
        self.assertEqual(self.events("notes") + self.events("error"), [])

    def test_a_removed_clip_is_logged_and_no_longer_watched(self):
        self.d.bass.clip_slots[0].set("has_clip", False)
        self.assertFields(self.last("clip_removed"), track="t0", slot=0)
        self.assertEqual(self.d.bass_clip.count(), 0)
        self.assertEqual(self.d.bass.clip_slots[0].count(), 1)  # the slot still is: a clip may come back

    def test_a_clip_change_is_logged_once_a_tick_with_the_new_values(self):
        self.d.bass_clip.set("loop_end", 8.0)
        self.d.bass_clip.set("name", "Bass B")
        self.d.bass_clip.set("muted", True)
        self.assertEqual(len(self.events("clip")), 1)
        self.assertFields(self.last("clip"), track="t0", slot=0, loop_end=8.0, name="Bass B", muted=True)

    def test_an_audio_clip_has_its_file_and_no_notes(self):
        audio = self.add(self.d.drums, 1, audio_clip("Vox"))
        self.assertFields(
            self.last("clip_added"), track="t1", slot=1, is_midi_clip=False, file_path="/audio/take.wav", gain=0.4
        )
        self.assertEqual(self.events("notes"), [])
        self.assertNotIn("notes", audio.listeners)

    def test_an_audio_clips_gain_pitch_and_warp_are_logged(self):
        audio = self.add(self.d.drums, 1, audio_clip("Vox"))
        audio.set("gain", 0.7)
        audio.set("pitch_coarse", -2)
        self.assertFields(self.last("clip"), gain=0.7, pitch_coarse=-2, warping=True)

    def test_a_midi_clip_is_not_watched_for_audio_properties(self):
        self.assertNotIn("gain", self.d.bass_clip.listeners)

    def test_a_clip_that_replaces_another_is_watched_once(self):
        self.d.bass.clip_slots[0].set("has_clip", False)
        new = self.add(self.d.bass, 0, clip("Bass C"))
        new.set("name", "Bass D")
        self.assertEqual(len(self.events("clip")), 1)


class SceneTest(DemoCase):
    def add_scene(self, name):
        self.d.song.scenes.append(scene(name))
        for track_ in (self.d.bass, self.d.drums):
            track_.clip_slots.append(slot())
        self.d.song.fire("scenes")

    def test_a_scene_launch_is_logged(self):
        self.d.song.scenes[1].set("is_triggered", True)
        self.assertFields(self.last("scene"), scene=1, name="B", triggered=True)
        self.d.song.scenes[1].set("is_triggered", False)
        self.assertFields(self.last("scene"), scene=1, triggered=False)

    def test_a_new_scene_logs_the_scene_names_and_the_clip_grid(self):
        self.add_scene("C")
        scenes = self.last("scenes")
        self.assertEqual(scenes["scenes"], ["A", "B", "C"])
        self.assertEqual(scenes["listeners"], listeners(self.d.song))
        self.assertGreaterEqual(scenes["bind_ms"], 0)
        self.assertEqual(list(scenes["clips"]), ["t0", "t1"])  # tracks with slots: no returns, no master
        self.assertEqual(scenes["clips"]["t0"]["0"]["name"], "Bass A")

    def test_the_new_scene_and_its_slots_are_watched(self):
        self.add_scene("C")
        self.tick()
        self.d.bass.clip_slots[2].clip = clip("Bass C")
        self.d.bass.clip_slots[2].set("has_clip", True)
        self.assertFields(self.last("clip_added"), track="t0", slot=2, name="Bass C")
        self.d.song.scenes[2].set("is_triggered", True)
        self.assertFields(self.last("scene"), scene=2, name="C")

    def test_the_scenes_and_clips_that_stay_are_not_watched_twice(self):
        self.add_scene("C")
        self.tick()
        self.assertEqual(self.d.song.scenes[0].count(), 1)
        self.assertEqual(self.d.bass.clip_slots[0].count(), 1)
        self.d.bass_clip.set("name", "Bass B")
        self.assertEqual(len(self.events("clip")), 1)

    def test_a_removed_scene_is_no_longer_watched(self):
        gone = self.d.song.scenes.pop()
        for track_ in (self.d.bass, self.d.drums):
            track_.clip_slots.pop()
        self.d.song.fire("scenes")
        self.assertEqual(self.last("scenes")["scenes"], ["A"])
        self.assertEqual(gone.count(), 0)


class TracksChangedTest(DemoCase):
    def add(self, new, at=None):
        """Put a track into the set, and let the script see it."""
        self.d.song.tracks.insert(len(self.d.song.tracks) if at is None else at, new)
        self.d.song.fire("tracks")
        self.tick()
        return new

    def remove(self, old):
        self.d.song.tracks.remove(old)
        self.d.song.fire("tracks")
        self.tick()

    def test_a_new_track_that_live_selects_at_once_is_logged_with_its_id(self):
        lead = track("Lead")
        self.d.song.tracks.append(lead)
        self.d.song.view.set("selected_track", lead)  # Live selects it before it says that there is one
        self.d.song.fire("tracks")
        self.assertEqual([e["e"] for e in self.events()][-2:], ["tracks", "select"])
        self.assertFields(self.last("select"), track="t2")

    def test_a_selection_in_the_tick_that_binds_the_whole_set_is_logged(self):
        self.d.song.view.set("selected_track", self.d.drums)
        self.d.song.return_tracks.append(track("Delay"))
        self.d.song.fire("return_tracks")
        self.assertEqual([e["e"] for e in self.events()][-2:], ["snapshot", "select"])
        self.assertFields(self.last("select"), track="t1")

    def test_an_added_track_is_logged_with_its_id_and_the_new_order(self):
        self.add(track("Lead", [slot(clip("Lead A")), slot()], [device("Synth", [param("Cutoff")])]))
        event = self.last("tracks")
        self.assertFields(event, order=["t0", "t1", "t2"], removed=[])
        (added,) = event["added"]
        self.assertFields(added, id="t2", name="Lead")
        self.assertEqual(added["clips"]["0"]["name"], "Lead A")
        self.assertEqual(added["devices"][0]["params"], [["Cutoff", 0.5, 0.0, 1.0]])

    def test_an_added_track_is_described_as_in_a_snapshot(self):
        self.add(track("Lead"))
        self.assertEqual(set(self.last("tracks")["added"][0]), set(self.last("snapshot")["tracks"][0]))

    def test_an_added_track_gives_no_new_snapshot(self):
        self.add(track("Lead"))
        self.assertEqual(len(self.events("snapshot")), 1)

    def test_the_added_track_is_watched(self):
        cutoff = param("Cutoff")
        lead = self.add(track("Lead", [slot()], [device("Synth", [cutoff])]))
        lead.set("mute", True)
        self.assertFields(self.last("track"), track="t2", name="Lead", prop="mute")
        cutoff.set("value", 0.9)
        self.assertFields(self.last("param"), track="t2", device="0", param="Cutoff")
        lead.clip_slots[0].clip = clip("Take")
        lead.clip_slots[0].set("has_clip", True)
        self.assertFields(self.last("clip_added"), track="t2", slot=0, name="Take")

    def test_the_other_tracks_keep_the_listeners_they_had(self):
        watched = [o for o in (self.d.macro, self.d.inner, self.d.bass, self.d.bass_clip, self.d.reverb)]
        before = [dict((prop, list(cbs)) for prop, cbs in o.listeners.items()) for o in watched]
        count = listeners(self.d.song)
        lead = self.add(track("Lead", [slot(), slot()], [device("Synth", [param("Cutoff")])]))
        for o, had in zip(watched, before, strict=True):
            for prop, cbs in had.items():
                self.assertEqual(len(o.listeners[prop]), len(cbs))
                for now, then in zip(o.listeners[prop], cbs, strict=True):
                    self.assertIs(now, then)  # not removed and added again
        self.assertEqual(listeners(self.d.song), count + listeners(lead))
        self.assertEqual(self.last("tracks")["listeners"], listeners(self.d.song))

    def test_adding_a_track_attaches_listeners_to_that_track_only(self):
        calls = []
        watch = self.script._watch
        self.script._watch = lambda group, *args: (calls.append(group), watch(group, *args))[1]
        lead = self.add(track("Lead", [slot(), slot()], [device("Synth", [param("Cutoff")])]))
        self.assertEqual(len(calls), listeners(lead))
        self.assertEqual({group.split("/")[0] for group in calls}, {"t2"})

    def test_a_removed_track_is_logged_and_no_longer_watched(self):
        self.remove(self.d.drums)
        self.assertFields(self.last("tracks"), order=["t0"], added=[], removed=["t1"])
        self.assertEqual(listeners(self.d.drums), 0)
        self.assertEqual(len(self.events("snapshot")), 1)

    def test_a_track_keeps_its_id_when_another_is_put_before_it(self):
        self.add(track("Lead"), at=0)
        self.assertEqual(self.last("tracks")["order"], ["t2", "t0", "t1"])
        self.d.bass.set("mute", True)
        self.assertFields(self.last("track"), track="t0", name="Bass")
        self.d.macro.set("value", 0.9)
        self.assertFields(self.last("param"), track="t0")
        self.d.song.view.set("selected_track", self.d.drums)
        self.assertFields(self.last("select"), track="t1")

    def test_a_track_that_moves_keeps_its_id(self):
        self.d.song.tracks.reverse()
        self.d.song.fire("tracks")
        self.assertFields(self.last("tracks"), order=["t1", "t0"], added=[], removed=[])
        self.d.drums.set("solo", True)
        self.assertFields(self.last("track"), track="t1", name="Drums")

    def test_the_id_of_a_removed_track_is_not_used_again(self):
        self.remove(self.d.drums)
        self.add(track("Lead"))
        self.assertFields(self.last("tracks"), order=["t0", "t2"], removed=[])
        self.assertEqual(self.last("tracks")["added"][0]["id"], "t2")

    def test_a_track_that_replaces_another_in_one_tick_is_added_and_the_other_removed(self):
        self.d.song.tracks[1] = track("Lead")
        self.d.song.fire("tracks")
        event = self.last("tracks")
        self.assertFields(event, order=["t0", "t2"], removed=["t1"])
        self.assertEqual([t["name"] for t in event["added"]], ["Lead"])
        self.assertEqual(listeners(self.d.drums), 0)

    def test_a_removed_track_that_can_no_longer_be_compared_is_still_removed(self):
        class Gone(type(self.d.drums)):
            def __eq__(self, other):
                raise RuntimeError("this object was deleted")

        self.d.song.tracks.remove(self.d.drums)
        self.d.drums.__class__ = Gone
        self.d.song.fire("tracks")
        self.assertFields(self.last("tracks"), order=["t0"], removed=["t1"])
        self.assertEqual(self.events("error"), [])
        self.d.reverb.set("mute", True)  # the return comes after the deleted track: it kept its id
        self.assertFields(self.last("track"), track="r0", name="Reverb")

    def test_a_track_list_that_cannot_be_read_leaves_the_ids_as_they_were(self):
        tracks, self.d.song.tracks = self.d.song.tracks, None
        self.d.song.fire("tracks")
        self.assertFields(self.last("error"), where="tick")
        self.d.song.tracks = tracks
        self.d.drums.set("mute", True)
        self.assertFields(self.last("track"), track="t1", name="Drums")

    def test_a_note_dump_that_was_due_for_a_removed_track_is_dropped(self):
        self.set("NOTES_QUIET_S", 5)
        self.d.drums.clip_slots[0].clip = clip("Beat", [(36, 0.0, 0.25, 100.0)])
        self.d.drums.clip_slots[0].set("has_clip", True)
        self.remove(self.d.drums)
        self.clock.now += 10
        self.assertEqual(self.events("notes"), [])
        self.assertEqual(self.events("error"), [])

    def test_a_device_change_on_a_track_removed_in_the_same_tick_is_skipped(self):
        self.d.drums.fire("devices")
        self.remove(self.d.drums)
        self.assertEqual(self.events("devices"), [])
        self.assertEqual(self.events("error"), [])

    def test_a_new_scene_in_the_same_tick_covers_the_new_track(self):
        lead = track("Lead", [slot(), slot(), slot(clip("Lead C"))])
        self.d.song.tracks.append(lead)
        self.d.song.fire("tracks")
        self.d.song.scenes.append(scene("C"))
        self.d.song.fire("scenes")
        self.assertEqual([e["e"] for e in self.events()][-2:], ["tracks", "scenes"])
        self.assertEqual(self.last("scenes")["clips"]["t2"]["2"]["name"], "Lead C")
        self.assertEqual(lead.clip_slots[2].count(), 1)  # watched once, though bound twice

    def test_a_new_return_track_gives_a_new_snapshot(self):
        self.d.song.return_tracks.append(track("Delay"))
        self.d.song.fire("return_tracks")
        self.assertEqual([t["id"] for t in self.last("snapshot")["tracks"]], ["t0", "t1", "r0", "r1", "master"])
        self.assertEqual(self.events("tracks"), [])

    def test_a_new_snapshot_keeps_the_ids_and_lists_the_tracks_in_their_order(self):
        self.add(track("Lead"), at=0)
        self.d.song.return_tracks.insert(0, track("Delay"))
        self.d.song.fire("return_tracks")
        tracks = self.last("snapshot")["tracks"]
        self.assertEqual([t["id"] for t in tracks], ["t2", "t0", "t1", "r1", "r0", "master"])
        self.assertEqual([t["name"] for t in tracks], ["Lead", "Bass", "Drums", "Delay", "Reverb", "Master"])
        self.d.bass.set("mute", True)
        self.assertFields(self.last("track"), track="t0", name="Bass")

    def test_nothing_is_watched_twice_after_a_new_snapshot(self):
        before = listeners(self.d.song)
        delay = track("Delay")
        self.d.song.return_tracks.append(delay)
        self.d.song.fire("return_tracks")
        self.tick()
        self.assertEqual(listeners(self.d.song), before + listeners(delay))
        self.assertEqual(self.last("snapshot")["listeners"], listeners(self.d.song))
        self.d.macro.set("value", 0.9)
        self.assertEqual(len(self.events("param")), 1)

    def test_a_track_and_a_return_in_one_tick_give_one_snapshot_and_nothing_else(self):
        self.d.song.tracks.append(track("Lead"))
        self.d.song.fire("tracks")
        self.d.song.return_tracks.append(track("Delay"))
        self.d.song.fire("return_tracks")
        self.assertEqual(len(self.events("snapshot")), 2)
        self.assertEqual(self.events("tracks"), [])
        self.assertEqual([t["id"] for t in self.last("snapshot")["tracks"]], ["t0", "t1", "t2", "r0", "r1", "master"])


class SetNameTest(DemoCase):
    def save_as(self, name):
        self.d.song.name, self.d.song.file_path = name, "/sets/%s.als" % name

    def test_a_set_saved_under_a_new_name_is_logged_once(self):
        self.save_as("demo 2")
        self.tick()
        self.assertEqual(len(self.events("set")), 1)
        self.assertFields(self.last("set"), name="demo 2", path="/sets/demo 2.als")

    def test_a_name_that_stays_is_not_logged(self):
        self.tick()
        self.assertEqual(self.events("set"), [])

    def test_the_file_is_renamed_at_the_end_to_the_name_the_set_has_then(self):
        started_as = self.script._log.path
        self.save_as("demo 2")
        self.script.disconnect()
        stamp = self.clock.strftime("%Y%m%d-%H%M%S")
        self.assertEqual(os.listdir(self.home), [stamp + " demo 2.jsonl"])
        self.assertNotEqual(self.script._log.path, started_as)
        self.assertEqual([e["e"] for e in self.events()][-2:], ["set", "end"])  # a save just before quitting

    def test_the_file_keeps_its_name_when_the_set_keeps_its(self):
        started_as = self.script._log.path
        self.script.disconnect()
        self.assertEqual(self.script._log.path, started_as)
        self.assertTrue(os.path.exists(started_as))

    def test_a_name_that_cannot_be_read_is_not_logged(self):
        del self.d.song.name
        self.tick()
        self.assertEqual(self.events("set") + self.events("error"), [])

    def test_a_rename_that_fails_leaves_the_log_where_it_was(self):
        started_as = self.script._log.path
        self.save_as("demo 2")
        os.mkdir(os.path.join(self.home, self.clock.strftime("%Y%m%d-%H%M%S") + " demo 2.jsonl"))
        self.script.disconnect()
        self.assertTrue(os.path.isfile(started_as))
        self.assertEqual(self.script._log.path, started_as)


class UnsavedSetTest(Case):
    def test_a_first_save_is_logged_and_names_the_file(self):
        unsaved = song(name="", file_path="")
        self.start(unsaved)
        unsaved.name, unsaved.file_path = "first", "/sets/first.als"
        self.assertFields(self.last("set"), name="first", path="/sets/first.als")
        self.script.disconnect()
        self.assertEqual(os.listdir(self.home), [self.clock.strftime("%Y%m%d-%H%M%S") + " first.jsonl"])


class ErrorTest(DemoCase):
    def test_a_listener_that_fails_becomes_an_error_event_and_the_logging_goes_on(self):
        self.d.bass.set("fired_slot_index", 7)  # there is no slot 7
        error = self.last("error")
        self.assertEqual(error["where"], "fired_slot_index")
        self.assertIn("IndexError", error["msg"])
        self.d.bass.set("mute", True)
        self.assertFields(self.last("track"), prop="mute", value=True)

    def test_a_note_dump_that_fails_becomes_an_error_event(self):
        self.d.bass_clip.get_notes_extended = lambda *args: 1 / 0
        self.d.bass_clip.fire("notes")
        self.assertFields(self.last("error"), where="notes")
        self.assertIn("ZeroDivisionError", self.last("error")["msg"])

    def test_a_parameter_that_fails_becomes_an_error_event(self):
        del self.d.macro.name
        self.d.macro.set("value", 0.9)
        self.assertFields(self.last("error"), where="pending")
        self.d.inner.set("value", 0.1)
        self.assertFields(self.last("param"), param="Decay")

    def test_a_rebind_that_fails_becomes_an_error_event(self):
        self.d.song.scenes = None  # cannot be listed
        self.d.song.fire("scenes")
        self.assertFields(self.last("error"), where="tick")
        self.d.bass.set("mute", True)
        self.assertFields(self.last("track"), prop="mute")


class NoListenerTest(Case):
    def test_a_property_without_a_listener_becomes_an_error_event(self):
        deaf = Deaf(name="C", is_triggered=False)
        self.start(song(scenes=("A",), tracks=[track("Bass")]))
        self.song.scenes.append(deaf)
        self.song.fire("scenes")
        self.assertFields(self.last("error"), where="watch is_triggered")
        self.assertEqual(self.last("scenes")["scenes"], ["A", "C"])
        self.song.scenes[0].set("is_triggered", True)
        self.assertFields(self.last("scene"), scene=0, name="A")


class MidiTest(DemoCase):
    def test_every_note_on_the_input_port_is_asked_for_without_taking_it_from_the_track(self):
        self.script.build_midi_map(11)
        self.assertEqual(len(forwarded), 16 * 128)
        self.assertEqual(
            set(forwarded), {(7, 11, channel, note, False) for channel in range(16) for note in range(128)}
        )

    def test_note_on_and_note_off_are_logged(self):
        self.script.receive_midi_chunk([(0x91, 60, 100), (0x81, 60, 64)])
        on, off = self.events("midi")
        self.assertFields(on, channel=1, note=60, velocity=100)
        self.assertFields(off, channel=1, note=60, velocity=0)

    def test_a_single_message_is_logged(self):
        self.script.receive_midi((0x90, 36, 127))
        self.assertFields(self.last("midi"), channel=0, note=36, velocity=127)

    def test_a_message_that_is_too_short_becomes_an_error_event(self):
        self.script.receive_midi_chunk([(0x90,), (0x90, 36, 127)])
        self.assertFields(self.last("error"), where="midi")
        self.assertFields(self.last("midi"), note=36)


class EndTest(DemoCase):
    def test_disconnect_removes_every_listener(self):
        self.assertGreater(listeners(self.d.song), 0)
        self.script.disconnect()
        self.assertEqual(listeners(self.d.song), 0)

    def test_the_log_ends_with_an_end_line_and_is_closed(self):
        self.script.disconnect()
        self.assertEqual(self.events()[-1]["e"], "end")
        self.assertTrue(self.script._log.file.closed)

    def test_the_end_line_says_how_many_ticks_the_log_had(self):
        for _ in range(3):
            self.tick()
        self.script.disconnect()
        self.assertFields(self.events()[-1], e="end", ticks=3)

    def test_listeners_added_after_the_start_are_removed_too(self):
        new = clip("Beat")
        self.d.drums.clip_slots[0].clip = new
        self.d.drums.clip_slots[0].set("has_clip", True)
        lead = track("Lead", devices=[device("Synth", [param("Cutoff")])])
        self.d.song.tracks.append(lead)
        self.d.song.fire("tracks")
        self.tick()
        self.script.disconnect()
        self.assertEqual(listeners(self.d.song), 0)


class StreamedScriptTest(Case):
    def test_with_a_host_in_the_config_the_log_is_streamed(self):
        client = self.client(half_close=True)
        d = demo()
        self.start(d.song, host="127.0.0.1", port=client.port)
        d.song.set("is_playing", True)
        size = self.script._log.size
        with open(self.script._log.path, "rb") as f:
            self.assertEqual(client.read(self.tick, size), f.read())
        self.assertTrue(client.data.startswith(b'{"seq":1,'))


class ReleaseTest(unittest.TestCase):
    def test_the_newest_changelog_entry_is_the_version(self):
        # CI releases __version__ with this entry as the release notes
        with open(os.path.join(ROOT, "CHANGELOG.md")) as f:
            newest = re.search(r"^## \[(\d[^\]]*)\]", f.read(), re.M)
        self.assertEqual(newest and newest.group(1), abledump.__version__)


if __name__ == "__main__":
    unittest.main()
