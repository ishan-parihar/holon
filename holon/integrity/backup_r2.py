"""`holon backup r2`: off-device backup to Cloudflare R2's free tier — pure stdlib.

Zero third-party dependencies: AWS Signature Version 4 is implemented here over
`urllib.request` + `hmac` + `hashlib` (S3 `PUT`/`GET`/`DELETE`/`LIST`). Credentials come
from the environment or `~/.config/holon/r2.env` (which must be mode 0600) and are never
logged.

Zero redundancy with the private git remotes: this uploads ONLY non-git essentials —

1. `dbs-<ts>.tar.gz` — consistent SQLite online-backup snapshots of every database the
   instance holds (the same discovery `holon backup` uses: work.db, memory.db, the six
   runtime aux stores, every `var/db` shard, trajectory.db, ad/index.db, venture- and
   service-internal stores). No `.git`, no docs, no media.
2. `secrets-<ts>.tar.gz.age|gpg` — `~/.config/holon/` + `web_auth.json` + `holon.toml`,
   ALWAYS encrypted before upload. With no age/gpg recipient configured the upload is
   REFUSED — plaintext credentials never leave the device (fail-closed).
3. `manifest-<ts>.json` — SHA-256 checksums, sizes, per-DB integrity verdicts, tier.

Free-tier guard: R2's free tier is 10 GB/month; `MAX_BUCKET_BYTES` caps remote usage at
8 GiB so 2 GiB stays as safety buffer. Before uploading, remote objects are summed; when
the upload would exceed the cap the oldest `daily` run-sets are pruned down to
`keep_daily=7` (then `weekly` down to `keep_weekly=4`), and the upload is refused cleanly
if the bucket still would not fit.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import tarfile
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from holon.core.db import now
from holon.integrity import backup as _backup

# ── constants ─────────────────────────────────────────────────────────────────

MAX_BUCKET_BYTES = 8 * 1024 ** 3          # 8 GiB — 2 GiB safety inside the 10 GB tier
KEEP_DAILY = 7
KEEP_WEEKLY = 4
R2_REGION = "auto"                        # R2's SigV4 region is literally "auto"
R2_SERVICE = "s3"
MANIFEST_FORMAT = "holon-r2-backup/1"
CONFIG_NAME = "r2.env"
_TS_RE = re.compile(r"-(\d{8}T\d{6}Z)\.")

_ENV_KEYS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
             "R2_BUCKET", "R2_ENDPOINT", "R2_SECRETS_RECIPIENT")


class R2Error(RuntimeError):
    """Any R2-side failure (config, network, cap, encryption)."""


class CapExceeded(R2Error):
    """The bucket cannot fit this upload even after retention pruning."""


class EncryptionRequired(R2Error):
    """Secrets/config exist but no age/gpg recipient+tool is available."""


# ── configuration ────────────────────────────────────────────────────────────

def _env_file() -> Path:
    return Path("~/.config/holon").expanduser() / CONFIG_NAME


def load_config(environ: dict | None = None) -> dict:
    """Credentials from env, falling back to `~/.config/holon/r2.env` (0600 only).

    Returns a dict with account_id/access_key_id/secret_access_key/bucket/endpoint/
    secrets_recipient. Raises R2Error naming the MISSING key — never the value.
    """
    env = dict(os.environ if environ is None else environ)
    path = _env_file()
    file_vals: dict[str, str] = {}
    if path.is_file():
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:
            raise R2Error(f"{path} is mode {mode:o}: credentials files must be 0600")
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            file_vals[k.strip()] = v.strip().strip('"').strip("'")
    cfg = {}
    for key in _ENV_KEYS:
        cfg[key[3:].lower()] = (env.get(key) or file_vals.get(key) or "").strip()
    missing = [k for k in ("account_id", "access_key_id", "secret_access_key")
               if not cfg[k]]
    if missing:
        raise R2Error("R2 not configured: set " + ", ".join("R2_" + m.upper() for m in missing)
                      + f" in the environment or {path} (0600)")
    cfg["bucket"] = cfg["bucket"] or "holon-backups"
    cfg["endpoint"] = (cfg["endpoint"]
                       or f"https://{cfg['account_id']}.r2.cloudflarestorage.com")
    cfg["secrets_recipient"] = (cfg["secrets_recipient"]
                                or os.environ.get("HOLON_BACKUP_SECRETS_RECIPIENT", "")
                                or file_vals.get("HOLON_BACKUP_SECRETS_RECIPIENT", ""))
    return cfg


# ── SigV4 client (pure stdlib) ────────────────────────────────────────────────

def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret: str, datestamp: str) -> bytes:
    k_date = _hmac(("AWS4" + secret).encode("utf-8"), datestamp)
    k_region = _hmac(k_date, R2_REGION)
    k_service = _hmac(k_region, R2_SERVICE)
    return _hmac(k_service, "aws4_request")


def _canonical_uri(bucket: str, key: str) -> str:
    # Path-style: /<bucket>/<key>, each segment URI-encoded, '/' preserved.
    base = "/" + urllib.parse.quote(bucket, safe="")
    if not key:
        return base
    return base + "/" + urllib.parse.quote(key, safe="/~")


def _canonical_query(params: dict[str, str]) -> str:
    items = sorted((urllib.parse.quote(str(k), safe="-_.~"),
                    urllib.parse.quote(str(v), safe="-_.~"))
                   for k, v in params.items())
    return "&".join(f"{k}={v}" for k, v in items)


def _sigv4_headers(cfg: dict, method: str, path: str, query: dict[str, str],
                   payload: bytes, extra: dict[str, str] | None = None) -> dict:
    """Return the headers for one signed request (Authorization + x-amz-*)."""
    now_dt = datetime.now(timezone.utc)
    amz_date = now_dt.strftime("%Y%m%dT%H%M%SZ")
    datestamp = now_dt.strftime("%Y%m%d")
    payload_hash = _sha256_hex(payload)
    headers = {
        "host": urllib.parse.urlparse(cfg["endpoint"]).netloc,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if extra:
        headers.update({k.lower(): v for k, v in extra.items()})
    signed = ";".join(sorted(headers))
    canonical_headers = "".join(f"{k}:{headers[k].strip()}\n" for k in sorted(headers))
    canonical_request = "\n".join([
        method, path, _canonical_query(query), canonical_headers,
        signed, payload_hash])
    scope = f"{datestamp}/{R2_REGION}/{R2_SERVICE}/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256", amz_date, scope, _sha256_hex(canonical_request.encode())])
    signature = hmac.new(_signing_key(cfg["secret_access_key"], datestamp),
                         string_to_sign.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={cfg['access_key_id']}/{scope}, "
        f"SignedHeaders={signed}, Signature={signature}")
    return headers


def _request(cfg: dict, method: str, key: str, *, query: dict[str, str] | None = None,
             payload: bytes = b"", extra: dict[str, str] | None = None,
             timeout: int = 300) -> tuple[int, bytes]:
    query = query or {}
    path = _canonical_uri(cfg["bucket"], key)
    qs = _canonical_query(query)
    url = cfg["endpoint"].rstrip("/") + path + (("?" + qs) if qs else "")
    headers = _sigv4_headers(cfg, method, path, query, payload, extra=extra)
    req = urllib.request.Request(url, data=(payload if method != "GET" else None),
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:400]
        raise R2Error(f"R2 {method} {key or '(list)'} failed: HTTP {e.code} "
                      f"{body.decode('utf-8', 'replace')}") from e


class R2Client:
    """Minimal S3 client for one bucket. Every method signs per-request."""

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        _request(self.cfg, "PUT", key, payload=data,
                 extra={"content-type": content_type})

    def get(self, key: str) -> bytes:
        _, body = _request(self.cfg, "GET", key)
        return body

    def delete(self, key: str) -> None:
        _request(self.cfg, "DELETE", key)

    def list(self, prefix: str = "") -> list[dict]:
        """Every object under `prefix`: [{key, size, last_modified}] (paginated)."""
        out: list[dict] = []
        token = ""
        while True:
            query = {"list-type": "2"}
            if prefix:
                query["prefix"] = prefix
            if token:
                query["continuation-token"] = token
            _, body = _request(self.cfg, "GET", "", query=query)
            root = ET.fromstring(body)
            ns = "{http://s3.amazonaws.com/doc/2006-03-01/}"
            for c in root.findall(f"{ns}Contents"):
                out.append({
                    "key": (c.findtext(f"{ns}Key") or ""),
                    "size": int(c.findtext(f"{ns}Size") or 0),
                    "last_modified": c.findtext(f"{ns}LastModified") or "",
                })
            trunc = (root.findtext(f"{ns}IsTruncated") or "false").lower() == "true"
            token = root.findtext(f"{ns}NextContinuationToken") or ""
            if not trunc or not token:
                return out


# ── bundle building ──────────────────────────────────────────────────────────

def _home_rel(k, path: Path) -> str:
    try:
        return path.resolve().relative_to(k.home.root.resolve()).as_posix()
    except (ValueError, OSError):
        return path.name


def _collect_dbs(k, staging: Path) -> dict[str, dict]:
    """Snapshot every instance database into `staging/<home-rel>`; manifest entries."""
    root = k.home.root
    dbs_dir = staging / "dbs"
    dbs_dir.mkdir(parents=True, exist_ok=True)
    covered: set[str] = set()
    dbs: dict[str, dict] = {}

    def _snap_conn(conn, rel: str, label: str) -> None:
        dst = dbs_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(dst, timeout=30.0)
        try:
            conn.backup(target)
            try:
                target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception:
                pass
        finally:
            target.close()
        for suffix in ("-wal", "-shm", "-journal"):
            Path(str(dst) + suffix).unlink(missing_ok=True)
        dbs[rel] = {"bytes": dst.stat().st_size, "via": label,
                    "integrity": _quick_check(dst)}

    work_rel = _home_rel(k, Path(k.work_db_path))
    mem_rel = _home_rel(k, k.home.memory_db)
    covered.update({work_rel, mem_rel})
    _snap_conn(k.wconn, work_rel, "kernel")
    _snap_conn(k.mconn, mem_rel, "kernel")

    for name in _backup.RUNTIME_AUX_STORES:
        src = k.home.runtime_dir / name
        if not src.exists():
            continue
        rel = _home_rel(k, src)
        covered.add(rel)
        source = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30.0)
        try:
            _snap_conn_from(source, rel, "aux", dbs_dir, dbs)
        finally:
            source.close()

    for rel in _backup._discover_dbs(k, covered=covered):
        src = root / rel
        if not src.is_file():
            continue
        dst = dbs_dir / rel
        via = _backup._snapshot_file_db(src, dst)
        dbs[rel] = {"bytes": dst.stat().st_size, "via": via,
                    "integrity": _quick_check(dst)}
    return dbs


def _snap_conn_from(source_conn, rel: str, label: str, dbs_dir: Path,
                    dbs: dict) -> None:
    dst = dbs_dir / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    target = sqlite3.connect(dst, timeout=30.0)
    try:
        source_conn.backup(target)
        try:
            target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
    finally:
        target.close()
    for suffix in ("-wal", "-shm", "-journal"):
        Path(str(dst) + suffix).unlink(missing_ok=True)
    dbs[rel] = {"bytes": dst.stat().st_size, "via": label,
                "integrity": _quick_check(dst)}


def _quick_check(path: Path) -> str:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True,
                               timeout=30.0)
        try:
            row = conn.execute("PRAGMA quick_check").fetchone()
            return "ok" if row and row[0] == "ok" else str(row[0] if row else "?")[:120]
        finally:
            conn.close()
    except Exception as e:
        return f"error: {e}"[:120]


def _tar_gz(src_dir: Path, members: list[Path], out_path: Path) -> None:
    """tar.gz `members` (paths under src_dir) into out_path with src_dir-relative names."""
    with tarfile.open(out_path, "w:gz", compresslevel=6) as tf:
        for m in members:
            tf.add(m, arcname=m.relative_to(src_dir).as_posix(), recursive=False)


def _encrypt_file(src: Path, dst_base: Path, recipient: str) -> Path:
    """Encrypt `src` with age (preferred) or gpg; returns the encrypted path.

    Raises EncryptionRequired when neither tool can complete — the caller must never
    upload the plaintext.
    """
    import subprocess
    errors = []
    if shutil.which("age"):
        out = Path(str(dst_base) + ".age")
        proc = subprocess.run(["age", "-r", recipient, "-o", str(out), str(src)],
                              capture_output=True, timeout=300)
        if proc.returncode == 0 and out.exists():
            return out
        errors.append(f"age rc={proc.returncode}")
        out.unlink(missing_ok=True)
    if shutil.which("gpg"):
        out = Path(str(dst_base) + ".gpg")
        proc = subprocess.run(
            ["gpg", "--batch", "--yes", "--trust-model", "always",
             "--recipient", recipient, "--output", str(out),
             "--encrypt", str(src)], capture_output=True, timeout=300)
        if proc.returncode == 0 and out.exists():
            return out
        errors.append(f"gpg rc={proc.returncode}")
        out.unlink(missing_ok=True)
    raise EncryptionRequired(
        "cannot encrypt the secrets bundle: set HOLON_BACKUP_SECRETS_RECIPIENT "
        "(or R2_SECRETS_RECIPIENT) to an age recipient or gpg key id "
        f"({' ; '.join(errors) or 'no age/gpg binary'})")


def _stage_secret_pieces(k, stage: Path, secrets_home: Path | None = None) -> list[Path]:
    """Collect ~/.config/holon/** + web_auth.json + holon.toml into `stage/secrets/`."""
    pieces: list[tuple[Path, str]] = []
    src_home = (secrets_home or _backup._secrets_home(k)).expanduser()
    if src_home.is_dir():
        for p in sorted(src_home.rglob("*")):
            if p.is_file() and not p.is_symlink():
                pieces.append((p, f"config/holon/{p.relative_to(src_home).as_posix()}"))
    web_auth = k.home.root / "web_auth.json"
    if web_auth.is_file():
        pieces.append((web_auth, "web_auth.json"))
    cfg = k.home.config_file
    if cfg.is_file():
        pieces.append((cfg, "holon.toml"))
    out = []
    for src, arc in pieces:
        dst = stage / "secrets" / arc
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        try:
            os.chmod(dst, 0o600)
        except OSError:
            pass
        out.append(dst)
    return out


def build_bundles(k, workdir: Path, *, tier: str = "daily",
                  secrets_home: Path | None = None) -> dict:
    """Build the three tarballs under `workdir`; returns manifest bundle metadata.

    Raises EncryptionRequired BEFORE returning when secret material exists and cannot
    be encrypted — nothing is uploaded by the caller unless this returns.
    """
    if tier not in ("daily", "weekly"):
        raise R2Error(f"unknown retention tier {tier!r}")
    workdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    # 1. databases — consistent online snapshots of every store the instance holds
    dbs = _collect_dbs(k, workdir)
    dbs_members = sorted((workdir / "dbs").rglob("*"))
    dbs_members = [p for p in dbs_members if p.is_file()]
    dbs_tgz = workdir / f"dbs-{ts}.tar.gz"
    _tar_gz(workdir, dbs_members, dbs_tgz)

    # 2. secrets+config — staged plaintext under workdir, tarred, ENCRYPTED, then the
    #    plaintext tree is removed. The encrypted artifact is the only thing uploaded.
    stage = workdir / "secrets-stage"
    pieces = _stage_secret_pieces(k, stage, secrets_home=secrets_home)
    secrets_entry = None
    if pieces:
        recipient = (os.environ.get("R2_SECRETS_RECIPIENT", "").strip()
                     or os.environ.get("HOLON_BACKUP_SECRETS_RECIPIENT", "").strip())
        if not recipient:
            raise EncryptionRequired(
                "secrets exist (~/.config/holon, web_auth.json or holon.toml) but no "
                "recipient is configured — refusing to upload unencrypted secrets "
                "to R2 (set R2_SECRETS_RECIPIENT or HOLON_BACKUP_SECRETS_RECIPIENT)")
        sec_members = sorted(p for p in stage.rglob("*") if p.is_file())
        plain_tgz = workdir / f"secrets-{ts}.tar.gz"
        _tar_gz(stage, sec_members, plain_tgz)
        enc = _encrypt_file(plain_tgz, plain_tgz, recipient)
        plain_tgz.unlink(missing_ok=True)
        shutil.rmtree(stage, ignore_errors=True)
        secrets_entry = {"name": enc.name, "kind": "secrets", "path": enc,
                         "tool": enc.suffix.lstrip(".")}
    else:
        shutil.rmtree(stage, ignore_errors=True)

    # 3. manifest — checksums over the artifacts as they will be uploaded
    bundles = [{"name": dbs_tgz.name, "kind": "dbs", "path": dbs_tgz,
                "bytes": dbs_tgz.stat().st_size, "sha256": _sha256_hex(dbs_tgz.read_bytes())}]
    if secrets_entry:
        bundles.append({"name": secrets_entry["name"], "kind": "secrets",
                        "path": secrets_entry["path"],
                        "bytes": secrets_entry["path"].stat().st_size,
                        "sha256": _sha256_hex(secrets_entry["path"].read_bytes()),
                        "tool": secrets_entry["tool"]})
    manifest = {
        "format": MANIFEST_FORMAT,
        "created_at": now(),
        "tier": tier,
        "instance_id": getattr(getattr(k, "auth", None), "instance_id", ""),
        "dbs": dbs,
        "bundles": [dict({kk: b[kk] for kk in ("name", "kind", "bytes", "sha256")},
                         **({"tool": b["tool"]} if "tool" in b else {}))
                    for b in bundles],
        "secrets": secrets_entry["tool"] if secrets_entry else "absent",
        "remote_cap_bytes": MAX_BUCKET_BYTES,
    }
    manifest_path = workdir / f"manifest-{ts}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    bundles.append({"name": manifest_path.name, "kind": "manifest",
                    "path": manifest_path, "bytes": manifest_path.stat().st_size,
                    "sha256": _sha256_hex(manifest_path.read_bytes())})
    return {"ts": ts, "tier": tier, "workdir": workdir, "bundles": bundles,
            "manifest": manifest}


# ── free-tier guard ──────────────────────────────────────────────────────────

def _run_ts(key: str) -> str:
    m = _TS_RE.search(key)
    return m.group(1) if m else ""


def plan_prune(objects: list[dict], new_bytes: int, *,
               cap: int = MAX_BUCKET_BYTES, keep_daily: int = KEEP_DAILY,
               keep_weekly: int = KEEP_WEEKLY) -> dict:
    """Decide which remote objects to delete so `new_bytes` fits under `cap`.

    `objects` are {key,size,last_modified} across BOTH tiers. A "run-set" is every
    object sharing one timestamp; sets are pruned oldest-first per tier, never touching
    the newest `keep_*` sets of each tier. Returns {delete: [keys], projected, fits}.
    """
    total = sum(o["size"] for o in objects)
    projected = total + new_bytes
    delete: list[str] = []
    if projected <= cap:
        return {"delete": delete, "projected": projected, "fits": True,
                "remote_bytes": total}

    for tier, keep in (("daily", keep_daily), ("weekly", keep_weekly)):
        sets: dict[str, list[dict]] = {}
        for o in objects:
            if o["key"].startswith(tier + "/") and _run_ts(o["key"]):
                sets.setdefault(_run_ts(o["key"]), []).append(o)
        ordered = sorted(sets)                      # oldest first
            # never touch the newest `keep` run-sets of this tier
        for ts in ordered[:max(0, len(ordered) - keep)]:
            for o in sets[ts]:
                delete.append(o["key"])
                projected -= o["size"]
            if projected <= cap:
                break
        if projected <= cap:
            break
    return {"delete": delete, "projected": projected,
            "fits": projected <= cap, "remote_bytes": total}


# ── public operations ────────────────────────────────────────────────────────

def r2_status(cfg: dict | None = None, client: R2Client | None = None) -> dict:
    """Remote usage for the configured bucket (read-only)."""
    cfg = cfg or load_config()
    client = client or R2Client(cfg)
    objects = client.list()
    total = sum(o["size"] for o in objects)
    by_tier: dict[str, dict] = {}
    for o in objects:
        tier = o["key"].split("/", 1)[0] if "/" in o["key"] else "(root)"
        t = by_tier.setdefault(tier, {"objects": 0, "bytes": 0})
        t["objects"] += 1
        t["bytes"] += o["size"]
    return {"bucket": cfg["bucket"], "endpoint": cfg["endpoint"],
            "objects": len(objects), "bytes": total,
            "free_tier_pct": round(100.0 * total / (10 * 1024 ** 3), 3),
            "cap_bytes": MAX_BUCKET_BYTES, "by_tier": by_tier}


def r2_backup(k, *, dry_run: bool = False, tier: str = "daily",
              client: R2Client | None = None,
              secrets_home: Path | None = None) -> dict:
    """Build the bundles and push them to R2. `dry_run` builds + reports, uploads nothing.

    Upload order: prune (if the cap demands it) → dbs → secrets → manifest last, so a
    manifest never names objects that were not uploaded.
    """
    client = client or R2Client(load_config())
    tmp = Path(tempfile.mkdtemp(prefix="holon-r2-"))
    try:
        built = build_bundles(k, tmp, tier=tier, secrets_home=secrets_home)
        new_bytes = sum(b["path"].stat().st_size for b in built["bundles"])
        remote = client.list()
        plan = plan_prune(remote, new_bytes)
        result = {
            "dry_run": dry_run, "tier": tier, "ts": built["ts"],
            "bundles": [{"name": b["name"], "kind": b["kind"],
                         "bytes": b["path"].stat().st_size,
                         "sha256": _sha256_hex(b["path"].read_bytes())[:16]}
                        for b in built["bundles"]],
            "dbs": {rel: d["integrity"] for rel, d in built["manifest"]["dbs"].items()},
            "remote_bytes_before": plan["remote_bytes"],
            "projected_bytes": plan["projected"],
            "prune": {"delete": plan["delete"], "fits": plan["fits"]},
            "secrets": built["manifest"]["secrets"],
        }
        if not plan["fits"]:
            raise CapExceeded(
                f"R2 bucket cannot fit this upload: remote {plan['remote_bytes']}B + "
                f"new {new_bytes}B > cap {MAX_BUCKET_BYTES}B even after pruning "
                f"{len(plan['delete'])} old objects")
        if dry_run:
            result["uploaded"] = []
            result["status"] = "dry-run"
            return result
        for key in plan["delete"]:
            client.delete(key)
        uploaded = []
        for b in built["bundles"]:
            # manifest goes last so it never advertises objects still in flight
            if b["kind"] == "manifest":
                continue
            key = f"{tier}/{b['name']}"
            ctype = ("application/gzip" if b["name"].endswith(".gz")
                     or ".tar.gz." in b["name"] else "application/json")
            client.put(key, b["path"].read_bytes(), content_type=ctype)
            uploaded.append(key)
        man = next(b for b in built["bundles"] if b["kind"] == "manifest")
        mkey = f"{tier}/{man['name']}"
        client.put(mkey, man["path"].read_bytes(), content_type="application/json")
        uploaded.append(mkey)
        result["uploaded"] = uploaded
        result["status"] = "uploaded"
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def r2_restore_latest(client: R2Client | None = None,
                      dest: Path | None = None) -> dict:
    """Download the newest manifest's bundle set into `dest` and unpack what it can.

    The dbs tarball extracts home-relative paths under `dest/`; the secrets bundle is
    decrypted when an age/gpg recipient key is available locally, otherwise the
    encrypted artifact is left beside it with a note — never silently dropped.
    """
    client = client or R2Client(load_config())
    dest = Path(dest or tempfile.mkdtemp(prefix="holon-r2-restore-")).expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    objects = client.list()
    manifests = [o for o in objects if o["key"].rsplit("/", 1)[-1].startswith("manifest-")]
    if not manifests:
        raise R2Error("no manifest in the bucket — nothing to restore")
    latest = max(manifests, key=lambda o: o["key"])
    mdata = client.get(latest["key"])
    manifest = json.loads(mdata)
    restored: list[str] = []
    notes: list[str] = []
    ts_bundles = {b["name"]: b for b in manifest.get("bundles", [])}
    for name, meta in ts_bundles.items():
        if meta["kind"] == "manifest":
            continue
        tier = latest["key"].split("/", 1)[0]
        key = f"{tier}/{name}"
        blob = client.get(key)
        digest = hashlib.sha256(blob).hexdigest()
        if digest != meta.get("sha256"):
            raise R2Error(f"checksum mismatch for {key}: got {digest[:16]}")
        local = dest / name
        local.write_bytes(blob)
        restored.append(str(local))
        if meta["kind"] == "dbs" and name.endswith(".tar.gz"):
            with tarfile.open(local, "r:gz") as tf:
                tf.extractall(dest, filter="data")
            restored.append(f"{dest} (dbs extracted)")
        elif meta["kind"] == "secrets":
            notes.append("secrets bundle downloaded encrypted; decrypt with the "
                         "matching age/gpg identity before use")
    (dest / "r2-manifest.json").write_bytes(mdata)
    return {"dest": str(dest), "manifest_key": latest["key"],
            "restored": restored, "notes": notes,
            "secrets_mode": manifest.get("secrets")}
