"""What the pads of a Push play: the pads a Drum Rack shows, and the song's scale."""

from support import Case, Deaf, abledump, chain, device, drum_rack, listeners, pads, param, scroll, slot, song, track


class Vector:
    """What Live gives for scale_intervals: it can be read in a loop, and JSON does not know it."""

    def __init__(self, *items):
        self.items = items

    def __iter__(self):
        return iter(self.items)


MINOR, MAJOR = (0, 2, 3, 5, 7, 8, 10), (0, 2, 4, 5, 7, 9, 11)


class PadsCase(Case):
    """Drums: a Drum Rack that shows the pads from 36, and a rack with a Drum Rack in its chain.
    Bass: an Operator."""

    def setUp(self):
        super().setUp()
        self.kick = chain("Kick", [device("Simpler")])
        self.kick.in_note = 36
        self.macro = param("Macro 1", 0.0)
        self.rack = drum_rack(first=36, parameters=[self.macro], chains=[self.kick])
        self.inner = drum_rack("Inner", first=60)
        self.fx = device("Rack", chains=[chain("Chain", [self.inner])])
        self.drums = track("Drums", [slot()], [self.rack, self.fx])
        self.bass = track("Bass", [slot()], [device("Operator")])
        scale = {"root_note": 2, "scale_name": "Minor", "scale_mode": True, "scale_intervals": Vector(*MINOR)}
        self.start(song([self.drums, self.bass], **scale))

    def devices(self, track_=0):
        return self.events("snapshot")[0]["tracks"][track_]["devices"]


class PadsTest(PadsCase):
    def test_the_snapshot_has_the_pitches_of_the_sixteen_pads_a_drum_rack_shows(self):
        rack, fx = self.devices()
        self.assertEqual(rack["pads"], list(range(36, 52)))
        self.assertEqual(fx["chains"][0]["devices"][0]["pads"], list(range(60, 76)), "a Drum Rack inside a rack")

    def test_only_a_drum_rack_has_pads(self):
        self.assertNotIn("pads", self.devices()[1])  # a rack of another kind
        self.assertNotIn("pads", self.devices(1)[0])

    def test_a_chain_of_a_drum_rack_has_the_pitch_that_plays_it(self):
        rack, fx = self.devices()
        self.assertFields(rack["chains"][0], name="Kick", in_note=36)
        self.assertNotIn("in_note", fx["chains"][0])  # the chain of another rack has none

    def test_other_pads_in_view_are_logged_once(self):
        scroll(self.rack, 52)  # Live calls two listeners for it
        self.assertEqual(
            [(e["track"], e["device"], e["pads"]) for e in self.events("pads")], [("t0", "0", list(range(52, 68)))]
        )
        self.rack.fire("visible_drum_pads")  # Live calls again, and the pads are the same
        self.assertEqual(len(self.events("pads")), 1)
        scroll(self.rack, 36)
        self.assertEqual([e["pads"][0] for e in self.events("pads")], [52, 36], "back where they were")

    def test_either_of_the_two_listeners_is_enough(self):
        self.rack.visible_drum_pads = pads(40)
        self.rack.fire("visible_drum_pads")
        self.assertEqual(self.last("pads")["pads"][0], 40)
        self.rack.visible_drum_pads = pads(44)
        self.rack.view.fire("drum_pads_scroll_position")
        self.assertEqual(self.last("pads")["pads"][0], 44)

    def test_pads_that_moved_twice_within_a_tick_are_logged_once_with_the_last(self):
        scroll(self.rack, 40)
        scroll(self.rack, 44)
        self.assertEqual([e["pads"][0] for e in self.events("pads")], [44])

    def test_a_listener_call_without_other_pads_is_not_logged(self):
        self.rack.fire("visible_drum_pads")
        self.rack.view.fire("drum_pads_scroll_position")
        scroll(self.inner, 64)
        scroll(self.inner, 60)  # and back, within the tick
        self.assertEqual(self.events("pads"), [])

    def test_a_drum_rack_inside_a_rack_is_logged_with_its_path(self):
        scroll(self.inner, 64)
        self.assertFields(self.last("pads"), track="t0", device="1/0/0", pads=list(range(64, 80)))

    def test_a_drum_rack_that_is_added_is_logged_with_its_pads_and_watched(self):
        new = drum_rack("New", first=48)
        self.bass.devices.append(new)
        self.bass.fire("devices")
        self.assertEqual(self.last("devices")["devices"][1]["pads"], list(range(48, 64)))
        scroll(new, 52)
        self.assertFields(self.last("pads"), track="t1", device="1")

    def test_a_removed_drum_rack_is_no_longer_watched_and_the_other_gets_its_new_path(self):
        self.drums.devices.remove(self.rack)
        self.drums.fire("devices")
        self.tick()
        self.assertEqual(listeners(self.rack), 0)
        scroll(self.rack, 52)
        scroll(self.inner, 64)
        self.assertEqual([e["device"] for e in self.events("pads")], ["0/0/0"])

    def test_binding_the_devices_again_does_not_log_the_pads_twice(self):
        self.drums.devices.append(device("Utility"))
        self.drums.fire("devices")
        self.tick()
        scroll(self.rack, 52)
        self.assertEqual(len(self.events("pads")), 1)
        self.assertEqual(self.rack.count() + self.rack.view.count(), 3)  # chains, and the two for the pads

    def test_pads_that_cannot_be_read_are_an_error_and_the_rest_is_logged(self):
        broken = drum_rack("Broken")
        del broken.visible_drum_pads
        self.drums.devices.append(broken)
        self.drums.fire("devices")
        tree = self.last("devices")["devices"]
        self.assertFields(tree[2], name="Broken", pads=None)
        self.assertEqual(tree[0]["pads"], list(range(36, 52)))
        self.assertFields(self.last("error"), where="pads")

    def test_pads_that_cannot_be_listened_to_are_an_error_and_are_in_the_snapshot(self):
        deaf = Deaf(name="Deaf", class_name="DrumGroupDevice", parameters=[], can_have_chains=False)
        deaf.can_have_drum_pads, deaf.visible_drum_pads, deaf.view = True, self.rack.visible_drum_pads, Deaf()
        self.bass.devices.append(deaf)
        self.bass.fire("devices")
        self.assertEqual(self.last("devices")["devices"][1]["pads"], list(range(36, 52)))
        self.assertEqual(
            [e["where"] for e in self.events("error")], ["watch visible_drum_pads", "watch drum_pads_scroll_position"]
        )

    def test_the_set_as_it_was_loaded_has_the_pads_and_adds_no_listener(self):
        count = listeners(self.song)
        scroll(self.rack, 52)
        self.macro.set("value", 0.9)  # the set gets its values
        for _ in range(abledump.LOAD_QUIET + 1):
            self.tick()
        loaded = [snapshot for snapshot in self.logged("snapshot") if snapshot.get("loaded")]
        self.assertEqual(loaded[0]["tracks"][0]["devices"][0]["pads"], list(range(52, 68)))
        self.assertEqual(listeners(self.song), count)
        scroll(self.rack, 56)
        self.assertEqual([e["pads"][0] for e in self.events("pads")], [52, 56])


class ScaleTest(PadsCase):
    def test_the_snapshot_has_the_key_and_the_scale_with_its_intervals_as_a_list(self):
        found = self.events("snapshot")[0]["song"]
        self.assertFields(found, root_note=2, scale_name="Minor", scale_mode=True, scale_intervals=list(MINOR))

    def test_a_change_of_key_or_scale_is_logged(self):
        self.song.set("scale_intervals", Vector(*MAJOR))
        self.assertFields(self.last("song"), prop="scale_intervals", value=list(MAJOR))
        self.song.set("scale_name", "Major")
        self.assertFields(self.last("song"), prop="scale_name", value="Major")
        self.song.set("root_note", 0)  # C: a value that is not true
        self.assertFields(self.last("song"), prop="root_note", value=0)
        self.song.set("scale_mode", False)
        self.assertFields(self.last("song"), prop="scale_mode", value=False)

    def test_a_scale_that_live_reports_again_unchanged_is_not_logged(self):
        self.song.fire("scale_intervals")  # Live does this for every new clip
        self.assertEqual(self.events("song"), [])
        self.song.set("scale_intervals", Vector(*MAJOR))
        self.song.fire("scale_intervals")
        self.assertEqual([event["value"] for event in self.events("song")], [list(MAJOR)])

    def test_a_live_without_these_properties_logs_the_rest(self):
        for name in ("scale_mode", "scale_intervals"):
            delattr(self.song, name)
        self.song.fire("tracks")
        self.song.set("is_playing", True)
        self.assertFields(self.last("song"), prop="is_playing", value=True)
        self.assertEqual(self.events("error"), [])
