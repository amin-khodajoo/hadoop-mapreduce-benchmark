import argparse
import csv
import json
import re
import statistics
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from validate import compare, count_source, read_hadoop

MIB = 1024**2
ROOT = Path("results")
INPUT = Path("data/trips.tsv")
MAIN = "io.github.aminkhodajoo.CategoryCount"
MAP_LIMIT = 15


def docker(*args, log=None, timeout=600):
    process = subprocess.run(["docker", *args], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=timeout)
    if log is not None:
        log.write_bytes(process.stdout + process.stderr)
    if process.returncode:
        detail = process.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"docker {' '.join(args)} failed: {detail}")
    return process.stdout.decode("utf-8", errors="replace")


def client(*args, **kwargs):
    return docker("compose", "exec", "-T", "namenode", *args, **kwargs)


def wait_cluster(workers):
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        try:
            hdfs = client("hdfs", "dfsadmin", "-report", "-live", timeout=20)
            yarn = client("yarn", "node", "-list", "-states", "RUNNING", timeout=20)
            if (f"Live datanodes ({workers})" in hdfs and
                    re.search(rf"Total Nodes\s*:\s*{workers}\b", yarn)):
                return hdfs, yarn
        except (RuntimeError, subprocess.TimeoutExpired):
            pass
        time.sleep(3)
    raise RuntimeError(f"HDFS and YARN did not both register {workers} live workers.")


def ingest(remote, workers, output, source):
    hdfs, yarn = wait_cluster(workers)
    (output / "cluster.txt").write_text(
        docker("compose", "ps") + "\n" + hdfs + "\n" + yarn, encoding="utf-8")
    client("hdfs", "dfsadmin", "-safemode", "wait")
    client("hdfs", "dfs", "-mkdir", "-p", remote)
    start = time.perf_counter()
    client("hdfs", "dfs", "-put", "/input-local/" + source.name, remote + "/trips.tsv",
           log=output / "put.log", timeout=1800)
    elapsed = time.perf_counter() - start
    client("hdfs", "dfs", "-ls", remote, log=output / "hdfs-ls.txt")
    client("hdfs", "fsck", remote, "-files", "-blocks", "-locations",
           log=output / "hdfs-blocks.txt")
    actual_size = int(client("hdfs", "dfs", "-stat", "%b", remote + "/trips.tsv").strip())
    if actual_size != source.stat().st_size:
        raise RuntimeError("HDFS and host input sizes differ.")
    return elapsed


def run_job(input_path, result_path, split, result_dir, trial, expected):
    log = result_dir / f"trial-{trial}.log"
    # Measure submission through completion, excluding upload and validation.
    start = time.perf_counter()
    client("hadoop", "jar", "/opt/project/category-count.jar", MAIN,
           f"-Dmapreduce.input.fileinputformat.split.maxsize={split * MIB}",
           f"-Dmapreduce.job.running.map.limit={MAP_LIMIT}",
           input_path, result_path, log=log, timeout=1800)
    elapsed = time.perf_counter() - start
    counts = result_dir / f"trial-{trial}.tsv"
    counts.write_text(client("hdfs", "dfs", "-cat", result_path + "/part-r-*"),
                      encoding="utf-8")
    validation = compare(expected, read_hadoop(counts))
    job = log.read_text(encoding="utf-8", errors="replace")

    def metric(pattern, default=None):
        found = re.search(pattern, job)
        if not found:
            if default is not None:
                return default
            raise RuntimeError(f"Missing job metric {pattern!r} in {log}")
        return int(found.group(1))

    maps = metric(r"number of splits\s*:\s*(\d+)")
    reduce_attempts = metric(r"Launched reduce tasks=(\d+)")
    return {
        "map_tasks": maps, "reduce_tasks": 1,
        "map_attempts": metric(r"Launched map tasks=(\d+)"),
        "reduce_attempts": reduce_attempts,
        "data_local_maps": metric(r"Data-local map tasks=(\d+)", 0),
        "shuffle_bytes": metric(r"Reduce shuffle bytes=(\d+)", 0),
        "wall_seconds": round(elapsed, 3), "validation": validation,
    }, elapsed


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="Run one job on a small input.")
    parser.add_argument("--resume", type=Path, help="Continue a previous full benchmark.")
    args = parser.parse_args()
    if args.smoke and args.resume:
        parser.error("--smoke and --resume cannot be combined")
    ROOT.mkdir(exist_ok=True)
    source = INPUT
    if args.smoke:
        source = INPUT.with_name("smoke.tsv")
        source.parent.mkdir(exist_ok=True)
        source.write_text("1\ttrip-a\n2\ttrip-b\n1\ttrip-c\n", encoding="utf-8")
    if not args.smoke and source.stat().st_size < 1024**3:
        raise SystemExit("Full benchmark requires at least 1 GiB of input.")
    output = args.resume or ROOT / (("smoke-" if args.smoke else "benchmark-") + uuid4().hex[:8])
    if not args.resume:
        output.mkdir()
    print(f"Saving evidence to {output}", flush=True)
    counts_file = output / "python-counts.json"
    expected = (json.loads(counts_file.read_text(encoding="utf-8")) if args.resume
                else count_source(source))
    if not expected:
        raise RuntimeError("The input contains no records.")
    manifest_path = source.with_name("manifest.json")
    if not args.smoke and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["dataset_bytes"] != source.stat().st_size or manifest["rows"] != sum(expected.values()):
            raise RuntimeError("Dataset size or row count differs from the manifest.")
        if args.resume:
            original = json.loads((output / "dataset-manifest.json").read_text(encoding="utf-8"))
            if manifest != original:
                raise RuntimeError("Cannot resume with a different dataset manifest.")
        (output / "dataset-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (output / "python-counts.json").write_text(
        json.dumps(expected, indent=2, sort_keys=True), encoding="utf-8")
    (output / "docker-info.txt").write_text(
        docker("info", "--format", "Docker OS={{.OSType}} CPUs={{.NCPU}} RAM bytes={{.MemTotal}}"),
        encoding="utf-8")
    if not args.resume:
        docker("compose", "up", "-d", "--scale", "worker=2", log=output / "setup.log")
        hdfs, yarn = wait_cluster(2)
        (output / "setup-cluster.txt").write_text(docker("compose", "ps") + hdfs + yarn, encoding="utf-8")
    conditions = ([("smoke", 2, 128)] if args.smoke else
                  [("workers", n, 128) for n in (1, 5, 10)] +
                  [("splits", 5, size) for size in (128, 256, 512)])
    rows = read_csv(output / "trials.csv")
    summary = read_csv(output / "summary.csv")
    uploaded = read_csv(output / "ingest.csv")
    for series, workers, split in conditions:
        def matches(row):
            return (row["series"], int(row["workers"]), int(row["split_mib"])) == (series, workers, split)

        if any(matches(row) for row in summary):
            continue
        label = f"{series}-w{workers}-s{split}"
        print(label, flush=True)
        result_dir = output / label
        result_dir.mkdir(exist_ok=True)
        docker("compose", "up", "-d", "--scale", f"worker={workers}", "--no-recreate")
        base = f"/benchmark/{output.name}/{label}"
        # Reuse the same physical HDFS blocks for every split-size comparison.
        input_base = f"/benchmark/{output.name}/splits-input" if series == "splits" else base
        if series != "splits" or split == 128:
            upload_case = "splits" if series == "splits" else label
            if any(row["condition"] == upload_case for row in uploaded):
                wait_cluster(workers)
                client("hdfs", "fsck", input_base + "/trips.tsv", "-files", "-blocks", "-locations",
                       log=result_dir / "hdfs-blocks-resume.txt")
            else:
                put_time = ingest(input_base, workers, result_dir, source)
                uploaded.append({"condition": upload_case, "dataset_bytes": source.stat().st_size,
                                 "workers": workers, "put_seconds": round(put_time, 3)})
                write_csv(output / "ingest.csv", uploaded)
        completed = [row for row in rows if matches(row)]
        times = [float(row["wall_seconds"]) for row in completed]
        maps = int(completed[-1]["map_tasks"]) if completed else 0
        status = completed[-1]["validation"] if completed else ""
        for trial in range(len(completed) + 1, 2 if args.smoke else 4):
            suffix = uuid4().hex[:8]
            old_log = result_dir / f"trial-{trial}.log"
            if old_log.exists():
                old_log.replace(result_dir / f"aborted-trial-{trial}-{suffix}.log")
            metrics, elapsed = run_job(input_base + "/trips.tsv", base + f"/out-{trial}-{suffix}",
                                       split, result_dir, trial, expected)
            times.append(elapsed)
            row = {"series": series, "dataset_bytes": source.stat().st_size,
                   "workers": workers, "split_mib": split, "trial": trial, **metrics}
            rows.append(row)
            write_csv(output / "trials.csv", rows)
            maps = metrics["map_tasks"]
            status = metrics["validation"]
            print(f"  trial {trial}: {elapsed:.3f}s, {maps} maps, {status}", flush=True)
        summary.append({"series": series, "workers": workers, "split_mib": split,
                        "map_tasks": maps, "reduce_tasks": 1, "trials": len(times),
                        "mean_seconds": round(statistics.mean(times), 3),
                        "stdev_seconds": round(statistics.stdev(times), 3) if len(times) > 1 else "",
                        "validation": status})
        write_csv(output / "summary.csv", summary)
        # Evidence is already local. Avoid stale HDFS blocks when old workers are removed.
        if series in ("workers", "smoke"):
            client("hdfs", "dfs", "-rm", "-r", "-skipTrash", input_base)


if __name__ == "__main__":
    main()
