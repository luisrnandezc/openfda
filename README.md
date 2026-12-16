# openFDA

openFDA is a Python project for retrospective flight-data analysis, with an
initial focus on general aviation and flight-school evaluation.
It aims to help pilots and developers review recorded flights using objective,
reproducible measurements and clearly documented assumptions.

The project brings together real-aircraft recordings from Flightradar24 and
controlled flights in X-Plane 12. Simulator telemetry and pilot observations
provide a basis for evaluating the analysis algorithms.

## Current status

openFDA is in early development. Work currently focuses on data quality and
basic flight segmentation through Python tools and a command-line interface.

| Available now | Description |
| --- | --- |
| Recording inspection | Read-only inspection of the supported FR24 CSV/KML export profile, including field and timestamp checks. |
| Recording-quality reports | HTML and JSON reports with missing/invalid values, sampling gaps, source references, and provenance. |
| Level-flight detection | A Python package that detects intervals lasting at least 30 seconds with every altitude within +/-100 ft of the interval's median. |
| Automated tests | Synthetic acceptance cases for data inspection, reporting, and level-flight detection. |

Level-flight detection currently accepts prepared sample objects; it is not yet
connected to a simulator CSV reader or the CLI. Its initial altitude-band rule
can also include slow climbs and descents, which will be evaluated with simulator
data and pilot feedback.

## Project direction

Planned work includes climb and descent segmentation, flight-phase transitions,
and terrain-proximity analysis using Copernicus DEM. These capabilities are not
yet implemented.

The initial aircraft scope is the Piper PA-28-235 for real-flight evaluation and
the Cessna 172 G1000 in X-Plane 12 for controlled validation. Core algorithms are
intended to remain aircraft-independent, with operational criteria evaluated by
pilots.

## Getting started

Use Python 3.10 or newer. The current tools use the Python standard library;
no third-party packages are required. Run commands from the repository root.

```sh
python f.py --help
python f.py report --help
```

To generate a recording-quality report, place a supported FR24 CSV such as
`Vuelo1.csv` in `data/real-flights-data/`, then run:

```sh
python f.py report 1
```

This creates `data/reports/Vuelo1.html` and `data/reports/Vuelo1.json`. Open the
HTML file in a browser to review the findings. Re-running the command replaces
those report files while leaving the source recording unchanged.

For a CSV/KML comparison, place the matching `Vuelo1.kml` alongside the CSV:

```sh
python f.py 1
```

On Windows PowerShell, the equivalent short commands are `.\f report 1` and
`.\f 1`. Input support is specific to the inspected FR24 export profile;
arbitrary CSV files, including simulator exports, are not accepted by these
commands. Recordings and generated reports are excluded from Git history.

## Development and validation

Run the automated tests with:

```sh
python -m unittest discover -s tests -v
```

Development favors small functions, explicit logic, and incremental changes with
acceptance tests. Original recordings are preserved, calculated values remain
distinct from source measurements, and results retain references to their inputs.
Simulator validation and pilot feedback guide the choice of operational criteria.

See the [technical guide](TECHNICAL_GUIDE.md) for detailed commands, configuration,
report calculations, data limitations, and the segmentation API.

## Interpreting results

openFDA supports retrospective review. Data-quality findings and detected flight
patterns are not definitive evidence of unsafe operations. Conclusions depend
on recording quality, measurement uncertainty, and operational context; terrain
and safety-event analysis remain future work.

## Contact and support

For questions, feedback, or support, contact
[luisrnandezc@gmail.com](mailto:luisrnandezc@gmail.com).
