# CS2 Advanced Bot

A comprehensive Counter-Strike 2 bot written in Python that connects to CS2 servers via Game State Integration (GSI) and plays with advanced, realistic player behaviour.

## Features

- **Game State Integration** – Receives real-time game data from CS2's built-in GSI system
- **Advanced Movement** – Realistic strafing, bunny-hopping, crouch-movement, jump-peeks
- **Combat & Aiming** – Smooth aim with human-like inaccuracy, spray control, recoil compensation, lead calculation
- **Tactical AI** – A\* pathfinding, objective prioritisation, risk assessment, rotation logic
- **Economy Management** – Full/force/eco-buy decisions based on team money and round history
- **Utility Usage** – Context-aware smoke, flash, HE, and molotov throws
- **Learning System** – Adapts aim jitter and reaction time based on round win/loss history
- **Multiple Personalities** – `aggressive`, `passive`, `balanced`, `lurker`, `support`
- **Multiple Difficulty Levels** – `easy`, `normal`, `hard`, `expert`

---

## Requirements

- Python 3.8+
- CS2 installed with GSI enabled (see setup below)

Install dependencies:

```bash
pip install -r requirements.txt
```

---

## CS2 GSI Setup

1. Create a configuration file in your CS2 `cfg` folder:

   **Windows:** `C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\cfg\gamestate_integration_cs2bot.cfg`

   **Linux/Mac:** `~/.steam/steam/steamapps/common/Counter-Strike Global Offensive/game/csgo/cfg/gamestate_integration_cs2bot.cfg`

2. File contents:

   ```
   "CS2 Bot GSI"
   {
     "uri"          "http://127.0.0.1:3000/"
     "timeout"      "5.0"
     "buffer"       "0.1"
     "throttle"     "0.1"
     "heartbeat"    "10.0"
     "auth"
     {
       "token" "cs2bot_token_123"
     }
     "data"
     {
       "provider"            "1"
       "map"                 "1"
       "map_round_wins"      "1"
       "player_id"           "1"
       "player_state"        "1"
       "player_weapons"      "1"
       "player_match_stats"  "1"
       "allplayers_id"       "1"
       "allplayers_state"    "1"
       "allplayers_match_stats" "1"
       "allplayers_weapons"  "1"
       "allplayers_position" "1"
       "round"               "1"
     }
   }
   ```

---

## Usage

```bash
# Run with default settings (normal difficulty, balanced personality)
python main.py

# Override difficulty
python main.py --difficulty hard

# Override personality
python main.py --personality aggressive

# Combined overrides with verbose logging
python main.py --difficulty expert --personality lurker --log-level DEBUG
```

### CLI Options

| Flag | Values | Description |
|------|--------|-------------|
| `--config` | path | Path to `bot_config.json` (default: `config/bot_config.json`) |
| `--difficulty` | easy / normal / hard / expert | Override difficulty level |
| `--personality` | aggressive / passive / balanced / lurker / support | Override personality |
| `--log-level` | DEBUG / INFO / WARNING / ERROR | Logging verbosity |

---

## Project Structure

```
├── main.py                  # Entry point
├── config/
│   ├── bot_config.json      # Main bot configuration
│   ├── difficulty.json      # Per-difficulty parameter sets
│   └── map_data.json        # Waypoint database for A* pathfinding
├── bot/
│   ├── __init__.py
│   ├── gsi_client.py        # GSI HTTP server + game-state accessors
│   ├── bot_controller.py    # Main control loop + subsystem orchestration
│   ├── movement.py          # Movement patterns (strafe, bhop, peek, crouch)
│   ├── aiming.py            # Aim tracking, spray control, fire decisions
│   ├── decision_making.py   # Tactical decision tree
│   ├── economy.py           # Buy-phase economy decisions
│   └── utility.py           # Grenade inventory and throw decisions
├── ai/
│   ├── __init__.py
│   ├── pathfinding.py       # A* pathfinder on waypoint graph
│   ├── predictor.py         # Kalman-filter enemy position predictor
│   ├── learning.py          # Win/loss adaptive learning system
│   └── behavior.py          # Personality profiles and modifiers
├── utils/
│   ├── __init__.py
│   ├── logger.py            # Rotating file + console logger
│   ├── constants.py         # Game constants (weapons, timings, teams)
│   └── helpers.py           # Math utilities (clamp, lerp, angles, etc.)
├── requirements.txt
└── README.md
```

---

## Configuration

### `config/bot_config.json`

| Key | Description |
|-----|-------------|
| `bot.difficulty` | Base difficulty (`easy` / `normal` / `hard` / `expert`) |
| `bot.personality` | Bot personality (see above) |
| `gsi.port` | Port the GSI HTTP server listens on (must match CS2 cfg) |
| `gsi.auth_token` | Auth token (must match CS2 cfg) |
| `combat.reaction_time_ms` | Base reaction delay in milliseconds |
| `ai.learning_enabled` | Enable/disable adaptive learning |
| `logging.level` | Log verbosity |

### `config/difficulty.json`

Each difficulty entry sets:
- `reaction_time_ms` – Time between spotting an enemy and firing
- `aim_accuracy` – 0–1 probability of choosing the head as aim point
- `aim_jitter` – Standard deviation of Gaussian aim noise (degrees)
- `spray_control_quality` – 0–1 recoil compensation effectiveness
- `movement_quality` – 0–1 overall movement skill
- `grenade_usage` – 0–1 probability of throwing a grenade when appropriate
- `economy_efficiency` – 0–1 buy-threshold scaling

---

## Personalities

| Personality | Style |
|-------------|-------|
| `aggressive` | High aggression, fast rotations, peeks at every opportunity |
| `passive` | Holds angles, saves money, retreats when damaged |
| `balanced` | Even mix of aggression and caution |
| `lurker` | Flanks and off-angles, independent play |
| `support` | Prioritises utility throws and team support |

---

## Disclaimer

This project is intended for **educational and research purposes only**.  
Use it only on servers where bots are explicitly permitted.  
Do not use this software to violate Steam's Terms of Service or Valve's CS2 rules.