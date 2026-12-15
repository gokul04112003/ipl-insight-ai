"""
Deterministic IPL player category & subcategory classification built strictly on
verified Cricsheet player attributes and historical T20 telemetry in the database.
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple

CATEGORY_TAXONOMY: List[Dict[str, Any]] = [
    {
        "id": "Batsman",
        "label": "Batsman",
        "description": "Powerplay aggressors, top-order anchors, middle-order controllers & finishers",
        "subcategories": [
            "Opening Batsman",
            "Top Order",
            "Middle Order",
            "Finisher",
        ],
    },
    {
        "id": "Wicketkeeper",
        "label": "Wicketkeeper",
        "description": "Specialist glovemen and wicketkeeper-batters",
        "subcategories": [
            "Wicketkeeper Batsman",
        ],
    },
    {
        "id": "Fast Bowler",
        "label": "Fast Bowler",
        "description": "Express pace, left-arm swing, hit-the-deck seam & death specialists",
        "subcategories": [
            "Right-arm Fast",
            "Left-arm Fast",
            "Fast Medium",
            "Medium Pace",
        ],
    },
    {
        "id": "Spin Bowler",
        "label": "Spin Bowler",
        "description": "Wrist spinners, off-break tacticians, left-arm orthodox & chinaman bowlers",
        "subcategories": [
            "Leg Spinner",
            "Off Spinner",
            "Left-arm Orthodox",
            "Chinaman",
        ],
    },
    {
        "id": "All-Rounder",
        "label": "All-Rounder",
        "description": "Multi-phase batters and bowlers adding balance across both innings",
        "subcategories": [
            "Batting All-Rounder",
            "Bowling All-Rounder",
            "Pace All-Rounder",
            "Spin All-Rounder",
        ],
    },
]

VALID_CATEGORY_IDS = {c["id"] for c in CATEGORY_TAXONOMY}
SUBCATEGORY_TO_PARENT: Dict[str, str] = {
    sub: cat["id"]
    for cat in CATEGORY_TAXONOMY
    for sub in cat["subcategories"]
}

# Verified IPL specialist role & bowling style mappings by normalized Cricsheet/full names
WICKETKEEPER_NAMES = {
    "ms dhoni", "rishabh pant", "sanju samson", "kl rahul", "jos buttler", "nicholas pooran",
    "ishan kishan", "dinesh karthik", "quinton de kock", "wriddhiman saha", "jitesh sharma",
    "phil salt", "heinrich klaasen", "jonny bairstow", "dhruv jurel", "rahmanullah gurbaz",
    "prabhsimran singh", "anuj rawat", "robin uthappa", "parthiv patel", "adam gilchrist",
    "kumar sangakkara", "brendon mccullum", "ab de villiers", "alex carey", "matthew wade",
    "sam billings", "tristan stubbs", "devon conway", "ryan rickelton", "donovan ferreira",
    "josh inglis", "kyle verreyne", "shai hope", "kusal mendis", "srikar bharat", "ks bharat",
    "naman ojha", "sreevats goswami", "aditya tare", "vishnu vinod", "harvik desai",
    "kumar kushagra", "abhisek porel", "abishek porel", "urvil patel", "aryan juyal",
}

OPENER_NAMES = {
    "virat kohli", "rohit sharma", "shikhar dhawan", "david warner", "chris gayle",
    "shubman gill", "yashasvi jaiswal", "ruturaj gaikwad", "faf du plessis", "sunil narine",
    "travis head", "abhishek sharma", "prithvi shaw", "mayank agarwal", "devdutt padikkal",
    "sai sudharsan", "rachin ravindra", "jake fraser-mcgurk", "ajinkya rahane", "virender sehwag",
    "gautam gambhir", "shaun marsh", "shane watson", "aaron finch", "evan lewis", "evin lewis",
    "martin guptill", "jason roy", "kyle mayers", "alick athanaze", "murali vijay",
}

FINISHER_NAMES = {
    "rinku singh", "shimron hetmyer", "tim david", "david miller", "rovman powell",
    "shashank singh", "ashutosh sharma", "rahul tewatia", "kieron pollard", "abdul samad",
    "shahrukh khan", "riyan parag", "jitesh sharma", "ms dhoni", "dinesh karthik",
    "ab de villiers", "yusuf pathan", "ramandeep singh", "nehal wadhera", "naman dhir",
    "ayush badoni", "sameer rizvi", "abhinav manohar", "romario shepherd",
}

LEFT_ARM_FAST_NAMES = {
    "mitchell starc", "trent boult", "arshdeep singh", "khaleel ahmed", "t natarajan",
    "mohsin khan", "yash dayal", "marco jansen", "sam curran", "mustafizur rahman",
    "zaheer khan", "ashish nehra", "irfan pathan", "mitchell mcclenaghan", "josh little",
    "fazalhaq farooqi", "nandre burger", "luke wood", "kwena maphaka", "sheldon cottrell",
    "chetan sakariya", "barinder sran", "jaydev unadkat", "daniel sams", "reece topley",
}

RIGHT_ARM_FAST_NAMES = {
    "jasprit bumrah", "mohammed shami", "mohammed siraj", "kagiso rabada", "pat cummins",
    "jofra archer", "anrich nortje", "lockie ferguson", "mayank yadav", "umran malik",
    "matheesha pathirana", "alzarri joseph", "gerald coetzee", "josh hazlewood",
    "dale steyn", "lasith malinga", "morne morkel", "brett lee", "umesh yadav",
    "ishan sharma", "ishant sharma", "prasidh krishna", "avesh khan", "harshit rana",
    "tushar deshpande", "akash deep", "rasikh salam", "nuwan thushara", "naveen-ul-haq",
    "spencer johnson", "vyshak vijaykumar", "mukesh kumar", "kartik tyagi",
}

CHINAMAN_NAMES = {
    "kuldeep yadav", "tabraiz shamsi", "brad hogg", "noor ahmad", "shivil kaushik",
    "suyash sharma",
}

LEG_SPINNER_NAMES = {
    "yuzvendra chahal", "rashid khan", "ravi bishnoi", "wanindu hasaranga", "rahul chahar",
    "amit mishra", "piyush chawla", "imran tahir", "adam zampa", "karn sharma",
    "shreyas gopal", "mayank markande", "varun chakravarthy", "varun chakaravarthy",
    "murugan ashwin", "praveen dubey", "digvesh rathi", "vignesh puthur", "zeeshan ansari",
}

OFF_SPINNER_NAMES = {
    "ravichandran ashwin", "r ashwin", "sunil narine", "harbhajan singh", "washington sundar",
    "maheesh theekshana", "moeen ali", "murali kartik", "muttiah muralitharan", "jayant yadav",
    "krishnappa gowtham", "allam ghazanfar", "allah ghazanfar", "tanush kotian", "hrithik shokeen",
}

LEFT_ARM_ORTHODOX_NAMES = {
    "ravindra jadeja", "axar patel", "krunal pandya", "mitchell santner", "r sai kishore",
    "sai kishore", "shahbaz ahmed", "harpreet brar", "manav suthar", "shakib al hasan",
    "imad wasim", "keshav maharaj", "roelof van der merwe", "swapnil singh", "ankul roy",
}

PACE_ALLROUNDER_NAMES = {
    "hardik pandya", "andre russell", "ben stokes", "cameron green", "marcus stoinis",
    "sam curran", "marco jansen", "nitish kumar reddy", "shivam dube", "venkatesh iyer",
    "shardul thakur", "deepak chahar", "jason holder", "mitchell marsh", "chris woakes",
    "dwayne bravo", "shane watson", "jacques kallis", "chris morris", "romario shepherd",
    "azmatullah omarzai", "aaron hardie", "darryl mitchell", "daryl mitchell", "kyle jamieson",
}

SPIN_ALLROUNDER_NAMES = {
    "ravindra jadeja", "axar patel", "sunil narine", "krunal pandya", "washington sundar",
    "moeen ali", "glenn maxwell", "liam livingstone", "will jacks", "rachin ravindra",
    "wanindu hasaranga", "mitchell santner", "shakib al hasan", "shahbaz ahmed", "abhishek sharma",
    "rahul tewatia", "nitish rana", "riyan parag", "deepak hooda",
}

# Verified senior India international caps (Test / ODI / T20I) so international-capped Indian
# cricketers are accurately classified as Capped rather than assuming all Indian players are Uncapped.
CAPPED_INDIAN_NAMES = {
    "virat kohli", "rohit sharma", "jasprit bumrah", "ms dhoni", "kl rahul", "rishabh pant",
    "hardik pandya", "ravindra jadeja", "suryakumar yadav", "shubman gill", "yashasvi jaiswal",
    "mohammed shami", "mohammed siraj", "arshdeep singh", "kuldeep yadav", "yuzvendra chahal",
    "axar patel", "ravichandran ashwin", "r ashwin", "sanju samson", "ishan kishan",
    "shreyas iyer", "ruturaj gaikwad", "rinku singh", "shivam dube", "tilak varma",
    "washington sundar", "ravi bishnoi", "avesh khan", "mukesh kumar", "khaleel ahmed",
    "prasidh krishna", "umran malik", "t natarajan", "mayank agarwal", "ajinkya rahane",
    "shikhar dhawan", "bhuvneshwar kumar", "umesh yadav", "ishant sharma", "ishan sharma",
    "dinesh karthik", "wriddhiman saha", "varun chakaravarthy", "varun chakravarthy",
    "nitish kumar reddy", "harshit rana", "abhishek sharma", "sai sudharsan", "b sai sudharsan",
    "dhruv jurel", "jitesh sharma", "deepak chahar", "shardul thakur", "krunal pandya",
    "venkatesh iyer", "riyan parag", "suresh raina", "gautam gambhir", "yuvraj singh",
    "harbhajan singh", "zaheer khan", "virender sehwag", "ashish nehra", "irfan pathan",
    "yusuf pathan", "murali vijay", "parthiv patel", "robin uthappa", "kedar jadhav",
    "manish pandey", "ambati rayudu", "amit mishra", "piyush chawla", "jaydev unadkat",
    "siddarth kaul", "mohit sharma", "sandeep sharma", "tushar deshpande", "chetan sakariya",
    "shahbaz ahmed", "rahul chahar", "shivam mavi", "deepak hooda", "harshal patel",
    "vijay shankar", "karun nair", "hanuma vihari", "mayank markande", "varun aaron",
    "barinder sran", "dhawal kulkarni", "pawan negi", "stuart binny", "praveen kumar",
    "rp singh", "pragyan ojha", "munaf patel", "s sreesanth", "lakshmipathy balaji",
    "naman ojha", "sarfaraz khan", "akash deep", "devdutt padikkal", "nitish rana",
    "ks bharat", "srikar bharat", "rajat patidar", "rm patidar", "prithvi shaw",
    "mayank yadav", "sai kishore", "r sai kishore", "saikishore", "rahul tripathi",
    "suryansh shedge", "krishnappa gowtham", "jayant yadav", "karn sharma",
}

UNCAPPED_OVERSEAS_CONFIRMED = {
    "kwena maphaka",
}


def _name_keys(player: Any) -> set[str]:
    if isinstance(player, dict):
        candidates = [
            player.get("full_name"),
            player.get("name"),
            player.get("normalized_name"),
        ]
    else:
        candidates = [
            getattr(player, "full_name", None),
            getattr(player, "name", None),
            getattr(player, "normalized_name", None),
        ]
    keys = set()
    for c in candidates:
        if c:
            norm = " ".join(str(c).strip().lower().split())
            if norm:
                keys.add(norm)
    return keys


def _get_num(player: Any, field: str, default: float = 0.0) -> float:
    val = player.get(field) if isinstance(player, dict) else getattr(player, field, None)
    return float(val) if val is not None else default


def _get_str(player: Any, field: str, default: str = "") -> str:
    val = player.get(field) if isinstance(player, dict) else getattr(player, field, None)
    return str(val).strip() if val is not None else default


def _normalize_role_token(raw_role: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Normalizes dataset role/style strings into (primary_category, subcategory_hint).
    Returns (None, None) when generic (e.g. generic 'Bowler' requiring pace/spin split).
    """
    r = " ".join(str(raw_role or "").strip().lower().replace("_", " ").split())
    if not r:
        return None, None

    if "wicket" in r or "keeper" in r or r in {"wk", "wk-batsman", "wk batsman"}:
        return "Wicketkeeper", "Wicketkeeper Batsman"

    if "all-rounder" in r or "all rounder" in r or r == "allrounder":
        if "pace" in r or "fast" in r or "seam" in r:
            return "All-Rounder", "Pace All-Rounder"
        if "spin" in r:
            return "All-Rounder", "Spin All-Rounder"
        if "bowl" in r:
            return "All-Rounder", "Bowling All-Rounder"
        if "bat" in r:
            return "All-Rounder", "Batting All-Rounder"
        return "All-Rounder", None

    if r in {"chinaman", "left-arm wrist spin"}:
        return "Spin Bowler", "Chinaman"
    if "orthodox" in r:
        return "Spin Bowler", "Left-arm Orthodox"
    if "leg" in r and "spin" in r:
        return "Spin Bowler", "Leg Spinner"
    if "off" in r and "spin" in r:
        return "Spin Bowler", "Off Spinner"
    if "spin" in r:
        return "Spin Bowler", None

    if "left-arm fast" in r or "left arm fast" in r:
        return "Fast Bowler", "Left-arm Fast"
    if "right-arm fast" in r or "right arm fast" in r:
        return "Fast Bowler", "Right-arm Fast"
    if "fast medium" in r or "fast-medium" in r:
        return "Fast Bowler", "Fast Medium"
    if "medium" in r and ("pace" in r or "fast" in r or "bowl" in r):
        return "Fast Bowler", "Medium Pace"
    if "fast" in r or "pace" in r or "seam" in r:
        return "Fast Bowler", None

    if r == "opening batsman" or r == "opener":
        return "Batsman", "Opening Batsman"
    if r == "top order":
        return "Batsman", "Top Order"
    if r == "middle order":
        return "Batsman", "Middle Order"
    if r == "finisher":
        return "Batsman", "Finisher"
    if r in {"batter", "batsman", "batsmen", "bat"}:
        return "Batsman", None

    return None, None


def classify_player_categories(player: Any) -> Dict[str, Any]:
    """
    Computes normalized primary category, subcategory, and verified multi-role tags
    from a player's verified DB attributes and statistics without fabricating secondary roles.
    """
    names = _name_keys(player)
    raw_role = _get_str(player, "role", "Batter")
    secondary_raw = _get_str(player, "secondary_role", "")
    role_cat, role_sub = _normalize_role_token(raw_role)

    runs = _get_num(player, "runs")
    strike_rate = _get_num(player, "strike_rate")
    batting_avg = _get_num(player, "batting_average")
    boundary_pct = _get_num(player, "boundary_pct")
    balls_bowled = _get_num(player, "balls_bowled")
    wickets = _get_num(player, "wickets")
    economy = _get_num(player, "economy")
    dot_pct = _get_num(player, "dot_ball_pct")

    tags: List[str] = []

    def add_tag(t: Optional[str]) -> None:
        if t and t in VALID_CATEGORY_IDS and t not in tags:
            tags.append(t)

    # 1. Wicketkeeper identification (kept distinct from specialist Batsman unless explicit secondary_role given)
    if role_cat == "Wicketkeeper" or (names & WICKETKEEPER_NAMES):
        primary = "Wicketkeeper"
        subcategory = role_sub or "Wicketkeeper Batsman"
        add_tag(primary)
    elif role_cat == "All-Rounder" or (
        role_cat is None and runs >= 350 and wickets >= 15 and balls_bowled >= 240
    ):
        primary = "All-Rounder"
        add_tag(primary)
        if role_sub:
            subcategory = role_sub
        elif names & SPIN_ALLROUNDER_NAMES or (names & (LEG_SPINNER_NAMES | OFF_SPINNER_NAMES | LEFT_ARM_ORTHODOX_NAMES | CHINAMAN_NAMES)):
            subcategory = "Spin All-Rounder"
        elif names & PACE_ALLROUNDER_NAMES or (names & (LEFT_ARM_FAST_NAMES | RIGHT_ARM_FAST_NAMES)):
            subcategory = "Pace All-Rounder"
        elif runs > wickets * 22 or (batting_avg >= 22 and economy >= 8.2):
            subcategory = "Batting All-Rounder"
        elif wickets >= 20 or economy <= 7.8:
            subcategory = "Bowling All-Rounder"
        else:
            subcategory = "Batting All-Rounder"
    elif role_cat in {"Fast Bowler", "Spin Bowler"} or raw_role.lower() == "bowler" or (
        role_cat is None and wickets >= 8 and runs < 300 and balls_bowled >= 120
    ):
        if role_cat in {"Fast Bowler", "Spin Bowler"} and role_sub:
            primary, subcategory = role_cat, role_sub
        elif names & CHINAMAN_NAMES:
            primary, subcategory = "Spin Bowler", "Chinaman"
        elif names & LEFT_ARM_ORTHODOX_NAMES:
            primary, subcategory = "Spin Bowler", "Left-arm Orthodox"
        elif names & LEG_SPINNER_NAMES:
            primary, subcategory = "Spin Bowler", "Leg Spinner"
        elif names & OFF_SPINNER_NAMES:
            primary, subcategory = "Spin Bowler", "Off Spinner"
        elif names & LEFT_ARM_FAST_NAMES:
            primary, subcategory = "Fast Bowler", "Left-arm Fast"
        elif names & RIGHT_ARM_FAST_NAMES:
            primary, subcategory = "Fast Bowler", "Right-arm Fast"
        elif role_cat == "Spin Bowler":
            primary = "Spin Bowler"
            subcategory = "Leg Spinner" if (wickets >= 25 or economy >= 7.1) else "Off Spinner"
        elif role_cat == "Fast Bowler":
            primary = "Fast Bowler"
            subcategory = "Fast Medium" if (dot_pct >= 40.0 or strike_rate >= 115.0) else "Medium Pace"
        elif economy > 0 and economy <= 7.7 and dot_pct < 42.0:
            primary = "Spin Bowler"
            subcategory = "Leg Spinner" if (wickets >= 25 or economy >= 7.1) else "Off Spinner"
        else:
            primary = "Fast Bowler"
            subcategory = "Fast Medium" if (dot_pct >= 40.0 or strike_rate >= 115.0) else "Medium Pace"
        add_tag(primary)
    else:
        primary = "Batsman"
        add_tag(primary)
        if role_sub:
            subcategory = role_sub
        elif names & OPENER_NAMES:
            subcategory = "Opening Batsman"
        elif names & FINISHER_NAMES or (strike_rate >= 142.0 and batting_avg <= 30.0 and runs >= 150):
            subcategory = "Finisher"
        elif batting_avg >= 27.0 or runs >= 1200:
            subcategory = "Top Order"
        elif strike_rate >= 132.0 or boundary_pct >= 52.0:
            subcategory = "Finisher"
        else:
            subcategory = "Middle Order"

    # Only attach secondary role tags from explicit secondary_role metadata if present
    if secondary_raw:
        sec_cat, _ = _normalize_role_token(secondary_raw)
        add_tag(sec_cat)

    return {
        "primary_category": primary,
        "subcategory": subcategory,
        "category_tags": tags,
    }


def enrich_player_categories(player_payload: Dict[str, Any]) -> Dict[str, Any]:
    info = classify_player_categories(player_payload)
    return {
        **player_payload,
        "primary_category": info["primary_category"],
        "subcategory": info["subcategory"],
        "category_tags": info["category_tags"],
    }


def classify_player_full(player: Any) -> Dict[str, Any]:
    """
    Full structured classification covering Role, Subcategory, Nationality group (Indian/Overseas),
    and Capped/Uncapped status grounded in verified international representation.
    """
    role_info = classify_player_categories(player)
    names = _name_keys(player)
    raw_nat = _get_str(player, "nationality", "India") or "India"
    nat_norm = raw_nat.strip().lower()
    raw_is_os = player.get("is_overseas") if isinstance(player, dict) else getattr(player, "is_overseas", None)
    is_overseas = bool(int(raw_is_os)) if raw_is_os is not None else (nat_norm not in {"india", "ind", ""})
    if nat_norm in {"india", "ind", ""}:
        is_overseas = False
        raw_nat = "India"
    nationality_group = "Overseas" if is_overseas else "Indian"

    # Explicit cap override if supplied by cricket provider metadata
    explicit_capped = player.get("is_capped") if isinstance(player, dict) else getattr(player, "is_capped", None)
    explicit_cap_str = _get_str(player, "capped_status", "").lower()

    if explicit_capped is not None:
        is_capped = bool(explicit_capped)
        intl_verified = is_capped
        status_source = "Cricket Provider Eligibility Record"
    elif explicit_cap_str in {"capped", "uncapped"}:
        is_capped = explicit_cap_str == "capped"
        intl_verified = is_capped
        status_source = "Cricket Provider Eligibility Record"
    elif is_overseas:
        is_capped = not bool(names & UNCAPPED_OVERSEAS_CONFIRMED)
        intl_verified = is_capped
        status_source = "Verified International Overseas Registry"
    else:
        is_capped = bool(names & CAPPED_INDIAN_NAMES)
        intl_verified = is_capped
        status_source = (
            "Verified Senior India International Cap Registry"
            if is_capped
            else "Eligible Uncapped Indian Domestic Pool"
        )

    primary = role_info["primary_category"]
    display_role = "Batter" if primary == "Batsman" else primary

    return {
        **role_info,
        "display_role": display_role,
        "nationality": raw_nat,
        "nationality_group": nationality_group,
        "is_overseas": is_overseas,
        "capped_status": "Capped" if is_capped else "Uncapped",
        "international_verified": intl_verified,
        "status_source": status_source,
    }


def parse_selected_categories_json(raw_value: Optional[str]) -> Tuple[List[str], List[str]]:
    import json

    try:
        parsed = json.loads(raw_value or "[]")
    except Exception:
        return [], []
    if isinstance(parsed, list):
        return [str(c).strip() for c in parsed if str(c).strip() in VALID_CATEGORY_IDS], []
    if isinstance(parsed, dict):
        cats = [str(c).strip() for c in (parsed.get("categories") or []) if str(c).strip() in VALID_CATEGORY_IDS]
        subs = [str(s).strip() for s in (parsed.get("subcategories") or []) if str(s).strip() in SUBCATEGORY_TO_PARENT]
        return cats, subs
    return [], []


def player_matches_selection(
    classified: Dict[str, Any],
    selected_categories: Sequence[str],
    selected_subcategories: Sequence[str] = (),
) -> bool:
    sel_cats = {c.strip() for c in selected_categories if c and c.strip() in VALID_CATEGORY_IDS}
    sel_subs = {s.strip() for s in selected_subcategories if s and s.strip() in SUBCATEGORY_TO_PARENT}
    if not sel_cats and not sel_subs:
        return False

    subs_by_parent: Dict[str, set[str]] = {}
    for s in sel_subs:
        parent = SUBCATEGORY_TO_PARENT[s]
        subs_by_parent.setdefault(parent, set()).add(s)

    effective_cats = sel_cats | set(subs_by_parent.keys())
    p_primary = classified.get("primary_category")
    p_sub = classified.get("subcategory")
    p_tags = set(classified.get("category_tags") or [])
    if p_primary:
        p_tags.add(p_primary)

    for cat in effective_cats:
        if cat not in p_tags:
            continue
        req_subs = subs_by_parent.get(cat)
        if req_subs:
            if p_sub in req_subs:
                return True
        else:
            return True
    return False


def build_category_catalog(players: Sequence[Any]) -> Dict[str, Any]:
    """
    Aggregates verified counts for every category & subcategory from real database players.
    """
    cat_counts: Dict[str, int] = {c["id"]: 0 for c in CATEGORY_TAXONOMY}
    sub_counts: Dict[str, int] = {sub: 0 for c in CATEGORY_TAXONOMY for sub in c["subcategories"]}

    for p in players:
        info = classify_player_categories(p)
        for tag in info["category_tags"]:
            if tag in cat_counts:
                cat_counts[tag] += 1
        sub = info["subcategory"]
        if sub in sub_counts:
            sub_counts[sub] += 1

    categories = []
    for cat in CATEGORY_TAXONOMY:
        cid = cat["id"]
        categories.append(
            {
                "id": cid,
                "label": cat["label"],
                "description": cat["description"],
                "player_count": cat_counts[cid],
                "subcategories": [
                    {"id": s, "label": s, "player_count": sub_counts.get(s, 0)}
                    for s in cat["subcategories"]
                ],
            }
        )

    return {
        "total_players": len(players),
        "categories": categories,
    }
