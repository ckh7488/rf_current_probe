"""Offline checks on the published 2026 bench records. No instrument I/O."""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
OCT = "probe/20261028_164117_probe/"
OSL = "probe/20261105_141714_port1_refresh/verification_samples/"
WIRE = "probe/20261106_gnd_bridge_test/"
ROUTE = "probe/20261106_cable_layout_test/"
SA = "probe/20261105_2050_sa_tracking_crosscheck_v3/"


def rows(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def document(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def check(value, message):
    if not value:
        raise ValueError(message)


def same(actual, expected, label):
    np.testing.assert_allclose(actual, expected, rtol=1e-7, atol=1e-8,
                               equal_nan=False, err_msg=label)


def db(z):
    return 20 * np.log10(np.abs(z))


def verify_files():
    files = {}
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        path = (ROOT / name).resolve()
        check(path.is_relative_to(ROOT) and name not in files, name)
        check(hashlib.sha256(path.read_bytes()).hexdigest() == digest, name)
        files[name] = digest
    return files


def load_sweeps(files):
    # The archive uses Touchstone 1.0, one RI sample per line, ordered 11,21,12,22.
    data = {}
    for row in rows("sweeps.csv"):
        name = row["file"]
        check(name not in data and files[name] == row["public_sha256"], name)
        unchanged = row["original_sha256"] == files[name]
        check(unchanged == (row["serial_masked"] == "0"), name)
        with (ROOT / name).open(encoding="utf-8-sig") as f:
            header = next(line.strip() for line in f if line.startswith("#"))
            check(header == "# Hz S RI R 50", name)
            samples = np.loadtxt(f)
        one_port = name.endswith(".s1p")
        check(samples.shape == (int(row["points"]), 3 if one_port else 9), name)
        hz = samples[:, 0]
        check(np.isfinite(samples).all() and np.all(np.diff(hz) > 0), name)
        check((hz[0], hz[-1]) == (int(row["start_hz"]), int(row["stop_hz"])), name)
        trace = {"Hz": hz}
        for i, key in enumerate(["S11"] if one_port else ["S11", "S21", "S12", "S22"]):
            trace[key] = samples[:, 1 + 2*i] + 1j * samples[:, 2 + 2*i]
        if name.startswith("probe/") and not one_port:
            expected = "S21" if name.startswith(OCT) else "S12"
            check(row["read"] == expected, name)
        data[name] = trace
    check(set(data) == {p for p in files if p.endswith((".s1p", ".s2p"))}, "inventory")
    handoff = document("handoff.json")
    index = {row["file"]: row["read"] for row in rows("sweeps.csv")}
    for anchor in handoff["anchors"].values():
        check(index[anchor["file"]] == anchor["read"], anchor["file"])
    for folder, key in (("probe", "probe"), ("ethernet", "ethernet_two_board"),
                        ("standards", "standards_and_checks")):
        check(sum(p.startswith(folder + "/") for p in data)
              == handoff["evidence"][key + "_touchstone"], folder)
    return data


def verify_probe(data, review):
    traces = [data[OSL + f"closed_probe_1-200MHz_Pm20_0{i}.s1p"] for i in (1, 2)]
    curves = np.loadtxt(ROOT / "models/head_comparison.csv", delimiter=",", skiprows=1)
    for i, trace in enumerate(traces):
        s = trace["S11"]
        z = np.abs(50 * (1 + s) / (1 - s))
        same(trace["Hz"], curves[:, 0], "head grid")
        same(z, curves[:, 1+i], "head impedance")
        peak = trace["Hz"][np.argmax(z)] / 1e6
        same(peak, review["P1_OSL"]["direct_OSL_frame_complete_head"][i]["absZ_peak_MHz"],
             "head peak")
    prediction = np.loadtxt(ROOT / "models/head_prediction.csv", delimiter=",", skiprows=1)
    same(prediction[:, [0, 3, 6]], curves[:, [0, 3, 4]], "frozen predictions")

    hz = data[OCT + "fixture_through_empty.s2p"]["Hz"]
    band = (hz >= 1e6) & (hz <= 150e6)

    def s21(name):
        trace = data[OCT + name + ".s2p"]
        same(trace["Hz"], hz, name)
        return db(trace["S21"][band])

    insertion = s21("fixture_through_empty") - s21("fixture_through_head_loaded")
    same([min(insertion), max(insertion)],
         review["through"]["additional_loss_db_range_1_150MHz"], "insertion")
    cycles = [s21(f"probe_transfer_reseat_repeat0{i}") for i in range(1, 6)]
    matched = [s21(f"probe_transfer_positionmatch_repeat0{i}") for i in range(1, 4)]
    matched.append(s21("probe_transfer_positionmatch_repeat04_final"))
    span = np.ptp(cycles, axis=0)
    span4 = np.ptp(matched, axis=0)
    same(span.max(), review["five_cycles"]["five_main_only"]
         ["maximum_pointwise_full_span_1_150MHz"]["value_db"], "five cycles")
    same(span4.max(), review["four_position_matched"]
         ["four_main_pointwise_full_span_1_150MHz"]["value_db"], "matched")
    check((span > 2).sum() == review["five_cycles"]["repeatability_goal_screen"]
          ["failing_sample_count"], "repeatability")
    static = data[OCT + "probe_transfer_positionmatch_repeat04_final_static01.s2p"]
    pair = np.interp([74.1e6, 75.75e6], static["Hz"], static["S21"])
    delta = db(pair[1] / pair[0])
    same(delta, review["scope"]["VNA_74p1_to75p75MHz_transfer_difference_dB"], "R05")
    return dict(head_peak_MHz=peak, five_cycle_span_dB=span.max(),
                matched_four_span_dB=span4.max(), samples_over_2dB=int((span > 2).sum()),
                VNA_delta_dB=delta)


def verify_boundary(data, review):
    spans = {}
    for stage in ("B_connected", "N_disconnected", "A_removed"):
        t = data[WIRE + stage + "_01_narrow_01.s2p"]
        mask = (t["Hz"] >= 72e6) & (t["Hz"] <= 86e6)
        spans[stage] = np.ptp(db(t["S12"][mask]))

    same([spans["B_connected"], spans["A_removed"]], [0.4287339833, 6.4169309859],
         "wire 72–86 MHz span")

    # For |Gamma| <= 1 at P1, map the unit disk through the measured two-port.
    for row in review["passive_load"]["comparisons"]:
        a, b = [data[WIRE + row[k] + ".s2p"] for k in ("base", "target")]
        same(a["Hz"], b["Hz"], "ground sweep grid")
        lo, hi = row["band_MHz"]
        use = (a["Hz"] >= lo * 1e6) & (a["Hz"] <= hi * 1e6)
        den = 1 - abs(a["S11"][use])**2
        check(np.all(den > 0), "passive load disk undefined")
        scale = a["S21"][use] * a["S12"][use] / den
        center = a["S22"][use] + scale * a["S11"][use].conj()
        outside = abs(b["S22"][use] - center) - abs(scale)
        same(outside.max(), row["maximum_complex_distance_outside_passive_disk"], row["target"])

    dips = {}
    for stage, key in (("B_spread", "spread"), ("A_return", "restored")):
        t = data[ROUTE + stage + "_middle_01.s2p"]
        use = (t["Hz"] >= 72e6) & (t["Hz"] <= 86e6)
        dips[key] = t["Hz"][use][np.argmin(abs(t["S12"][use]))] / 1e6
        same(dips[key], review["route"]["spread_vs_restored"][key]["minimum_MHz_72_86"], stage)
    for row in review["SA"]["rows"]:
        port = row["SA_source_port"]
        f = ROOT / SA / f"SA_TG_P{port}_Pm20_72_86MHz_01.csv"
        values = np.loadtxt(f, delimiter=",", skiprows=1)
        dip = values[np.argmin(values[:, row["SA_receiver_port"]]), 0] / 1e6
        same(dip, row["minimum_MHz"], f.name)
    return dict(wire_span_72_86MHz_dB=spans, layout_minimum_MHz=dips)

def verify_ethernet(data):
    result = {}
    for row in rows("ethernet/at_100MHz.csv"):
        t = data["ethernet/" + row["file"]]
        hz = t["Hz"]
        for key in ("S11", "S21", "S12", "S22"):
            value = db(np.interp(100e6, hz, t[key]))
            same(value, float(row[key + "_dB"]), row["file"] + " " + key)
            if key == "S21":
                result[row["file"][14:-4]] = value
    check(len(result) == sum(p.startswith("ethernet/") for p in data), "B-RJ2 count")
    return result


def band_rms(hz, density, high):
    use = (hz >= 1e6) & (hz <= high)
    return 1000 * np.sqrt(np.trapezoid(density[use], hz[use], axis=0))


def verify_scope(review):
    cw = {}
    waves = rows("scope/waveforms.csv")
    counts = document("handoff.json")["evidence"]
    for kind, key in (("fundamental", "cw_waveforms"), ("band_1_to_3_MHz", "harness_waveforms")):
        check(sum(w["measurement"] == kind for w in waves) == counts[key], kind)
    for archive in sorted({w["archive"] for w in waves}):
        with np.load(ROOT / "scope" / archive, allow_pickle=False) as npz:
            records = [w for w in waves if w["archive"] == archive]
            check(sorted(npz.files) == sorted(w["key"] for w in records), archive)
            for w in records:
                raw = npz[w["key"]].tobytes()
                check(hashlib.sha256(raw).hexdigest() == w["curve_sha256"], w["key"])
                check(raw[:8] == b"#6200000" and raw[200008:] == b"\n", "scope block")
                code = np.frombuffer(raw[8:-1], dtype=">i2")
                v = (code - float(w["yoff"])) * float(w["ymult_V"]) + float(w["yzero_V"])
                dt = float(w["dt_s"])
                if w["measurement"] == "fundamental":
                    # Use the recorded frequency fit. DC + first three harmonics.
                    angle = 2 * np.pi * float(w["fit_hz"]) * dt * np.arange(len(v))
                    cols = [np.ones(len(v))]
                    for h in (1, 2, 3):
                        cols.extend((np.cos(h * angle), np.sin(h * angle)))
                    fit = np.linalg.lstsq(np.column_stack(cols), v, rcond=None)[0]
                    rms = np.hypot(fit[1], fit[2]) * 1000 / np.sqrt(2)
                    cw[w["case"], int(w["requested_hz"])] = rms
                else:
                    # Rectangular single-sided periodogram. DC/Nyquist are outside the band.
                    density = 2 * dt * abs(np.fft.rfft(v - v.mean()))**2 / len(v)
                    rms = band_rms(np.fft.rfftfreq(len(v), dt), density, 3e6)
                same(rms, float(w["display_mVrms"]), w["key"])

    for row in rows("scope/relative_voltage_ratios.csv"):
        hz = int(row["frequency_hz"])
        same(db(cw["fixture", hz] / cw["direct", hz]),
             float(row["fixture_over_direct_db"]), f"CW ratio {hz}")
    delta = db(cw["fixture", 75750000] / cw["fixture", 74100000])
    same(delta, review["scope"]["scope_74p1_to75p75MHz_voltage_ratio_dB"], "CW")
    observation = document("observation/review.json")
    for name in ("sensor", "motor"):
        p = np.loadtxt(ROOT / "observation" / f"{name}_psd.csv", delimiter=",", skiprows=1)
        rms = band_rms(p[:, 0], p[:, 1:], 150e6)
        same(rms, [g["rms_1to150MHz_mV_from_mean_PSD"] for g in observation[name]["groups"]],
             name + " PSD")
    return dict(waveforms=len(waves), fixture_CW_delta_dB=delta)


def verify():
    files = verify_files()
    data = load_sweeps(files)
    review = document("reviews.json")
    return dict(verified_files=len(files), sweeps=len(data),
                **verify_probe(data, review), **verify_boundary(data, review),
                **verify_scope(review), ethernet_S21_dB_at_100MHz=verify_ethernet(data))


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, allow_nan=False))
