"""Read-only fixed-industry board over one immutable VO1 snapshot.

This module never refreshes providers, changes the representative seed, or stores
preferences. Fixed and rolling projections share the same statistical eligibility contract.
"""
from copy import deepcopy
import json
from pathlib import Path
from time import perf_counter
from .read_model_v1 import ObservationReadModel, INDEX_NAMES
from ...domain.valuation_observation.contracts_v1 import serialize
from ...domain.valuation_observation.industry_board_statistics_v1 import (
    CONTRACT, TTM_MEASURES, fixed_statistics, legal_history_start, fundamental_tags, tag, number, reason_label, financial_context_observation,
)

STATUSES = ("VALID", "PE_NOT_APPLICABLE", "INSUFFICIENT_HISTORY", "DATA_MISSING",
            "DATA_STALE", "REQUEST_FAILED", "METHOD_UNVERIFIED")


def _coverage(objects, target):
    out = dict(target=target,listed=len(objects),with_current_pe=sum(o["current_pe"] is not None for o in objects),
               with_curve=sum(sum(p.get("pe") is not None for p in o["points"])>1 for o in objects))
    out.update(reference_valid=sum(bool((o.get('statistics') or {}).get('reference_valid')) for o in objects),
        retrospective_eligible=sum(bool(o.get('retrospective_observation',{}).get('eligible')) for o in objects),
        historical_signal_eligible=sum(o.get('historical_signal_eligible') is True for o in objects),
        applicability_counts={s:sum(o.get('applicability',{}).get('status')==s for o in objects)
            for s in ('REFERENCE_OK','CAUTION','NOT_APPLICABLE','UNKNOWN')})
    out.update({s.lower():sum(o["data_status"]==s for o in objects) for s in STATUSES})
    return out


class IndustryBoard:
    def __init__(self, read_model):
        self.read_model = read_model
        self.project = Path(read_model.repo.project)

    def _entity(self, snapshot, kind, identity, name, *, industry_id=None, representative=None, years=8):
        obj = dict(entity_type=kind,entity_id=identity,name=name,industry_id=industry_id,
            taxonomy="SW2021" if kind!="index" else None,level="L1" if kind!="index" else None,
            current_pe=None,pe_ttm=None,percentile=None,statistics=None,data_status="DATA_MISSING",
            observation_state="NOT_APPLICABLE",reasons=[],reason=None,tags=[],points=[],method={},sources=[],pit=False,
            latest_point_date=None,comparison_trade_date=snapshot.get("as_of_trade_date"),default_series_id=None,
            available_series=[],snapshot_id=snapshot.get("snapshot_id"),financial_quality_status="NOT_EVALUATED")
        obj.update(applicability=dict(status='UNKNOWN',summary='适用性待核',reason_codes=['SOURCE_OR_SERIES_MISSING'],
            evidence_refs=[],rule_version='pe-applicability-v1'),
            retrospective_observation=dict(eligible=False,state='NOT_APPLICABLE',basis='CURRENT_REVISION_RETROSPECTIVE',
                attention_level='UNKNOWN',reason_codes=['SOURCE_OR_SERIES_MISSING']),historical_signal_eligible=False)
        entity = next((e for e in snapshot.get("entities",[]) if e.get("entity_type")==kind and e.get("entity_id")==identity),None)
        if entity is None:
            obj["reasons"].append("FULL_INDUSTRY_SERIES_MISSING" if kind=="industry" else "ENTITY_NOT_IN_SNAPSHOT")
            if kind=="industry" and snapshot.get("industry_preflight",{}):
                preflight=snapshot["industry_preflight"]
                if preflight.get("status") in {"SOURCE_UNAVAILABLE","FAILED","BLOCKED"}:
                    obj["data_status"]="REQUEST_FAILED"
                obj["source_failure"]=deepcopy(preflight)
        else:
            obj.update(available_series=deepcopy(entity.get("available_series",[])),default_series_id=entity.get("default_series_id"))
            for field in ('membership','expected_member_count','actual_member_count','missing_members','gaps','recovery_action'):
                if field in entity:
                    obj[field] = deepcopy(entity[field])
            if entity.get("source_failure"):
                obj["source_failure"] = deepcopy(entity["source_failure"])
            sid=obj["default_series_id"]
            if not sid:
                obj["reasons"].append(entity.get("reason") or "SERIES_NOT_AVAILABLE")
                if entity.get("status") in {"FAILED","SOURCE_FAILED","UNAVAILABLE"} and entity.get("reason"):
                    obj["data_status"]="REQUEST_FAILED"
            else:
                try:
                    # One verified manifest per board request; individual series
                    # references retain their entity binding and hash checks.
                    projected=self.read_model._series_from_verified_snapshot(snapshot,kind,identity,sid,years)
                    stats=projected["board_statistics"]
                    obj.update(applicability=projected['applicability'],
                        retrospective_observation=projected['retrospective_observation'],
                        historical_signal_eligible=projected['historical_signal_eligible'])
                    method=projected["method"]
                    current=stats.get("current") or {}
                    observation=financial_context_observation(projected.get("financial_context"),entity_id=identity,
                        as_of=snapshot["as_of_trade_date"],financial=industry_id in {"SW2021:L1:480000","SW2021:L1:490000"})
                    obj["financial_summary"]={k:v for k,v in observation.items() if k!="tags"}
                    obj["tags"].extend(observation["tags"])
                    obj.update(statistics={k:v for k,v in stats.items() if k not in {"points","current"}},
                        points=[{k:p.get(k) for k in ("date","pe","market_cap","earnings_ttm","reason","point_evidence_id")} for p in stats["points"]],
                        current_pe=current.get("pe"),pe_ttm=current.get("pe") if method.get("earnings_measure") in TTM_MEASURES else None,
                        latest_point_date=current.get("date"),percentile=stats.get("percentile"),method=method,
                        sources=method.get("source_refs",[]),pit=method.get("pit") is True,
                        observation_state=stats["observation_state"],
                        current_basis={k:current.get(k) for k in ("market_cap","earnings_ttm","close_price","total_shares","earnings_inputs","earnings_report_period","member_count","profitable_count","loss_count","unknown_count")})
                    obj["reasons"].extend(stats["reasons"]+stats["eligibility_reasons"])
                    if current.get("reason"):
                        obj["reasons"].append(current["reason"])
                    if current.get("reason")=="NON_POSITIVE_EARNINGS":
                        obj["data_status"]="PE_NOT_APPLICABLE"
                        obj["tags"].append(tag("NON_POSITIVE_EARNINGS","FUNDAMENTAL","亏损/PE不适用","归母TTM非正。",
                            values={"earnings_ttm":current.get("earnings_ttm")},period=current.get("earnings_report_period"),source_refs=current.get("source_refs",obj["sources"]),updated_at=current.get("date")))
                    elif current.get("pe") is None:
                        obj["data_status"]="DATA_MISSING"
                        obj["reasons"].append(current.get("reason") or "MISSING_CURRENT_PE")
                    elif stats["freshness_status"]!="CURRENT":
                        obj["data_status"]="DATA_STALE"
                    elif method.get("earnings_measure") not in TTM_MEASURES or stats["eligibility_reasons"]:
                        obj["data_status"]="METHOD_UNVERIFIED"
                    elif not stats["reference_valid"]:
                        obj["data_status"]="INSUFFICIENT_HISTORY"
                    else:
                        obj["data_status"]="VALID"
                    if kind=="industry" and (method.get("coverage_basis")!="COMPLETE" or method.get("taxonomy")!="SW2021"):
                        obj["data_status"]="METHOD_UNVERIFIED"
                        obj["observation_state"]="NOT_APPLICABLE"
                        obj["reasons"].append("FULL_INDUSTRY_COVERAGE_UNVERIFIED")
                        obj["covered_sample_pe"]=obj["current_pe"]
                        obj.update(current_pe=None,pe_ttm=None,percentile=None,historical_signal_eligible=False)
                        obj['retrospective_observation'] = dict(eligible=False,state='NOT_APPLICABLE',
                            basis='COVERAGE_UNVERIFIED',attention_level='UNKNOWN',
                            reason_codes=['FULL_INDUSTRY_COVERAGE_UNVERIFIED'])
                except (OSError,ValueError,KeyError,TypeError) as exc:
                    obj.update(data_status="REQUEST_FAILED",observation_state="NOT_APPLICABLE")
                    obj["reasons"].append("SERIES_READ_FAILED: "+str(exc)[:240])
        if entity and (entity.get('source_status') in {'SOURCE_FAILED','FAILED','SOURCE_UNAVAILABLE','UNAVAILABLE'}
                or entity.get('refresh_status')=='SOURCE_FAILED_RETAINED_PREVIOUS'):
            obj['data_status']='REQUEST_FAILED'
            obj['reasons'].append(entity.get('reason') or 'CURRENT_SOURCE_FAILED_HISTORY_ONLY')
            obj['historical_signal_eligible']=False
            obj['retrospective_observation']=dict(eligible=False,state='NOT_APPLICABLE',
                basis='HISTORICAL_REFERENCE_ONLY',attention_level='UNKNOWN',reason_codes=['CURRENT_SOURCE_FAILED_HISTORY_ONLY'])
        if obj.get('statistics'):
            obj['statistics']['retrospective_observation']=deepcopy(obj['retrospective_observation'])
            obj['statistics']['historical_signal_eligible']=obj['historical_signal_eligible']
        retrospective=obj['retrospective_observation']
        state=retrospective.get('state')
        if retrospective.get('eligible') and state in {'BELOW_REFERENCE','ABOVE_REFERENCE'}:
            below=state=='BELOW_REFERENCE'
            obj["tags"].append(tag(state,'VALUATION' if obj['applicability']['status']=='REFERENCE_OK' else 'APPLICABILITY',
                ('回溯低位观察' if below else '回溯高位观察') if obj['applicability']['status']=='REFERENCE_OK' else ('回溯低位·谨慎参照' if below else '回溯高位·谨慎参照'),
                "当前PE低于历史均值减一个样本标准差。" if below else "当前PE高于历史均值加一个样本标准差。",
                values={"current_pe":obj["current_pe"],"lower":obj["statistics"]["lower"],"upper":obj["statistics"]["upper"]},
                period=obj["latest_point_date"],source_refs=obj["sources"],updated_at=obj["latest_point_date"]))
        obj['tags'].append(tag('PE_APPLICABILITY','APPLICABILITY',obj['applicability']['summary'],
            '；'.join(obj['applicability']['reason_codes']) or '来源绑定的盈利历史和研究政策支持描述性比较，非投资资格。',
            values=obj['applicability'].get('diagnostics',{}),source_refs=obj['sources']))
        if obj["data_status"] not in {"VALID","PE_NOT_APPLICABLE"}:
            obj["tags"].append(tag(obj["data_status"],
                "HISTORY" if obj["data_status"]=="METHOD_UNVERIFIED" and retrospective.get('eligible') else "DATA",
                "严格历史资格待核" if obj["data_status"]=="METHOD_UNVERIFIED" and retrospective.get('eligible') else "数据待补齐",
                "；".join(reason_label(str(x)) for x in obj["reasons"]),updated_at=obj["latest_point_date"]))
        if representative:
            obj.update({k:deepcopy(representative.get(k)) for k in ("stock_id","stock_code","research_mode","research_mode_label","research_risks","valuation_guidance","role_label")})
            obj["selection_basis"]=dict(kind="MANUAL_RESEARCH_CONFIGURATION",selection_reason=representative.get("selection_reason"),
                reviewed_on=representative.get("refinement_reviewed_on"),evidence_refs=representative.get("evidence_refs",[]),
                sources=[deepcopy(self.source_catalog[ref]) for ref in representative.get("evidence_refs",[]) if ref in self.source_catalog],
                latest_review_notes=deepcopy(representative.get("latest_review_notes",[])),
                latest_review_note_scope=representative.get("latest_review_note_scope"),dynamic_fact=False)
            obj["tags"].append(tag(representative.get("research_mode","RESEARCH"),"RESEARCH",
                representative.get("research_mode_label","研究观察"),"固定研究用途，不是动态风险或财务合格证明。"))
        obj["reasons"]=list(dict.fromkeys(str(x) for x in obj["reasons"]))
        obj["reason_codes"]=obj["reasons"]
        obj["reasons"]=[reason_label(code) for code in obj["reason_codes"]]
        obj["reason"]=obj["reasons"][0] if obj["reasons"] else None
        obj["attention"]=any(t["category"] in {"VALUATION","FUNDAMENTAL"} for t in obj["tags"])
        return obj

    def board(self, years=8, snapshot_id=None):
        if years not in (3,5,8,10):
            raise ValueError("INVALID_WINDOW")
        started=perf_counter()
        snapshot=self.read_model.repo.snapshot(snapshot_id)
        if snapshot is None and snapshot_id is not None:
            raise FileNotFoundError('SNAPSHOT_NOT_FOUND')
        snapshot=snapshot or {}
        sealed_selection=(snapshot.get('representative_selection') or {}).get('snapshot')
        cfg=sealed_selection or json.loads((self.project/'config/industry-representatives-v2.json').read_text(encoding='utf-8'))
        self.source_catalog={s["source_id"]:s for s in cfg.get("sources",[])}
        industries=cfg["industries"]
        ids=[r["stock_id"] for i in industries for r in i["representatives"]]
        if len(industries)!=31 or len(ids)!=35 or len(set(ids))!=35 or len({i['industry_id'] for i in industries})!=31:
            raise ValueError("INVALID_31_INDUSTRY_35_STOCK_SELECTION")
        if any(i.get("taxonomy")!="SW2021" or i.get("level")!="L1" for i in industries):
            raise ValueError("INVALID_FIXED_TAXONOMY")
        tiles=[]
        stocks=[]
        for i in sorted(industries,key=lambda i:i["display_order"]):
            tile={k:deepcopy(i[k]) for k in ("industry_id","industry_code","industry_index_code","industry_name","taxonomy","level","display_order")}
            whole=self._entity(snapshot,"industry",i["industry_id"],i["industry_name"],industry_id=i["industry_id"],years=years)
            reps=[self._entity(snapshot,"stock",r["stock_id"],r["name"],industry_id=i["industry_id"],representative=r,years=years) for r in i["representatives"]]
            stocks.extend(reps)
            counts=dict(fundamental=sum(any(t["category"]=="FUNDAMENTAL" for t in r["tags"]) for r in reps),
                        low=sum(r["retrospective_observation"]["state"]=="BELOW_REFERENCE" for r in reps),high=sum(r["retrospective_observation"]["state"]=="ABOVE_REFERENCE" for r in reps))
            tile.update(industry=whole,representatives=reps,representative_count=len(reps),representative_attention=counts,
                        tags=[tag("REPRESENTATIVES_NEED_REVIEW","FUNDAMENTAL",f"代表股待核{counts['fundamental']}只","仅指代表股，不是行业整体结论。")]
                            if counts["fundamental"] else [],attention=whole["attention"] or any(r["attention"] for r in reps))
            tiles.append(tile)
        cfg_indices=snapshot.get("config",{}).get("index_ids")
        if cfg_indices is None:
            old_cfg=self.project/'config/valuation-observation-v1.json'
            cfg_indices=json.loads(old_cfg.read_text(encoding='utf-8')).get('index_ids',[]) if old_cfg.is_file() else []
        indices=[self._entity(snapshot,"index",i,INDEX_NAMES.get(i,i),years=years) for i in cfg_indices]
        coverage=dict(stocks=_coverage(stocks,35),industries=_coverage([t["industry"] for t in tiles],31),indices=_coverage(indices,len(indices)))
        return serialize(dict(schema_version="vo1.industry_board.v1",statistics_contract_version=CONTRACT,
            snapshot_id=snapshot.get("snapshot_id"),as_of_trade_date=snapshot.get("as_of_trade_date"),
            selection_id=cfg["selection_id"],selection_binding='SNAPSHOT' if sealed_selection else 'CURRENT_CONFIG_UNVERIFIED_FOR_OLD_SNAPSHOT',years=years,coverage=coverage,tiles=tiles,indices=indices,
            user_overrides=deepcopy(snapshot.get("user_overrides",[])),user_override_count=len(snapshot.get("user_overrides",[])),
            readiness="COMPLETE" if all(o["data_status"] in {"VALID","PE_NOT_APPLICABLE"} for o in stocks+[t["industry"] for t in tiles]+indices) else "PARTIAL",
            calculation_ms=round((perf_counter()-started)*1000,3),action="no_order",formal_eligibility=False))


def board(project, years=8, snapshot_id=None):
    """Public route entrypoint. Reads a verified published snapshot, never refreshes it."""
    return IndustryBoard(ObservationReadModel(project)).board(years=years, snapshot_id=snapshot_id)
