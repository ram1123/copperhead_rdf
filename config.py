"""Configuration resolution and explicit coverage gates."""
from pathlib import Path
from .partitions import fingerprint


def resolve_stage1(year, nano_version, switches, dataset_yaml):
    from omegaconf import OmegaConf
    from src.lib.get_parameters import getParametersForYr
    from modules.get_sample_info import get_golden_json
    root = Path(__file__).resolve().parents[1]
    config = getParametersForYr(str(root / "configs/parameters") + "/", str(year), str(Path(switches).resolve()))
    config = OmegaConf.to_container(OmegaConf.create(config), resolve=True)
    config["NanoAODv"] = int(nano_version)
    config["lumimask"] = get_golden_json(str(Path(dataset_yaml).resolve()), str(year))
    # Preserve the existing resolver without silently inventing correction defaults.
    return config


def require_stage1_coverage(config):
    raise NotImplementedError(
        "NanoAOD-to-stage1 RDF physics parity is not implemented. "
        "Do not use this backend for production stage1. Available mode: "
        "skim-hist on already corrected scalar ROOT skims. "
        f"Requested configuration hash: {fingerprint(config)}")


def resolve_column(fields, base, variation="nominal"):
    base = base.removesuffix("_nominal")
    for name in (f"{base}_{variation}", f"{base}_nominal", base):
        if name in fields:
            return name
    raise KeyError(f"Missing required column {base}, variation {variation}")


def selection_columns(fields, selection, variation):
    # These optional recipes need their own graph dependencies before enabling them.
    if "vbf_tag_override" in fields:
        raise NotImplementedError("Precomputed VBF override selection is not implemented")
    if selection.get("eta_region", "all") in fields:
        raise NotImplementedError("Precomputed jet-region mask overrides are not implemented")
    names = ["dimuon_mass", "njets", "nBtagLoose", "nBtagMedium", "jj_mass",
             "jj_dEta", "jet1_pt", "jet1_eta", "jet2_eta", "nfatJets_drmuon", "MET_pt"]
    required = {0}
    if selection["category"] != "nocat":
        required.update({1, 2, 3})
        if selection.get("vh_veto"):
            required.update({9, 10})
    if selection["category"] in {"vbf", "ggh"}:
        required.update({4, 5, 6})
    if selection.get("eta_region", "all") != "all":
        required.update({1, 7})
        if not selection["eta_region"].startswith("single_"):
            required.add(8)
    return [resolve_column(fields, name, variation) if i in required else ""
            for i, name in enumerate(names)]


def validate_variation(fields, variation):
    if variation == "nominal":
        return
    if variation.startswith("wgt_"):
        if variation not in fields:
            raise KeyError(f"Missing weight variation: {variation}")
    elif not (variation.endswith("_up") or variation.endswith("_down")) or not any(
            name.endswith("_" + variation) for name in fields):
        raise KeyError(f"No shifted input columns exist for variation: {variation}")
