"""
Game constants for CS2.
"""

# Player stats
MAX_HP: int = 100
MAX_ARMOR: int = 100
HEAD_OFFSET_Z: float = 64.0       # Approximate vertical offset from entity origin to head
MAX_SPEED: float = 250.0          # units/s running
CROUCH_SPEED: float = 85.0        # units/s crouching
WALK_SPEED: float = 130.0         # units/s walking (shift held)

# Timing (seconds)
BOMB_TIMER_SECONDS: float = 40.0
ROUND_TIME_SECONDS: float = 115.0
FREEZE_TIME_SECONDS: float = 15.0
DEFUSE_TIME_SECONDS: float = 10.0
DEFUSE_TIME_KIT_SECONDS: float = 5.0
PLANT_TIME_SECONDS: float = 3.2
RESPAWN_TIME_SECONDS: float = 5.0

# Weapon fire rates (rounds/min → rounds/s)
FIRE_RATES: dict = {
    "ak47":      600 / 60,
    "m4a1":      800 / 60,
    "m4a1_s":    600 / 60,
    "awp":       41  / 60,
    "deagle":    154 / 60,
    "usp_s":     352 / 60,
    "glock":     400 / 60,
    "p250":      400 / 60,
    "famas":     800 / 60,
    "galil":     666 / 60,
    "sg556":     800 / 60,
    "aug":       666 / 60,
    "scout":     90  / 60,
    "negev":    1000 / 60,
    "mp9":      900  / 60,
    "mac10":    800  / 60,
    "ump45":    666  / 60,
    "nova":     68   / 60,
    "xm1014":   200  / 60,
}

# Weapon damage (approximate body-shot at medium range)
WEAPON_DAMAGE: dict = {
    "ak47":    35,
    "m4a1":    30,
    "m4a1_s":  29,
    "awp":    115,
    "deagle":  54,
    "usp_s":   35,
    "glock":   25,
    "p250":    38,
    "famas":   25,
    "galil":   30,
    "sg556":   34,
    "aug":     30,
    "scout":   70,
    "negev":   35,
    "mp9":     26,
    "mac10":   29,
    "ump45":   35,
    "nova":    20,
    "xm1014":  18,
}

# Weapon buy prices
WEAPON_PRICES: dict = {
    "ak47":    2700,
    "m4a1":    3100,
    "m4a1_s":  2900,
    "awp":     4750,
    "deagle":   700,
    "usp_s":    200,
    "glock":      0,
    "p250":     300,
    "famas":   2050,
    "galil":   1800,
    "sg556":   2955,
    "aug":     3150,
    "scout":   1700,
    "negev":   2000,
    "mp9":     1250,
    "mac10":   1050,
    "ump45":   1200,
    "nova":    1050,
    "xm1014":  2000,
    "kevlar":   650,
    "helmet":   350,
    "defuse_kit": 400,
    "smoke":    300,
    "flash":    200,
    "he":       300,
    "molotov":  400,
    "incgrenade": 600,
    "decoy":    50,
}

# Recoil patterns (pitch/yaw offsets per shot for first 10 bullets)
RECOIL_PATTERNS: dict = {
    "ak47": [
        (0.0,  0.0),
        (1.2,  0.2),
        (2.4, -0.1),
        (3.6,  0.3),
        (4.5, -0.4),
        (5.1,  0.2),
        (5.6, -0.3),
        (6.2,  0.1),
        (6.9, -0.2),
        (7.5,  0.4),
    ],
    "m4a1": [
        (0.0,  0.0),
        (0.9,  0.1),
        (1.8, -0.1),
        (2.7,  0.2),
        (3.5, -0.3),
        (4.1,  0.1),
        (4.6, -0.2),
        (5.1,  0.1),
        (5.5, -0.1),
        (5.9,  0.2),
    ],
    "default": [
        (0.0, 0.0),
        (1.0, 0.0),
        (2.0, 0.1),
        (3.0, -0.1),
        (4.0, 0.2),
        (5.0, -0.2),
        (6.0, 0.1),
        (7.0, -0.1),
        (8.0, 0.0),
        (9.0, 0.1),
    ],
}

# Team identifiers
TEAM_T: str = "T"
TEAM_CT: str = "CT"
TEAM_SPEC: str = "Spectator"
TEAM_UNASSIGNED: str = "Unassigned"

# Game phases
PHASE_FREEZETIME: str = "freezetime"
PHASE_LIVE: str = "live"
PHASE_OVER: str = "over"
PHASE_WARMUP: str = "warmup"
PHASE_INTERMISSION: str = "intermission"

# Activity states
ACTIVITY_PLAYING: str = "playing"
ACTIVITY_MENU: str = "menu"
ACTIVITY_TEXTINPUT: str = "textinput"
