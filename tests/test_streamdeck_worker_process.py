import tempfile
import threading
import time
import unittest

from ai_usage_sentinel.streamdeck.controller import Controller
from ai_usage_sentinel.streamdeck.worker import valid_state, worker_main


def scripted_worker(channel, observations, counter, state):
    with counter.get_lock():
        counter.value += 1
        attempt = counter.value
    observations.put(("start", attempt, dict(state)))
    channel.send(("connected",))
    if attempt == 1:
        # PAGE, brightness, then POWER off. Each key must be acknowledged
        # before the worker sends the next one.
        for key in (10, 13, 14):
            channel.send(("key", key))
            if not channel.poll(3):
                return
            reply = channel.recv()
            if not (isinstance(reply, tuple) and reply[0] == "state"):
                return
        return
    while True:
        if channel.poll(0.1):
            if channel.recv() == ("stop",):
                return


def eof_worker(channel, state):
    channel.send(("connected",))
    # Deliberately close without a shutdown message.


def disconnected_after_key(channel, state):
    channel.send(("key", 10))
    channel.close()


def hanging_worker(channel, state):
    channel.send(("connected",))
    time.sleep(60)


class WorkerProtocolTests(unittest.TestCase):
    def test_renderer_unit_keeps_existing_sandbox(self):
        from pathlib import Path
        unit = (Path(__file__).parents[1] / "deploy/systemd/streamdeck/"
                "ai-usage-sentinel-streamdeck.service").read_text()
        self.assertIn("PrivateNetwork=yes", unit)
        self.assertIn("DevicePolicy=closed", unit)
        self.assertIn("DeviceAllow=char-usb_device rw", unit)
        self.assertIn("DeviceAllow=char-hidraw rw", unit)
        self.assertIn("InaccessiblePaths=/var/lib/ai-usage-sentinel", unit)

    def test_state_validation_is_strict(self):
        self.assertTrue(valid_state(
            {"page": 1, "brightness": 65, "awake": False}, 2))
        for invalid in (
            {"page": True, "brightness": 65, "awake": False},
            {"page": 2, "brightness": 65, "awake": False},
            {"page": 0, "brightness": 66, "awake": False},
            {"page": 0, "brightness": 35, "awake": 0},
            {"page": 0, "brightness": 35, "awake": True, "command": "exec"},
        ):
            self.assertFalse(valid_state(invalid, 2))

    def test_fresh_worker_per_reconnect_and_state_retained_when_dark(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        observations = ctx.Queue()
        counter = ctx.Value("i", 0)
        controller = Controller(None, [lambda b: {}, lambda b: {}])
        stop = threading.Event()
        thread = threading.Thread(
            target=controller._run_spawned,
            args=(stop, (observations, counter), 0),
            kwargs={"worker_target": scripted_worker, "context": ctx},
            daemon=True,
        )
        thread.start()
        first = observations.get(timeout=5)
        second = observations.get(timeout=10)
        self.assertEqual(first[:2], ("start", 1))
        self.assertEqual(second[:2], ("start", 2))
        self.assertEqual(second[2], {
            "page": 1, "brightness": 65, "awake": False,
        })
        stop.set()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(controller.page, 1)
        self.assertEqual(controller.brightness, 65)
        self.assertFalse(controller.awake)

    def test_worker_exit_after_key_does_not_crash_supervisor(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        controller = Controller(None, [lambda b: {}, lambda b: {}])
        stop = threading.Event()
        errors = []

        def run():
            try:
                controller._run_spawned(
                    stop, (), 0.05, worker_target=disconnected_after_key,
                    context=ctx, stop_timeout=0.2)
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        time.sleep(0.3)
        stop.set()
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertFalse(any(
            child.name == "ai-usage-sentinel-usb-worker"
            for child in multiprocessing.active_children()
        ))

    def test_stop_during_retry_backoff(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        controller = Controller(None, [lambda b: {}])
        stop = threading.Event()
        thread = threading.Thread(
            target=controller._run_spawned,
            args=(stop, (), 10),
            kwargs={"worker_target": eof_worker, "context": ctx},
            daemon=True,
        )
        thread.start()
        time.sleep(0.3)
        stop.set()
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())

    def test_hung_worker_is_terminated_and_reaped_on_stop(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        controller = Controller(None, [lambda b: {}])
        stop = threading.Event()
        thread = threading.Thread(
            target=controller._run_spawned,
            args=(stop, (), 10),
            kwargs={"worker_target": hanging_worker, "context": ctx,
                    "stop_timeout": 0.2},
            daemon=True,
        )
        thread.start()
        time.sleep(0.3)
        stop.set()
        thread.join(timeout=4)
        self.assertFalse(thread.is_alive())



class FakeImage:
    def tobytes(self):
        return b"fake-image"


class FakeRenderer:
    def __init__(self, *args):
        pass

    def blank(self):
        return FakeImage()

    def tile(self, *args, **kwargs):
        return FakeImage()


def fake_dashboard(renderer, data, now, **kwargs):
    return {index: FakeImage() for index in range(15)}


class FakeDeck:
    def __init__(self, flood=0, hang=False):
        self.flood = flood
        self.hang = hang

    def reset(self):
        pass

    def set_key_callback(self, callback):
        for _ in range(self.flood):
            callback(self, 13, True)

    def set_brightness(self, value):
        if self.hang:
            time.sleep(60)

    def set_key_image(self, index, image):
        if self.hang:
            time.sleep(60)


class FakeSession:
    def __init__(self, flood=0, hang=False):
        self.deck = FakeDeck(flood=flood, hang=hang)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def check(self):
        pass

    def native(self, image):
        return image


def flood_worker(channel, display_path, state):
    worker_main(channel, display_path, None, "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf", 180, state,
                session_factory=lambda: FakeSession(flood=5000),
                renderer_factory=FakeRenderer, dashboard_fn=fake_dashboard,
                display_reader=lambda _path: {}, page_color="purple")


def hanging_usb_worker(channel, display_path, counter, state):
    with counter.get_lock():
        counter.value += 1
    worker_main(channel, display_path, None, "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf", 180, state,
                session_factory=lambda: FakeSession(hang=True),
                renderer_factory=FakeRenderer, dashboard_fn=fake_dashboard,
                display_reader=lambda _path: {}, page_color="purple")


class CountingController(Controller):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.key_count = 0

    def event(self, key):
        self.key_count += 1
        super().event(key)


class WorkerBackpressureTests(unittest.TestCase):
    def _display_file(self):
        handle = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        handle.write("{}")
        handle.close()
        self.addCleanup(lambda: __import__("os").unlink(handle.name))
        return handle.name

    def test_real_worker_callback_queue_bounds_5000_key_burst(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        controller = CountingController(None, [lambda b: {}])
        stop = threading.Event()
        display_path = self._display_file()
        errors = []

        def run():
            try:
                controller._run_spawned(
                    stop, (display_path,), 0,
                    worker_target=flood_worker, context=ctx,
                    stop_timeout=0.2, startup_timeout=5,
                    progress_timeout=5)
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 8
        while controller.key_count < 32 and time.monotonic() < deadline:
            time.sleep(0.02)
        stop.set()
        thread.join(timeout=4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(controller.key_count, 32)
        self.assertFalse(any(
            child.name == "ai-usage-sentinel-usb-worker"
            for child in multiprocessing.active_children()
        ))

    def test_real_worker_native_io_hang_is_restarted_by_progress_watchdog(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        counter = ctx.Value("i", 0)
        controller = Controller(None, [lambda b: {}])
        stop = threading.Event()
        display_path = self._display_file()
        thread = threading.Thread(
            target=controller._run_spawned,
            args=(stop, (display_path, counter), 0),
            kwargs={"worker_target": hanging_usb_worker, "context": ctx,
                    "stop_timeout": 0.2, "startup_timeout": 5,
                    "progress_timeout": 0.3},
            daemon=True,
        )
        thread.start()
        deadline = time.monotonic() + 8
        while counter.value < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        stop.set()
        thread.join(timeout=4)
        self.assertGreaterEqual(counter.value, 2)
        self.assertFalse(thread.is_alive())
        self.assertFalse(any(
            child.name == "ai-usage-sentinel-usb-worker"
            for child in multiprocessing.active_children()
        ))


def stable_usb_identity():
    return (("usb1", "006d", "001", "002"),)


def enumerate_no_devices():
    return []


def enumerate_multiple_devices():
    return [UnsupportedDeck(), UnsupportedDeck()]


def enumerate_unsupported_layout():
    return [UnsupportedDeck()]


class UnsupportedDeck:
    def open(self):
        pass

    def is_visual(self):
        return False

    def set_key_callback(self, callback):
        pass

    def reset(self):
        pass

    def close(self):
        pass


class NoDeviceSession:
    def __new__(cls):
        from ai_usage_sentinel.streamdeck.device import DeviceSession
        return DeviceSession(enumerate_fn=enumerate_no_devices,
                             identity_fn=stable_usb_identity)


class MultipleDevicesSession:
    def __new__(cls):
        from ai_usage_sentinel.streamdeck.device import DeviceSession
        return DeviceSession(enumerate_fn=enumerate_multiple_devices,
                             identity_fn=stable_usb_identity)


class UnsupportedLayoutSession:
    def __new__(cls):
        from ai_usage_sentinel.streamdeck.device import DeviceSession
        return DeviceSession(enumerate_fn=enumerate_unsupported_layout,
                             identity_fn=stable_usb_identity)


class UnexpectedOSErrorSession:
    def __enter__(self):
        raise OSError("synthetic HID I/O failure")

    def __exit__(self, *args):
        return False


def no_device_worker(channel, display_path, state):
    worker_main(channel, display_path, None, "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf", 180, state,
                session_factory=NoDeviceSession,
                renderer_factory=FakeRenderer, dashboard_fn=fake_dashboard,
                display_reader=lambda _path: {}, page_color="purple")


def multiple_devices_worker(channel, display_path, state):
    worker_main(channel, display_path, None, "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf", 180, state,
                session_factory=MultipleDevicesSession,
                renderer_factory=FakeRenderer, dashboard_fn=fake_dashboard,
                display_reader=lambda _path: {}, page_color="purple")


def unsupported_layout_worker(channel, display_path, state):
    worker_main(channel, display_path, None, "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf", 180, state,
                session_factory=UnsupportedLayoutSession,
                renderer_factory=FakeRenderer, dashboard_fn=fake_dashboard,
                display_reader=lambda _path: {}, page_color="purple")


def unexpected_io_worker(channel, display_path, state):
    worker_main(channel, display_path, None, "DejaVuSans.ttf",
                "DejaVuSans-Bold.ttf", 180, state,
                session_factory=UnexpectedOSErrorSession,
                renderer_factory=FakeRenderer, dashboard_fn=fake_dashboard,
                display_reader=lambda _path: {}, page_color="purple")


def expected_unavailable_without_ipc_worker(channel, display_path, state):
    # Simulates a child that exits before the parent consumes its pipe status.
    raise SystemExit(75)


class WorkerDisconnectLoggingTests(unittest.TestCase):
    def _display_file(self):
        handle = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        handle.write("{}")
        handle.close()
        self.addCleanup(lambda: __import__("os").unlink(handle.name))
        return handle.name

    def _spawn_real_worker(self, target):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        parent, child = ctx.Pipe(duplex=True)
        display_path = self._display_file()
        state = {"page": 0, "brightness": 35, "awake": True}
        process = ctx.Process(
            target=target,
            args=(child, display_path, state),
            name="ai-usage-sentinel-usb-worker")
        process.start()
        child.close()
        process.join(timeout=5)
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        messages = []
        while parent.poll(0):
            try:
                messages.append(parent.recv())
            except EOFError:
                break
        parent.close()
        self.assertFalse(process.is_alive())
        exitcode = process.exitcode
        process.close()
        return exitcode, messages


    def test_supervisor_classifies_reserved_exit_without_pipe_message(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        controller = Controller(None, [lambda brightness: {}])
        stop = threading.Event()
        thread = threading.Thread(
            target=controller._run_spawned,
            args=(stop, (self._display_file(),), 10),
            kwargs={"worker_target": expected_unavailable_without_ipc_worker,
                    "context": ctx, "startup_timeout": 5},
            daemon=True)
        with self.assertLogs(
                "ai_usage_sentinel.streamdeck.controller",
                level="WARNING") as captured:
            thread.start()
            deadline = time.monotonic() + 5
            while not any(
                    "expected device unavailability (exit=75)" in r.getMessage()
                    for r in captured.records) and time.monotonic() < deadline:
                time.sleep(0.02)
            stop.set()
            thread.join(timeout=3)
        self.assertTrue(any(
            "expected device unavailability (exit=75)" in r.getMessage()
            for r in captured.records))
        self.assertFalse(thread.is_alive())

    def test_no_device_has_deterministic_expected_exit_and_reason(self):
        from ai_usage_sentinel.streamdeck.worker import EXPECTED_UNAVAILABLE_EXIT
        exitcode, messages = self._spawn_real_worker(no_device_worker)
        self.assertEqual(exitcode, EXPECTED_UNAVAILABLE_EXIT)
        self.assertIn(("unavailable", "No Stream Deck detected"), messages)

    def test_multiple_devices_has_specific_reason(self):
        from ai_usage_sentinel.streamdeck.worker import EXPECTED_UNAVAILABLE_EXIT
        exitcode, messages = self._spawn_real_worker(multiple_devices_worker)
        self.assertEqual(exitcode, EXPECTED_UNAVAILABLE_EXIT)
        self.assertIn(
            ("unavailable", "Multiple Stream Deck devices detected"), messages)

    def test_unsupported_layout_has_specific_reason(self):
        from ai_usage_sentinel.streamdeck.worker import EXPECTED_UNAVAILABLE_EXIT
        exitcode, messages = self._spawn_real_worker(unsupported_layout_worker)
        self.assertEqual(exitcode, EXPECTED_UNAVAILABLE_EXIT)
        self.assertIn(
            ("unavailable", "Unsupported Stream Deck layout"), messages)

    def test_unexpected_oserror_through_worker_main_remains_exit_one(self):
        exitcode, messages = self._spawn_real_worker(unexpected_io_worker)
        self.assertEqual(exitcode, 1)
        self.assertNotIn(("unavailable", "synthetic HID I/O failure"), messages)


if __name__ == "__main__":
    unittest.main()
