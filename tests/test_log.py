"""The helpers, the config file, the log file and its TCP stream."""

import json
import os
import select
import socket
import time
import types
import unittest
from unittest import mock

from support import Case, Obj, abledump, free_port, wait_until


class HelpersTest(unittest.TestCase):
    def test_get_reads_a_property(self):
        self.assertEqual(abledump.get(Obj(name="Bass"), "name"), "Bass")

    def test_get_gives_the_default_for_a_property_the_object_lacks(self):
        self.assertIsNone(abledump.get(Obj(), "arm"))
        self.assertEqual(abledump.get(Obj(), "arm", False), False)

    def test_get_gives_the_default_for_a_property_that_raises(self):
        class Group:
            @property
            def arm(self):  # as Live does for arm on a group track
                raise RuntimeError("Master or sendtracks have no 'Arm' state!")

        self.assertEqual(abledump.get(Group(), "arm", "n/a"), "n/a")

    def test_props_leaves_out_what_the_object_lacks(self):
        self.assertEqual(
            abledump.props(Obj(name="Bass", mute=False), ("name", "mute", "gain")), {"name": "Bass", "mute": False}
        )

    def test_log_path_is_the_start_time(self):
        with mock.patch.object(abledump, "HOME", "/home"):
            self.assertEqual(abledump.log_path("20261218-202713", ""), os.path.join("/home", "20261218-202713.jsonl"))
            self.assertEqual(abledump.log_path("20261218-202713", None), os.path.join("/home", "20261218-202713.jsonl"))

    def test_log_path_carries_the_set_name(self):
        with mock.patch.object(abledump, "HOME", "/home"):
            self.assertEqual(
                abledump.log_path("20261218-202713", "My Set"), os.path.join("/home", "20261218-202713 My Set.jsonl")
            )

    def test_log_path_keeps_a_slash_out_of_the_file_name(self):
        with mock.patch.object(abledump, "HOME", "/home"):
            self.assertEqual(abledump.log_path("1", "a/b"), os.path.join("/home", "1 a-b.jsonl"))


class ConfigTest(Case):
    def write(self, text):
        path = os.path.join(self.home, "config.json")
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_no_file_gives_the_defaults(self):
        config = abledump.load_config(os.path.join(self.home, "config.json"))
        self.assertEqual(
            config,
            {
                "host": None,
                "port": 9100,
                "params": True,
                "loaded_snapshot": True,
                "driven_params": False,
                "ports": True,
            },
        )

    def test_the_file_overrides_the_defaults_it_names(self):
        config = abledump.load_config(
            self.write(
                '{"host": "10.0.0.5", "params": "top", "loaded_snapshot": false, "driven_params": true,'
                ' "ports": ["Push"]}'
            )
        )
        self.assertEqual(
            config,
            {
                "host": "10.0.0.5",
                "port": 9100,
                "params": "top",
                "loaded_snapshot": False,
                "driven_params": True,
                "ports": ["Push"],
            },
        )

    def test_a_broken_file_gives_the_defaults_and_says_so(self):
        config = abledump.load_config(self.write('{"host": '))
        self.assertEqual((config["host"], config["port"], config["params"]), (None, 9100, True))
        self.assertIn("config_error", config)

    def test_loading_does_not_change_the_defaults(self):
        abledump.load_config(self.write('{"port": 1}'))
        self.assertEqual(abledump.DEFAULTS["port"], 9100)


class LogFileTest(Case):
    def lines(self, log):
        log.pump()
        with open(log.path, "rb") as f:
            return f.read().splitlines()

    def test_each_event_is_one_numbered_line_of_compact_json(self):
        log = self.log()
        log.write({"e": "song", "value": True})
        log.write({"e": "end"})
        self.assertEqual(self.lines(log), [b'{"seq":1,"e":"song","value":true}', b'{"seq":2,"e":"end"}'])

    def test_a_value_json_cannot_hold_is_written_as_text(self):
        log = self.log()
        log.write({"e": "x", "value": 1 + 2j})  # a complex number: not JSON
        self.assertEqual(json.loads(self.lines(log)[0])["value"], "(1+2j)")

    def test_size_is_the_length_of_the_file(self):
        log = self.log()
        log.write({"e": "clip", "name": "Zöld ✓"})
        log.pump()
        self.assertEqual(log.size, os.path.getsize(log.path))

    def test_an_existing_file_is_added_to(self):
        first = self.log()
        first.write({"e": "one"})
        first.close()
        second = self.log()
        self.assertEqual(second.size, first.size)  # it knows how long the file already is
        second.write({"e": "two"})
        self.assertEqual([json.loads(line)["e"] for line in self.lines(second)], ["one", "two"])

    def test_without_a_host_nothing_is_sent(self):
        log = self.log()
        log.write({"e": "x"})
        with mock.patch.object(socket, "socket", wraps=socket.socket) as made:
            log.pump()
        self.assertEqual(made.call_count, 0)
        self.assertIsNone(log.sock)


# What the script has of the select module on Windows.
ONLY_SELECT = types.SimpleNamespace(select=select.select)


class ReadyTest(Case):
    """ready() says the same of a socket whichever call it asks, and whatever the socket's number."""

    def pair(self):
        ours, theirs = socket.socketpair()
        for sock in (ours, theirs):
            sock.setblocking(False)
            self.addCleanup(sock.close)
        return ours, theirs

    def check(self):
        ours, theirs = self.pair()
        self.assertEqual(abledump.ready(ours), (False, True), "nothing to read, room to send")
        theirs.send(b"x")
        self.assertEqual(abledump.ready(ours), (True, True), "something to read")
        ours.recv(10)
        self.assertEqual(abledump.ready(ours), (False, True), "read")
        with self.assertRaises(BlockingIOError):
            while True:
                ours.send(b"x" * 65536)
        self.assertEqual(abledump.ready(ours), (False, False), "the buffer is full")

        ours, theirs = self.pair()
        theirs.shutdown(socket.SHUT_WR)
        self.assertEqual(abledump.ready(ours), (True, True), "the other side sends no more, and still reads")
        ours.send(b"still here")
        self.assertEqual(theirs.recv(10), b"still here")

        ours, theirs = self.pair()
        theirs.close()
        self.assertEqual(abledump.ready(ours), (True, True), "gone: reading or sending says so")
        return ours.fileno()

    def test_as_this_system_asks(self):
        self.check()

    def test_with_select_alone(self):
        self.set("select", ONLY_SELECT)
        self.check()

    def test_a_socket_numbered_above_1023(self):
        self.crowd()
        self.assertGreater(self.check(), 1023)

    def test_select_refuses_that_socket(self):  # why ready() is there
        self.crowd()
        self.set("select", ONLY_SELECT)
        with self.assertRaises(ValueError):
            abledump.ready(self.pair()[0])


class StreamTest(Case):
    def stream(self, client, lines=3, pad=0, name="log.jsonl"):
        """A log that streams to the client, with some lines in it."""
        log = self.log("127.0.0.1", client.port, name)
        for i in range(lines):
            log.write({"e": "x", "i": i, "pad": "p" * pad})
        return log

    def content(self, log):
        with open(log.path, "rb") as f:
            return f.read()

    def test_the_client_gets_the_file(self):
        client = self.client()
        log = self.stream(client)
        self.assertEqual(client.read(log.pump, log.size), self.content(log))

    def test_a_file_longer_than_one_send_arrives_whole(self):
        client = self.client()
        log = self.stream(client, lines=40, pad=10000)  # 400 KB: several sends of 64 KB
        self.assertGreater(log.size, 5 * 65536)
        self.assertEqual(client.read(log.pump, log.size), self.content(log))

    def test_a_client_that_closes_its_sending_side_still_gets_everything(self):
        # `nc` does this when it is started without a terminal. It is not a hang-up.
        client = self.client(half_close=True)
        log = self.stream(client, lines=40, pad=10000)
        self.assertEqual(client.read(log.pump, log.size), self.content(log))
        for _ in range(50):  # and the file is not sent a second time
            log.pump()
            client.poll()
        self.assertEqual(client.data, self.content(log))

    def test_new_lines_follow_without_a_replay(self):
        for half_close in (False, True):
            with self.subTest(half_close=half_close):
                client = self.client(half_close=half_close)
                log = self.stream(client, name="follow-%s.jsonl" % half_close)
                client.read(log.pump, log.size)
                log.write({"e": "later"})
                self.assertEqual(client.read(log.pump, log.size), self.content(log))

    def test_a_restarted_client_gets_the_file_again_from_the_first_line(self):
        for half_close in (False, True):
            with self.subTest(half_close=half_close):
                client = self.client(half_close=half_close)
                log = self.stream(client, name="restart-%s.jsonl" % half_close)
                client.read(log.pump, log.size)
                client.drop()
                log.write({"e": "after the restart"})  # the script notices at its next send
                data = client.read(log.pump, log.size)
                self.assertEqual(data, self.content(log))
                self.assertTrue(data.startswith(b'{"seq":1,'))

    def test_a_client_that_starts_late_is_found(self):
        port = free_port()
        log = self.log("127.0.0.1", port)
        log.write({"e": "before anyone listens"})
        for _ in range(20):  # refused: no error reaches the caller
            log.pump()
        client = self.client(port=port)
        self.assertEqual(client.read(log.pump, log.size), self.content(log))

    def test_it_waits_retry_s_between_attempts(self):
        self.set("RETRY_S", 3)
        log = self.log("127.0.0.1", free_port())
        log.write({"e": "x"})
        with mock.patch.object(socket, "socket", wraps=socket.socket) as made:
            log.pump()
            wait_until(lambda: (log.pump(), log.sock is None)[1])  # the attempt was refused
            for _ in range(5):
                log.pump()
            self.assertEqual(made.call_count, 1)  # too early for another
            self.clock.now += 3
            log.pump()
            self.assertEqual(made.call_count, 2)

    def test_a_client_that_does_not_read_never_holds_the_caller_up(self):
        client = self.client()  # it listens, and never reads
        log = self.log("127.0.0.1", client.port)
        log.write({"e": "big", "pad": "p" * (32 << 20)})
        started = time.time()
        for _ in range(600):
            log.pump()
        self.assertLess(time.time() - started, 20)
        self.assertLess(log.sent, log.size)  # the rest waits in the file

    def test_a_full_buffer_does_not_end_the_connection(self):
        for half_close in (False, True):
            with self.subTest(half_close=half_close):
                client = self.client(half_close=half_close)
                log = self.stream(client, name="full-%s.jsonl" % half_close)
                client.read(log.pump, log.size)
                sock = log.sock
                log.write({"e": "big", "pad": "p" * (16 << 20)})
                for _ in range(600):  # the client does not read now
                    log.pump()
                self.assertIs(log.sock, sock)
                self.assertLess(log.sent, log.size)
                self.assertEqual(client.read(log.pump, log.size), self.content(log))
                self.assertIs(log.sock, sock)

    def test_the_script_streams_its_log_without_an_error(self):
        client = self.client()
        self.start(host="127.0.0.1", port=client.port)
        log = self.script._log
        client.read(self.tick, log.size)
        for _ in range(20):
            self.tick()
            client.poll()
        self.assertEqual([e for e in self.logged("error") if e["where"] == "pump"], [])
        self.assertEqual(client.read(self.tick, log.size), self.content(log))

    def test_close_sends_what_is_left(self):
        client = self.client()
        log = self.stream(client)
        client.read(log.pump, log.size)
        log.write({"e": "end"})
        log.close()
        self.assertEqual(client.read(lambda: None, log.size), self.content(log))
        self.assertTrue(log.file.closed)


class StreamAbove1023Test(StreamTest):
    """All of it again in a Live with so many files open that the socket's number is above 1023."""

    def setUp(self):
        super().setUp()
        self.crowd()

    def test_the_client_gets_the_file(self):
        client = self.client()
        log = self.stream(client)
        self.assertEqual(client.read(log.pump, log.size), self.content(log))
        self.assertGreater(log.sock.fileno(), 1023)


class StreamWithSelectAloneTest(StreamTest):
    """All of it again as Windows does it."""

    def setUp(self):
        super().setUp()
        self.set("select", ONLY_SELECT)


if __name__ == "__main__":
    unittest.main()
