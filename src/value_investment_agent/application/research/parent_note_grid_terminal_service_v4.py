"""Retry a sealed V3 terminal reply that omitted policy provenance.

The rejected numbers remain observations.  The new provider response must supply
fresh source-bound explanations and pass the unchanged economic validators.
"""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path

from . import parent_note_grid_terminal_service_v3 as v3
from .agent_review.task_execution_v1 import _bytes, _hash, _now
from ..product.common import write_new_bytes


WIRE = "NOTE_GRID_FLAT_TERMINAL_V4"
ERROR = "BEAR_TERMINAL_PARENT_DRAFT_TERM_SOURCE_INVALID"


def implementation():
    return v3.implementation() | {__name__: _hash(Path(__file__).read_bytes())}


class ParentCashService(v3.ParentCashService):
    def _implementation_matches(self, spec):
        if spec.get("terminal_response_wire") == WIRE:
            return (spec.get(v3.frozen.grid.MARKER) == v3.frozen.grid.VERSION
                    and spec["implementation_sha256"] == implementation())
        return super()._implementation_matches(spec)

    def _wire(self, spec, stage, request, *, root=None):
        if spec.get("terminal_response_wire") != WIRE:
            return super()._wire(spec, stage, request, root=root)
        view = dict(spec, terminal_response_wire=v3.WIRE)
        wire = super()._wire(view, stage, request, root=root)
        if not v3.v2._bear_terminal(dict(view, terminal_response_wire=v3.v2.WIRE), stage, request):
            return wire
        payload = json.loads(wire.user)
        payload["rejected_shape_observation"] = spec["rejected_shape_observation"]
        fields = wire.output_schema["properties"]["policy"]["required"]
        example = {field: {"values": ["REPLACE_WITH_SUPPORTED_DECIMAL"],
                           "evidence_anchors": ["REPLACE_WITH_ALLOWED_SOURCE_ID"],
                           "mechanism": "REPLACE_WITH_ECONOMIC_DRIVER_AND_PERIOD",
                           "counter_evidence": "REPLACE_WITH_CONTRARY_SOURCE_EVIDENCE",
                           "reopen_condition": "REPLACE_WITH_OBSERVABLE_REOPEN_TRIGGER"}
                   for field in fields}
        return replace(wire, user=_bytes(payload).decode("utf-8"),
            transport_output_contract=wire.transport_output_contract +
            " JSON object mode does not enforce this schema. Every policy field MUST "
            "be an object with values, evidence_anchors, mechanism, counter_evidence "
            "and reopen_condition; never a bare number or string. This is a SHAPE "
            "example only, not financial values or approved evidence: " +
            json.dumps({"policy": example}, ensure_ascii=False, separators=(",", ":")) +
            " Replace each illustrative value and anchor with independently supported "
            "scenario-specific research. Unsupported economics must remain unresolved.")

    def _parse_stage(self, spec, stage, response, request, source_fingerprint):
        if spec.get("terminal_response_wire") == WIRE:
            spec = dict(spec, terminal_response_wire=v3.WIRE)
        return super()._parse_stage(spec, stage, response, request, source_fingerprint)

    @staticmethod
    def _preflight_terminal(spec, request, parsed):
        if spec.get("terminal_response_wire") == WIRE:
            spec = dict(spec, terminal_response_wire=v3.WIRE)
        return v3.ParentCashService._preflight_terminal(spec, request, parsed)

    def run(self, task_id, *, now=None):
        try:
            return v3.v2.ParentCashService.run(self, task_id, now=now)
        except v3.v2._BaseFinancingBlocked:
            directory = self._directory(task_id)
            with self._lock(directory, "execution"), self._lock(directory):
                spec, state, head = self._load(task_id)
                if state["status"] == "FAILED" and state.get("error_code") == v3.BASE_BLOCKER:
                    return self._view(spec, state, head, _now(now))
                if (spec.get("terminal_response_wire") != WIRE or state["status"] != "RUNNING"
                        or not v3.v2._base_financing_unverified(spec)
                        or set(state["responses"]) != v3.frozen.PREFIX | {"bear.terminal"}
                        or Decimal(state["reserved_cost"]) != 0
                        or any(row["scenario"] != "bear.terminal" or row["status"] != "SETTLED"
                               for row in state["reservations"].values())
                        or len(state["reservations"]) != 1):
                    raise
                at = _now(now)
                self._verify_charges(state)
                state, head = self._save(spec, state, head, at, status="FAILED", error_code=v3.BASE_BLOCKER)
                return self._view(spec, state, head, at)

    def continue_bear_terminal_v4(self, predecessor, binding, *, now=None):
        now = _now(now)
        parent, failed, head = self._load(predecessor)
        mode = "TEST_ONLY_PARENT_CASH_V3" if self.test_provider is not None else "LIVE_PARENT_CASH_V3"
        if (parent.get(v3.frozen.grid.MARKER) != v3.frozen.grid.VERSION
                or parent.get("terminal_response_wire") != v3.WIRE
                or not self._implementation_matches(parent) or not parent.get("seed")
                or parent["mode"] != mode or parent["spec_binding"] != binding
                or failed["status"] != "FAILED" or failed.get("error_code") != ERROR
                or set(failed["responses"]) != v3.frozen.PREFIX
                or Decimal(failed["reserved_cost"]) != 0
                or any(row["status"] != "SETTLED" for row in failed["reservations"].values())):
            raise ValueError("NOTE_GRID_TERMINAL_V4_PREDECESSOR_INELIGIBLE")
        context = self._context(parent, now)
        outputs = self._stage_outputs(parent, failed, now, verified_context=context)
        request = v3.frozen.grid.staged_parent_cash_request_v3(
            root=self.root, spec_binding=binding, scenario="bear", stage="terminal",
            prior_drafts=outputs["bear"], generated_at=datetime.fromisoformat(parent["created_at"]),
            verified_context=context, max_completion_tokens=parent["config"]["max_completion_tokens_cap"])
        original = self._wire(parent, "terminal", request, root=self.root)
        matching = [ref for ref in failed["returned_responses"]
                    if (packet := self._bound(ref)).get("scenario") == "bear.terminal"
                    and packet.get("request_sha256") == _hash(_bytes(original.__dict__))
                    and packet.get("source_fingerprint") == context["input_fingerprint"]
                    and packet.get("action") == "no_order"]
        if len(matching) != 1 or self._load(predecessor)[2] != head:
            raise ValueError("NOTE_GRID_TERMINAL_V4_REJECTED_RESPONSE_REQUIRED")
        packet = self._bound(matching[0])
        raw = json.loads(packet["response"]["text"],
                         object_pairs_hook=v3.frozen.grid.native._identical_prose_duplicate_only)
        policy = raw.get("policy") if isinstance(raw, dict) else None
        required = set(original.output_schema["properties"]["policy"]["required"])
        if (packet["response"].get("tool_calls") or not isinstance(policy, dict)
                or set(policy) != required or not all(isinstance(policy[k], str) for k in required)
                or not isinstance(raw.get("cost_of_equity"), dict)
                or not isinstance(raw.get("financing"), dict)):
            raise ValueError("NOTE_GRID_TERMINAL_V4_SEALED_SHAPE_REQUIRED")
        # The rejected response is immutable and never supplies the new evidence.
        observation = {"response_binding": matching[0], "classification": "REJECTED_MODEL_SHAPE_ONLY"}
        from .parent_cash_task_completion_v1 import preflight_parent_cash_task
        case, paid = preflight_parent_cash_task(self, binding, symbol=context["symbol"])
        if (case != parent["case_package_binding"]
                or paid != parent["implemented_distribution_receipt_binding"]):
            raise ValueError("NOTE_GRID_TERMINAL_REGISTRATION_CHANGED")
        spend = self._chain_spend(parent, failed)
        if spend >= Decimal(str(parent["config"]["max_run_cost"])):
            raise ValueError("PARENT_TASK_BUDGET_EXHAUSTED")
        task_id = "rt-" + _hash(_bytes([WIRE, predecessor, head]))[:32]
        seed = {"task_id": predecessor, "head": head, "responses": dict(failed["responses"])}
        spec = dict(parent, task_id=task_id, seed=seed, ancestor_spend=str(spend),
                    terminal_response_wire=WIRE, replay_from_stage="bear.terminal",
                    rejected_shape_observation=observation, implementation_sha256=implementation())
        state = dict(status="QUEUED", responses=dict(seed["responses"]), reservations={},
                     provider_requests=0, usage=dict(prompt_tokens=0, completion_tokens=0),
                     reserved_cost="0", settled_cost="0", action="no_order",
                     formal_eligibility=False, error_code=None, new_llm_calls=0)
        directory = self._directory(task_id)
        with self._lock(directory):
            if (directory / "input.json").exists():
                old, saved, pin = self._load(task_id)
                if old != spec:
                    raise ValueError("PARENT_REQUEST_KEY_CONFLICT")
                return self._view(old, saved, pin, now)
            self._stage_outputs(spec, state, now, verified_context=context)
            write_new_bytes(directory / "input.json", _bytes(spec))
            state, pin = self._save(spec, state, None, now)
            return self._view(spec, state, pin, now)
