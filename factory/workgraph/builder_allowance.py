"""Small, explicitly initialized allowances for bounded subscription trials.

The registry freezes a policy digest, never a mutable remaining-attempt count.
Operator state survives worker versions and epics. A reservation is durable
before the child launches and is never refunded after an uncertain outcome.
This is admission evidence, not provider usage or a claim that a model ran.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from factory.locking import LockUnavailable, exclusive_lock
from factory.workgraph.codex_credential import CodexOwnerDeclaration
from temporalio import activity
from temporalio.exceptions import ApplicationError


MAX_BYTES = 32 * 1024


class AllowanceRefused(ValueError):
    """No child may launch under this allowance."""


def valid_token(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(policy: dict) -> str:
    return hashlib.sha256(_bytes(policy)).hexdigest()


def _private(path: Path, *, directory: bool = False) -> None:
    details = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(details.st_mode) or details.st_uid != os.getuid():
        raise AllowanceRefused("allowance requires an operator-owned regular file/private directory")
    if stat.S_IMODE(details.st_mode) != (0o700 if directory else 0o600):
        raise AllowanceRefused("allowance state must remain private")


def allowance_path(root: Path, token: str) -> Path:
    if not valid_token(token):
        raise AllowanceRefused("invalid launch allowance digest")
    return Path(root).resolve() / "builder-allowances" / f"{token}.json"


def _read(path: Path, *, private: bool = True) -> dict:
    if private:
        _private(path)
    # O_NOFOLLOW refuses a replaced leaf rather than following an alias to a
    # different allowance. The containing directory is operator-only.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise AllowanceRefused("allowance input is not a regular file")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise AllowanceRefused("allowance state exceeds its bound")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise AllowanceRefused("duplicate allowance field")
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=pairs)
    if not isinstance(value, dict):
        raise AllowanceRefused("allowance state is not an object")
    return value


def _policy(policy: dict) -> None:
    keys = {"version", "trial_id", "target_repo", "model_alias", "reasoning_effort",
            "owner_directory", "owner_id", "host_id", "limit"}
    if not isinstance(policy, dict) or set(policy) != keys:
        raise AllowanceRefused("invalid allowance policy fields")
    if type(policy["version"]) is not int or policy["version"] != 1:
        raise AllowanceRefused("unsupported allowance policy version")
    if type(policy["limit"]) is not int or not 1 <= policy["limit"] <= 3:
        raise AllowanceRefused("bounded builder trial permits one to three reservations")
    if any(not isinstance(policy[key], str) or not policy[key] or len(policy[key]) > 4096
           for key in keys - {"version", "limit"}):
        raise AllowanceRefused("incomplete allowance identity")
    for key in ("target_repo", "owner_directory"):
        path = Path(policy[key])
        if not path.is_absolute() or str(path.resolve()) != str(path):
            raise AllowanceRefused("allowance paths must be canonical and absolute")
    from factory.verify.codex_judge import EFFORTS
    if policy["reasoning_effort"] not in EFFORTS:
        raise AllowanceRefused("unsupported allowance effort")


def _state(value: dict, token: str) -> None:
    if set(value) not in ({"policy", "launches"}, {"policy", "launches", "resumes"}):
        raise AllowanceRefused("invalid allowance state fields")
    _policy(value["policy"])
    if _digest(value["policy"]) != token:
        raise AllowanceRefused("allowance policy changed after dispatch")
    rows = value["launches"]
    if not isinstance(rows, list) or len(rows) > value["policy"]["limit"]:
        raise AllowanceRefused("invalid allowance reservations")
    identities = set()
    for index, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or set(row) != {"slot", "invocation_id", "session_id", "reserved_at"}
            or type(row["slot"]) is not int or row["slot"] != index
            or any(not isinstance(row[k], str) or not row[k] or len(row[k]) > 2048
                   for k in ("invocation_id", "session_id", "reserved_at"))):
            raise AllowanceRefused("invalid allowance reservation identity")
        identity = (row["invocation_id"], row["session_id"])
        if identity in identities:
            raise AllowanceRefused("duplicate allowance reservation")
        identities.add(identity)
    resumes = value.get("resumes", [])
    if not isinstance(resumes, list):
        raise AllowanceRefused("invalid allowance resumes")
    questions: dict[str, int] = {}
    for row in resumes:
        if (not isinstance(row, dict)
            or set(row) != {"question_id", "invocation_id", "session_id", "reserved_at"}
            or any(not isinstance(item, str) or not item or len(item) > 2048
                   for item in row.values())):
            raise AllowanceRefused("invalid allowance resume identity")
        identity = (row["invocation_id"], row["session_id"])
        if identity in identities:
            raise AllowanceRefused("duplicate allowance reservation")
        identities.add(identity)
        question = row["question_id"]
        questions[question] = questions.get(question, 0) + 1
        if questions[question] > value["policy"]["limit"]:
            raise AllowanceRefused("invalid allowance resume count")


def _write(path: Path, value: dict) -> None:
    payload = _bytes(value) + b"\n"
    if len(payload) > MAX_BYTES:
        raise AllowanceRefused("allowance state exceeds its bound")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".allowance-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            parent = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        finally:
            temporary.unlink(missing_ok=True)


def initialize_allowance(root: Path, policy: dict) -> str:
    """Explicit operator action only; never called from the launch path.

    An exact repeated initialization preserves all consumed slots. Declarations
    name a single target, model, effort and dedicated owner, not a global route.
    """
    _policy(policy)
    token = _digest(policy)
    path = allowance_path(root, token)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    _private(path.parent, directory=True)
    with exclusive_lock(path, timeout_s=5):
        if path.exists() or path.is_symlink():
            _state(_read(path), token)
        else:
            _write(path, {"policy": policy, "launches": []})
    return token


def read_allowance(root: Path, token: str) -> dict:
    """A redacted, read-only status snapshot; absence never means zero used."""
    try:
        path = allowance_path(root, token)
        _private(path.parent, directory=True)
        value = _read(path)
        _state(value, token)
        return value
    except (OSError, ValueError, TypeError, RecursionError) as error:
        raise AllowanceRefused("launch allowance unavailable or invalid") from error


@dataclass(frozen=True)
class AllowanceOwnerRequest:
    """Only frozen policy identities cross into this host-side read."""

    policy_digests: tuple[str, ...] = ()
    target_repo: str = ""


def resolve_owner(root: Path, request: AllowanceOwnerRequest, *,
                  allow_missing_manifest: bool = False) -> CodexOwnerDeclaration:
    """Bind the declared dedicated owner, without reading or bootstrapping auth.

    Only an admission writes the owner's manifest, and the first one comes after
    dispatch. So dispatch permits a missing manifest and a launch does not.
    """
    if len(set(request.policy_digests)) != 1:
        raise AllowanceRefused("one bounded epic must name one shared allowance")
    policy = read_allowance(root, request.policy_digests[0])["policy"]
    if not request.target_repo or str(Path(request.target_repo).resolve()) != policy["target_repo"]:
        raise AllowanceRefused("launch allowance target differs from dispatch")
    return _resolve_declared_owner(Path(policy["owner_directory"]), policy["owner_id"],
                                   policy["host_id"],
                                   allow_missing_manifest=allow_missing_manifest)


def _resolve_declared_owner(
    owner: Path, owner_id: str, host_id: str, *, allow_missing_manifest: bool = False,
) -> CodexOwnerDeclaration:
    """Read the worker declaration and its owner manifest without admitting it."""
    source_value = os.environ.get("ERGANE_CODEX_BOOTSTRAP_SOURCE", "")
    if os.environ.get("ERGANE_CODEX_OWNER_PATH") != str(owner) or not source_value:
        raise AllowanceRefused("bounded dispatch requires the declared dedicated owner and source")
    source = Path(source_value)
    if not source.is_absolute() or str(source.resolve()) != str(source):
        raise AllowanceRefused("dedicated source must be an absolute canonical path")
    # Before the manifest is looked for: a policy states these separately from the
    # directory, and without a manifest nothing else could disagree with it.
    if owner.name != owner_id or owner.parent.name != host_id:
        raise AllowanceRefused("dedicated owner directory names another owner or host")
    for directory in (owner, owner.parent, owner.parent.parent):
        if allow_missing_manifest and not directory.exists() and not directory.is_symlink():
            continue
        _private(directory, directory=True)
    manifest_path = owner / "owner-manifest.json"
    if allow_missing_manifest and not manifest_path.exists() and not manifest_path.is_symlink():
        return CodexOwnerDeclaration(owner_id=owner_id, source_path=str(source),
            host_id=host_id, operator_state_root=str(owner.parent.parent),
            operator_uid=os.getuid(), generation=1)
    manifest = _read(manifest_path)
    root_stat = owner.parent.parent.stat()
    if (manifest.get("owner_id") != owner_id
        or manifest.get("host_id") != host_id
        or manifest.get("source_identity") != hashlib.sha256(str(source).encode()).hexdigest()
        or manifest.get("root_device") != root_stat.st_dev
        or manifest.get("root_inode") != root_stat.st_ino
        or type(manifest.get("generation")) is not int or manifest["generation"] < 1):
        raise AllowanceRefused("dedicated owner declaration changed or is incomplete")
    return CodexOwnerDeclaration(owner_id=owner_id, source_path=str(source),
        host_id=host_id, operator_state_root=str(owner.parent.parent),
        operator_uid=os.getuid(), generation=manifest["generation"])


@activity.defn(name="resolve_allowance_owner")
async def resolve_allowance_owner(request: AllowanceOwnerRequest) -> CodexOwnerDeclaration:
    """Both CLI and roadmap reach the same worker-local owner resolution."""
    from factory.activities.agent_activities import factory_root
    try:
        return resolve_owner(factory_root(), request, allow_missing_manifest=True)
    except (OSError, ValueError, TypeError, RecursionError) as error:
        raise ApplicationError("bounded builder owner resolution refused",
                               type="GRAPH_INVALID", non_retryable=True) from error


def resolve_worker_owner(*, launch: bool = False) -> CodexOwnerDeclaration | None:
    """Resolve the worker's dedicated owner; only dispatch permits a new root."""
    owner_value = os.environ.get("ERGANE_CODEX_OWNER_PATH", "")
    source_value = os.environ.get("ERGANE_CODEX_BOOTSTRAP_SOURCE", "")
    if not owner_value and not source_value:
        return None
    if not (owner_value and source_value):
        raise AllowanceRefused(
            "worker Codex owner requires both ERGANE_CODEX_OWNER_PATH and ERGANE_CODEX_BOOTSTRAP_SOURCE")
    owner = Path(owner_value)
    if not owner.is_absolute() or str(owner.resolve()) != str(owner):
        raise AllowanceRefused("dedicated owner must be an absolute canonical path")
    return _resolve_declared_owner(owner, owner.name, owner.parent.name,
                                   allow_missing_manifest=not launch)


@activity.defn(name="resolve_worker_codex_owner")
async def resolve_worker_codex_owner(request: AllowanceOwnerRequest) -> CodexOwnerDeclaration | None:
    """Report the worker declaration without reading an allowance or writing state."""
    try:
        if request.policy_digests:
            raise AllowanceRefused("worker owner resolution requires empty policy_digests")
        return resolve_worker_owner()
    except (OSError, ValueError, TypeError, RecursionError) as error:
        raise ApplicationError("worker Codex owner resolution refused",
                               type="GRAPH_INVALID", non_retryable=True) from error


def validate_owner_binding(root: Path, context) -> CodexOwnerDeclaration | None:
    """Compare this delivery's exact lease to the current host, not any holder."""
    if context.launch_allowance is not None:
        declaration = resolve_owner(root, AllowanceOwnerRequest((context.launch_allowance,), context.target_repo))
    elif context.codex_owner is not None:
        if context.agent != "codex" or context.route != "subscription":
            raise AllowanceRefused("worker owner requires Codex/subscription")
        declaration = resolve_worker_owner(launch=True)
        if declaration is None:
            raise AllowanceRefused("worker no longer declares the Codex credential owner")
    else:
        return None
    admission = context.codex_owner
    owner = Path(declaration.operator_state_root) / declaration.host_id / declaration.owner_id
    if (admission is None or admission.lease is None or admission.busy is not None
        or admission.refusal is not None or admission.owner_directory != str(owner)
        or admission.operator_uid != declaration.operator_uid
        or _read(owner / "active-lease.json") != asdict(admission.lease)):
        raise AllowanceRefused("bounded launch does not own the active credential lease")
    return declaration


def reserve_launch(root: Path, context) -> int | None:
    """Reserve before the actual child spawn, across all activity deliveries."""
    token = context.launch_allowance
    if token is None:
        return None
    if context.agent != "codex" or context.route != "subscription":
        raise AllowanceRefused("launch allowance requires Codex/subscription")
    if any(not isinstance(value, str) or not value or len(value) > 2048
           for value in (context.invocation_id, context.session_id)):
        raise AllowanceRefused("launch allowance requires exact invocation/session identity")
    try:
        validate_owner_binding(root, context)
        path = allowance_path(root, token)
        _private(path.parent, directory=True)
        with exclusive_lock(path, timeout_s=5):
            value = read_allowance(root, token)
            policy = value["policy"]
            if (context.model_alias != policy["model_alias"]
                or context.reasoning_effort != policy["reasoning_effort"]
                or not context.target_repo
                or str(Path(context.target_repo).resolve()) != policy["target_repo"]):
                raise AllowanceRefused("launch allowance does not match target/model/effort")
            owner = Path(policy["owner_directory"])
            if os.environ.get("ERGANE_CODEX_OWNER_PATH") != str(owner):
                raise AllowanceRefused("launch allowance requires the declared dedicated owner")
            _private(owner, directory=True)
            lease = _read(owner / "active-lease.json", private=False)
            if (lease.get("owner_id") != policy["owner_id"]
                or lease.get("host_id") != policy["host_id"] or not lease.get("lease_id")):
                raise AllowanceRefused("launch allowance requires active dedicated-owner admission")
            rows = value["launches"]
            resumes = value.get("resumes", [])
            if any((row["invocation_id"], row["session_id"]) ==
                   (context.invocation_id, context.session_id) for row in rows + resumes):
                raise AllowanceRefused("launch allowance identity already reserved")
            if context.resumes_question is not None:
                question = context.resumes_question
                if not isinstance(question, str) or not question or len(question) > 2048:
                    raise AllowanceRefused("launch allowance requires exact answered-question identity")
                if sum(row["question_id"] == question for row in resumes) >= policy["limit"]:
                    raise AllowanceRefused("launch allowance resume limit exhausted")
                resumes.append({"question_id": question, "invocation_id": context.invocation_id,
                                "session_id": context.session_id,
                                "reserved_at": datetime.now(timezone.utc).isoformat()})
                value["resumes"] = resumes
                _write(path, value)
                return 0
            if len(rows) >= policy["limit"]:
                raise AllowanceRefused("launch allowance exhausted; further builder launch refused")
            slot = len(rows) + 1
            rows.append({"slot": slot, "invocation_id": context.invocation_id,
                         "session_id": context.session_id,
                         "reserved_at": datetime.now(timezone.utc).isoformat()})
            _write(path, value)
            return slot
    except AllowanceRefused:
        raise
    except (OSError, ValueError, TypeError, LockUnavailable, RecursionError) as error:
        raise AllowanceRefused("launch allowance unavailable; builder launch refused") from error
