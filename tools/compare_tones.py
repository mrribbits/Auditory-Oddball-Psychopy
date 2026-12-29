"""Compare the Coder and Builder tone settings without launching PsychoPy."""

import argparse
import ast
import math
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CODER = ROOT / "oddball_active_cued_ft_VPIXXaudio_KBDinput.py"
BUILDER = ROOT / "builder" / "oddball_cued_builder.psyexp"

# Display label, Coder constant, Builder toneSetup variable.
FIELDS = [
    ("Standard (Hz)", "STANDARD_FREQ", "standardFreqHz"),
    ("Deviant (Hz)", "DEVIANT_FREQ", "deviantFreqHz"),
    ("Duration (s)", "TONE_DURATION", "toneDurationSec"),
    ("Cosine ramp (s)", "RAMP_DURATION", "rampSec"),
    ("Sample rate (Hz)", "AUDIO_SAMPLE_RATE", "sampleRate"),
    ("Digital amplitude", "AUDIO_AMPLITUDE", "toneLoudness"),
]


def read_constants(source, names):
    """Read top-level numeric literals only. Never import either experiment."""
    values = {}
    for statement in ast.parse(source).body:
        if not isinstance(statement, ast.Assign):
            continue
        for target in statement.targets:
            if not isinstance(target, ast.Name) or target.id not in names:
                continue
            value = statement.value
            if (
                target.id in values
                or not isinstance(value, ast.Constant)
                or type(value.value) not in (int, float)
                or not math.isfinite(value.value)
            ):
                raise ValueError(f"Expected one numeric literal for {target.id}")
            values[target.id] = value.value
    missing = set(names) - values.keys()
    if missing:
        raise ValueError(f"Missing tone settings: {sorted(missing)}")
    return [values[name] for name in names]


def settings(coder, builder):
    params = ET.parse(builder).findall(
        ".//CodeComponent[@name='toneSetup']/Param[@name='Before Experiment']"
    )
    if len(params) != 1:
        raise ValueError("Expected one toneSetup Before Experiment tab")
    # PsychoPy escapes newlines a second time inside the XML attribute.
    setup = params[0].get("val", "").replace("&#10;", "\n")
    return {
        "Coder": read_constants(
            coder.read_text(encoding="utf-8-sig"), [f[1] for f in FIELDS]
        ),
        "Builder": read_constants(setup, [f[2] for f in FIELDS]),
    }


def export_tones(configs, path, base):
    import sstim
    from rdflib import Graph

    graph = Graph()
    graph.bind("sstim", sstim.TERM_NAMESPACE + "#")
    graph.bind("sstim-ex", sstim.TERM_NAMESPACE + "/exposure#")
    for version, values in configs.items():
        standard, deviant, duration, ramp, rate, amplitude = values
        for kind, hz in [("standard", standard), ("deviant", deviant)]:
            spec = sstim.Stimulus(
                f"{base}{version.lower()}/{kind}/",
                label=f"{version} {kind}",
                description=(
                    f"Mono sine tone with {ramp} s cosine ramps at both ends, "
                    f"sample rate {rate} Hz and digital amplitude {amplitude}."
                ),
            )
            spec.channel("Mono", signal=spec.signal(hz=hz), seconds=duration)
            graph += spec.graph()
    report = sstim.validate(graph, profile="core", version="0.22.0")
    if not report.ok:
        raise ValueError(str(report))
    turtle = graph.serialize(format="turtle")
    with path.open("x", encoding="utf-8") as output:
        output.write(turtle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sstim", type=Path, help="Also write a new Turtle file")
    parser.add_argument("--base", help="Unique study URL ending in / for the export")
    args = parser.parse_args()
    if args.sstim and not (args.base and args.base.endswith("/")):
        parser.error("--sstim requires --base ending in /")
    try:
        configs = settings(CODER, BUILDER)
        print(f"{'Parameter':20} {'Coder':>10} {'Builder':>10}")
        for (label, _, _), a, b in zip(FIELDS, configs["Coder"], configs["Builder"]):
            print(f"{label:20} {a:>10} {b:>10}" + ("  differs" if a != b else ""))
        if args.sstim:
            export_tones(configs, args.sstim, args.base)
    except (
        OSError,
        SyntaxError,
        ET.ParseError,
        ValueError,
        ImportError,
        RuntimeError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
