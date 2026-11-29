# The wind farm on real ground

The site the repository is delivered with stands on an invented ground: one ridge, made by a formula. `tools/real-terrain.py` puts the same wind farm on the ground of a real place. It fetches the heights of a square of six kilometres from the 3D Elevation Program of the U.S. Geological Survey and lays the site out on them again.

**The wind farm stays invented.** The ground is real; no turbine of this site stands there, and the page says so where it names the ground.

Nothing in Azure or Fabric is asked or changed by it. It needs Python and nothing installed.

## What you do

In the folder of the repository, **before** a deployment is started from it:

```bash
python3 tools/real-terrain.py
```

That is the place the site has always been put at: 32.215° N, 100.48° W, high ground south of Sweetwater, Texas. The service gives 779 m for that point. For another place in the United States:

```bash
python3 tools/real-terrain.py --latitude 32.30 --longitude -100.35
```

It prints the ground before and after, the heights the turbines now stand at, and what follows from the change. Then start the deployment as you would have.

- **In a folder that holds a deployment of the runner (`.deploy/`), the tool stops and changes nothing.** A deployment keeps the site it was made with. Put the archive into a new folder, run the tool there, and start the new deployment there.

To see which ground a folder holds, and to go back:

```bash
python3 tools/real-terrain.py --show
```

```bash
python3 tools/real-terrain.py --invented
```

## If the download does not go through

The tool asks one public address, with no account and no key. A proxy, a firewall or WSL without a route can stand in the way. It then ends with the reason and with these steps, with your place's own values in them.

1. Print the address:

   ```bash
   python3 tools/real-terrain.py --url
   ```

2. Open that address in a browser on a computer that has the Internet. It downloads one small file, a TIFF of about 70 kB. If the browser shows a line of text with `"href"` in it instead, open the address that follows `"href"`.

3. Copy the file to where the repository is, and give it to the tool:

   ```bash
   python3 tools/real-terrain.py --elevation-file /mnt/c/Users/YOUR-NAME/Downloads/export.tiff
   ```

   With another place, give `--latitude` and `--longitude` in both lines. A file of another place than the one named is refused: the tool reads from the file which square it covers.

If the browser gets an error from that address too, the service is down or has moved. Try later; nothing else in the repository depends on it.

## What changes, and what does not

| Changes | Stays |
|---|---|
| `data/reference/terrain/heightmap.json`: the heights, with a `source` that names the service, the day and the address | The twelve turbines: their names, serial numbers, strings and dates |
| `site.json`, `turbines.csv`, `site.csv` and the four files in `gis/`: where the turbines, the met mast, the substation and the building stand, their heights, and the access roads between them | Components, spare parts, people, contracts, alarms, the power curve, the operating procedures |
| The twin's site data, and with it the number of the app's build | Every script, notebook, KQL file and the simulator's code |

The turbines are placed by the rule they were always placed by: on the highest ground of the square, at least 4.2 rotor diameters apart, numbered from west to east. The met mast stands 1.3 km upwind of their middle, the substation at the lowest point of the southern strip. The access roads are still the site's own, drawn between its turbines: they belong to a wind farm that does not exist, so they cannot come from a map.

In the twin, the view of the whole site is worked out from where the turbines stand, and the list of turbines names the source of the ground.

**What follows for a deployment.** A deployment started from the folder afterwards is on the new ground everywhere: the simulator on the edge reads `site.json`, notebook 01 loads the reference files, notebook 02 makes the history from them, and the twin is built with them. A deployment that exists is not changed by the tool, and changing its site by hand means the simulator's image, the reference data and notebooks 01 and 02 again ([../simulator/README.md](../simulator/README.md)). A new deployment is the clean way.

**What is the delivered site's only.** The example answers in [question-bank-example-answers.md](question-bank-example-answers.md), the pictures in `docs/images` and the preview file `app/preview/windfarm-twin-preview.html` show the invented site. On another ground the figures differ, because the wind a turbine gets depends on where it stands: how high, and in whose wake. A story that names a turbine by its number, such as the rehearsal's limit on WT-03, shows less on a ground where that turbine stands in another's wake in the prevailing wind. That was not looked at for any real place. To build the preview again, in `app/`: `npm install && node build-preview.mjs`.

## What was tried, and what was not

| What | How | Result |
|---|---|---|
| The request | The parameters the tool sends were sent to the real service on 28 November 2026, from outside this repository's build, asking for its description of the picture | It answered with a picture of 129 by 129 over exactly the square asked for, in degrees. Without `imageSR` and `adjustAspectRatio=false` it answered with another square, which is why the tool sends both and checks the answer |
| The height at the default place | One point asked of the service the same day | 779.353, which is metres: about 2,557 feet, the height of the high ground of that county |
| The tool against the service | **Not run.** The place where the repository is built cannot reach the service; its network refuses the host | The first run on your computer is the first real one |
| The file the service sends | **Not seen.** The reader is tried on TIFF files written by another library (libtiff): plain, LZW, deflate, with and without predictors, in strips; and on files the tests write themselves, in tiles and with the bytes in the other order, which that library reads back the same | If the service's file is of a form the reader does not read, the tool says which, and changes nothing |
| The whole run | Against a stand-in for the service on the test computer, with a made-up table land: the download, the layout, every reference file, the twin's data, and back | 47 tests. On a copy of the repository standing on that ground, all the Python tests and all the twin's tests pass |
| The look of a real place in the twin | **Not seen.** The stand-in's ground was looked at in the preview, once | A table land reads well. A place with little height in it is refused by the tool: less than 8 m between its lowest and highest point |

**Not built.** Public roads of the place from open map data. The site's own roads have to stay drawn, as said above, and public roads would be a second layer in the scene from a second service. One form of TIFF is refused although it could be read: numbers most significant byte first together with a floating point predictor. Two accounts of that form disagreed when the reader was written, and a wrong ground that looks like a ground is worse than none.

## The source

The service is `https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer`, which describes itself as the bare earth elevation service of the USGS 3D Elevation Program and gives "USGS National Map 3D Elevation Program (3DEP)" as its credit. The tool uses its `exportImage` operation, documented in Esri's reference for image services. The heightmap keeps the credit, the address and the day; the twin shows the credit. What the USGS asks of those who use its data is on its own pages and was not read for this repository beyond the service's description.
