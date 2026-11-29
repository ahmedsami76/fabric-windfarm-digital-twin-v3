"""tools/real-terrain.py: the wind farm on the ground of a real place.

Nothing here asks the Internet. The elevation service is a stand-in on this computer that answers the tool's
request the way the real one's documentation and its answers of 28 November 2026 say, with the heights of a made-up
ground. What the stand-in cannot show is the real service's own file; the reader is therefore tried on files
that another library wrote (`fixtures/terrain`, by libtiff), in every form it claims to read.
"""
from __future__ import annotations

import csv
import filecmp
import hashlib
import importlib.util
import json
import math
import shutil
import struct
import threading
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from windfarm_sim import sitegen

REPO = Path(__file__).resolve().parents[2]
REFERENCE = REPO / "data" / "reference"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "terrain"
LAT, LON = 32.215, -100.48
#: Files of the reference data that say nothing of a position or a height: a new ground must leave them as they are.
UNMOVED = ("alarm_codes.csv", "components.csv", "contracts.csv", "oncall_roster.csv", "power_curve.csv", "sop_index.csv",
           "spare_parts.csv", "technicians.csv")


def _tool():
    spec = importlib.util.spec_from_file_location("real_terrain", REPO / "tools" / "real-terrain.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = _tool()


# ------------------------------------------------------------------------------------------------ a made-up ground
def ground(latitude: float, longitude: float) -> float:
    """A table land with a scarp across it and a valley cut into it: the kind of ground the default place has."""
    y = (latitude - LAT) * 111_320.0
    x = (longitude - LON) * 111_320.0 * math.cos(math.radians(LAT))
    scarp = 1.0 / (1.0 + math.exp(-(y - 0.35 * x + 400.0) / 180.0))
    valley = math.exp(-((x - 900.0 - 0.3 * y) / 260.0) ** 2)
    return 690.0 + 85.0 * scarp - 40.0 * valley * scarp + 6.0 * math.sin(x / 310.0) * math.cos(y / 270.0) + 0.004 * x


def fixture_value(r: int, c: int) -> float:
    """The heights of the fixture files, as the script that wrote them made them."""
    return struct.unpack("f", struct.pack("f", 700.0 + 0.1 * ((r * 37 + c * 91) % 997) + 0.013 * r))[0]


def write_tiff(rows: list[list[float]], order: str = "<", compression: int = 1, predictor: int = 1, tile: int | None = None,
               rows_per_strip: int | None = None, place: tuple[float, float, float, float] | None = None, nodata: str | None = None,
               claims_predictor: int | None = None) -> bytes:
    """A TIFF of 32-bit floating point heights, written by the tests: little or big end first, in strips or tiles,
    plain or deflated, with or without the floating point predictor, with or without the place it covers."""
    height, width = len(rows), len(rows[0])

    def block(lines: list[list[float]], columns: int) -> bytes:
        out = b""
        for line in lines:
            line = list(line) + [0.0] * (columns - len(line))
            if predictor == 3:
                big = struct.pack(f">{columns}f", *line)
                planes = bytearray(b"".join(bytes(big[i * 4 + j] for i in range(columns)) for j in range(4)))
                for k in range(len(planes) - 1, 0, -1):
                    planes[k] = (planes[k] - planes[k - 1]) & 0xFF
                out += bytes(planes)
            else:
                out += struct.pack(f"{order}{columns}f", *line)
        return zlib.compress(out) if compression == 8 else out

    if tile:
        across, down = -(-width // tile), -(-height // tile)
        empty = [0.0] * tile
        blocks = [block([(rows[ty * tile + line][tx * tile:(tx + 1) * tile] if ty * tile + line < height else empty) for line in range(tile)], tile)
                  for ty in range(down) for tx in range(across)]
        where, sizes = (324, 325)
    else:
        per = rows_per_strip or height
        blocks = [block(rows[at:at + per], width) for at in range(0, height, per)]
        where, sizes = (273, 279)
    entries: list[tuple[int, int, list]] = [(256, 4, [width]), (257, 4, [height]), (258, 3, [32]), (259, 3, [compression]), (262, 3, [1]),
                                            (277, 3, [1]), (339, 3, [3])]
    if predictor != 1 or claims_predictor:
        entries.append((317, 3, [claims_predictor or predictor]))
    entries += [(322, 4, [tile]), (323, 4, [tile])] if tile else [(278, 4, [rows_per_strip or height])]
    if place:
        west, south, east, north = place
        entries += [(33550, 12, [(east - west) / width, (north - south) / height, 0.0]), (33922, 12, [0.0, 0.0, 0.0, west, north, 0.0])]
    if nodata is not None:
        entries.append((42113, 2, [nodata]))
    entries += [(where, 4, [0] * len(blocks)), (sizes, 4, [len(b) for b in blocks])]
    entries.sort()
    letters = {3: "H", 4: "I", 12: "d"}
    head = 8 + 2 + 12 * len(entries) + 4
    extra, directory = b"", []
    payloads = {}
    for tag, kind, values in entries:
        raw = (values[0].encode("ascii") + b"\x00") if kind == 2 else struct.pack(f"{order}{len(values)}{letters[kind]}", *values)
        payloads[tag] = (kind, len(raw) if kind == 2 else len(values), raw)
    at = head + sum(len(raw) for _k, _n, raw in payloads.values() if len(raw) > 4)
    offsets = []
    for b in blocks:
        offsets.append(at)
        at += len(b)
    payloads[where] = (4, len(blocks), struct.pack(f"{order}{len(blocks)}I", *offsets))
    cursor = head
    for tag in sorted(payloads):
        kind, n, raw = payloads[tag]
        if len(raw) > 4:
            directory.append(struct.pack(f"{order}HHII", tag, kind, n, cursor))
            extra += raw
            cursor += len(raw)
        else:
            directory.append(struct.pack(f"{order}HHI", tag, kind, n) + raw.ljust(4, b"\x00"))
    assert cursor == head + len(extra)
    return ((b"II*\x00" if order == "<" else b"MM\x00*") + struct.pack(f"{order}I", 8) + struct.pack(f"{order}H", len(directory))
            + b"".join(directory) + struct.pack(f"{order}I", 0) + extra + b"".join(blocks))


# ------------------------------------------------------------------------------------------------ the stand-in service
class Service:
    """A stand-in for the elevation service on this computer. `mode` says what it does with a request."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.asked: list[dict] = []
        self.fails_left = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

            def send(self, code: int, body: bytes, kind: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                parts = urllib.parse.urlsplit(self.path)
                query = {k: v[0] for k, v in urllib.parse.parse_qs(parts.query).items()}
                outer.asked.append({"path": parts.path, **query})
                if outer.fails_left > 0:
                    outer.fails_left -= 1
                    return self.send(503, b"busy", "text/plain")
                if outer.mode == "down":
                    return self.send(500, b"Internal error", "text/plain")
                if parts.path.endswith("/picture.tif"):
                    return self.send(200, outer.picture(outer.last), "image/tiff")
                if not parts.path.endswith("/3DEPElevation/ImageServer/exportImage"):
                    return self.send(404, b"no such thing", "text/plain")
                if outer.mode == "refuses":
                    return self.send(200, json.dumps({"error": {"code": 400, "message": "Invalid or missing input parameters.", "details": []}}).encode())
                # What the tool must have asked for, parameter by parameter, as the real service's documentation names them.
                wanted = {"bboxSR": "4326", "imageSR": "4326", "size": "129,129", "adjustAspectRatio": "false", "format": "tiff", "pixelType": "F32",
                          "interpolation": "RSP_BilinearInterpolation"}
                if any(query.get(k) != v for k, v in wanted.items()) or query.get("f") not in ("json", "image"):
                    return self.send(200, json.dumps({"error": {"code": 400, "message": f"not the request the tests expect: {query}"}}).encode())
                outer.last = tuple(float(v) for v in query["bbox"].split(","))
                if query["f"] == "image" or outer.mode == "image-only":
                    if query["f"] == "json":
                        return self.send(200, b"<html>no JSON here</html>", "text/html")
                    return self.send(200, outer.picture(outer.last), "image/tiff")
                west, south, east, north = outer.last
                host = f"http://{self.headers['Host']}"
                answer = {"href": f"{host}/arcgis/rest/directories/out/picture.tif", "width": 129, "height": 129,
                          "extent": {"xmin": west, "ymin": south, "xmax": east, "ymax": north, "spatialReference": {"wkid": 4326, "latestWkid": 4326}}, "scale": 0}
                if outer.mode == "elsewhere":
                    answer["href"] = "http://203.0.113.9/picture.tif"
                if outer.mode == "other-square":
                    answer["extent"] = {**answer["extent"], "xmin": west - 0.01, "xmax": east - 0.01}
                if outer.mode == "other-size":
                    answer["width"] = 400
                if outer.mode == "no-href":
                    del answer["href"]
                return self.send(200, json.dumps(answer).encode())

        self.last: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/arcgis/rest/services/3DEPElevation/ImageServer"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def picture(self, box: tuple[float, float, float, float]) -> bytes:
        """The picture of a square as the service makes it: 129 by 129 cells, the first row the northern one, each
        value the height at the middle of its cell."""
        west, south, east, north = box
        n = 129
        rows = [[ground(north - (r + 0.5) * (north - south) / n, west + (c + 0.5) * (east - west) / n) for c in range(n)] for r in range(n)]
        if self.mode == "holes":
            for c in range(40, 60):
                rows[7][c] = -3.4028234663852886e38
        if self.mode == "flat":
            rows = [[741.0 + 0.01 * (r % 3) for _c in range(n)] for r in range(n)]
        if self.mode == "small":
            rows = [row[:100] for row in rows[:100]]
        if self.mode == "not-a-picture":
            return b"<html><body>Service unavailable</body></html>"
        return write_tiff(rows, compression=8, predictor=3, rows_per_strip=31, place=box,
                          nodata="-3.4028234663852886e+38" if self.mode == "holes" else None)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def service():
    stand_in = Service()
    yield stand_in
    stand_in.close()


@pytest.fixture()
def folder(tmp_path):
    """A copy of the reference data, as shipped: the invented site."""
    copy = tmp_path / "reference"
    shutil.copytree(REFERENCE, copy)
    if sitegen.kept_terrain(copy) is not None:                 # the repository's own folder may hold a real ground
        sitegen.generate(copy, 42)
    return copy


def digest(folder: Path) -> str:
    made = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            made.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes())
    return made.hexdigest()


def run(folder: Path, service: Service | None, *more: str) -> tuple[int, str]:
    said: list[str] = []
    options = ["--reference", str(folder), "--no-assets", "--tries", "2", "--pause", "0", "--timeout", "5"]
    if service is not None:
        options += ["--service", service.url]
    code = tool.main([*options, *more], say=lambda text="": said.append(str(text)))
    return code, "\n".join(said)


# ------------------------------------------------------------------------------------------------ the request
def test_the_square_asked_for_puts_a_point_of_the_grid_in_the_middle_of_every_cell():
    west, south, east, north = tool.square(LAT, LON)
    cell_y, cell_x = (north - south) / 129, (east - west) / 129
    # The middle of the first and of the last cell are the outer points of the grid: three kilometres from the origin.
    assert (south + cell_y / 2 - LAT) * 111_320.0 == pytest.approx(-3000.0, abs=0.02)
    assert (north - cell_y / 2 - LAT) * 111_320.0 == pytest.approx(3000.0, abs=0.02)
    east_west = 111_320.0 * math.cos(math.radians(LAT))
    assert (west + cell_x / 2 - LON) * east_west == pytest.approx(-3000.0, abs=0.02)
    assert (east - cell_x / 2 - LON) * east_west == pytest.approx(3000.0, abs=0.02)
    # And the cells are as far apart as the points of the site's grid.
    assert cell_y * 111_320.0 == pytest.approx(6000.0 / 128, abs=0.001)


def test_the_address_is_the_one_tried_against_the_real_service():
    """The parameters of this address were sent to the real service on 28 November 2026, which answered with a picture
    of 129 by 129 over exactly the square asked for. A change to any of them is a change to something that was seen
    to work, and has to be made knowingly."""
    url = tool.request_url(LAT, LON)
    parts = urllib.parse.urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
    assert {k: v[0] for k, v in urllib.parse.parse_qs(parts.query).items()} == {
        "bbox": "-100.5121018,32.1878401,-100.4478982,32.2421599", "bboxSR": "4326", "imageSR": "4326", "size": "129,129",
        "adjustAspectRatio": "false", "format": "tiff", "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": "image"}
    assert "f=json" in tool.request_url(LAT, LON, answer="json")
    assert "%2C" not in url and " " not in url                    # an address a person can paste into a browser


# ------------------------------------------------------------------------------------------------ the file
@pytest.mark.parametrize("name, shape", [("plain.tif", (5, 7)), ("lzw.tif", (48, 64)), ("deflate.tif", (48, 64)),
                                         ("lzw-predictor3.tif", (129, 129)), ("deflate-predictor3.tif", (129, 129))])
def test_the_reader_reads_what_another_library_wrote(name, shape):
    picture = tool.read_tiff((FIXTURES / name).read_bytes())
    assert (picture["height"], picture["width"]) == shape
    assert picture["rows"] == [[fixture_value(r, c) for c in range(shape[1])] for r in range(shape[0])]
    assert picture["place"] is None and picture["missing"] is None


def test_the_reader_reads_whole_numbers_with_their_predictor():
    picture = tool.read_tiff((FIXTURES / "whole-numbers.tif").read_bytes())
    assert picture["rows"] == [[float(int(700.0 + 0.1 * ((r * 37 + c * 91) % 997) + 0.013 * r)) for c in range(7)] for r in range(5)]


@pytest.mark.parametrize("how", [dict(order=">"), dict(compression=8), dict(compression=8, predictor=3),
                                 dict(rows_per_strip=4), dict(tile=16), dict(tile=16, compression=8, predictor=3), dict(tile=64, order=">"),
                                 dict(claims_predictor=3), dict(claims_predictor=3, order=">", tile=16)])
def test_the_reader_reads_strips_and_tiles_either_end_first(how):
    rows = [[fixture_value(r, c) for c in range(37)] for r in range(21)]
    place = (-100.5, 32.1, -100.4, 32.3)
    data = write_tiff(rows, place=place, nodata="-9999", **how)
    picture = tool.read_tiff(data)
    assert picture["rows"] == rows
    assert picture["missing"] == -9999.0
    assert [picture["place"][k] for k in ("west", "south", "east", "north")] == pytest.approx(list(place), abs=1e-9)
    # The same file, read by the library that wrote the fixtures, where it is installed: the tests' own writer is not
    # the only witness of the tests' own reader.
    # (The last two forms name a predictor and compress nothing. That library takes no notice of the predictor
    # then, and the first form of this reader did: it read such a file as its own writer had written it, and wrongly.)
    image = pytest.importorskip("PIL.Image")
    import io
    with image.open(io.BytesIO(data)) as opened:
        values = struct.unpack(f"{37 * 21}f", opened.tobytes())
    assert [list(values[r * 37:(r + 1) * 37]) for r in range(21)] == rows


@pytest.mark.parametrize("data, says", [
    (b"<html><body>Service unavailable</body></html>", "not a TIFF file"),
    (json.dumps({"error": {"code": 498, "message": "Invalid Token", "details": ["a", "b"]}}).encode(), "498 Invalid Token (a; b)"),
    (b"II+\x00\x08\x00\x00\x00" + b"\x00" * 40, "BigTIFF"),
    (b"II*\x00\xff\xff\x00\x00", "cut short"),
    (b"", "not a TIFF file"),
])
def test_the_reader_says_what_it_was_given_when_that_is_no_picture(data, says):
    with pytest.raises(tool.Stop, match=says.replace("(", r"\(").replace(")", r"\)")):
        tool.read_tiff(data)


def test_the_reader_refuses_what_it_does_not_read_and_names_it():
    rows = [[1.0, 2.0], [3.0, 4.0]]
    good = write_tiff(rows)

    def with_tag(tag: int, value: int) -> bytes:
        at = good.index(struct.pack("<HHI", tag, 3, 1)) + 8
        return good[:at] + struct.pack("<H", value) + good[at + 2:]

    assert tool.read_tiff(good)["rows"] == rows
    with pytest.raises(tool.Stop, match="compression 32773"):
        tool.read_tiff(with_tag(259, 32773))
    with pytest.raises(tool.Stop, match="3 bands"):
        tool.read_tiff(with_tag(277, 3))
    with pytest.raises(tool.Stop, match="sample format 3, 16 bits"):
        tool.read_tiff(with_tag(258, 16))
    with pytest.raises(tool.Stop, match="fewer values"):
        tool.read_tiff(good[:-3])
    # One form it could read and does not: the two accounts of it that were at hand disagree. The tests' writer and the
    # reader's first form agreed with each other, and the library that wrote the fixtures read other numbers.
    with pytest.raises(tool.Stop, match="most significant byte first and a floating point predictor"):
        tool.read_tiff(write_tiff(rows, order=">", compression=8, predictor=3))


# ------------------------------------------------------------------------------------------------ the site on real ground
def test_the_site_is_laid_out_on_the_ground_the_service_gave(folder, service):
    before = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    code, said = run(folder, service)
    assert code == 0, said
    assert [a["f"] for a in service.asked if a["path"].endswith("exportImage")] == ["json"]
    site = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    held = json.loads((folder / "terrain" / "heightmap.json").read_text(encoding="utf-8"))

    # The ground is the service's, point for point: a height of the made-up ground at each point of the grid.
    rows = held["elevationsM"]
    assert len(rows) == 129 and all(len(row) == 129 for row in rows)
    worst = max(abs(rows[r][c] - ground(LAT + (-3000 + r * 46.875) / 111_320.0, LON + (-3000 + c * 46.875) / (111_320.0 * math.cos(math.radians(LAT)))))
                for r in range(129) for c in range(129))
    assert worst < 0.06                       # a decimetre's rounding and the 32 bits of the file
    assert held["source"]["name"] == "USGS 3D Elevation Program (3DEP)" and held["source"]["credit"]
    assert held["source"]["service"].startswith("https://elevation.nationalmap.gov/")
    assert "invented" in held["description"] and "invented" in held["source"]["note"]
    assert (held["minElevationM"], held["maxElevationM"]) == (min(v for row in rows for v in row), max(v for row in rows for v in row))
    assert (held["originLatitude"], held["originLongitude"]) == (LAT, LON)

    # The wind farm is the same one: the same turbines with the same numbers, on other spots.
    assert site["fictional"] is True and site["terrain"]["source"] == held["source"]["name"]
    for was, now in zip(before["turbines"], site["turbines"]):
        assert {k: v for k, v in now.items() if k not in ("x", "y", "latitude", "longitude", "elevationM")} == \
               {k: v for k, v in was.items() if k not in ("x", "y", "latitude", "longitude", "elevationM")}
    assert [(t["x"], t["y"]) for t in site["turbines"]] != [(t["x"], t["y"]) for t in before["turbines"]]
    height = sitegen.grid_elevation(rows)
    spots = [(t["x"], t["y"]) for t in site["turbines"]]
    assert all(abs(t["elevationM"] - height(t["x"], t["y"])) < 0.051 for t in site["turbines"])
    assert all(math.dist(a, b) >= 4.2 * 150.0 for i, a in enumerate(spots) for b in spots[i + 1:])
    assert all(abs(x) <= 2400 and abs(y) <= 2400 for x, y in spots)
    # They stand on the high ground, which is the rule of the layout: no free spot is higher than the lowest turbine.
    # A free spot is one of the layout's own, 75 metres apart, that is far enough from every turbine.
    lowest = min(t["elevationM"] for t in site["turbines"])
    free = [(x, y) for x in range(-2400, 2401, 75) for y in range(-2400, 2401, 75) if all(math.dist((x, y), s) >= 4.2 * 150.0 for s in spots)]
    assert free and max(height(x, y) for x, y in free) <= lowest + 0.051
    assert lowest > sorted(v for row in rows for v in row)[len(rows) * len(rows) // 2]            # and well above the middle of the ground
    for thing in (site["metMast"], site["substation"], site["omBuilding"]):
        assert abs(thing["elevationM"] - height(thing["x"], thing["y"])) < 0.051

    # What says nothing of a position is the same file as before.
    for name in UNMOVED:
        assert filecmp.cmp(folder / name, REFERENCE / name, shallow=False) or sitegen.kept_terrain(REFERENCE) is not None, name
    with (folder / "turbines.csv").open(encoding="utf-8", newline="") as handle:
        table = list(csv.DictReader(handle))
    assert [(float(r["localX"]), float(r["localY"]), float(r["elevationM"])) for r in table] == [(t["x"], t["y"], t["elevationM"]) for t in site["turbines"]]
    roads = json.loads((folder / "gis" / "roads.geojson").read_text(encoding="utf-8"))
    assert len(roads["features"]) == 13 and {f["properties"]["to"] for f in roads["features"]} >= {t["turbineId"] for t in site["turbines"]}
    assert "real ground" in said and "invented ground" in said and "--invented" in said


def test_the_generator_keeps_a_real_ground_and_gives_the_same_site_again(folder, service):
    assert run(folder, service)[0] == 0
    first = digest(folder)
    assert sitegen.main(["--out", str(folder)]) == 0            # as somebody would run it for another reason
    assert digest(folder) == first
    # And the other reason: a later end of the warranty. The ground stays, the date moves.
    assert sitegen.main(["--out", str(folder), "--drivetrain-warranty-end", "2027-12-31"]) == 0
    assert sitegen.kept_terrain(folder) is not None
    assert "2027-12-31" in (folder / "contracts.csv").read_text(encoding="utf-8")
    again = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    assert again["terrain"]["source"] == "USGS 3D Elevation Program (3DEP)"


def test_the_way_back_is_the_invented_site_byte_for_byte(folder, service):
    shipped = digest(folder)
    assert run(folder, service)[0] == 0
    assert digest(folder) != shipped
    code, said = run(folder, None, "--invented")
    assert code == 0 and "invented ground again" in said
    assert digest(folder) == shipped
    code, said = run(folder, None, "--invented")
    assert code == 0 and "already" in said and digest(folder) == shipped
    # The generator's own way back.
    assert run(folder, service)[0] == 0
    assert sitegen.main(["--out", str(folder), "--terrain", "invented"]) == 0
    assert digest(folder) == shipped


def test_a_choice_made_before_is_kept(folder, service):
    """A folder whose warranty was moved for a demonstration keeps that date when its ground changes."""
    sitegen.generate(folder, 42, "2027-12-31")
    assert run(folder, service)[0] == 0
    assert "2027-12-31" in (folder / "contracts.csv").read_text(encoding="utf-8")
    assert run(folder, None, "--invented")[0] == 0
    assert "2027-12-31" in (folder / "contracts.csv").read_text(encoding="utf-8")


def test_another_place_moves_the_site_there(folder, service):
    code, said = run(folder, service, "--latitude", "32.30", "--longitude", "-100.35")
    assert code == 0, said
    site = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    assert site["origin"] == {"latitude": 32.3, "longitude": -100.35}
    assert service.asked[0]["bbox"] == ",".join(str(v) for v in tool.square(32.30, -100.35))
    with (folder / "site.csv").open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert (float(row["latitude"]), float(row["longitude"])) == (32.3, -100.35)
    assert all(abs(t["latitude"] - 32.30) < 0.03 and abs(t["longitude"] + 100.35) < 0.035 for t in site["turbines"])
    # Run again with no place: it stays where it is now.
    code, _ = run(folder, service)
    assert code == 0 and service.asked[-2]["bbox"] == service.asked[0]["bbox"]


def test_a_file_saved_by_hand_gives_the_same_site(folder, service, tmp_path):
    assert run(folder, service)[0] == 0
    downloaded = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    saved = tmp_path / "export.tiff"
    saved.write_bytes(service.picture(tool.square(LAT, LON)))
    assert run(folder, None, "--invented")[0] == 0
    asked = len(service.asked)
    code, said = run(folder, None, "--elevation-file", str(saved))
    assert code == 0, said
    assert len(service.asked) == asked                              # nothing was asked of any service
    assert json.loads((folder / "site.json").read_text(encoding="utf-8")) == downloaded
    assert "saved by hand (export.tiff)" in json.loads((folder / "terrain" / "heightmap.json").read_text(encoding="utf-8"))["source"]["from"]


def test_a_file_of_another_place_is_not_taken_for_this_one(folder, service, tmp_path):
    saved = tmp_path / "export.tiff"
    saved.write_bytes(service.picture(tool.square(33.0, -101.0)))
    before = digest(folder)
    code, said = run(folder, None, "--elevation-file", str(saved))
    assert code == 2 and "another place" in said and digest(folder) == before
    code, said = run(folder, None, "--elevation-file", str(saved), "--latitude", "33.0", "--longitude", "-101.0")
    assert code == 0, said


@pytest.mark.parametrize("mode, says", [
    ("down", "could not be fetched"), ("refuses", "refused the request: 400 Invalid or missing input parameters."),
    ("elsewhere", "another host"), ("other-square", "another square"), ("other-size", "400 by 129"), ("no-href", "without saying where"),
    ("holes", "20 of the 16641 heights are missing"), ("flat", "is flat"), ("small", "100 by 100"), ("not-a-picture", "not a TIFF file"),
])
def test_what_goes_wrong_is_said_and_the_folder_is_left_as_it_was(folder, service, mode, says):
    service.mode = mode
    before = digest(folder)
    code, said = run(folder, service)
    assert code == 2 and says in said, said
    assert digest(folder) == before
    assert "\nreal-terrain: " in said


def test_a_service_that_cannot_be_reached_ends_with_the_way_by_hand(folder, service):
    service.mode = "down"
    code, said = run(folder, service)
    assert code == 2
    assert "the service answered 500" in said and "try 1 of 2" in said
    assert "fetch the file by hand" in said and "--elevation-file PATH-OF-THE-FILE" in said
    assert f"--latitude {LAT} --longitude {LON}" in said
    assert tool.request_url(LAT, LON, service.url) in said
    assert len([a for a in service.asked if a["path"].endswith("exportImage")]) == 2          # two tries, as asked, and no more


def test_a_busy_service_is_asked_again(folder, service):
    service.fails_left = 1
    code, said = run(folder, service)
    assert code == 0 and "try 1 of 2: the service answered 503" in said


def test_a_service_that_only_sends_the_picture_is_taken_too(folder, service):
    service.mode = "image-only"
    code, said = run(folder, service)
    assert code == 0, said
    assert [a["f"] for a in service.asked] == ["json", "image"]


def test_the_forms_that_change_nothing(folder, service):
    before = digest(folder)
    code, said = run(folder, service, "--url")
    assert code == 0 and said == tool.request_url(LAT, LON, service.url) and service.asked == []
    code, said = run(folder, service, "--show")
    assert code == 0 and "invented ground" in said and "32.215° N, 100.48° W" in said
    for options, says in ((("--url", "--show"), "four different things"), (("--invented", "--latitude", "33"), "takes no place"),
                          (("--latitude", "95"), "not a latitude"), (("--elevation-file", str(folder / "nothing.tif")), "is not a file")):
        code, said = run(folder, service, *options)
        assert code == 2 and says in said, said
    assert digest(folder) == before and service.asked == []
    assert run(folder, service)[0] == 0
    code, said = run(folder, None, "--show")
    assert "real ground at 32.215° N, 100.48° W, from USGS 3D Elevation Program (3DEP)" in said


def test_a_folder_with_a_deployment_is_left_alone(tmp_path, service, monkeypatch):
    repo = tmp_path / "repo"
    shutil.copytree(REFERENCE, repo / "data" / "reference")
    (repo / ".deploy" / "abc").mkdir(parents=True)
    (repo / ".deploy" / "profiles").mkdir()
    monkeypatch.setattr(tool, "REPO", repo)
    assert tool.deployments(repo) == []                          # a folder without a record is no deployment
    said: list[str] = []
    options = ["--reference", str(repo / "data" / "reference"), "--no-assets", "--service", service.url]
    assert tool.main(options, say=lambda text="": said.append(str(text))) == 0
    assert tool.main([*options, "--invented"], say=lambda text="": None) == 0
    (repo / ".deploy" / "abc" / "state.json").write_text("{}", encoding="utf-8")
    before = digest(repo / "data" / "reference")
    said.clear()
    assert tool.main(options, say=lambda text="": said.append(str(text))) == 2
    assert "holds a deployment (abc)" in said[0] and "new folder" in said[0]
    assert digest(repo / "data" / "reference") == before
    # Looking is still allowed there.
    assert tool.main([*options, "--show"], say=lambda text="": None) == 0
    assert tool.main([*options, "--url"], say=lambda text="": None) == 0


def test_the_generator_refuses_a_ground_it_cannot_build_on(tmp_path):
    good = {"elevationsM": [[700.0 + 0.01 * (r + c) for c in range(129)] for r in range(129)], "originLatitude": LAT, "originLongitude": LON,
            "source": {"name": "a test"}}
    sitegen.check_terrain(good)
    for change, says in (({"elevationsM": good["elevationsM"][:100]}, "129 rows of 129"), ({"elevationsM": [row[:5] for row in good["elevationsM"]]}, "129 rows of 129"),
                         ({"elevationsM": [[float("nan")] * 129] * 129}, "not a number"), ({"elevationsM": [[30000.0] * 129] * 129}, "not the Earth"),
                         ({"originLatitude": None}, "originLatitude"), ({"originLatitude": 123.0}, "not a latitude"), ({"source": {}}, "where its heights are from")):
        with pytest.raises(ValueError, match=says):
            sitegen.generate(tmp_path / "never", 42, terrain={**good, **change})
    assert not (tmp_path / "never").exists()


def test_between_the_points_of_the_grid_the_ground_is_the_plane_through_them():
    rows = [[float(10 * r + c) for c in range(129)] for r in range(129)]
    height = sitegen.grid_elevation(rows)
    assert height(-3000.0, -3000.0) == 0.0 and height(3000.0, 3000.0) == 1408.0
    assert height(-3000.0 + 46.875 * 2.5, -3000.0 + 46.875 * 7.25) == pytest.approx(72.5 + 2.5)
    assert height(-9000.0, 0.0) == height(-3000.0, 0.0) and height(0.0, 9000.0) == height(0.0, 3000.0)       # outside: the nearest edge


def test_the_twin_is_told_whose_ground_it_stands_on(folder, service, monkeypatch):
    """The twin's site data names the source of a real ground and its credit, and neither for the invented one: the
    page says "an invented wind farm on real ground" by that, and shows the credit under the list of turbines."""
    spec = importlib.util.spec_from_file_location("build_twin_assets", REPO / "tools" / "build-twin-assets.py")
    assets = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(assets)
    monkeypatch.setattr(assets, "REF", folder)
    invented = assets.build()["terrain"]
    assert invented["source"] is None and invented["credit"] is None
    assert run(folder, service)[0] == 0
    real = assets.build()
    assert real["terrain"]["source"] == "USGS 3D Elevation Program (3DEP)"
    assert real["terrain"]["credit"] == "USGS National Map 3D Elevation Program (3DEP)"
    held = json.loads((folder / "terrain" / "heightmap.json").read_text(encoding="utf-8"))
    assert real["terrain"]["elevationsDm"] == [[round(v * 10) for v in row] for row in held["elevationsM"]]
    site = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    assert [(t["id"], t["x"], t["y"]) for t in real["turbines"]] == [(t["turbineId"], t["x"], t["y"]) for t in site["turbines"]]
    twin = REPO / "app" / "overlay" / "packages" / "frontend" / "src" / "twin"
    assert "Ground: {SITE.terrain.credit ?? SITE.terrain.source}" in (twin / "ui" / "panels.tsx").read_text(encoding="utf-8")
    assert "The wind farm on it is invented." in (twin / "ui" / "panels.tsx").read_text(encoding="utf-8")
