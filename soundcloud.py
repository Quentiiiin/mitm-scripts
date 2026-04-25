"""
mitmproxy script to disable SoundCloud ads by rewriting the configuration response.

Usage:
    mitmproxy -s soundcloud_noads.py
    # or
    mitmdump -s soundcloud_noads.py
"""

import json
from mitmproxy import http

# Adjust this to match the exact endpoint you want to intercept.
TARGET_URL_SUBSTRING = "/configuration/ios"  # e.g. "api-v2.soundcloud.com/configuration"


def response(flow: http.HTTPFlow) -> None:
    if TARGET_URL_SUBSTRING not in flow.request.pretty_url:
        return

    try:
        data = json.loads(flow.response.get_text())
    except (ValueError, TypeError):
        return

    # 1. Disable the ads-related feature flags, enable ad-free perks
    ad_disable_features = {
        "ads_krux": False,
        "no_audio_ads": True,
        "offline_sync": True,
        "hq_audio": True,
    }
    for feat in data.get("features", []):
        name = feat.get("name")
        if name in ad_disable_features:
            feat["enabled"] = ad_disable_features[name]

    # 2. Upgrade plan to a paid tier so client treats user as ad-free
    if "plan" in data:
        data["plan"]["id"] = "high_tier"
        data["plan"]["plan_id"] = "high_tier"
        data["plan"]["plan_name"] = "SoundCloud Go+"
        data["plan"]["plan_upsells"] = []
        data["plan"]["upsells"] = []

    # 3. Mark geo as non-monetizable
    data["is_monetizable_ad_geo"] = False

    # 4. Remove upsell targets
    if "upsells" in data:
        for key in list(data["upsells"].keys()):
            data["upsells"][key] = {}

    # 5. Disable every ad placement in ads_configuration
    ads_cfg = data.get("ads_configuration", {}).get("display", {})
    if "ad_placements" in ads_cfg:
        for placement in ads_cfg["ad_placements"]:
            ads_cfg["ad_placements"][placement] = None

    # 6. Disable every placement in ads_config
    placements = data.get("ads_config", {}).get("placements", {})
    for placement, cfg in placements.items():
        if isinstance(cfg, dict):
            cfg["enabled"] = False

    # 7. Strip targeting segments and ad request context
    if "segments" in data:
        data["segments"] = []
    if "ads_config" in data:
        data["ads_config"].setdefault("ads_request_context", {})["segments"] = []
        data["ads_config"]["sponsored_playlists"] = {
            "playlist_urns": [],
            "system_playlist_types": [],
        }
        # Neutralize targeting fields
        for key in ("gam", "aditude"):
            tgt = data["ads_config"].get("targeting", {}).get(key)
            if isinstance(tgt, dict):
                tgt["segments"] = ""

    # 8. Same for the legacy ads_configuration targeting
    legacy_targeting = (
        data.get("ads_configuration", {})
            .get("display", {})
            .get("targeting", {})
            .get("fields")
    )
    if isinstance(legacy_targeting, dict):
        legacy_targeting["segments"] = ""

    flow.response.set_text(json.dumps(data))
    flow.response.headers["content-type"] = "application/json"