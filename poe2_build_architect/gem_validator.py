"""
PoE 2 Build Architect — PoB2 1.0 Gem & Support Compatibility Validator.

Reads official Path of Building Community (PoE2) `Data/Gems.lua` and
`Data/Skills/*.lua` when available locally and validates every skill link group
in `builds_catalog.py` against PoE 2 1.0's exact engine rules:
  1. Active skill exists in PoE 2 1.0 (`Gems.lua` or granted player skill).
  2. Every support gem exists in PoE 2 1.0 with exact 1.0 tier naming
     (e.g. `Magnified Area II`, `Rapid Attacks II`, `Elemental Armament II`).
  3. No non-Meta active skills accidentally stuffed into `supports[]`.
  4. True Meta Gems (`Blasphemy`, `Cast on *`, `Ancestral Warrior Totem`,
     `Hand of Chayula`, `Ferocious Roar`) allow compatible socketed Active Skills
     and validate remaining supports against either the Meta Gem or the
     socketed Active Skill(s).
  5. Exact PoB2 postfix RPN evaluation of `requireSkillTypes` and
     `excludeSkillTypes`, including `additionalGrantedEffectId*` sub-skills
     (e.g. `Dark Effigy` projectile, `Artillery Ballista` bolt, minions).
  6. Zero duplicate `gemFamily` supports within the same link group.
"""

from __future__ import annotations

import glob
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Set, Tuple


def find_pob2_data_dir() -> Optional[Path]:
    """Locate local Path of Building Community (PoE2) `Data/` directory if installed."""
    candidates: List[Path] = []
    for env_key in ("APPDATA", "LOCALAPPDATA"):
        base = os.environ.get(env_key)
        if base:
            candidates.append(Path(base) / "Path of Building Community (PoE2)" / "Data")
    candidates.append(Path.home() / "AppData" / "Roaming" / "Path of Building Community (PoE2)" / "Data")
    for path in candidates:
        if (path / "Gems.lua").is_file() and (path / "Skills").is_dir():
            return path
    return None


def _eval_require_rpn(req_tokens: List[str], skill_types: Set[str]) -> bool:
    """Evaluate PoE/PoB2 postfix RPN `requireSkillTypes` expression."""
    if not req_tokens:
        return True
    stack: List[bool] = []
    for tok in req_tokens:
        if tok == "AND":
            b = stack.pop() if stack else True
            a = stack.pop() if stack else True
            stack.append(a and b)
        elif tok == "OR":
            b = stack.pop() if stack else False
            a = stack.pop() if stack else False
            stack.append(a or b)
        elif tok == "NOT":
            a = stack.pop() if stack else False
            stack.append(not a)
        else:
            stack.append(tok in skill_types)
    return any(stack)


class PoB2GemValidator:
    """In-memory PoE 2 1.0 skill/support compatibility engine backed by PoB2 Lua data."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else find_pob2_data_dir()
        self.active_gems: Dict[str, Dict[str, Any]] = {}
        self.support_gems: Dict[str, Dict[str, Any]] = {}
        self.effects_by_id: Dict[str, Dict[str, Any]] = {}
        self._loaded = False
        if self.data_dir and (self.data_dir / "Gems.lua").is_file():
            self._load()

    @property
    def available(self) -> bool:
        return self._loaded

    def _load(self) -> None:
        assert self.data_dir is not None
        # 1. Load Skills/*.lua first
        for p in sorted(glob.glob(str(self.data_dir / "Skills" / "*.lua"))):
            text = Path(p).read_text(encoding="utf-8", errors="ignore")
            blocks = re.split(r'\nskills\["([^"]+)"\]\s*=\s*\{', text)
            for i in range(1, len(blocks), 2):
                sid = blocks[i]
                body = blocks[i + 1]
                m_name = re.search(r'\bname\s*=\s*"([^"]+)"', body)
                is_sup = bool(re.search(r'\bsupport\s*=\s*true', body))
                st_m = re.search(r'skillTypes\s*=\s*\{([^}]*)\}', body)
                st = set(re.findall(r'SkillType\.([A-Za-z0-9_]+)', st_m.group(1))) if st_m else set()
                mst_m = re.search(r'minionSkillTypes\s*=\s*\{([^}]*)\}', body)
                mst = set(re.findall(r'SkillType\.([A-Za-z0-9_]+)', mst_m.group(1))) if mst_m else set()
                req_m = re.search(r'requireSkillTypes\s*=\s*\{([^}]*)\}', body)
                req = re.findall(r'SkillType\.([A-Za-z0-9_]+)', req_m.group(1)) if req_m else []
                exc_m = re.search(r'excludeSkillTypes\s*=\s*\{([^}]*)\}', body)
                exc = re.findall(r'SkillType\.([A-Za-z0-9_]+)', exc_m.group(1)) if exc_m else []
                add_m = re.search(r'addSkillTypes\s*=\s*\{([^}]*)\}', body)
                add_st = set(re.findall(r'SkillType\.([A-Za-z0-9_]+)', add_m.group(1))) if add_m else set()
                fam_m = re.search(r'gemFamily\s*=\s*\{([^}]*)\}', body)
                fam = re.findall(r'"([^"]+)"', fam_m.group(1)) if fam_m else []
                self.effects_by_id[sid] = {
                    "id": sid,
                    "name": m_name.group(1) if m_name else sid,
                    "is_support": is_sup,
                    "skillTypes": st,
                    "minionSkillTypes": mst,
                    "req": req,
                    "exc": exc,
                    "add_st": add_st,
                    "fam": fam,
                    "ignoreMinionTypes": bool(re.search(r'\bignoreMinionTypes\s*=\s*true', body)),
                    "cannotBeSupported": bool(re.search(r'\bcannotBeSupported\s*=\s*true', body)),
                }

        # 2. Load Gems.lua (prefer standard non-Unique player gem entries!)
        gems_text = (self.data_dir / "Gems.lua").read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r'\t\["([^"]+)"\]\s*=\s*\{(.*?)\n\t\},', gems_text, re.S):
            gid = m.group(1)
            body = m.group(2)
            mn = re.search(r'\bname\s*=\s*"([^"]+)"', body)
            mge = re.search(r'\bgrantedEffectId\s*=\s*"([^"]+)"', body)
            if not mn or not mge:
                continue
            name = mn.group(1)
            ge = mge.group(1)
            adds = re.findall(r'additionalGrantedEffectId\d*\s*=\s*"([^"]+)"', body)
            mt = re.search(r'\bTier\s*=\s*(\d+)', body)
            mfam = re.search(r'\bgemFamily\s*=\s*"([^"]+)"', body)
            eff = self.effects_by_id.get(ge)
            is_sup = bool(eff and eff["is_support"]) or ("Support" in gid)
            is_unique_variant = ("Unique" in gid) or ("Unique" in ge) or ("Triggered" in gid)
            rec = {
                "gem_id": gid,
                "name": name,
                "grantedEffectId": ge,
                "additional": adds,
                "is_unique_variant": is_unique_variant,
                "tier": int(mt.group(1)) if mt else 0,
                "is_lineage": bool(re.search(r'\blineage\s*=\s*true', body)),
                "gem_family": mfam.group(1) if mfam else "",
            }
            target_dict = self.support_gems if is_sup else self.active_gems
            existing = target_dict.get(name)
            if existing is None or (existing["is_unique_variant"] and not is_unique_variant):
                target_dict[name] = rec

        self._loaded = bool(self.active_gems and self.support_gems)

    def _get_active_effects(self, skill_name: str) -> List[Dict[str, Any]]:
        """Return primary + additionalGrantedEffectId effects for an active skill."""
        rec = self.active_gems.get(skill_name)
        effects: List[Dict[str, Any]] = []
        if rec:
            for eid in [rec["grantedEffectId"], *rec["additional"]]:
                e = self.effects_by_id.get(eid)
                if e and not e["is_support"]:
                    effects.append(e)
            if effects:
                return effects
        # Fallback for granted/ascendancy skills not in Gems.lua
        matches = [
            e for e in self.effects_by_id.values()
            if not e["is_support"] and e["name"] == skill_name and "Player" in e["id"]
        ]
        if not matches:
            matches = [e for e in self.effects_by_id.values() if not e["is_support"] and e["name"] == skill_name]
        return matches[:1]

    def _get_support_effect(self, sup_name: str) -> Optional[Dict[str, Any]]:
        rec = self.support_gems.get(sup_name)
        if rec:
            e = self.effects_by_id.get(rec["grantedEffectId"])
            if e and e["is_support"]:
                return e
        # Lineage supports or special supports defined in Skills/*.lua
        for e in self.effects_by_id.values():
            if e["is_support"] and e["name"] == sup_name:
                return e
        return None

    def _is_meta_skill(self, skill_name: str) -> bool:
        rec = self.active_gems.get(skill_name)
        if rec:
            # Check if any primary effect has Meta or any additional effect is a Support wrapper
            for eid in [rec["grantedEffectId"], *rec["additional"]]:
                e = self.effects_by_id.get(eid)
                if not e:
                    continue
                if "Meta" in e["skillTypes"] or e["is_support"]:
                    return True
        return False

    def get_gem_tier(self, gem_name: str) -> int:
        rec = self.support_gems.get(gem_name) or self.active_gems.get(gem_name)
        return int(rec.get("tier") or 0) if rec else 0

    def is_lineage_support(self, gem_name: str) -> bool:
        rec = self.support_gems.get(gem_name)
        return bool(rec and rec.get("is_lineage"))

    def get_gem_family(self, gem_name: str) -> str:
        rec = self.support_gems.get(gem_name)
        return str(rec.get("gem_family") or "") if rec else ""

    def _support_compatible_with_effect(
        self,
        se: Dict[str, Any],
        supe: Dict[str, Any],
        extra_types: Optional[Set[str]] = None,
    ) -> Tuple[bool, str]:
        if se.get("cannotBeSupported"):
            return False, "CANNOT_BE_SUPPORTED"
        extra = extra_types or set()
        # Mirror PoB2 `calcLib.canGrantedEffectSupportActiveSkill` exact semantics:
        # 1. Exclusions apply to primary skillTypes (never bypassed by minionSkillTypes)
        # 2. If `ignoreMinionTypes` is False, `minionSkillTypes` can satisfy `requireSkillTypes`
        primary_st = se["skillTypes"] | extra
        if supe["exc"] and _eval_require_rpn(supe["exc"], primary_st):
            return False, f"EXCLUDED({supe['exc']})"
        if not supe["req"]:
            return True, "OK"
        if _eval_require_rpn(supe["req"], primary_st):
            return True, "OK"
        if (not supe.get("ignoreMinionTypes")) and se.get("minionSkillTypes"):
            combined_st = primary_st | se["minionSkillTypes"]
            if _eval_require_rpn(supe["req"], combined_st):
                return True, "OK"
        return False, f"MISSING_REQ({supe['req']})"

    def validate_link_group(self, active_gem: str, supports: List[str]) -> List[Tuple[str, str]]:
        """
        Validate one link group (`active_gem` + `supports`).
        Returns list of `(gem_name, error_reason)` tuples (empty list = 100% valid).
        """
        if not self._loaded:
            return []
        errors: List[Tuple[str, str]] = []
        primary_effects = self._get_active_effects(active_gem)
        if not primary_effects:
            return [(active_gem, f"ACTIVE_SKILL_NOT_FOUND({active_gem})")]

        is_meta = self._is_meta_skill(active_gem)
        # Collect candidate active effects (including socketed active skills if Meta gem!)
        candidate_effects: List[Dict[str, Any]] = list(primary_effects)
        support_entries: List[str] = []

        for item in supports:
            supe = self._get_support_effect(item)
            if supe is not None:
                support_entries.append(item)
                continue
            # Not a support gem — is it an active skill?
            sub_effs = self._get_active_effects(item)
            if sub_effs:
                if is_meta:
                    # Validate that Meta gem's internal support wrapper (if present) accepts this active skill
                    rec = self.active_gems.get(active_gem)
                    meta_wrappers = [
                        self.effects_by_id[eid]
                        for eid in (rec["additional"] if rec else [])
                        if eid in self.effects_by_id and self.effects_by_id[eid]["is_support"]
                    ]
                    if meta_wrappers:
                        ok_meta = any(
                            self._support_compatible_with_effect(sub_e, mw)[0]
                            for sub_e in sub_effs
                            for mw in meta_wrappers
                        )
                        if not ok_meta:
                            errors.append((item, f"META_SKILL_REJECTS_ACTIVE({active_gem} <- {item})"))
                            continue
                    candidate_effects.extend(sub_effs)
                else:
                    errors.append((item, f"ACTIVE_SKILL_IN_SUPPORTS({item} is an active skill, not a support of {active_gem})"))
            else:
                errors.append((item, f"SUPPORT_NOT_FOUND({item})"))

        # Pre-collect `addSkillTypes` contributed by each compatible support
        # (so sibling supports see added types like `ComboStacking` from `Culmination II`,
        # without a support excluding itself via its own `addSkillTypes`).
        sup_added_map: Dict[int, Set[str]] = {}
        for idx, sup in enumerate(support_entries):
            supe = self._get_support_effect(sup)
            if supe and supe.get("add_st"):
                if any(self._support_compatible_with_effect(eff, supe)[0] for eff in candidate_effects):
                    sup_added_map[idx] = set(supe["add_st"])

        # Validate each real support gem against candidate_effects + check gemFamily duplicates
        seen_family: Dict[str, str] = {}
        for idx, sup in enumerate(support_entries):
            supe = self._get_support_effect(sup)
            assert supe is not None
            other_added: Set[str] = set()
            for oidx, ost in sup_added_map.items():
                if oidx != idx:
                    other_added |= ost
            reasons: List[str] = []
            compatible = False
            for eff in candidate_effects:
                ok, reason = self._support_compatible_with_effect(eff, supe, extra_types=other_added)
                if ok:
                    compatible = True
                    break
                reasons.append(f"{eff['name']}:{reason}")
            if not compatible:
                errors.append((sup, f"INCOMPATIBLE({'; '.join(reasons)})"))
            fams = list(supe["fam"])
            gfam = self.get_gem_family(sup)
            if gfam and gfam.replace(" ", "").lower() not in {f.replace(" ", "").lower() for f in fams}:
                fams.append(gfam)
            for fam in fams:
                fkey = fam.replace(" ", "").lower()
                if fkey in seen_family:
                    errors.append((sup, f"DUPLICATE_FAMILY({fam} with {seen_family[fkey]})"))
                else:
                    seen_family[fkey] = sup

        return errors

    def audit_builds(self, builds: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """Validate all `skill_gems` and PoE 2 1.0 semantic mechanics across a list of build dicts."""
        issues: List[Dict[str, str]] = []
        if not self._loaded:
            return issues
        for b in builds:
            bid = str(b.get("id", ""))
            # Detect whether this build actually uses Reviving Minions
            build_text = " ".join([
                str(b.get("title", "")),
                str(b.get("summary_pt", "")),
                " ".join(str(t) for t in (b.get("playstyle_tags") or [])),
                " ".join(str(g.get("active_gem", "")) for g in (b.get("skill_gems") or [])),
            ]).lower()
            is_minion_build = any(k in build_text for k in ("minion", "skeletal", "arsonist", "cleric", "summoner", "unearth", "companion"))

            seen_lineage: Dict[str, str] = {}
            for grp in b.get("skill_gems", []):
                active = str(grp.get("active_gem", ""))
                sups = [str(s) for s in grp.get("supports", [])]
                notes = str(grp.get("notes_pt", "")).lower()
                for s in sups:
                    if self.is_lineage_support(s):
                        if s in seen_lineage and seen_lineage[s] != active:
                            issues.append({
                                "build_id": bid,
                                "group": str(grp.get("group", "")),
                                "active_gem": active,
                                "gem": s,
                                "reason": f"DUPLICATE_LINEAGE_SUPPORT({s} is Limited to 1 per character; already socketed in {seen_lineage[s]})",
                            })
                        else:
                            seen_lineage[s] = active
                # PoE 2 1.0 Semantic Guard: Grim Feast is Minion-only (no longer ES overflow!)
                if active == "Grim Feast":
                    if not is_minion_build:
                        issues.append({
                            "build_id": bid,
                            "group": str(grp.get("group", "")),
                            "active_gem": active,
                            "gem": active,
                            "reason": "SEMANTIC_1_0_REWORK(Grim Feast is Minion-only in PoE 2 1.0; use Convalescence or Ghost Dance for ES builds)",
                        })
                    if "dobra" in notes and "energy shield" in notes:
                        issues.append({
                            "build_id": bid,
                            "group": str(grp.get("group", "")),
                            "active_gem": active,
                            "gem": active,
                            "reason": "SEMANTIC_1_0_STALE_NOTE(Grim Feast no longer doubles Energy Shield in PoE 2 1.0)",
                        })
                for gem_name, reason in self.validate_link_group(active, sups):
                    issues.append({
                        "build_id": bid,
                        "group": str(grp.get("group", "")),
                        "active_gem": active,
                        "gem": gem_name,
                        "reason": reason,
                    })
        return issues

    def suggest_compatible_supports(self, active_gem: str, keyword: str = "") -> List[str]:
        """Helper to list PoE 2 1.0 supports compatible with `active_gem`."""
        effs = self._get_active_effects(active_gem)
        if not effs:
            return []
        out: List[str] = []
        kw = keyword.lower().strip()
        for sname in sorted(self.support_gems.keys()):
            if kw and kw not in sname.lower():
                continue
            supe = self._get_support_effect(sname)
            if not supe:
                continue
            if any(self._support_compatible_with_effect(e, supe)[0] for e in effs):
                out.append(sname)
        return out
