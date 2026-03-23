"""
CS2 Advanced Bot - Main Entry Point
"""
import argparse
import json
import os
import sys

from utils.logger import setup_logger
from bot.bot_controller import BotController


def load_config(path: str) -> dict:
    """Load JSON config file."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CS2 Advanced Bot")
    parser.add_argument(
        "--config",
        default=os.path.join("config", "bot_config.json"),
        help="Path to bot configuration file",
    )
    parser.add_argument(
        "--difficulty",
        choices=["easy", "normal", "hard", "expert"],
        default=None,
        help="Override difficulty level from config",
    )
    parser.add_argument(
        "--personality",
        choices=["aggressive", "passive", "balanced", "lurker", "support"],
        default=None,
        help="Override bot personality",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        help="Logging verbosity",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    config_dir = os.path.dirname(args.config)

    # Load configs
    bot_config = load_config(args.config)
    difficulty_config = load_config(os.path.join(config_dir, "difficulty.json"))
    map_data = load_config(os.path.join(config_dir, "map_data.json"))

    # Apply CLI overrides
    if args.difficulty:
        bot_config["bot"]["difficulty"] = args.difficulty
    if args.personality:
        bot_config["bot"]["personality"] = args.personality
    if args.log_level:
        bot_config["logging"]["level"] = args.log_level

    # Set up logging
    log_cfg = bot_config.get("logging", {})
    logger = setup_logger(
        name="cs2bot",
        level=log_cfg.get("level", "INFO"),
        log_file=log_cfg.get("file"),
        max_bytes=log_cfg.get("max_bytes", 5_242_880),
        backup_count=log_cfg.get("backup_count", 3),
    )

    logger.info("Starting CS2 Advanced Bot")
    logger.info(
        "Difficulty: %s | Personality: %s",
        bot_config["bot"]["difficulty"],
        bot_config["bot"]["personality"],
    )

    difficulty = difficulty_config.get(bot_config["bot"]["difficulty"], difficulty_config["normal"])

    controller = BotController(
        bot_config=bot_config,
        difficulty=difficulty,
        map_data=map_data,
        logger=logger,
    )

    try:
        controller.run()
    except KeyboardInterrupt:
        logger.info("Bot stopped by user (KeyboardInterrupt)")
    except Exception as exc:  # pylint: disable=broad-except
        logger.exception("Unhandled exception: %s", exc)
        sys.exit(1)
    finally:
        controller.shutdown()
        logger.info("Bot shut down cleanly")


if __name__ == "__main__":
    main()
