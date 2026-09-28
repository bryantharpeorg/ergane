"""Bounded read-only delivery and cost importer (spec 218 US2).

US2 joins exported GitHub runs/jobs, PR/queue events and the landed US1
serial-verification packets by exact identity — repository, run, attempt,
job — and reconstructs, without scraping any mutable operator store:

- the delivery intervals around a merge, each computed from its own declared
  endpoints and left ``None`` (unknown, never zero) when an endpoint is
  missing: ``implementation_return_to_merged_at`` (from the correlated
  authoritative ``implementation_return`` event, never from the
  verification finish), ``verification_start_proxy`` (the earliest
  required verification start, ending at merged_at), ``pr_to_merge`` and
  ``factory_recognition_delay``;
- cost arithmetic in explicit units: every actual job attempt — including
  its startup and collector time, and including cancelled attempts — counts
  once as runner minutes (seconds / 60); elapsed wall time is the union of
  job intervals, never the sum of overlapping ones; work shared by a merge
  group is allocated once over the declared cohort; and every declared
  completed push's job attempts are charged once as well;
- a seal: a cohort whose evidence has named gaps — missing pages, jobs
  and attempts, unproven completed pushes, wrong revisions, attributable
  work beyond the declared cutoff, unknown merge state — stays incomplete
  with those gaps named, no zero-filled cost and no successful
  comparison.  Exact duplicate transport copies deduplicate by identity;
  contradictory copies are refused outright.

The importer reads its inputs and writes only the report named by ``--out``
(or stdout).  No dependency beyond the standard library.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

COHORT_SCHEMA = "ergane.ci-evidence.cohort/1"
RUNS_SCHEMA = "ergane.ci-evidence.runs/1"
EVENTS_SCHEMA = "ergane.ci-evidence.events/1"
SERIAL_SCHEMA = "ergane.ci-evidence.serial/1"
REPORT_SCHEMA = "ergane.ci-evidence.delivery/1"
REFUSAL_EXIT = 2
SECONDS_PER_MINUTE = 60.0


class Refusal(Exception):
    """A declaration the importer cannot honor; nothing is written."""


class ContradictoryDuplicate(Refusal):
    """One evidence identity arrived twice with different content."""


def _parse_utc(value: str) -> datetime:
    if not isinstance(value, str):
        raise Refusal(f"timestamp {value!r} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise Refusal(
            f"timestamp {value!r} is not a valid ISO-8601 instant: {error}"
        ) from error
    if parsed.tzinfo is None:
        raise Refusal(f"timestamp {value!r} must carry a UTC offset")
    return parsed


def _minutes_between(started: str, completed: str) -> float:
    seconds = (_parse_utc(completed) - _parse_utc(started)).total_seconds()
    if seconds < 0:
        raise Refusal(f"interval ends before it starts: {started} > {completed}")
    return seconds / SECONDS_PER_MINUTE


def _minutes_union(intervals: list[tuple[datetime, datetime]]) -> float:
    if not intervals:
        return 0.0
    union_seconds = 0.0
    ordered = sorted(intervals)
    current_start, current_end = ordered[0]
    for start, end in ordered[1:]:
        if start > current_end:
            union_seconds += (current_end - current_start).total_seconds()
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    union_seconds += (current_end - current_start).total_seconds()
    return union_seconds / SECONDS_PER_MINUTE


def _canonical(document) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _identity_key(workflow, run_id, attempt, job_id) -> tuple[str, str, str, str]:
    return (str(workflow), str(run_id), str(attempt), str(job_id))


def _collect_jobs(runs: dict) -> tuple[dict, list[str]]:
    """Index job attempts by exact identity; dedupe exact transport copies.

    The index key is (repository, run_id, attempt, job_id); the indexed
    payload binds the job to its run-level fields.  A second record with the
    same identity and identical content is a transport copy and is
    deduplicated; a second record with the same identity and different
    content is a contradiction the importer refuses.
    """
    jobs: dict[tuple, dict] = {}
    payloads: dict[tuple, str] = {}
    transport_copies: list[str] = []
    for run in runs["runs"]:
        run_fields = {key: value for key, value in run.items() if key != "jobs"}
        for job in run["jobs"]:
            key = (
                runs["repository"],
                str(run["run_id"]),
                str(run["attempt"]),
                str(job["job_id"]),
            )
            payload = _canonical({"run": run_fields, "job": job})
            previous = payloads.get(key)
            if previous is not None:
                if previous != payload:
                    raise ContradictoryDuplicate(
                        "contradictory duplicate job "
                        f"{key[1]}/{key[2]}/{key[3]}: completion differs"
                    )
                transport_copies.append("/".join(key[1:]))
                continue
            payloads[key] = payload
            jobs[key] = {"run": run_fields, "job": job}
    return jobs, transport_copies


def _collect_verifications(
    verifications: list[dict],
) -> tuple[dict, list[str]]:
    """Index US1 packets by their declared execution identity."""
    packets: dict[tuple, dict] = {}
    transport_copies: list[str] = []
    for packet in verifications:
        if packet.get("schema") != SERIAL_SCHEMA:
            raise Refusal(
                f"verification record schema {packet.get('schema')!r} "
                f"is not {SERIAL_SCHEMA!r}"
            )
        identity = packet["identity"]
        key = _identity_key(
            identity["workflow"],
            identity["run_id"],
            identity["attempt"],
            identity["job_id"],
        )
        payload = _canonical(packet)
        previous = packets.get(key)
        if previous is not None:
            if _canonical(previous) != payload:
                raise ContradictoryDuplicate(
                    "contradictory duplicate verification "
                    f"{'/'.join(key)}: packets differ"
                )
            transport_copies.append("/".join(key))
            continue
        packets[key] = packet
    return packets, transport_copies


def _collect_returns(events: dict) -> dict[tuple[int, str], str]:
    """Correlate authoritative return events by declared source identity.

    One ``(pr, head_sha)`` identity carries at most one authoritative
    implementation-return endpoint: an exact duplicate is not a second
    observation, and two events claiming one identity at different
    instants are a contradiction the importer refuses instead of letting
    one silently win.
    """
    returns: dict[tuple[int, str], str] = {}
    for event in events["events"]:
        if event.get("kind") != "implementation_return":
            continue
        missing = [
            field
            for field in ("at", "pr", "head_sha")
            if event.get(field) is None
        ]
        if missing:
            raise Refusal(
                "implementation_return event is missing "
                f"{', '.join(missing)}: {event!r}"
            )
        at = _parse_utc(event["at"])
        try:
            number = int(event["pr"])
        except (TypeError, ValueError) as error:
            raise Refusal(
                f"implementation_return pr {event['pr']!r} is not an integer"
            ) from error
        key = (number, str(event["head_sha"]))
        previous = returns.get(key)
        if previous is not None:
            if _parse_utc(previous) != at:
                raise ContradictoryDuplicate(
                    "contradictory implementation_return endpoints for PR "
                    f"{number}: {previous} and {event['at']}"
                )
            continue
        returns[key] = event["at"]
    return returns


def _require_repository(document: dict, cohort: dict, label: str) -> None:
    declared = document.get("repository")
    if declared != cohort["repository"]:
        raise ContradictoryDuplicate(
            f"{label} export is for {declared!r}, "
            f"cohort declares {cohort['repository']!r}"
        )


def _events_by_pr(events: dict) -> dict[int, list[dict]]:
    joined: dict[int, list[dict]] = {}
    for event in events["events"]:
        if event.get("pr") is not None:
            joined.setdefault(int(event["pr"]), []).append(event)
    return joined


def _first_event(events: list[dict], kind: str) -> dict | None:
    matching = sorted(
        (event for event in events if event["kind"] == kind),
        key=lambda event: event["at"],
    )
    return matching[0] if matching else None


def _interval(started: str | None, ended: str | None) -> dict | None:
    if started is None or ended is None:
        return None
    return {
        "minutes": round(_minutes_between(started, ended), 6),
        "from": started,
        "to": ended,
    }


def _resolve_attempt(jobs: dict, repository: str, ref: dict) -> list[tuple]:
    """All distinct job attempts of one declared (run, attempt) join.

    The workflow is matched against the exported run's declared workflow,
    never against ambient state, so a ref binds only evidence that declares
    itself the same pipeline.
    """
    workflow = ref["workflow"]
    run_id = str(ref["run_id"])
    attempt = str(ref["attempt"])
    return [
        key
        for key in jobs
        if key[0] == repository
        and key[1] == run_id
        and key[2] == attempt
        and str(jobs[key]["run"].get("workflow")) == workflow
    ]


def _cost_of(jobs: dict, attempt_keys: list[tuple]) -> dict:
    job_rows = []
    runner_minutes = 0.0
    unsuccessful_minutes = 0.0
    for key in attempt_keys:
        record = jobs[key]
        job = record["job"]
        started = job["started_at"]
        completed = job["completed_at"]
        minutes = _minutes_between(started, completed)
        conclusion = job.get("conclusion", "success")
        job_rows.append(
            {
                "attempt_key": f"{key[1]}/{key[2]}/{key[3]}",
                "started_at": started,
                "completed_at": completed,
                "conclusion": conclusion,
                "runner_minutes": round(minutes, 6),
                "runner": job.get("runner", {}),
                "lock_digest": job.get("lock_digest"),
            }
        )
        runner_minutes += minutes
        if conclusion != "success":
            unsuccessful_minutes += minutes
    return {
        "job_attempts": len(job_rows),
        "attempt_keys": [row["attempt_key"] for row in job_rows],
        "jobs": job_rows,
        "runner_minutes": round(runner_minutes, 6),
        "wall_minutes": round(
            _minutes_union(
                [
                    (_parse_utc(jobs[key]["job"]["started_at"]),
                     _parse_utc(jobs[key]["job"]["completed_at"]))
                    for key in attempt_keys
                ]
            ),
            6,
        ),
        "unsuccessful_runner_minutes": round(unsuccessful_minutes, 6),
    }


def _resolve_pr_evidence(
    pr: dict,
    repository: str,
    jobs: dict,
    packets: dict,
    gaps: list[str],
) -> tuple[list[tuple], list[tuple], str | None, str | None]:
    """Join one declared PR to its verification packets and job attempts.

    Returns the joined attempt keys, the verification window endpoints,
    appending named gaps for every reference that cannot be resolved.
    """
    number = pr["pr"]
    attempt_keys: list[tuple] = []
    window_start: str | None = None
    window_end: str | None = None
    for ref in pr.get("verifications", []):
        packet_key = _identity_key(
            ref["workflow"], ref["run_id"], ref["attempt"], ref["job_id"]
        )
        key_text = "/".join(packet_key)
        packet = packets.get(packet_key)
        if packet is None:
            gaps.append(f"missing-verification:{number}:{key_text}")
            continue
        bound_repository = packet["identity"]["repository"]
        if bound_repository != repository:
            gaps.append(
                f"wrong-repository:{number}:{key_text}:{bound_repository}"
            )
            continue
        declared_revision = ref.get("checkout_sha")
        bound_revision = packet["identity"]["checkout_sha"]
        if declared_revision is not None and bound_revision != declared_revision:
            gaps.append(
                f"wrong-revision:{number}:{key_text}:"
                f"bound={bound_revision} declared={declared_revision}"
            )
            continue
        packet_job_key = (
            repository,
            str(ref["run_id"]),
            str(ref["attempt"]),
            str(ref["job_id"]),
        )
        if packet_job_key not in jobs:
            gaps.append(f"missing-job:{number}:{key_text}")
            if not any(
                key[1] == str(ref["run_id"])
                and key[2] == str(ref["attempt"])
                for key in jobs
            ):
                gaps.append(
                    f"missing-attempt:{number}:"
                    f"{ref['run_id']}/{ref['attempt']}"
                )
            continue
        attempts = _resolve_attempt(jobs, repository, ref)
        if not attempts:
            gaps.append(
                f"missing-attempt:{number}:"
                f"{ref['run_id']}/{ref['attempt']}"
            )
            continue
        attempts.sort()
        started = packet["process"]["utc_started"]
        finished = packet["process"]["utc_finished"]
        if window_start is None or started < window_start:
            window_start = started
        if window_end is None or finished > window_end:
            window_end = finished
        for key in attempts:
            if key not in attempt_keys:
                attempt_keys.append(key)
    return attempt_keys, window_start, window_end


def _push_attempt_keys(jobs: dict, push: dict) -> list[tuple]:
    """Exported ``event: push`` job attempts bound to one declared push.

    The join is the pushed SHA from the declaration, tightened by the
    run/attempt identity the declaration carries when it declares one.
    """
    keys = [
        key
        for key in sorted(jobs)
        if jobs[key]["run"].get("event") == "push"
        and jobs[key]["run"].get("head_sha") == push.get("commit")
    ]
    declared_run = push.get("run_id")
    declared_attempt = push.get("attempt")
    if declared_run is not None or declared_attempt is not None:
        keys = [
            key
            for key in keys
            if (declared_run is None or str(key[1]) == str(declared_run))
            and (
                declared_attempt is None
                or str(key[2]) == str(declared_attempt)
            )
        ]
    return keys


def _push_gap(jobs: dict, push: dict) -> str:
    """The named gap for a declared completed push with no joined jobs."""
    commit = push.get("commit")
    declared_run = push.get("run_id")
    declared_attempt = push.get("attempt")
    if declared_run is not None or declared_attempt is not None:
        bound = [
            key
            for key in sorted(jobs)
            if (declared_run is None or str(key[1]) == str(declared_run))
            and (
                declared_attempt is None
                or str(key[2]) == str(declared_attempt)
            )
        ]
        if not bound:
            return (
                f"missing-attempt:{commit}:"
                f"{declared_run}/{declared_attempt}"
            )
        bound_sha = jobs[bound[0]]["run"].get("head_sha")
        if bound_sha != commit:
            return f"wrong-revision:{commit}:bound={bound_sha}"
    return f"missing-push:{commit}"


def _pr_intervals(
    events: list[dict],
    merged_at: str | None,
    window_start: str | None,
    return_at: str | None,
) -> dict:
    """Intervals around one merge, each from its own declared endpoints.

    Real delivery runs from the correlated authoritative implementation
    return to merged_at and stays unknown when either endpoint is
    missing; the verification-start proxy substitutes the earliest
    required verification start and also ends at merged_at, never at
    the verification finish.
    """
    created = _first_event(events, "pr_created")
    recognized = _first_event(events, "factory_recognized")
    return {
        "implementation_return_to_merged_at": _interval(
            return_at, merged_at
        ),
        "verification_start_proxy": _interval(window_start, merged_at),
        "pr_to_merge": _interval(
            created["at"] if created else None, merged_at
        ),
        "factory_recognition_delay": _interval(
            merged_at, recognized["at"] if recognized else None
        ),
    }


def import_cohort(
    cohort: dict,
    runs: dict,
    events: dict,
    verifications: list[dict],
) -> dict:
    """Join one declared cohort's read-only evidence and account for it."""
    if cohort.get("schema") != COHORT_SCHEMA:
        raise Refusal(
            f"cohort manifest schema {cohort.get('schema')!r} "
            f"is not {COHORT_SCHEMA!r}"
        )
    if runs.get("schema") != RUNS_SCHEMA:
        raise Refusal(
            f"runs export schema {runs.get('schema')!r} is not {RUNS_SCHEMA!r}"
        )
    if events.get("schema") != EVENTS_SCHEMA:
        raise Refusal(
            f"events export schema {events.get('schema')!r} "
            f"is not {EVENTS_SCHEMA!r}"
        )
    _require_repository(runs, cohort, "runs")
    _require_repository(events, cohort, "events")

    jobs, run_copies = _collect_jobs(runs)
    packets, verification_copies = _collect_verifications(verifications)
    returns = _collect_returns(events)
    events_by_pr = _events_by_pr(events)
    gaps: list[str] = []

    pagination = cohort.get("pagination") or {}
    expected_runs = pagination.get("expected_runs")
    cutoff = pagination.get("cutoff")
    observed_runs = len({(str(key[1]), str(key[2])) for key in jobs})
    if expected_runs is not None and observed_runs < int(expected_runs):
        gaps.append(
            f"missing-page:runs expected={expected_runs} "
            f"observed={observed_runs}"
        )

    shared_keys: list[tuple] = []
    cohort_prs: set[int] = set()
    for group in cohort.get("merge_groups", []):
        for ref in group.get("verifications", []):
            for key in _resolve_attempt(jobs, cohort["repository"], ref):
                if key not in shared_keys:
                    shared_keys.append(key)
        cohort_prs.update(int(number) for number in group.get("cohort_prs", []))
    shared_minutes = sum(
        _minutes_between(
            jobs[key]["job"]["started_at"],
            jobs[key]["job"]["completed_at"],
        )
        for key in shared_keys
    )
    allocation = round(shared_minutes / len(cohort_prs), 6) if cohort_prs else 0.0
    attributed: set[tuple] = set(shared_keys)

    rollout_rows: list[dict] = []
    qualification_rows: list[dict] = []
    rollout_minutes = 0.0
    qualification_minutes = 0.0
    rollout_unsuccessful = 0.0
    qualification_unsuccessful = 0.0

    for pr in cohort["prs"]:
        number = int(pr["pr"])
        attempt_keys, window_start, window_end = _resolve_pr_evidence(
            pr, cohort["repository"], jobs, packets, gaps
        )
        merged_declared = pr.get("merged")
        pr_events = events_by_pr.get(number, [])
        merged_event = _first_event(pr_events, "merged")
        merged_at = pr.get("merged_at")
        if merged_at is None and merged_event is not None:
            merged_at = merged_event["at"]
        if (
            merged_at is not None
            and merged_event is not None
            and merged_event["at"] != merged_at
        ):
            gaps.append(
                f"contradiction:merged-at:{number}:"
                f"declared={merged_at} event={merged_event['at']}"
            )
        if merged_declared is None:
            gaps.append(f"unknown-merged-state:{number}")
        cost = _cost_of(jobs, attempt_keys)
        attributed.update(attempt_keys)
        share = allocation if number in cohort_prs else 0.0
        return_at = returns.get((number, pr.get("head_sha")))
        intervals = _pr_intervals(
            pr_events, merged_at, window_start, return_at
        )
        row = {
            "pr": number,
            "head_sha": pr.get("head_sha"),
            "merge_sha": pr.get("merge_sha"),
            "merge_group_sha": pr.get("merge_group_sha"),
            "landed_sha": pr.get("landed_sha"),
            "merged": merged_declared,
            "merged_at": merged_at,
            "job_attempts": cost["job_attempts"],
            "attempt_keys": cost["attempt_keys"],
            "jobs": cost["jobs"],
            "runner_minutes": cost["runner_minutes"],
            "wall_minutes": cost["wall_minutes"],
            "unsuccessful_runner_minutes": cost["unsuccessful_runner_minutes"],
            "allocated_shared_minutes": share,
            "intervals": intervals,
            "cost": None,
        }
        if pr.get("qualification", False):
            qualification_rows.append(row)
            qualification_minutes += cost["runner_minutes"] + share
            qualification_unsuccessful += cost["unsuccessful_runner_minutes"]
        else:
            rollout_rows.append(row)
            rollout_minutes += cost["runner_minutes"] + share
            rollout_unsuccessful += cost["unsuccessful_runner_minutes"]

    push_minutes = 0.0
    push_unsuccessful = 0.0
    for push in cohort.get("pushes", []):
        if not push.get("complete", False):
            gaps.append(f"unfinished-push:{push['commit']}")
            continue
        keys = _push_attempt_keys(jobs, push)
        if not keys:
            gaps.append(_push_gap(jobs, push))
            continue
        for key in keys:
            if key in attributed:
                continue
            attributed.add(key)
            minutes = _minutes_between(
                jobs[key]["job"]["started_at"],
                jobs[key]["job"]["completed_at"],
            )
            push_minutes += minutes
            if jobs[key]["job"].get("conclusion", "success") != "success":
                push_unsuccessful += minutes
    rollout_minutes += push_minutes
    rollout_unsuccessful += push_unsuccessful
    if cutoff is not None:
        for key in sorted(attributed):
            completed = jobs[key]["job"]["completed_at"]
            if _parse_utc(completed) > _parse_utc(cutoff):
                gaps.append(
                    f"insufficient-cutoff:{key[1]}/{key[2]}/{key[3]}:"
                    f"completed={completed} cutoff={cutoff}"
                )

    observed_minutes = 0.0
    observed_unsuccessful = 0.0
    for key in sorted(jobs):
        minutes = _minutes_between(
            jobs[key]["job"]["started_at"],
            jobs[key]["job"]["completed_at"],
        )
        observed_minutes += minutes
        if jobs[key]["job"].get("conclusion", "success") != "success":
            observed_unsuccessful += minutes
    observed_wall = round(
        _minutes_union(
            [
                (
                    _parse_utc(jobs[key]["job"]["started_at"]),
                    _parse_utc(jobs[key]["job"]["completed_at"]),
                )
                for key in sorted(jobs)
            ]
        ),
        6,
    )

    sealed = not gaps
    merged_count = sum(1 for row in rollout_rows if row["merged"])
    if sealed:
        if merged_count:
            if rollout_minutes > 0:
                cost_per_merged = {
                    "runner_minutes": round(
                        rollout_minutes / merged_count, 6
                    ),
                    "merged_prs": merged_count,
                }
            else:
                cost_per_merged = {
                    "runner_minutes": None,
                    "undefined_because": "zero baseline cost",
                    "merged_prs": merged_count,
                }
        else:
            cost_per_merged = {
                "runner_minutes": None,
                "undefined_because": "zero merged PRs",
                "merged_prs": 0,
            }
        comparison = {"state": "available", "cost_per_merged_pr": cost_per_merged}
        for row in rollout_rows:
            row["cost"] = {
                "runner_minutes": round(
                    row["runner_minutes"] + row["allocated_shared_minutes"], 6
                )
            }
    else:
        cost_per_merged = None
        comparison = None
    return {
        "schema": REPORT_SCHEMA,
        "cohort": cohort.get("cohort"),
        "repository": cohort["repository"],
        "sealed": sealed,
        "gaps": gaps,
        "pagination": {
            "expected_runs": expected_runs,
            "observed_runs": observed_runs,
            "cutoff": pagination.get("cutoff"),
        },
        "dedupe": {
            "run_transport_copies": run_copies,
            "verification_transport_copies": verification_copies,
        },
        "totals": {
            "unit": "minutes",
            "observed_runner_minutes": round(observed_minutes, 6),
            "wall_minutes": observed_wall,
            "unsuccessful_runner_minutes": round(observed_unsuccessful, 6),
            "rollout_runner_minutes": round(rollout_minutes, 6),
            "shared_runner_minutes": round(shared_minutes, 6),
            "one_time_qualification_runner_minutes": round(
                qualification_minutes, 6
            ),
            "coverage": {
                "declared_runs": expected_runs,
                "observed_runs": observed_runs,
            },
        },
        "prs": rollout_rows,
        "one_time_qualification": {
            "runner_minutes": round(qualification_minutes, 6),
            "unsuccessful_runner_minutes": round(qualification_unsuccessful, 6),
            "prs": qualification_rows,
        },
        "cost_per_merged_pr": cost_per_merged,
        "comparison": comparison,
        "pushes": cohort.get("pushes", []),
    }


def _load_document(path: Path, label: str) -> dict:
    if not path.is_file():
        raise Refusal(f"{label} document {path} does not exist")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise Refusal(f"{label} export {path} is not readable JSON: {error}")


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="delivery.py",
        description=(
            "Reconstruct delivery and cost for one declared cohort from "
            "read-only exported evidence."
        ),
    )
    parser.add_argument("--cohort", required=True)
    parser.add_argument("--runs", required=True)
    parser.add_argument("--events", required=True)
    parser.add_argument("--verifications", nargs="+", required=True)
    parser.add_argument("--out")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        cohort_path = Path(args.cohort)
        runs_path = Path(args.runs)
        events_path = Path(args.events)
        verification_paths = [Path(value) for value in args.verifications]
        out_path = Path(args.out) if args.out else None
        sources = [cohort_path, runs_path, events_path, *verification_paths]
        if out_path is not None and out_path.resolve() in (
            path.resolve() for path in sources
        ):
            raise Refusal(
                f"--out {out_path} collides with an evidence input; "
                "the importer never mutates its stores"
            )
        cohort = _load_document(cohort_path, "cohort manifest")
        runs = _load_document(runs_path, "runs")
        events = _load_document(events_path, "events")
        verifications = [
            _load_document(path, "verification") for path in verification_paths
        ]
        report = import_cohort(cohort, runs, events, verifications)
    except Refusal as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    body = json.dumps(report, sort_keys=True, indent=2) + "\n"
    if out_path is None:
        sys.stdout.write(body)
    else:
        temporary = out_path.with_name(out_path.name + ".tmp")
        temporary.write_text(body, encoding="utf-8")
        temporary.replace(out_path)
        print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
