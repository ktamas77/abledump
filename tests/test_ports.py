"""MIDI ports: the helper that reads them, and what the script makes of its lines."""

import os
import sys
import textwrap
import time
import unittest

from support import REAL_HELPER, Case, FakePorts, demo, wait_until

PUSH = "Ableton Push 3 Live Port"


class PortLinesTest(Case):
    """The helper's lines, as the script logs them. No program is started."""

    def setUp(self):
        super().setUp()
        self.d = demo()
        self.start(self.d.song)

    def read(self, *lines):
        """Log one tick in which the helper printed these lines, after it named its ports."""
        self.script._ports = FakePorts(["P 0 " + PUSH, "P 1 Keys"], list(lines))
        self.tick()
        self.tick()
        return [{k: v for k, v in e.items() if k not in ("seq", "t", "beat", "e")} for e in self.logged("midi")]

    def test_the_ports_that_are_read_are_logged_by_name(self):
        self.read()
        self.assertEqual(self.last("ports")["ports"], [PUSH, "Keys"])

    def test_a_port_that_was_plugged_in_again_is_named_once(self):
        self.script._ports = FakePorts(["P 0 Keys"], ["P 1 Keys"])
        self.tick()
        self.tick()
        self.assertEqual([e["ports"] for e in self.logged("ports")], [["Keys"], ["Keys"]])

    def test_a_port_that_comes_later_is_logged_with_the_others(self):
        self.script._ports = FakePorts(["P 0 " + PUSH], [], ["P 1 Keys"])
        for _ in range(3):
            self.tick()
        self.assertEqual([e["ports"] for e in self.logged("ports")], [[PUSH], [PUSH, "Keys"]])

    def test_a_note_says_its_port_when_it_was_played_and_how_hard(self):
        self.assertEqual(
            self.read("M 1800000000.25 0 147 52 66"),
            [{"port": PUSH, "at": 1800000000.25, "channel": 3, "note": 52, "velocity": 66}],
        )

    def test_the_same_note_on_another_port_says_that_port(self):
        self.assertEqual([e["port"] for e in self.read("M 1.0 0 144 60 100", "M 1.1 1 144 60 100")], [PUSH, "Keys"])

    def test_a_note_off_has_velocity_zero_whichever_way_it_was_sent(self):
        events = self.read("M 1.0 0 128 52 64", "M 1.1 0 144 53 0")
        self.assertEqual([(e["note"], e["velocity"]) for e in events], [(52, 0), (53, 0)])

    def test_every_note_of_a_tick_is_logged(self):
        events = self.read("M 1.0 0 144 52 60", "M 1.1 0 128 52 0", "M 1.2 0 144 52 70")
        self.assertEqual([e["velocity"] for e in events], [60, 0, 70])

    def test_a_controller_is_logged_once_a_tick_with_its_last_value(self):
        events = self.read("M 1.0 0 176 74 1", "M 1.1 0 176 74 3", "M 1.2 0 176 74 2")
        self.assertEqual(events, [{"port": PUSH, "at": 1.2, "channel": 0, "cc": 74, "value": 2, "n": 3}])

    def test_other_controllers_channels_and_ports_are_logged_apart(self):
        events = self.read("M 1.0 0 176 74 1", "M 1.1 0 176 75 1", "M 1.2 0 177 74 1", "M 1.3 1 176 74 1")
        self.assertEqual(
            [(e["port"], e["channel"], e["cc"], e["n"]) for e in events],
            [(PUSH, 0, 74, 1), (PUSH, 0, 75, 1), (PUSH, 1, 74, 1), ("Keys", 0, 74, 1)],
        )

    def test_the_pressure_of_a_channel_is_logged_once_a_tick(self):
        events = self.read("M 1.0 0 211 40 0", "M 1.1 0 211 90 0")
        self.assertEqual(events, [{"port": PUSH, "at": 1.1, "channel": 3, "pressure": 90, "n": 2}])

    def test_the_pressure_of_a_key_is_logged_for_that_key(self):
        events = self.read("M 1.0 1 160 60 40", "M 1.1 1 160 60 50", "M 1.2 1 160 62 70")
        self.assertEqual([(e["note"], e["pressure"], e["n"]) for e in events], [(60, 50, 2), (62, 70, 1)])
        self.assertNotIn("velocity", events[0])

    def test_pitch_bend_is_logged_around_zero(self):
        events = self.read("M 1.0 0 225 0 64", "M 2.0 0 226 0 0", "M 3.0 0 227 127 127")
        self.assertEqual([e["bend"] for e in events], [0, -8192, 8191])

    def test_a_program_change_is_logged(self):
        self.assertEqual(
            self.read("M 1.0 1 192 5 0"), [{"port": "Keys", "at": 1.0, "channel": 0, "program": 5, "n": 1}]
        )

    def test_the_lines_of_a_tick_are_in_the_order_they_were_played(self):
        events = self.read("M 1.0 0 147 52 66", "M 1.1 0 211 90 0", "M 1.2 0 131 52 0")
        self.assertEqual([e["at"] for e in events], [1.0, 1.1, 1.2])

    def test_the_next_tick_counts_again(self):
        self.script._ports = FakePorts(["M 1.0 0 176 74 1", "M 1.1 0 176 74 1"], ["M 2.0 0 176 74 1"])
        self.tick()
        self.tick()
        self.assertEqual([e["n"] for e in self.logged("midi")], [2, 1])

    def test_a_line_that_was_cut_off_is_left_out_and_the_others_are_logged(self):
        events = self.read("M 1.0 0 144 52", "M x 0 144 52 66", "M", "P", "?", "", "M 2.0 0 144 53 66")
        self.assertEqual([e["note"] for e in events], [53])
        self.assertEqual(self.events("error"), [])

    def test_a_helper_that_ended_is_logged_as_an_error_and_not_read_again(self):
        ports = FakePorts()
        ports.proc.poll = lambda: 9
        ports.proc.returncode = 9
        self.script._ports = ports
        self.tick()
        self.tick()
        (error,) = self.events("error")
        self.assertFields(error, where="ports", msg="the helper ended: 9")
        self.assertIsNone(self.script._ports)

    def test_a_turn_of_an_encoder_is_logged_before_the_parameter_it_moved(self):
        self.script._ports = FakePorts(["M 1.0 0 176 71 1"])
        self.d.macro.set("value", 0.9)  # logged on the tick, like the encoder
        self.tick()
        self.assertEqual([e["e"] for e in self.logged()][-2:], ["midi", "param"])

    def test_disconnect_stops_the_helper(self):
        ports = self.script._ports = FakePorts()
        self.script.disconnect()
        self.assertTrue(ports.closed)


@unittest.skipIf(os.name == "nt", "the helper is for macOS, and a fake one here needs a #! line")
class HelperTest(Case):
    """The script with a program in the helper's place."""

    def helper(self, body, **config):
        """Start the script with a helper that is a Python script with this body."""
        path = os.path.join(self.home, "helper")
        with open(path, "w") as f:
            f.write("#!%s\nimport sys, time\n%s" % (sys.executable, textwrap.dedent(body)))
        os.chmod(path, 0o755)
        self.set("HELPER", path)
        self.start(**config)
        return self.script._ports

    def until(self, kind, count=1):
        """Tick until the log has this many events of the kind."""
        wait_until(lambda: len(self.events(kind)) >= count)
        return self.logged(kind)

    def test_the_helper_is_started_and_what_it_prints_is_logged(self):
        self.helper("""
            print("P 0 Keys\\nM 1.5 0 144 60 100", flush=True)
            time.sleep(60)
        """)
        self.assertFields(self.events("ports")[0], ports=[], spawn_ms=0)
        (note,) = self.until("midi")
        self.assertFields(note, port="Keys", at=1.5, note=60, velocity=100)
        self.assertEqual(self.logged("ports")[-1]["ports"], ["Keys"])

    def test_a_line_that_comes_in_two_parts_is_logged_when_it_is_whole(self):
        self.helper("""
            sys.stdout.write("P 0 Keys\\nM 1.5 0 144 6"); sys.stdout.flush()
            time.sleep(0.3)
            sys.stdout.write("0 100\\n"); sys.stdout.flush()
            time.sleep(60)
        """)
        (note,) = self.until("midi")
        self.assertFields(note, note=60, velocity=100)

    def test_a_list_in_the_config_goes_to_the_helper_as_the_ports_to_read(self):
        self.helper(
            """
            print("P 0 " + "|".join(sys.argv[1:]), flush=True)
            time.sleep(60)
        """,
            ports=["Push", "Keys"],
        )
        self.assertEqual(self.until("ports", 2)[-1]["ports"], ["Push|Keys"])

    def test_one_name_in_the_config_is_one_port_to_read_not_its_letters(self):
        self.helper(
            """
            print("P 0 " + "|".join(sys.argv[1:]), flush=True)
            time.sleep(60)
        """,
            ports="Push",
        )
        self.assertEqual(self.until("ports", 2)[-1]["ports"], ["Push"])

    def test_an_empty_list_starts_no_helper(self):
        self.assertIsNone(self.helper("raise SystemExit('started')", ports=[]))
        self.assertEqual(self.events("ports") + self.events("error"), [])

    def test_a_value_that_names_no_ports_is_an_error_and_starts_no_helper(self):
        for value in (5, None, {"Push": True}, ["Push", 5], ["Push", ""], ""):
            with self.subTest(value=value):
                self.assertIsNone(self.helper("raise SystemExit('started')", ports=value))
                self.assertEqual(self.events("ports"), [])
                self.assertFields(self.last("error"), where="ports")
                self.assertIn("must be true, false or a list of names", self.last("error")["msg"])
                self.script.disconnect()

    def test_with_all_ports_the_helper_gets_no_argument(self):
        self.helper("""
            print("P 0 %d" % len(sys.argv[1:]), flush=True)
            time.sleep(60)
        """)
        self.assertEqual(self.until("ports", 2)[-1]["ports"], ["0"])

    def test_ports_false_starts_no_helper(self):
        self.assertIsNone(self.helper("raise SystemExit('started')", ports=False))
        self.assertEqual(self.events("ports") + self.events("error"), [])

    def test_an_install_without_the_helper_logs_the_rest(self):
        self.start()
        self.assertIsNone(self.script._ports)
        self.assertEqual([e["e"] for e in self.events()], ["session", "snapshot"])

    def test_a_helper_that_cannot_be_started_is_an_error_and_the_rest_is_logged(self):
        path = os.path.join(self.home, "helper")
        with open(path, "w") as f:
            f.write("not a program")
        os.chmod(path, 0o755)
        self.set("HELPER", path)
        self.start()
        self.assertFields(self.last("error"), where="ports")
        self.assertEqual(self.events("snapshot")[0]["e"], "snapshot")

    def test_a_helper_that_ends_is_logged_once(self):
        self.helper("raise SystemExit(3)")
        (error,) = self.until("error")
        self.assertFields(error, where="ports", msg="the helper ended: 3")
        self.tick()
        self.assertEqual(len(self.events("error")), 1)

    def test_disconnect_ends_the_helper(self):
        proc = self.helper("time.sleep(60)").proc
        self.script.disconnect()
        self.assertIsNotNone(proc.poll())

    def test_reading_never_waits_for_the_helper(self):
        self.helper("time.sleep(3)")
        started = time.monotonic()
        self.tick()  # with a pipe that blocks, this would last until the helper ends
        self.assertLess(time.monotonic() - started, 1.5)


@unittest.skipUnless(os.path.exists(REAL_HELPER), "midi-helper is not built here: run install.sh on a Mac")
class RealHelperTest(Case):
    def test_the_real_helper_starts_names_its_ports_in_its_own_format_and_stops(self):
        self.set("HELPER", REAL_HELPER)
        self.start()
        proc = self.script._ports.proc
        for _ in range(5):
            self.tick()
        self.assertEqual(self.events("error"), [])
        self.assertIsNone(proc.poll())
        for names in (e["ports"] for e in self.events("ports")):
            self.assertTrue(all(isinstance(name, str) and name for name in names))
        self.script.disconnect()
        self.assertIsNotNone(proc.poll())


if __name__ == "__main__":
    unittest.main()
