#!/usr/bin/env python3
"""Puts the invented wind farm on the ground of a real place.

    python3 tools/real-terrain.py                                   the place the site is at: 32.215 N, 100.48 W, West Texas
    python3 tools/real-terrain.py --latitude 32.30 --longitude -100.35      another place
    python3 tools/real-terrain.py --url                             print the address the heights come from, and do nothing else
    python3 tools/real-terrain.py --elevation-file export.tif       heights from a file saved from that address by hand
    python3 tools/real-terrain.py --invented                        back to the invented ground
    python3 tools/real-terrain.py --show                            say which ground the folder holds, and change nothing

It asks the 3D Elevation Program of the U.S. Geological Survey for the heights of a square of six kilometres about
the place, 129 by 129 of them, which is the grid the site has always had. With those heights the site generator
(`simulator/windfarm_sim/sitegen.py`) lays out the same twelve turbines by the same rules: on the highest ground,
4.2 rotor diameters apart. Every reference file that names a position or a height follows, and so does the twin's
site data. Nothing else changes: the same turbines, serial numbers, components, people, contracts and alarms.

The wind farm stays invented. The ground is real; no turbine of this site stands there.

What it reads from the network is one address, with no account and no key. It runs on your computer because the
place where this repository is built cannot reach that address. Nothing of Azure or Fabric is asked or changed.
It needs Python and nothing installed.

It changes `data/reference/` and the twin's generated files in this folder. A deployment that exists keeps the
site it was made with, on the edge and in Fabric, so the tool stops in a folder that holds a deployment: use a
new folder for a new site.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "simulator"))
from windfarm_sim import sitegen  # noqa: E402

SERVICE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
SOURCE_NAME = "USGS 3D Elevation Program (3DEP)"
#: What the service gives as its credit line.
CREDIT = "USGS National Map 3D Elevation Program (3DEP)"
GRID = sitegen.GRID
SIZE_M = sitegen.TERRAIN_SIZE_M
#: The service covers the United States. Outside this box it has nothing to give, and the tool says so before it asks.
COVERED = {"south": -15.0, "north": 84.0, "west": -180.0, "east": 180.0}
#: A ground with less height between its lowest and highest point than this has no high ground to put turbines on.
FLAT_M = 8.0


class Stop(Exception):
    """Something this tool will not go on from. The text is for the person at the keyboard."""


# ------------------------------------------------------------------------------------------------ the request
def square(latitude: float, longitude: float) -> tuple[float, float, float, float]:
    """West, south, east and north edge, in degrees, of the picture to ask for.

    The site's grid has a height at each of its 129 points, the outer ones on the edge of the square of six
    kilometres. A picture has its values at the middle of its cells, so the picture asked for is half a cell
    larger on every side: then the middle of each cell is a point of the grid.
    """
    half = SIZE_M / 2 + SIZE_M / (GRID - 1) / 2
    north_south = half / 111_320.0
    east_west = half / (111_320.0 * math.cos(math.radians(latitude)))
    return (round(longitude - east_west, 7), round(latitude - north_south, 7),
            round(longitude + east_west, 7), round(latitude + north_south, 7))


def request_url(latitude: float, longitude: float, service: str = SERVICE, answer: str = "image") -> str:
    """The address the heights come from. Every parameter is in the service's own documentation of `exportImage`;
    the square is in degrees (4326), and `adjustAspectRatio=false` keeps it the square asked for. With
    `answer="image"` the service sends the picture itself, which is what a browser wants; with `"json"` it says
    where the picture it made lies and what it covers."""
    west, south, east, north = square(latitude, longitude)
    query = {
        "bbox": f"{west},{south},{east},{north}", "bboxSR": "4326", "imageSR": "4326",
        "size": f"{GRID},{GRID}", "adjustAspectRatio": "false",
        "format": "tiff", "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "f": answer,
    }
    return f"{service.rstrip('/')}/exportImage?{urllib.parse.urlencode(query, safe=',')}"


def download(url: str, tries: int = 3, timeout: float = 60.0, pause: float = 5.0, say=print) -> bytes:
    """Fetch the address. A few tries, because a public service is sometimes busy; then the reason, as it was given."""
    last = ""
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "fabric-windfarm-digital-twin real-terrain"})
            with urllib.request.urlopen(request, timeout=timeout) as answer:  # noqa: S310 - the address is built above
                return answer.read()
        except urllib.error.HTTPError as error:
            last = f"the service answered {error.code} {error.reason}"
            if error.code in (400, 401, 403, 404):
                break                                   # asking again gets the same answer
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last = f"no answer: {getattr(error, 'reason', error)}"
        if attempt < tries:
            say(f"  try {attempt} of {tries}: {last}. Again in {pause:.0f} s.")
            time.sleep(pause)
    raise Stop(f"The heights could not be fetched: {last}.")


def fetch(latitude: float, longitude: float, service: str = SERVICE, say=print, **how) -> bytes:
    """Get the picture of the square from the service. It is asked first where the picture lies, because that
    answer also says what the picture covers and gives a plain reason when there is none; then the picture is
    fetched from where the service said, on the same host and nowhere else. A service that does not answer
    that way is asked for the picture itself."""
    described = download(request_url(latitude, longitude, service, "json"), say=say, **how)
    try:
        answer = json.loads(described.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        answer = None
    if not isinstance(answer, dict):
        return download(request_url(latitude, longitude, service, "image"), say=say, **how)
    if answer.get("error"):
        error = answer["error"]
        raise Stop(f"The service refused the request: {error.get('code', '')} {error.get('message', '')}".rstrip())
    href = answer.get("href")
    if not isinstance(href, str) or not href:
        raise Stop("The service answered without saying where the picture is.")
    if urllib.parse.urlsplit(href).netloc != urllib.parse.urlsplit(service).netloc or urllib.parse.urlsplit(href).scheme != urllib.parse.urlsplit(service).scheme:
        raise Stop(f"The service points at another host for the picture ({urllib.parse.urlsplit(href).netloc}). This tool fetches from the service only.")
    if (answer.get("width"), answer.get("height")) != (GRID, GRID):
        raise Stop(f"The service made a picture of {answer.get('width')} by {answer.get('height')}, not the {GRID} by {GRID} asked for.")
    extent = answer.get("extent") or {}
    west, south, east, north = square(latitude, longitude)
    cell = (east - west) / GRID
    if any(not isinstance(extent.get(key), (int, float)) or abs(extent[key] - want) > cell / 2
           for key, want in (("xmin", west), ("ymin", south), ("xmax", east), ("ymax", north))):
        raise Stop(f"The service made a picture of another square than the one asked for: {json.dumps(extent)[:200]}")
    return download(href, say=say, **how)


# ------------------------------------------------------------------------------------------------ the file
def _lzw(data: bytes) -> bytes:
    """Undo the LZW compression of a TIFF: codes of 9 to 12 bits, most significant bit first, 256 clears the
    table, 257 ends the data, and the codes grow one entry early."""
    out = bytearray()
    table: list[bytes] = []
    width, bits, held, at, before = 9, 0, 0, 0, None
    while True:
        while held < width:
            if at >= len(data):
                return bytes(out)
            bits = (bits << 8) | data[at]
            at += 1
            held += 8
        code = (bits >> (held - width)) & ((1 << width) - 1)
        held -= width
        bits &= (1 << held) - 1
        if code == 256:
            table = [bytes([i]) for i in range(256)] + [b"", b""]
            width, before = 9, None
            continue
        if code == 257:
            return bytes(out)
        if not table:
            raise Stop("The file's compressed data does not begin as LZW data does.")
        if before is None:
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(before + entry[:1])
        elif code == len(table):
            entry = before + before[:1]
            table.append(entry)
        else:
            raise Stop("The file's compressed data is damaged.")
        out += entry
        before = entry
        if len(table) >= (1 << width) - 1 and width < 12:
            width += 1


def read_tiff(data: bytes) -> dict:
    """Read a picture of one band from a TIFF file: its width, its height, its values row by row from the top,
    and, when the file says, where on the Earth it lies.

    It reads what an elevation service gives: strips or tiles; no compression, LZW or deflate; whole numbers of
    8, 16 or 32 bits and floating point of 32 or 64 bits, with or without a predictor. Anything else stops with
    what was found, so that nobody has to guess.
    """
    if data[:4] == b"II*\x00":
        order = "<"
    elif data[:4] == b"MM\x00*":
        order = ">"
    elif data[:2] in (b"II", b"MM") and 43 in (data[2], data[3]):
        raise Stop("The file is a BigTIFF, which this tool does not read. The address the tool prints gives a small, plain TIFF.")
    else:
        opening = data[:200].decode("utf-8", "replace").strip()
        if opening.startswith("{"):
            try:
                error = json.loads(data.decode("utf-8", "replace")).get("error", {})
                detail = "; ".join(str(d) for d in error.get("details", []) if d)
                raise Stop(f"The service answered with an error instead of a picture: {error.get('code', '')} {error.get('message', '')}"
                           f"{' (' + detail + ')' if detail else ''}".rstrip())
            except json.JSONDecodeError:
                pass
        raise Stop(f"This is not a TIFF file. It begins: {opening[:80]!r}")
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
    letters = {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d"}
    try:
        (offset,) = struct.unpack(order + "I", data[4:8])
        (count,) = struct.unpack(order + "H", data[offset:offset + 2])
        tags: dict[int, list] = {}
        for i in range(count):
            entry = data[offset + 2 + 12 * i:offset + 14 + 12 * i]
            tag, kind, n = struct.unpack(order + "HHI", entry[:8])
            if kind not in sizes:
                continue
            length = sizes[kind] * n
            if length <= 4:
                raw = entry[8:8 + length]
            else:
                (where,) = struct.unpack(order + "I", entry[8:12])
                raw = data[where:where + length]
            if len(raw) != length:
                raise Stop("The file is cut short: a part its directory names is not there.")
            if kind == 2:
                tags[tag] = [raw.split(b"\x00")[0].decode("ascii", "replace")]
            elif kind in (5, 10):
                pairs = struct.unpack(order + ("II" if kind == 5 else "ii") * n, raw)
                tags[tag] = [pairs[2 * k] / pairs[2 * k + 1] if pairs[2 * k + 1] else 0.0 for k in range(n)]
            elif kind == 7:
                tags[tag] = [raw]
            else:
                tags[tag] = list(struct.unpack(order + letters[kind] * n, raw))
    except struct.error as error:
        raise Stop(f"The file is cut short or is not the TIFF it begins as ({error}).") from None

    def one(tag: int, default=None):
        return tags[tag][0] if tag in tags else default

    width, height = one(256), one(257)
    if not width or not height:
        raise Stop("The file does not say how wide and how high its picture is.")
    if one(277, 1) != 1:
        raise Stop(f"The picture has {one(277)} bands; heights are one band.")
    bits, kind, compression, predictor = one(258, 1), one(339, 1), one(259, 1), one(317, 1)
    letter = {(1, 8): "B", (1, 16): "H", (1, 32): "I", (2, 8): "b", (2, 16): "h", (2, 32): "i", (3, 32): "f", (3, 64): "d"}.get((kind, bits))
    if letter is None:
        raise Stop(f"The picture's values are of a kind this tool does not read (sample format {kind}, {bits} bits).")
    if compression not in (1, 5, 8, 32946):
        raise Stop(f"The picture is compressed in a way this tool does not read (TIFF compression {compression}).")
    if compression == 1:
        predictor = 1          # a predictor belongs to a compression; the library everybody reads TIFF with ignores it without one
    if predictor not in (1, 2, 3) or (predictor == 3 and kind != 3) or (predictor == 2 and kind == 3):
        raise Stop(f"The picture uses a predictor this tool does not read ({predictor}).")
    if predictor == 3 and order == ">":
        # Two readings of this form were at hand when this was written, and they gave different heights. A wrong
        # ground that looks like a ground is worse than none.
        raise Stop("The file has its numbers most significant byte first and a floating point predictor, a form this tool does not read.")
    step = bits // 8

    def unpacked(block: bytes, columns: int, lines: int) -> list[list[float]]:
        if compression == 5:
            block = _lzw(block)
        elif compression in (8, 32946):
            try:
                block = zlib.decompress(block)
            except zlib.error as error:
                raise Stop(f"The picture's compressed data is damaged ({error}).") from None
        if len(block) < columns * lines * step:
            raise Stop("The picture has fewer values than its width and height say.")
        rows = []
        for line in range(lines):
            row = bytearray(block[line * columns * step:(line + 1) * columns * step])
            if predictor == 3:
                # Bytes of the same weight lie together, most significant first, each the difference to the one before.
                for k in range(1, len(row)):
                    row[k] = (row[k] + row[k - 1]) & 0xFF
                plain = bytearray(len(row))
                for i in range(columns):
                    for j in range(step):
                        plain[i * step + j] = row[j * columns + i]
                values = list(struct.unpack(f">{columns}{letter}", bytes(plain)))
            else:
                values = list(struct.unpack(f"{order}{columns}{letter}", bytes(row)))
                if predictor == 2:
                    limit = 1 << bits
                    for k in range(1, columns):
                        values[k] = (values[k] + values[k - 1]) % limit
                    if kind == 2:
                        values = [v - limit if v >= limit // 2 else v for v in values]
            rows.append([float(v) for v in values])
        return rows

    picture: list[list[float]] = [[] for _ in range(height)]
    if 324 in tags:                                                      # tiles
        tile_w, tile_h = one(322), one(323)
        offsets, lengths = tags[324], tags.get(325, [])
        across, down = -(-width // tile_w), -(-height // tile_h)
        if len(offsets) != across * down or len(lengths) != len(offsets):
            raise Stop("The picture's tiles do not add up to its width and height.")
        for ty in range(down):
            strips = [unpacked(data[offsets[ty * across + tx]:offsets[ty * across + tx] + lengths[ty * across + tx]], tile_w, tile_h)
                      for tx in range(across)]
            for line in range(min(tile_h, height - ty * tile_h)):
                merged: list[float] = []
                for tile in strips:
                    merged.extend(tile[line])
                picture[ty * tile_h + line] = merged[:width]
    elif 273 in tags:                                                    # strips
        per_strip = min(one(278, height), height)
        offsets, lengths = tags[273], tags.get(279, [])
        if len(lengths) != len(offsets) or len(offsets) != -(-height // per_strip):
            raise Stop("The picture's strips do not add up to its height.")
        for index, (where, length) in enumerate(zip(offsets, lengths)):
            lines = min(per_strip, height - index * per_strip)
            for line, row in enumerate(unpacked(data[where:where + length], width, lines)):
                picture[index * per_strip + line] = row
    else:
        raise Stop("The file has neither strips nor tiles.")

    place = None
    scale, tie = tags.get(33550), tags.get(33922)
    if scale and tie and len(scale) >= 2 and len(tie) >= 6 and scale[0] and scale[1]:
        # The corner of the cell (tie[0], tie[1]) lies at (tie[3], tie[4]); cells are scale[0] wide and scale[1] high.
        west = tie[3] - tie[0] * scale[0]
        north = tie[4] + tie[1] * scale[1]
        place = {"west": west, "north": north, "east": west + width * scale[0], "south": north - height * scale[1]}
    missing = None
    if 42113 in tags:
        try:
            missing = float(tags[42113][0])
        except ValueError:
            missing = None
    return {"width": width, "height": height, "rows": picture, "place": place, "missing": missing}


def to_terrain(picture: dict, latitude: float, longitude: float, origin_of_file: str) -> dict:
    """Turn the picture into the ground the site generator takes, after checking that it is the ground asked for."""
    if (picture["width"], picture["height"]) != (GRID, GRID):
        raise Stop(f"The picture is {picture['width']} by {picture['height']}; the site's ground is {GRID} by {GRID}. "
                   "Use the address this tool prints with --url, as it stands.")
    west, south, east, north = square(latitude, longitude)
    if picture["place"]:
        cell_x, cell_y = (east - west) / GRID, (north - south) / GRID
        off = max(abs(picture["place"]["west"] - west) / cell_x, abs(picture["place"]["east"] - east) / cell_x,
                  abs(picture["place"]["south"] - south) / cell_y, abs(picture["place"]["north"] - north) / cell_y)
        if off > 0.5:
            found = picture["place"]
            raise Stop("The picture is of another place than the one asked for: it reaches from "
                       f"{found['south']:.5f} to {found['north']:.5f} north and {found['west']:.5f} to {found['east']:.5f} east, "
                       f"and the square of {latitude} and {longitude} reaches from {south:.5f} to {north:.5f} and {west:.5f} to {east:.5f}. "
                       "Give --latitude and --longitude of the place the file is of, or fetch the file from the address of --url.")
    flat = [v for row in picture["rows"] for v in row]
    missing = picture["missing"]
    holes = sum(1 for v in flat if not math.isfinite(v) or v < -500.0 or v > 9000.0 or (missing is not None and v == missing))
    if holes:
        raise Stop(f"{holes} of the {len(flat)} heights are missing: the service has no elevation data for all of this square. "
                   "It covers the United States; choose a place inside it and away from the coast.")
    if max(flat) - min(flat) < FLAT_M:
        raise Stop(f"The ground of this square is flat: {min(flat):.1f} to {max(flat):.1f} m. The site's turbines stand on high ground, "
                   "and the twin would show a plain. Choose a place with hills.")
    rows = [[round(v, 1) for v in row] for row in reversed(picture["rows"])]     # the picture's first row is the northern edge
    return {
        "elevationsM": rows, "originLatitude": latitude, "originLongitude": longitude,
        "source": {"name": SOURCE_NAME, "credit": CREDIT, "service": SERVICE, "retrieved": date.today().isoformat(),
                   "from": origin_of_file,
                   "note": "Heights in metres as the service gives them, sampled at the 129 by 129 points of the site's grid. "
                           "The wind farm on this ground is invented."},
    }


# ------------------------------------------------------------------------------------------------ the folder
def held(reference: Path) -> dict:
    """What the folder holds now: which ground, where, and the choices of an earlier run that must be kept."""
    site = json.loads((reference / "site.json").read_text(encoding="utf-8"))
    ground = json.loads((reference / "terrain" / "heightmap.json").read_text(encoding="utf-8"))
    warranty = sitegen.DRIVETRAIN_WARRANTY_END
    with (reference / "contracts.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("contractId") == "CT-WAR-001" and row.get("endDate"):
                warranty = row["endDate"]
    heights = [t["elevationM"] for t in site["turbines"]]
    return {"seed": int(site["terrain"].get("seed", 42)), "warranty": warranty, "source": ground.get("source"),
            "latitude": site["origin"]["latitude"], "longitude": site["origin"]["longitude"],
            "ground": (ground["minElevationM"], ground["maxElevationM"]), "turbines": (min(heights), max(heights))}


def describe(now: dict) -> str:
    where = f"{abs(now['latitude']):g}° {'N' if now['latitude'] >= 0 else 'S'}, {abs(now['longitude']):g}° {'E' if now['longitude'] >= 0 else 'W'}"
    ground = (f"the real ground at {where}, from {now['source']['name']}, fetched on {now['source'].get('retrieved', 'an unknown day')}"
              if now["source"] else f"the invented ground, placed at {where}")
    return (f"{ground}. Ground {now['ground'][0]:.1f} to {now['ground'][1]:.1f} m, "
            f"turbines at {now['turbines'][0]:.1f} to {now['turbines'][1]:.1f} m.")


def deployments(repo: Path) -> list[str]:
    """The deployments this folder holds: those of the runner, each a folder with a record of its own."""
    root = repo / ".deploy"
    return sorted(p.name for p in root.iterdir() if p.is_dir() and (p / "state.json").is_file()) if root.is_dir() else []


def main(argv: list[str] | None = None, say=print) -> int:
    parser = argparse.ArgumentParser(description="Put the invented wind farm on the ground of a real place.", allow_abbrev=False)
    parser.add_argument("--latitude", type=float, help="degrees north of the middle of the square (default: where the site is now)")
    parser.add_argument("--longitude", type=float, help="degrees east; west of Greenwich is negative (default: where the site is now)")
    parser.add_argument("--elevation-file", metavar="FILE", help="a TIFF saved by hand from the address that --url prints, instead of a download")
    parser.add_argument("--url", action="store_true", help="print the address the heights come from, and do nothing else")
    parser.add_argument("--invented", action="store_true", help="go back to the invented ground")
    parser.add_argument("--show", action="store_true", help="say which ground the folder holds, and change nothing")
    parser.add_argument("--reference", default=str(REPO / "data" / "reference"), help=argparse.SUPPRESS)     # for the tests
    parser.add_argument("--service", default=SERVICE, help=argparse.SUPPRESS)                                  # for the tests
    parser.add_argument("--no-assets", action="store_true", help=argparse.SUPPRESS)                            # for the tests
    parser.add_argument("--tries", type=int, default=3, help=argparse.SUPPRESS)
    parser.add_argument("--pause", type=float, default=5.0, help=argparse.SUPPRESS)
    parser.add_argument("--timeout", type=float, default=60.0, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    reference = Path(args.reference).resolve()
    try:
        if sum(bool(x) for x in (args.url, args.invented, args.show, args.elevation_file)) > 1:
            raise Stop("--url, --show, --invented and --elevation-file are four different things to do: give one of them.")
        now = held(reference)
        if args.show:
            say(f"This folder holds {describe(now)}")
            return 0
        latitude = now["latitude"] if args.latitude is None else args.latitude
        longitude = now["longitude"] if args.longitude is None else args.longitude
        if args.invented and (args.latitude is not None or args.longitude is not None):
            raise Stop("--invented takes no place: the invented site is at 32.215 N, 100.48 W.")
        if not COVERED["south"] <= latitude <= COVERED["north"] or not COVERED["west"] <= longitude <= COVERED["east"]:
            raise Stop(f"{latitude}, {longitude} is not a latitude and longitude the service can have heights for.")
        url = request_url(latitude, longitude, args.service)
        if args.url:
            say(url)
            return 0
        if reference == (REPO / "data" / "reference").resolve() and deployments(REPO):
            raise Stop(f"This folder holds a deployment ({', '.join(deployments(REPO))}). A deployment keeps the site it was made with: on the edge, "
                       "in the Lakehouse and in its history. Changing the site here would leave this folder describing a site that the "
                       "deployment does not have. For a deployment on another ground, put the repository's archive into a new folder, "
                       "run this tool there, and start the deployment from there.")
        if args.invented:
            if not now["source"]:
                say("This folder holds the invented ground already. Nothing changed.")
                return 0
            sitegen.generate(reference, now["seed"], now["warranty"])
            say("The site is on the invented ground again.")
        else:
            if args.elevation_file:
                path = Path(args.elevation_file).expanduser()
                if not path.is_file():
                    raise Stop(f"{path} is not a file.")
                data, origin_of_file = path.read_bytes(), f"a file saved by hand ({path.name})"
                say(f"Reading {path} ...")
            else:
                say(f"Asking the {SOURCE_NAME} for the ground at {latitude}, {longitude} ...")
                try:
                    data = fetch(latitude, longitude, args.service, say=say, tries=args.tries, timeout=args.timeout, pause=args.pause)
                except Stop as stop:
                    raise Stop(f"{stop}\n\nIf this computer cannot reach the service (a proxy, a firewall, WSL without a route), fetch the file by hand:\n"
                               "  1. Open this address in a browser. It downloads a small file, a TIFF of about 70 kB:\n"
                               f"     {url}\n"
                               "     (If the browser shows a line of text with \"href\" in it instead, open the address that follows \"href\".)\n"
                               "  2. Run this tool again with the file:\n"
                               f"     python3 tools/real-terrain.py --latitude {latitude} --longitude {longitude} --elevation-file PATH-OF-THE-FILE\n"
                               "If the browser gets an error too, the service is down or has moved: try later.") from None
                origin_of_file = "the service, by this tool"
            terrain = to_terrain(read_tiff(data), latitude, longitude, origin_of_file)
            try:
                sitegen.generate(reference, now["seed"], now["warranty"], terrain)
            except ValueError as error:
                raise Stop(f"The site could not be laid out on this ground: {error}.") from None
            say("The site is on real ground.")
        after = held(reference)
        say(f"Before: {describe(now)}")
        say(f"Now:    {describe(after)}")
        if not args.no_assets:
            built = subprocess.run([sys.executable, str(REPO / "tools" / "build-twin-assets.py")], capture_output=True, text=True, check=False)
            if built.returncode != 0:
                raise Stop("The reference data is written, and the twin's site data could not be built from it:\n" + (built.stdout + built.stderr).strip())
            say("The twin's site data is built from it (python3 tools/build-twin-assets.py).")
        say("")
        say("What follows from this:")
        say("  - A deployment started from this folder from now on is on this site: the simulator on the edge, the reference tables,")
        say("    the history that notebook 02 makes, and the twin.")
        say("  - The preview file app/preview/windfarm-twin-preview.html still shows the site as it was. To build it again, in app/:")
        say("    npm install && node build-preview.mjs")
        say("  - docs/question-bank-example-answers.md and the pictures in docs/images are of the invented site. On another ground the")
        say("    figures differ, because the wind each turbine gets depends on where it stands.")
        say("  - Back to the invented ground: python3 tools/real-terrain.py --invented")
        return 0
    except Stop as stop:
        say(f"real-terrain: {stop}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
