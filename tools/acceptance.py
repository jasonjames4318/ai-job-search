"""One disposable Linux acceptance run. Trusted supervisor, never a production launcher."""
import argparse
import csv
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 8 * 1024**2
PROFILE = dict(synthetic=True, domain="power", years=2, salary=None, qualifications=[],
               skills=["IGBT","MOSFET","PCB","Analog electronics","Gate driver","MATLAB",
                       "Simulink","PLECS","Hardware testing"], missing_skills=["SiC","GaN"],
               languages=["Italian","English"], authorized=["IT"], denied=[])

# Fixed, trusted role instructions. No interpolation of data into code.
BOOT = """
import sys
from pathlib import Path
from importlib import util
def guard(event,args):
    if event.startswith(('socket.', 'subprocess.', 'os.system', 'os.exec', 'os.spawn', 'os.fork')):
        raise SystemExit(90)
sys.addaudithook(guard)
base = Path.cwd().parent
spec = util.spec_from_file_location('role_boot',base/sys.argv[1]/'launch.py')
boot = util.module_from_spec(spec)
spec.loader.exec_module(boot)
boot.activate()
from apps.transfer.contracts import MODE, require, encode
require(MODE in ('fixture','public') and MODE == sys.argv[2] and boot.ROLE == sys.argv[1])
raw = sys.stdin.buffer.read()
"""
TASKS = {
    "collector": """
from apps.collector.discovery import acceptance
from datetime import date
try:
    changes = []
    payload, ledger = acceptance(raw,date.fromisoformat(sys.argv[3]),normalizations=changes)
except (ValueError,TypeError,KeyError) as exc:
    if str(exc).startswith("line ") and str(exc).endswith("or evidence"):
        print(str(exc),file=sys.stderr)
    raise SystemExit(2)
sys.stdout.buffer.write(encode([ledger,changes])+b'\\n'+payload)
""",
    "validator": """
from apps.gateway.validator import normalize
sys.stdout.buffer.write(normalize(raw))
""",
    "issuer": """
from datetime import datetime,timezone,timedelta
from apps.issuer.seal import Ed25519PrivateKey, seal
from hashlib import sha256
require(sha256(raw).hexdigest()==sys.argv[3])
key = Ed25519PrivateKey.generate()
now = datetime.now(timezone.utc)
stamp = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')
sealed = seal(raw,key=key,sequence=1,created=stamp(now),expires=stamp(now+timedelta(hours=1)),
              approved=True,worker_ok=True)
# Return verification key via trusted pipe, never as an item on transfer media.
sys.stdout.buffer.write(key.public_key().public_bytes_raw()+sealed['manifest.sig']+sealed['manifest.json'])
""",
    "importer": """
from apps.analyzer.importer import import_demo
from apps.analyzer.public_store import database
from hashlib import sha256
import sqlite3
media = base/'media'
import_demo(media,pinned_key=raw)
try:
    import_demo(media,pinned_key=raw)
except ValueError:
    pass
else:
    raise SystemExit(3)
db = database()
with sqlite3.connect(db) as conn:
    flags = [x[0] for x in conn.execute('SELECT quarantine FROM jobs ORDER BY rowid')]
conn.close()
sys.stdout.buffer.write(encode([sha256(db.read_bytes()).hexdigest(),flags]))
""",
    "analyzer": """
from apps.analyzer.rank_demo import main
main(integrated=True,quiet=True)
main(integrated=True,dashboard=True,quiet=True)
""",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def approve(mode, action, digest):
    if mode == "public":
        print(action, flush=True)
        check(sys.stdin.isatty() and input("Type the independently checked SHA-256 to proceed: ") == digest,
              "Operator approval absent or mismatched.")


def run(mode, day):
    check(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
          and sys.platform == "linux" and os.geteuid() != 0, "Use unprivileged Linux Python -I -S -B.")
    os.umask(0o077)
    runpy.run_path(str(ROOT/"benchmarks/offline.py"))["offline"]()
    dist = runpy.run_path(str(ROOT/"tools/runtime_dist.py"))
    path = Path.cwd()/"ads.jsonl"
    dist["directory"](path.parent)
    check(not path.is_relative_to(ROOT) and not (path.parent/".git").exists()
          and path.parent.stat().st_uid == os.geteuid() and stat.S_IMODE(path.parent.stat().st_mode)==0o700,
          "Run in a private 0700 intake directory outside the checkout.")
    check(dist["regular"](path) <= LIMIT and path.stat().st_uid == os.geteuid()
          and stat.S_IMODE(path.stat().st_mode)==0o600, "Expected private 0600 ads.jsonl up to 8 MiB.")
    with path.open("rb") as stream:
        data = stream.read(LIMIT+1)
    check(0 < len(data) <= LIMIT,"Empty or oversized input.")
    base = Path(tempfile.mkdtemp(prefix="career-acceptance-",dir="/tmp"))
    print("Offline acceptance only. Production disabled. Private run:",base,flush=True)

    def role(name, data=b"", arg="", pin=None):
        root = base/name
        work = base/(name+"-data")
        work.mkdir()
        dist["build"](name,root,mode=mode,pin=pin)
        if name in ("collector","importer","analyzer"):
            slot = root/".job-private/components"/("collector" if name=="collector" else "analyzer")
            slot.mkdir(parents=True)
            if name == "analyzer":
                write(slot/"profile.json",json.dumps(PROFILE).encode())
                write(slot/"imported.sqlite",data)
                data = b""
        for item in root.rglob("*"):
            if ".job-private" not in item.parts or item.name in (".job-private","components"):
                item.chmod(0o500 if item.is_dir() else 0o400)
        root.chmod(0o500)
        base.chmod(0o500)
        try:
            proc = subprocess.run([sys.executable,"-I","-S","-B","-c",BOOT+TASKS[name],name,mode,arg],
                                  input=data,capture_output=True,cwd=work,env={"TMPDIR":str(work)},timeout=60)
        finally:
            base.chmod(0o700)
        if proc.returncode:
            if name=="collector" and proc.returncode==2 and proc.stderr.startswith(b"line "):
                raise ValueError(proc.stderr.decode("ascii").strip())
            raise ValueError(name+" refused input. Check schema, limits, pins, signature and runtime isolation.")
        return proc.stdout

    raw, payload = role("collector",data,day).split(b"\n",1)
    ledger, changes = json.loads(raw)
    check(len(ledger)==len(data.splitlines()),"Incomplete comparison.")
    write(base/"ads.jsonl",data)
    if changes:
        write(base/"normalization.json",json.dumps(changes,sort_keys=True).encode())
    if payload:
        check(role("validator",payload)==payload,"Validator bytes differ.")
        write(base/"validated.json",payload)
        digest = sha256(payload).hexdigest()
        approve(mode,"Review validated.json against ads.jsonl before signing",digest)
        reply = role("issuer",payload,digest)
        check(96 < len(reply) <= 96+4096,"Invalid issuer response.")
        key = reply[:32]
        # Audit copy only. Neither this nor a key supplied on media is a trust input.
        write(base/"issuer-public.bin",key)
        media = base/"media"
        media.mkdir()
        for name, value in (("records.json",payload),("manifest.sig",reply[32:96]),("manifest.json",reply[96:])):
            write(media/name,value)
            (media/name).chmod(0o400)
        media.chmod(0o500)
        pin,flags = json.loads(role("importer",key))
        db = base/"importer/.job-private/components/analyzer"/("public-"+mode)/"jobs.sqlite"
        check(db.stat().st_size<=64*1024**2,"Oversized snapshot.")
        snapshot = db.read_bytes()
        check(sha256(snapshot).hexdigest()==pin,"Snapshot changed.")
        approve(mode,"Review and pin "+str(db),pin)
        role("analyzer",snapshot,pin=pin)
        report = base/"analyzer/.job-private/components/analyzer/intelligence.json"
        result = json.loads(report.read_bytes())
        evidence = result["market"]["evidence"]
        analyzed = {evidence[j["ref"]]["input_sha256"]:j["review_only"] for j in result["rankings"]}
        pending = [row for row in ledger if row[3]=="pending import"]
        for row,flag in zip(pending,flags,strict=True):
            if flag:
                row[2:] = ["quarantined",flag]
            elif row[1] in analyzed:
                row[2:] = ["accepted","analyzed for manual review" if analyzed[row[1]] else "analyzed"]
            else:
                row[2:] = ["review","outside analysis sample"]
        check(sum(row[2]=="accepted" for row in ledger)==len(evidence),"Comparison mismatch.")
        print("Report:",report,"Dashboard:",base/"analyzer-data/dashboard.html")
    else:
        print("No transferable observations. Review comparison.csv.")
    with (base/"comparison.csv").open("x",newline="",encoding="utf8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["mode","line","sha256","outcome","reason"])
        for row in ledger:
            writer.writerow([mode,*row])
    write(base/"receipt.json",json.dumps(dict(mode=mode,as_of=day,production=False,
          synthetic_candidate=True,inputs=len(ledger),input_sha256=sha256(data).hexdigest(),
          payload_sha256=digest if payload else None,snapshot_sha256=pin if payload else None),
          sort_keys=True).encode())
    print("Comparison:",base/"comparison.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--offline",action="store_true",required=True)
    parser.add_argument("--mode",choices=("fixture","public"),required=True)
    parser.add_argument("--as-of",type=date.fromisoformat,required=True)
    args = parser.parse_args()
    try:
        run(args.mode,args.as_of.isoformat())
    except ValueError as exc:
        sys.exit(str(exc) if type(exc) is ValueError else "Invalid acceptance data.")
    except (OSError, RuntimeError, subprocess.TimeoutExpired, KeyError, TypeError, AttributeError):
        sys.exit("Acceptance stopped. Check private input, offline sandbox and restricted runtime prerequisites.")
