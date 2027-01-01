"""The read-only map may add a drawing, never an operating time."""

import unittest
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from dista.gtfs import DEFAULT_DATA, DEFAULT_DAY, load
from dista.server import Lab, make_server


class AtlasTests(unittest.TestCase):
    def test_static_timetable(self):
        lab = Lab(DEFAULT_DATA)
        with patch("dista.server.run", side_effect=AssertionError("unexpected simulation")):
            data = lab.atlas(DEFAULT_DAY)
        table = load()
        self.assertEqual(set(data["trains"]), set(table.trains))
        passes = 0
        for key, train in data["trains"].items():
            self.assertNotIn("floors", train)
            self.assertEqual(
                list(train["access"].values()),
                [[c.pickup, c.drop_off, c.sequence] for c in table.trains[key].calls],
            )
            scheduled = []
            for stop, arrival, departure, published in train["calls"]:
                self.assertIn(stop, data["stops"])
                if published:
                    scheduled.append((stop, arrival, departure))
                else:
                    self.assertEqual((arrival, departure), (None, None))
                    passes += 1
            self.assertEqual(
                scheduled, [(c.station, c.arrival, c.departure) for c in table.trains[key].calls]
            )
        self.assertEqual(passes, data["audit"]["passes"])
        self.assertTrue(
            any(3 in row[:2] for t in data["trains"].values() for row in t["access"].values())
        )
        self.assertEqual(data["audit"]["links"], len(data["links"]))
        # Cartographic snaps are confined to the drawn location.
        for key, station in table.stations.items():
            if key in data["stops"]:
                self.assertEqual(data["stops"][key][5:], [station.lon, station.lat])
        self.assertEqual(len(data["spans"]), len(lab.network(DEFAULT_DAY)[0].spans))
        self.assertNotIn("events", data)

    def test_dedicated_server_is_read_only(self):
        with make_server(port=0, atlas=True) as server:
            loop = Thread(target=server.serve_forever, daemon=True)
            loop.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                for url in ("/", "/atlas/", "/atlas"):
                    with urlopen(base + url) as r:
                        self.assertIn(b"Rail atlas", r.read())
                with urlopen(base + "/atlas/layers/grid.json.gz") as r:
                    self.assertEqual(r.read(2), b"\x1f\x8b")
                for url, body, status in (
                    ("/api/run", b"{}", 404),
                    ("/api/export", b"{}", 404),
                    ("/api/atlas?day=2030-01-01", None, 400),
                    ("/atlas/layers/../land.json", None, 404),
                ):
                    with self.assertRaises(HTTPError) as err:
                        urlopen(base + url, data=body)
                    self.assertEqual(err.exception.code, status)
                    err.exception.close()
            finally:
                server.shutdown()
                loop.join()
