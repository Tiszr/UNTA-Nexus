import sys
import json
import os
import glob
import requests
import re
from PySide6.QtWidgets import QPushButton
from pathlib import Path
from datetime import datetime, timezone
from PySide6.QtCore import Qt, QObject, Signal, QThread, QTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel,
    QVBoxLayout, QGridLayout, QGroupBox, QMenuBar,
    QInputDialog, QFileDialog, QMessageBox
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel,
    QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QMenuBar,
    QInputDialog, QFileDialog, QMessageBox, QPushButton,
    QStackedWidget, QFrame, QScrollArea
)
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

APP_VERSION = "0.1.0-beta"
INARA_API_URL = "https://inara.cz/inapi/v1/"
INARA_COOLDOWN_SECONDS = 60

UPDATE_CHECK_URL = "https://raw.githubusercontent.com/Tiszr/UNTA-Nexus-Updates/refs/heads/main/version.json"

APP_NAME = "UNTA Nexus"
CONFIG_FILE = Path("config.json")
DEFAULT_JOURNAL_FOLDER = Path.home() / "Saved Games" / "Frontier Developments" / "Elite Dangerous"

SHIP_NAMES = {
    "mediumtransport01": "Lynx Highlander",
}

SUIT_NAMES = {
    "explorationsuit": "Artemis Suit",
    "explorationsuit_class1": "Artemis Suit Grade 1",
    "explorationsuit_class2": "Artemis Suit Grade 2",
    "explorationsuit_class3": "Artemis Suit Grade 3",
    "explorationsuit_class4": "Artemis Suit Grade 4",
    "explorationsuit_class5": "Artemis Suit Grade 5",
    "flightsuit": "Flight Suit",
    "tacticalsuit": "Dominator Suit",
    "utilitysuit": "Maverick Suit",
}

UNTA_RANK_NAMES = {
    0: "Squadron Commander",
    1: "Deputy Squadron Commander",
    2: "Assistant Squadron Commander",
    3: "Chief Operations Commander",
    4: "Operations Commander",
    5: "Deputy Ops Commander",
    6: "Specialist Officer",
    7: "Mentor",
    8: "Logistics Specialist - THC",
    9: "Warden - ADC",
    10: "Supply Officer - THC",
    11: "Sentinel - ADC",
    12: "Hauler - THC",
    13: "Scout - ADC",
    14: "Junior Pilot",
}

INFO_NAME_STYLE = """
    background-color: #060b12;
    border-radius: 8px;
    padding: 6px;
    font-weight: bold;
"""

INFO_VALUE_STYLE = """
    background-color: #0b1220;
    border: 1px solid #1f2a3a;
    border-radius: 8px;
    padding: 6px;
"""

def check_for_updates(self, manual=False):
    try:
        print("Checking for updates...")
        print("Current app version:", APP_VERSION)
        print("Update URL:", UPDATE_CHECK_URL)

        response = requests.get(UPDATE_CHECK_URL, timeout=10)
        print("Update response code:", response.status_code)
        print("Update response text:", response.text)

        response.raise_for_status()
        data = response.json()

        latest_version = data.get("latest_version", "").strip()
        download_url = data.get("download_url", "").strip()
        release_notes = data.get("release_notes", "").strip()

        print("Latest version from JSON:", latest_version)

        if latest_version and latest_version > APP_VERSION:
            message = (
                f"UNTA Nexus {latest_version} is available.\n\n"
                f"Current version: {APP_VERSION}\n\n"
                f"{release_notes}\n\n"
                "Open download page?"
            )

            reply = QMessageBox.question(
                self,
                "Update Available",
                message,
                QMessageBox.Yes | QMessageBox.No
            )

            if reply == QMessageBox.Yes:
                if download_url:
                    import webbrowser
                    webbrowser.open(download_url)
                else:
                    QMessageBox.information(
                        self,
                        "No Download Link",
                        "Update detected, but no download link is set yet."
                    )

        elif manual:
            QMessageBox.information(
                self,
                "No Updates",
                f"UNTA Nexus is up to date.\n\nCurrent version: {APP_VERSION}"
            )

    except Exception as e:
        print("Update check failed:", e)

        if manual:
            QMessageBox.warning(
                self,
                "Update Check Failed",
                f"Could not check for updates:\n\n{e}"
            )

def load_config():
    default_config = {
        "journal_folder": str(DEFAULT_JOURNAL_FOLDER),
        "inara_api_key": "",
        "google_script_url": "",
        "google_secret_key": "",
        "logged_rescue_missions": []
    }

    bundled_defaults_path = Path("default_config.json")

    # Load bundled squadron defaults if present
    if bundled_defaults_path.exists():
        try:
            with open(bundled_defaults_path, "r", encoding="utf-8") as file:
                bundled_defaults = json.load(file)

            default_config.update({
                key: value
                for key, value in bundled_defaults.items()
                if key in default_config and value
            })
        except Exception as e:
            print(f"Could not load default_config.json: {e}")

    # If user config does not exist, create it from merged defaults
    if not CONFIG_FILE.exists():
        save_config(default_config)
        return default_config

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            config = json.load(file)

        # Fill missing or blank important keys from defaults
        for key, value in default_config.items():
            if key not in config:
                config[key] = value

            # Auto-repair blank journal folder
            if key == "journal_folder" and not str(config.get(key, "")).strip():
                config[key] = str(DEFAULT_JOURNAL_FOLDER)

            # Auto-repair blank Google settings from bundled defaults
            if key in ("google_script_url", "google_secret_key"):
                if not str(config.get(key, "")).strip() and str(value).strip():
                    config[key] = value

        save_config(config)
        return config

    except Exception:
        save_config(default_config)
        return default_config

def save_config(config):
    with open(CONFIG_FILE, "w", encoding="utf-8") as file:
        json.dump(config, file, indent=4)


def format_ship_name(raw):
    if not raw:
        return "Not detected"
    return SHIP_NAMES.get(raw.lower(), raw)


def format_suit_name(raw):
    if not raw:
        return "Not detected"

    raw_lower = raw.lower()

    if raw_lower in SUIT_NAMES:
        return SUIT_NAMES[raw_lower]

    return raw.replace("_", " ").title()


class AppState:
    def __init__(self):

        
        self.activity_feed = []

        # Session Summary
        self.total_credits = 0
        self.total_cargo = 0
        self.total_passengers = 0
        self.total_combat_credits = 0
        
        #CMDR Main
        
        self.cmdr = "Not detected"
        self.squadron_name = "Not detected"
        self.squadron_rank = "Not detected"
        self.is_unta_member = False
        self.welcome_message = "Welcome, CMDR"
        self.ship = "Not detected"
        self.ship_name = "Not detected"
        self.raw_ship = ""
        self.ship_id = None
        self.suit = "Not detected"
        self.system = "Not detected"
        self.station = "Not docked"
        self.body = "Unknown"
        self.market_id = None
        self.docked = False

        #Fuel / Cargo

        self.fuel = 0.0
        self.fuel_capacity = 0.0
        self.cargo_used = 0
        self.cargo_capacity = 0

        #Inara

        self.inara_status = "Not connected"
        self.inara_last_upload = "Never"
        self.last_inara_upload = None

        #Database Status

        self.db_status = "Not connected"
        self.db_last_sent = "Never"

        #Exploration

        self.visited_systems = set()
        self.session_start = datetime.now()
        self.session_jumps = 0
        self.session_ly = 0.0
        self.last_inara_system = None
        self.last_inara_station = None

        #Trade
        self.delivery_tons = 0
        self.delivery_count = 0
        self.delivery_profit = 0
        self.last_commodity = "None"

        self.last_source_system = "Unknown"
        self.last_source_station = "Unknown"
        self.last_source_market_id = "Unknown"
        self.last_source_buy_price = "Unknown"

        self.last_delivery_system = "None"
        self.last_delivery_station = "None"
        self.last_delivery_market_id = "None"
        self.last_delivery_type = "None"

        # Resuce Tracker
        self.rescue_passengers = 0
        self.rescue_missions = 0
        self.rescue_credits = 0
        self.last_rescue_passengers = 0
        self.last_rescue_reward = 0
        self.last_rescue_destination = "Unknown"
        self.last_rescue_mission = "None"

        self.logged_rescue_missions = set()

        # Mining Tracker
        self.mining_tons = 0
        self.mining_refines = 0
        self.last_mining_commodity = "None"
        self.last_mining_system = "Unknown"
        self.last_mining_body = "Unknown"

        # Combat Tracker
        self.combat_kills = 0
        self.combat_bonds = 0
        self.combat_credits = 0
        self.last_combat_type = "None"
        self.last_combat_victim_faction = "Unknown"
        self.last_combat_reward = 0
        self.last_combat_system = "Unknown"


class InfoCard(QGroupBox):
    def __init__(self, title, rows):
        super().__init__(title)
        self.labels = {}

        layout = QGridLayout()
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(6)

        for row, (key, value) in enumerate(rows):
            name = QLabel(key)
            data = QLabel(value)
            if title in ["💰 Credits", "📦 Cargo", "⛽ Fuel"]:
                data.setStyleSheet("""
                    background-color: #0b1220;
                    border: 1px solid #1f2a3a;
                    border-radius: 8px;
                    padding: 8px;
                    font-size: 16px;
                    font-weight: bold;
                """)
            name.setMinimumHeight(32)
            data.setMinimumHeight(32)

            name.setStyleSheet("""
                background-color: #060b12;
                border-radius: 8px;
                padding: 6px;
                font-weight: bold;
            """)

            data.setStyleSheet("""
                background-color: #0b1220;
                border: 1px solid #1f2a3a;
                border-radius: 8px;
                padding: 6px;
            """)

            data.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            name.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

            layout.addWidget(name, row, 0)
            layout.addWidget(data, row, 1)

            self.labels[key] = data

        self.setLayout(layout)

    def update_value(self, key, value):
        if key in self.labels:
            self.labels[key].setText(str(value))

    def update_value(self, key, value):
        if key in self.labels:
            self.labels[key].setText(str(value))


class JournalSignals(QObject):
    event_received = Signal(dict)
    status = Signal(str)


class JournalHandler(FileSystemEventHandler):
    def __init__(self, journal_reader):
        super().__init__()
        self.journal_reader = journal_reader

    def on_modified(self, event):
        if not event.is_directory and event.src_path == str(self.journal_reader.current_file):
            self.journal_reader.read_new_lines()

    def on_created(self, event):
        if not event.is_directory and "Journal." in os.path.basename(event.src_path):
            self.journal_reader.switch_to_latest_journal()


class JournalReader:
    def __init__(self, signals, journal_folder):
        self.signals = signals
        self.journal_folder = Path(journal_folder)
        self.current_file = None
        self.file_position = 0
        self.observer = None
        self.live_mode = False

    def get_latest_journal(self):
        files = glob.glob(str(self.journal_folder / "Journal.*.log"))
        if not files:
            return None
        return Path(max(files, key=os.path.getmtime))

    def start(self):
        if not self.journal_folder.exists():
            self.signals.status.emit(f"Journal folder not found: {self.journal_folder}")
            return

        self.switch_to_latest_journal()

        self.observer = Observer()
        self.observer.schedule(JournalHandler(self), str(self.journal_folder), recursive=False)
        self.observer.start()

        self.signals.status.emit("Watching Elite Dangerous journal folder")

    def stop(self):
        if self.observer:
            self.observer.stop()
            self.observer.join()

    def switch_to_latest_journal(self):
        latest = self.get_latest_journal()

        if latest is None:
            self.signals.status.emit("No journal files found")
            return

        if latest != self.current_file:
            self.current_file = latest
            self.file_position = 0
            self.signals.status.emit(f"Using journal: {latest.name}")
            self.read_existing_file()

    def read_existing_file(self):
        try:
            with open(self.current_file, "r", encoding="utf-8") as file:
                for line in file:
                    self.parse_line(line, live=False)

                self.file_position = file.tell()
                self.live_mode = True

        except Exception as e:
            self.signals.status.emit(f"Journal read error: {e}")

    def read_new_lines(self):
        try:
            with open(self.current_file, "r", encoding="utf-8") as file:
                file.seek(self.file_position)

                for line in file:
                    self.parse_line(line, live=True)

                self.file_position = file.tell()

        except Exception as e:
            self.signals.status.emit(f"Live journal read error: {e}")

    def parse_line(self, line, live=False):
        line = line.strip()
        if not line:
            return

        try:
            event = json.loads(line)
            event["_unta_live"] = live
            self.signals.event_received.emit(event)
        except json.JSONDecodeError:
            pass

class JournalThread(QThread):
    def __init__(self, signals, journal_folder):
        super().__init__()
        self.reader = JournalReader(signals, journal_folder)

    def run(self):
        self.reader.start()
        self.exec()

    def stop(self):
        self.reader.stop()
        self.quit()
        self.wait()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.config = load_config()
        self.state = AppState()
        self.state.logged_rescue_missions = set(self.config.get("logged_rescue_missions", []))
        self.journal_thread = None

        self.setWindowTitle(APP_NAME)
        self.setGeometry(80, 80, 1200, 760)
        self.setMinimumSize(1000, 800)
        self.apply_unta_theme()

        self.build_ui()

        self.signals = JournalSignals()
        self.signals.event_received.connect(self.handle_journal_event)
        self.signals.status.connect(self.set_status)

        self.start_journal_thread()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_session_timer)
        self.timer.start(1000)

        self.statusBar().showMessage("UNTA Nexus ready")
        QTimer.singleShot(2500, lambda: self.check_for_updates(manual=False))
        
    def add_activity(self, text):
        timestamp = datetime.now().strftime("%H:%M:%S")
        entry = f"[{timestamp}] {text}"

        self.state.activity_feed.insert(0, entry)

        # keep last 20
        self.state.activity_feed = self.state.activity_feed[:20]

        self.update_activity_feed_ui()

    def apply_unta_theme(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0b0f14;
            }

            QWidget {
                background-color: #0b0f14;
                color: #e6edf3;
                font-family: Segoe UI;
                font-size: 13px;
            }

            QLabel {
                color: #e6edf3;
            }

            QGroupBox {
                background-color: #111827;
                border: 1px solid #243447;
                border-radius: 14px;
                margin-top: 18px;
                padding: 14px;
                font-weight: bold;
                color: #7dd3fc;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 4px 10px;
                background-color: #0b0f14;
                border-radius: 8px;
            }

            QPushButton {
                background-color: #162033;
                color: #e6edf3;
                border: 1px solid #2f81f7;
                border-radius: 10px;
                padding: 9px 14px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #1f6feb;
                color: white;
            }

            QPushButton:pressed {
                background-color: #1158c7;
            }

            QPushButton:checked {
                background-color: #2563eb;
                color: white;
                border-left: 4px solid #7dd3fc;
            }

            QMenuBar {
                background-color: #111827;
                color: #e6edf3;
                padding: 4px;
            }

            QMenuBar::item:selected {
                background-color: #1f2937;
                border-radius: 6px;
            }

            QMenu {
                background-color: #111827;
                color: #e6edf3;
                border: 1px solid #243447;
            }

            QMenu::item:selected {
                background-color: #1f6feb;
            }

            QStatusBar {
                background-color: #111827;
                color: #9ca3af;
            }
        """)

    def process_journal_event(self, event):
        if not event.get("_unta_live", False):
            return

        event_type = event.get("event")

        if event_type == "MarketBuy":
            self.handle_market_buy(event)

        elif event_type == "MarketSell":
            self.handle_market_sell(event)

        elif event_type == "MissionCompleted":
            self.handle_rescue_mission_completed(event)
        elif event_type == "MiningRefined":
            self.handle_mining_refined(event)

        elif event_type == "Bounty":
            self.handle_bounty(event)

        elif event_type == "FactionKillBond":
            self.handle_faction_kill_bond(event)

    def handle_market_buy(self, event):
        self.state.last_source_system = self.state.system or "Unknown"
        self.state.last_source_station = self.state.station or "Unknown"
        self.state.last_source_market_id = str(event.get("MarketID", self.state.market_id or "Unknown"))

        self.state.last_commodity = event.get("Type_Localised") or event.get("Type", "Unknown")
        self.state.last_source_buy_price = int(event.get("BuyPrice", 0))

        count = int(event.get("Count", 0))
        self.state.cargo_used += count

        total_cost = int(event.get("TotalCost", 0))
        if total_cost > 0:
            self.state.total_credits = max(0, self.state.total_credits - total_cost)

        self.update_delivery_tracker_ui()

    def handle_market_sell(self, event):
        commodity = event.get("Type_Localised") or event.get("Type", "Unknown")
        count = int(event.get("Count", 0))
        sell_price = int(event.get("SellPrice", 0))
        buy_price = int(event.get("AvgPricePaid", 0))

        if count <= 0:
            return

        profit = (sell_price - buy_price) * count

        self.state.cargo_used = max(0, self.state.cargo_used - count)
        self.state.delivery_tons += count
        self.state.total_cargo += count
        self.state.delivery_count += 1
        self.state.delivery_profit += profit
        self.state.total_credits += int(event.get("TotalSale", sell_price * count))
        self.state.last_commodity = commodity

        self.state.last_delivery_system = self.state.system or "Unknown"
        self.state.last_delivery_station = self.state.station or "Unknown"
        self.state.last_delivery_market_id = str(event.get("MarketID", self.state.market_id or "Unknown"))
        self.state.last_delivery_type = "Market Sell"

        self.send_to_unta_database("delivery", {
            "cmdr": self.state.cmdr or "Unknown",
            "commodity": commodity,
            "tons": count,
            "sellPrice": sell_price,
            "buyPrice": buy_price,
            "profit": profit,
            "destinationSystem": self.state.last_delivery_system,
            "destinationStation": self.state.last_delivery_station,
            "marketId": self.state.last_delivery_market_id,
            "type": self.state.last_delivery_type,
            "timestamp": event.get("timestamp", datetime.utcnow().isoformat())
        })

        self.add_activity(f"+{count}t {commodity} sold ({profit:+,} CR)")
        self.update_delivery_tracker_ui()

    def update_delivery_tracker_ui(self):
        self.delivery_summary_card.update_value("Session Delivered", f"{self.state.delivery_tons:,} t")
        self.delivery_summary_card.update_value("Deliveries", str(self.state.delivery_count))
        self.delivery_summary_card.update_value("Profit / Loss", f"{self.state.delivery_profit:+,} CR")
        self.delivery_summary_card.update_value("Last Commodity", self.state.last_commodity)

        self.delivery_location_card.update_value("System", self.state.last_delivery_system)
        self.delivery_location_card.update_value("Station", self.state.last_delivery_station)
        self.delivery_location_card.update_value("Market ID", self.state.last_delivery_market_id)
        self.delivery_location_card.update_value("Type", self.state.last_delivery_type)

        self.delivery_source_card.update_value("System", self.state.last_source_system)
        self.delivery_source_card.update_value("Station", self.state.last_source_station)
        self.delivery_source_card.update_value("Market ID", self.state.last_source_market_id)

        if isinstance(self.state.last_source_buy_price, int):
            buy_price_text = f"{self.state.last_source_buy_price:,} CR"
        else:
            buy_price_text = str(self.state.last_source_buy_price)

        self.delivery_source_card.update_value("Buy Price", buy_price_text)

    def extract_rescue_passengers(self, event):
        text_fields = [
            event.get("LocalisedName", ""),
            event.get("Name_Localised", ""),
            event.get("Name", ""),
        ]

        combined = " ".join(str(t) for t in text_fields)

        # Try to extract any number before known words
        match = re.search(
            r"(\d+)\s+(Tourists|Passengers|Refugees|Evacuees|Civilians|Politicians)",
            combined,
            re.IGNORECASE
        )

        if match:
            return int(match.group(1))

        # fallback: grab any number if wording changes
        fallback = re.search(r"(\d+)", combined)
        if fallback:
            return int(fallback.group(1))

        return 0

    def handle_rescue_mission_completed(self, event):
        mission_id = str(event.get("MissionID", ""))

        if mission_id and mission_id in self.state.logged_rescue_missions:
            print(f"[RESCUE] Duplicate mission ignored: {mission_id}")
            return

        passengers = self.extract_rescue_passengers(event)

        if passengers <= 0:
            return

        if mission_id:
            self.state.logged_rescue_missions.add(mission_id)
            self.config["logged_rescue_missions"] = list(self.state.logged_rescue_missions)
            save_config(self.config)

        reward = int(event.get("Reward", 0))

        destination = (
            event.get("DestinationStation")
            or event.get("DestinationSystem")
            or self.state.station
            or "Unknown"
        )

        mission_name = (
            event.get("LocalisedName")
            or event.get("Name_Localised")
            or event.get("Name")
            or "Rescue Mission"
        )

        self.state.rescue_passengers += passengers
        self.state.rescue_missions += 1
        self.state.rescue_credits += reward
        self.state.total_credits += reward
        self.state.total_passengers += passengers

        self.state.last_rescue_passengers = passengers
        self.state.last_rescue_reward = reward
        self.state.last_rescue_destination = destination
        self.state.last_rescue_mission = mission_name

        self.send_to_unta_database("rescue", {
            "passengers": passengers,
            "reward": reward,
            "destinationStation": event.get("DestinationStation", ""),
            "destinationSystem": event.get("DestinationSystem", ""),
            "missionId": mission_id or "Unknown",
            "timestamp": event.get("timestamp", datetime.now(timezone.utc).isoformat())
        })

        self.add_activity(f"+{passengers} passengers rescued ({reward:,} CR)")
        self.update_rescue_tracker_ui()

    def handle_mining_refined(self, event):
        commodity = event.get("Type_Localised") or event.get("Type", "Unknown")

        self.state.mining_tons += 1
        self.state.mining_refines += 1
        self.state.last_mining_commodity = commodity
        self.state.last_mining_system = self.state.system or "Unknown"
        self.state.last_mining_body = self.state.body or "Unknown"

        self.send_to_unta_database("mining", {
            "commodity": commodity,
            "tons": 1,
            "system": self.state.last_mining_system,
            "body": self.state.last_mining_body,
            "eventType": "MiningRefined",
            "timestamp": event.get("timestamp", datetime.now(timezone.utc).isoformat())
        })

        self.add_activity(f"+1t {commodity} refined")
        self.update_mining_tracker_ui()

    def update_rescue_tracker_ui(self):
        if self.state.rescue_missions > 0:
            average = self.state.rescue_passengers / self.state.rescue_missions
        else:
            average = 0

        self.rescue_summary_card.update_value("Passengers Rescued", f"{self.state.rescue_passengers:,}")
        self.rescue_summary_card.update_value("Rescue Missions", str(self.state.rescue_missions))
        self.rescue_summary_card.update_value("Credits Earned", f"{self.state.rescue_credits:,} CR")
        self.rescue_summary_card.update_value("Average Pax / Mission", f"{average:.1f}")

        self.rescue_last_card.update_value("Passengers", str(self.state.last_rescue_passengers))
        self.rescue_last_card.update_value("Reward", f"{self.state.last_rescue_reward:,} CR")
        self.rescue_last_card.update_value("Destination", self.state.last_rescue_destination)
        self.rescue_last_card.update_value("Mission", self.state.last_rescue_mission)

    def update_mining_tracker_ui(self):
        self.mining_summary_card.update_value("Tons Refined", f"{self.state.mining_tons:,} t")
        self.mining_summary_card.update_value("Refine Events", str(self.state.mining_refines))
        self.mining_summary_card.update_value("Last Commodity", self.state.last_mining_commodity)

        self.mining_location_card.update_value("System", self.state.last_mining_system)
        self.mining_location_card.update_value("Body", self.state.last_mining_body)

    def update_combat_tracker_ui(self):
        self.combat_summary_card.update_value("Kills", str(self.state.combat_kills))
        self.combat_summary_card.update_value("Kill Bonds", str(self.state.combat_bonds))
        self.combat_summary_card.update_value("Credits Earned", f"{self.state.combat_credits:,} CR")

        self.combat_last_card.update_value("Type", self.state.last_combat_type)
        self.combat_last_card.update_value("Victim Faction", self.state.last_combat_victim_faction)
        self.combat_last_card.update_value("Reward", f"{self.state.last_combat_reward:,} CR")
        self.combat_last_card.update_value("System", self.state.last_combat_system)

    def update_database_panel(self, status):
        self.state.db_status = status
        self.state.db_last_sent = datetime.now().strftime("%H:%M:%S")

        self.database_card.update_value("Status", status)
        self.database_card.update_value("Last Sent", self.state.db_last_sent)

        label = self.database_card.labels["Status"]

        if "success" in status.lower():
            colour = "#4CAF50"  # green
        elif "failed" in status.lower():
            colour = "#F44336"  # red
        else:
            colour = "#FFC107"  # yellow

        label.setStyleSheet(f"""
            background-color: #0b1220;
            border: 1px solid #1f2a3a;
            border-radius: 8px;
            padding: 6px;
            color: {colour};
            font-weight: bold;
        """)

    def update_settings_ui(self):
        if not hasattr(self, "settings_status_card"):
            return

        journal_folder = self.config.get("journal_folder", "")
        inara_key = self.config.get("inara_api_key", "")
        google_url = self.config.get("google_script_url", "")
        google_secret = self.config.get("google_secret_key", "")

        self.settings_status_card.update_value(
            "Journal Folder",
            "Set" if journal_folder else "Not set"
        )

        self.settings_status_card.update_value(
            "Inara API Key",
            "Set" if inara_key else "Not set"
        )

        self.settings_status_card.update_value(
            "Google Script URL",
            "Set" if google_url else "Not set"
        )

        self.settings_status_card.update_value(
            "Google Secret Key",
            "Set" if google_secret else "Not set"
        )

    def handle_bounty(self, event):
        reward = int(event.get("TotalReward", event.get("Reward", 0)))

        self.state.combat_kills += 1
        self.state.combat_credits += reward
        self.state.total_credits += reward
        self.state.total_combat_credits += reward
        self.state.last_combat_type = "Bounty"
        self.state.last_combat_reward = reward
        self.state.last_combat_system = self.state.system or "Unknown"

        victim_faction = "Unknown"

        rewards = event.get("Rewards", [])
        if rewards and isinstance(rewards, list):
            victim_faction = rewards[0].get("Faction", "Unknown")

        self.state.last_combat_victim_faction = victim_faction

        self.send_to_unta_database("combat", {
            "eventType": "Bounty",
            "reward": reward,
            "victimFaction": victim_faction,
            "system": self.state.last_combat_system,
            "timestamp": event.get("timestamp", datetime.now(timezone.utc).isoformat())
        })

        self.add_activity(f"+{reward:,} CR {self.state.last_combat_type}")
        self.update_combat_tracker_ui()

    def handle_faction_kill_bond(self, event):
        reward = int(event.get("Reward", 0))
        victim_faction = event.get("VictimFaction", "Unknown")

        self.state.combat_kills += 1
        self.state.combat_bonds += 1
        self.state.combat_credits += reward
        self.state.total_credits += reward
        self.state.total_combat_credits += reward
        self.state.last_combat_type = "Faction Kill Bond"
        self.state.last_combat_victim_faction = victim_faction
        self.state.last_combat_reward = reward
        self.state.last_combat_system = self.state.system or "Unknown"

        self.send_to_unta_database("combat", {
            "eventType": "FactionKillBond",
            "reward": reward,
            "victimFaction": victim_faction,
            "system": self.state.last_combat_system,
            "timestamp": event.get("timestamp", datetime.now(timezone.utc).isoformat())
        })

        self.add_activity(f"+{reward:,} CR {self.state.last_combat_type}")
        self.update_combat_tracker_ui()

    def send_to_unta_database(self, database_type, payload):
        url = self.config.get("google_script_url", "").strip()
        secret = self.config.get("google_secret_key", "").strip()

        if not url or not secret:
            return

        payload["secret"] = secret
        payload["databaseType"] = database_type
        payload["cmdr"] = self.state.cmdr
        payload["timestamp"] = payload.get("timestamp", datetime.now(timezone.utc).isoformat())

        try:
            response = requests.post(url, json=payload, timeout=10)
            print(f"UNTA DB response: {response.text}")

            self.update_database_panel("Success")
        except Exception as e:
            self.update_database_panel("Failed")

    def send_rescue_to_google_sheet(self, event, passengers):
        url = self.config.get("google_script_url", "").strip()
        secret = self.config.get("google_secret_key", "").strip()

        if not url or not secret:
            return

        payload = {
            "secret": secret,
            "timestamp": event.get("timestamp", ""),
            "cmdr": self.state.cmdr,
            "passengers": passengers,
            "reward": event.get("Reward", 0),
            "destinationStation": event.get("DestinationStation", ""),
            "destinationSystem": event.get("DestinationSystem", ""),
            "missionId": event.get("MissionID", "")
        }

        try:
            response = requests.post(url, json=payload, timeout=10)
            print(f"Google Sheets response: {response.text}")
        except Exception as e:
            print(f"Google Sheets send failed: {e}")
    
    # Dev Buttons

    def send_test_delivery(self):
        from datetime import datetime

        self.send_to_unta_database("delivery", {
            "cmdr": self.state.cmdr or "TEST_CMDR",
            "commodity": "Test Commodity",
            "tons": 10,
            "sellPrice": 5000,
            "buyPrice": 3000,
            "profit": 20000,
            "destinationSystem": self.state.system or "Test System",
            "destinationStation": self.state.station or "Test Station",
            "marketId": self.state.market_id or "TEST_MARKET",
            "type": "Test Delivery",
            "timestamp": datetime.utcnow().isoformat()
        })

        self.add_activity("+10t Test Commodity sold (+20,000 CR)")

    def send_test_rescue(self):
        from datetime import datetime

        self.send_to_unta_database("rescue", {
            "cmdr": self.state.cmdr or "TEST_CMDR",
            "passengers": 180,
            "reward": 1200000,
            "destinationStation": self.state.station or "Test Station",
            "destinationSystem": self.state.system or "Test System",
            "missionId": f"TEST_MISSION_{datetime.utcnow().timestamp()}",
            "timestamp": datetime.utcnow().isoformat()
        })

        self.add_activity("+180 passengers rescued (1,200,000 CR)")
 
    def send_test_mining(self):
        from datetime import datetime

        self.send_to_unta_database("mining", {
            "cmdr": self.state.cmdr or "TEST_CMDR",
            "commodity": "Test Painite",
            "tons": 1,
            "system": self.state.system or "Test System",
            "body": self.state.body or "Test Body",
            "eventType": "Test Mining",
            "timestamp": datetime.utcnow().isoformat()
        })

        self.add_activity("+1t Test Painite refined")

    def send_test_combat(self):
        from datetime import datetime

        self.send_to_unta_database("combat", {
            "cmdr": self.state.cmdr or "TEST_CMDR",
            "eventType": "Test Combat",
            "reward": 250000,
            "victimFaction": "Test Pirates",
            "system": self.state.system or "Test System",
            "timestamp": datetime.utcnow().isoformat()
        })
    
        self.add_activity("+250,000 CR Test Combat")

    # Dev Button Ends
    
    def update_inara_panel(self, status=None):
        if status is not None:
            self.state.inara_status = status

        remaining = self.get_inara_cooldown_remaining()
        status = self.state.inara_status.lower()

        if "connected" in status:
            colour = "#4CAF50"  # green
        elif "cooldown" in status or "waiting" in status:
            colour = "#FFC107"  # yellow
        else:
            colour = "#F44336"  # red

        label = self.inara_card.labels["Status"]
        label.setText(self.state.inara_status)
        label.setStyleSheet(f"""
            background-color: #0b1220;
            border: 1px solid #1f2a3a;
            border-radius: 8px;
            padding: 6px;
            color: {colour};
            font-weight: bold;
        """)
        
        self.inara_card.update_value("Last Upload", self.state.inara_last_upload)

        if remaining > 0:
            self.inara_card.update_value("Cooldown", f"{remaining}s")
        else:
            self.inara_card.update_value("Cooldown", "Ready")
        # --- Button state handling ---
        if hasattr(self, "send_inara_button"):
            if remaining > 0:
                self.send_inara_button.setEnabled(False)
                self.send_inara_button.setText(f"Send to Inara ({remaining}s)")
            else:
                self.send_inara_button.setEnabled(True)
                self.send_inara_button.setText("Send to Inara")

    def update_dashboard_ui(self):
        self.commander_card.update_value("CMDR", self.state.cmdr or "Not detected")
        self.commander_card.update_value("Suit", self.state.suit or "Not detected")
        self.commander_card.update_value("Ship", self.state.ship or "Not detected")
        self.commander_card.update_value("Ship Name", self.state.ship_name or "Not detected")
        self.commander_card.update_value("Status", "Journal active")

        credits_text = f"{self.state.total_credits:,} CR"
        self.summary_credits.update_value("Current", credits_text)

        cargo_text = f"{self.state.cargo_used} / {self.state.cargo_capacity} t"
        self.summary_cargo.update_value("Current", cargo_text)

        fuel = self.state.fuel
        capacity = self.state.fuel_capacity if self.state.fuel_capacity > 0 else 0

        if capacity > 0 and fuel > capacity:
            fuel = capacity
            self.state.fuel = capacity

        if capacity > 0:
            percent = (fuel / capacity) * 100
            fuel_text = f"{fuel:.2f} / {capacity:.2f} t ({percent:.0f}%)"
        else:
            fuel_text = f"{fuel:.2f} t"

        self.summary_fuel.update_value("Current", fuel_text)

        self.location_card.update_value("System", self.state.system or "Not detected")
        self.location_card.update_value("Station", self.state.station or "Not docked")
        self.location_card.update_value("Body", self.state.body or "Unknown")
        self.location_card.update_value("Docked", "Yes" if self.state.docked else "No")

        self.session_card.update_value("Jumps", str(self.state.session_jumps))
        self.session_card.update_value("Distance", f"{self.state.session_ly:.2f} LY")
        self.session_card.update_value("Systems Visited", str(len(self.state.visited_systems)))

    def update_profile_ui(self):
        cmdr = self.state.cmdr or "Not detected"

        if cmdr != "Not detected":
            self.state.welcome_message = f"Welcome back, CMDR {cmdr}"
        else:
            self.state.welcome_message = "Welcome, CMDR"

        self.profile_welcome_label.setText(self.state.welcome_message)

        self.profile_commander_card.update_value("CMDR", cmdr)
        self.profile_commander_card.update_value("Ship", self.state.ship or "Not detected")
        self.profile_commander_card.update_value("Suit", self.state.suit or "Not detected")

        self.profile_squadron_card.update_value("Squadron", self.state.squadron_name)
        self.profile_squadron_card.update_value("Rank", self.state.squadron_rank)

        if self.state.is_unta_member:
            status = "UNTA Member"
        elif self.state.squadron_name not in ("Not detected", "None", ""):
            status = "External Squadron"
        else:
            status = "No Squadron Detected"

        self.profile_squadron_card.update_value("UNTA Status", status)

    def get_inara_cooldown_remaining(self):
        if not self.state.last_inara_upload:
            return 0

        elapsed = (datetime.now(timezone.utc) - self.state.last_inara_upload).total_seconds()
        remaining = INARA_COOLDOWN_SECONDS - int(elapsed)

        return max(0, remaining)

    def build_inara_payload(self):
        event_data = {
            "starsystemName": self.state.system,
        }

        if self.state.station and self.state.station != "Not docked":
            event_data["stationName"] = self.state.station

        if self.state.market_id:
            event_data["marketID"] = self.state.market_id

        return {
            "header": {
                "appName": APP_NAME,
                "appVersion": APP_VERSION,
                "isBeingDeveloped": True,
                "APIkey": self.config.get("inara_api_key", "").strip(),
                "commanderName": self.state.cmdr,
            },
            "events": [
                {
                    "eventName": "setCommanderTravelLocation",
                    "eventTimestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "eventData": event_data,
                }
            ],
        }

    def send_data_to_inara(self, manual=False):
        api_key = self.config.get("inara_api_key", "").strip()

        if not api_key:
            if manual:
                QMessageBox.warning(
                    self,
                    "Inara API Key Missing",
                    "Please add your Inara API key first via Settings → Inara API Key."
                )
            return

        if not self.state.cmdr or self.state.cmdr == "Not detected":
            if manual:
                QMessageBox.warning(
                    self,
                    "Commander Not Detected",
                    "UNTA Nexus has not detected your CMDR name yet."
                )
            return

        if not self.state.system or self.state.system == "Not detected":
            if manual:
                QMessageBox.warning(
                    self,
                    "System Not Detected",
                    "UNTA Nexus has not detected your current system yet."
                )
            return

        remaining = self.get_inara_cooldown_remaining()
        if remaining > 0:
            message = f"Inara cooldown active: {remaining}s remaining"
            self.update_inara_panel("Cooldown active")
            self.statusBar().showMessage(message)

            if manual:
                QMessageBox.information(self, "Inara Cooldown", message)

            return

        payload = self.build_inara_payload()

        try:
            response = requests.post(INARA_API_URL, json=payload, timeout=15)
            response.raise_for_status()
            data = response.json()

            print(json.dumps(data, indent=2))

            header_status = data.get("header", {}).get("eventStatus")
            event_response = data.get("events", [{}])[0]
            event_status = event_response.get("eventStatus")
            event_text = event_response.get("eventStatusText", "")

            if header_status == 200 and event_status in (200, 202):
                self.state.last_inara_upload = datetime.now(timezone.utc)
                self.state.inara_last_upload = datetime.now().strftime("%H:%M:%S")
                self.state.last_inara_system = self.state.system
                self.state.last_inara_station = self.state.station

                message = "Uploaded location to Inara"
                self.add_activity("📡 Inara updated")
                self.update_inara_panel("Connected")
                self.statusBar().showMessage(message)

                if manual:
                    QMessageBox.information(self, "Inara Upload Successful", message)


                return

            if header_status == 400 and "no access allowed" in str(data).lower():
                message = "Inara app access not authorised"
            else:
                message = f"Inara upload failed: header {header_status}, event {event_status} {event_text}"

            self.update_inara_panel(message)
            self.statusBar().showMessage(message)

        except requests.exceptions.RequestException as e:
            message = f"Inara network error: {e}"
            self.statusBar().showMessage("Inara network error")

            if manual:
                QMessageBox.critical(self, "Inara Network Error", message)

        except Exception as e:
            message = f"Unexpected Inara error: {e}"
            self.statusBar().showMessage("Unexpected Inara error")

            if manual:
                QMessageBox.critical(self, "Inara Error", message)

    def manual_send_to_inara(self):
        remaining = self.get_inara_cooldown_remaining()

        if remaining > 0:
            QMessageBox.information(
                self,
                "Inara Cooldown",
                f"Please wait {remaining} seconds before sending to Inara again."
            )
            self.update_inara_panel(f"Cooldown: {remaining}s remaining")
            return

        self.send_data_to_inara(manual=True)
    
    def build_menu(self):
        menu_bar = QMenuBar(self)

        file_menu = menu_bar.addMenu("File")

        reset_action = file_menu.addAction("Reset Session")
        reset_action.triggered.connect(self.reset_session)

        exit_action = file_menu.addAction("Exit")
        exit_action.triggered.connect(self.close)

        settings_menu = menu_bar.addMenu("Settings")

        inara_action = settings_menu.addAction("Inara API Key")
        inara_action.triggered.connect(self.set_inara_api_key)

        google_url_action = settings_menu.addAction("Google Script URL")
        google_url_action.triggered.connect(self.set_google_script_url)

        google_secret_action = settings_menu.addAction("Google Secret Key")
        google_secret_action.triggered.connect(self.set_google_secret_key)

        journal_action = settings_menu.addAction("Journal Folder")
        journal_action.triggered.connect(self.set_journal_folder)

        tools_menu = menu_bar.addMenu("Tools")

        force_scan_action = tools_menu.addAction("Force Journal Scan")
        force_scan_action.triggered.connect(self.force_journal_scan)

        send_inara_action = tools_menu.addAction("Send Data to Inara")
        send_inara_action.triggered.connect(self.manual_send_to_inara)

        help_menu = menu_bar.addMenu("Help")

        about_action = help_menu.addAction("About UNTA Nexus")
        about_action.triggered.connect(self.show_about)

        self.setMenuBar(menu_bar)

    def build_ui(self):
        central = QWidget()
        root_layout = QHBoxLayout()
        root_layout.setContentsMargins(0, 0, 0, 0)

        self.sidebar = QFrame()
        self.sidebar.setFixedWidth(160)
        self.sidebar.setStyleSheet("""
            QFrame {
                background-color: #070b10;
                border-right: 1px solid #1f2937;
            }

            QPushButton {
                background-color: transparent;
                color: #9ca3af;
                border: none;
                border-radius: 10px;
                padding: 10px;
                margin: 4px 8px;
                text-align: left;
                font-size: 13px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #111827;
                color: #e6edf3;
            }

            QPushButton:checked {
                background-color: #1f6feb;
                color: white;
                border-left: 4px solid #7dd3fc;
            }
        """)

        sidebar_layout = QVBoxLayout()
        sidebar_layout.setContentsMargins(0, 10, 0, 10)

        app_title = QLabel("UNTA\nNEXUS")
        app_title.setAlignment(Qt.AlignCenter)
        app_title.setStyleSheet("""
            color: #7dd3fc;
            font-size: 24px;
            font-weight: bold;
            padding: 18px;
            letter-spacing: 2px;
        """)
        sidebar_layout.addWidget(app_title)

        self.dashboard_button = QPushButton("🏠 Dashboard")
        self.profile_button = QPushButton("👤 Commander\nProfile")
        self.delivery_button = QPushButton("📦 Delivery\nTracker")
        self.rescue_button = QPushButton("🛟 Rescue\nTracker")
        self.mining_button = QPushButton("⛏️ Mining\nTracker")
        self.combat_button = QPushButton("⚔️ Combat\nTracker")
        self.settings_button = QPushButton("⚙️ Settings")

        self.nav_buttons = [
            self.dashboard_button,
            self.profile_button,
            self.delivery_button,
            self.rescue_button,
            self.mining_button,
            self.combat_button,
            self.settings_button,
        ]

        for button in self.nav_buttons:
            button.setCheckable(True)
            button.setMinimumHeight(48)
            sidebar_layout.addWidget(button)

        sidebar_layout.addStretch()
        self.sidebar.setLayout(sidebar_layout)

        self.pages = QStackedWidget()

        self.dashboard_page = self.build_dashboard_page()
        self.profile_page = self.build_profile_page()
        self.delivery_page = self.build_delivery_page()
        self.rescue_page = self.build_rescue_page()
        self.mining_page = self.build_mining_page()
        self.combat_page = self.build_combat_page()
        self.settings_page = self.build_settings_page()

        self.pages.addWidget(self.dashboard_page)
        self.pages.addWidget(self.profile_page)
        self.pages.addWidget(self.delivery_page)
        self.pages.addWidget(self.rescue_page)
        self.pages.addWidget(self.mining_page)
        self.pages.addWidget(self.combat_page)
        self.pages.addWidget(self.settings_page)

        self.dashboard_button.clicked.connect(lambda: self.switch_page(0))
        self.profile_button.clicked.connect(lambda: self.switch_page(1))
        self.delivery_button.clicked.connect(lambda: self.switch_page(2))
        self.rescue_button.clicked.connect(lambda: self.switch_page(3))
        self.mining_button.clicked.connect(lambda: self.switch_page(4))
        self.settings_button.clicked.connect(lambda: self.switch_page(6))

        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(self.pages)

        central.setLayout(root_layout)
        self.setCentralWidget(central)

        self.switch_page(0)

    def switch_page(self, index):
        self.pages.setCurrentIndex(index)

        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)

    def build_dashboard_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()
        main_layout.setSpacing(12)

        title = QLabel("Dashboard")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Elite Dangerous Squadron Companion Tool")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        summary_layout = QGridLayout()
        summary_layout.setSpacing(10)

        self.summary_credits = InfoCard("💰 Credits", [("Current", "0 CR")])
        self.summary_cargo = InfoCard("📦 Cargo", [("Current", "0 / 0 t")])
        self.summary_fuel = InfoCard("⛽ Fuel", [("Current", "0.00 t")])

        summary_styles = {
            self.summary_credits: "#22c55e",
            self.summary_cargo: "#38bdf8",
            self.summary_fuel: "#f59e0b",
        }

        for card, colour in summary_styles.items():
            card.setStyleSheet(f"""
                QGroupBox {{
                    background-color: #111827;
                    border: 1px solid {colour};
                    border-radius: 14px;
                    margin-top: 18px;
                    padding: 14px;
                    font-weight: bold;
                    color: {colour};
                }}

                QGroupBox::title {{
                    subcontrol-origin: margin;
                    subcontrol-position: top left;
                    padding: 4px 10px;
                    background-color: #0b0f14;
                    border-radius: 8px;
                    color: {colour};
                }}
            """)
            card.setMaximumHeight(90)

        summary_layout.addWidget(self.summary_credits, 0, 0)
        summary_layout.addWidget(self.summary_cargo, 0, 1)
        summary_layout.addWidget(self.summary_fuel, 0, 2)

        grid = QGridLayout()

        self.commander_card = InfoCard("Commander & Ship", [
            ("CMDR", "Not detected"),
            ("Suit", "Not detected"),
            ("Ship", "Not detected"),
            ("Ship Name", "Not detected"),
            ("Status", "Waiting for journal"),
        ])

        self.location_card = InfoCard("Location", [
            ("System", "Not detected"),
            ("Station", "Not docked"),
            ("Body", "Unknown"),
            ("Docked", "Unknown"),
        ])

        self.session_card = InfoCard("Session Stats", [
            ("Session Time", "00:00:00"),
            ("Jumps", "0"),
            ("Distance", "0.00 LY"),
            ("Systems Visited", "0"),
        ])

        self.inara_card = InfoCard("Inara", [
            ("Status", "Not connected"),
            ("Last Upload", "Never"),
            ("Cooldown", "Ready"),
        ])

        self.database_card = InfoCard("Database", [
            ("Status", "Not connected"),
            ("Last Sent", "Never"),
        ])

        self.activity_card = QGroupBox("Activity Feed")
        activity_layout = QVBoxLayout()

        self.activity_labels = []

        for _ in range(5):
            label = QLabel("")
            label.setStyleSheet("""
                background-color: #0b1220;
                border-radius: 6px;
                padding: 6px;
                color: #9ca3af;
            """)
            activity_layout.addWidget(label)
            self.activity_labels.append(label)

        self.activity_card.setLayout(activity_layout)

        grid.addWidget(self.commander_card, 0, 0, 1, 2)
        grid.addWidget(self.location_card, 1, 0)
        grid.addWidget(self.session_card, 1, 1)
        grid.addWidget(self.inara_card, 2, 0, 1, 2)
        grid.addWidget(self.database_card, 3, 0, 1, 2)
        grid.addWidget(self.activity_card, 4, 0, 1, 2)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addLayout(summary_layout)
        main_layout.addLayout(grid)

        button_layout = QHBoxLayout()

        self.reset_jumps_button = QPushButton("Reset Jumps / LY")
        self.reset_jumps_button.clicked.connect(self.reset_jump_stats)

        self.send_inara_button = QPushButton("Send to Inara")
        self.send_inara_button.clicked.connect(self.manual_send_to_inara)

        button_layout.addWidget(self.reset_jumps_button)
        button_layout.addWidget(self.send_inara_button)
        button_layout.addStretch()

        main_layout.addLayout(button_layout)

        content = QWidget()
        content.setLayout(main_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        scroll.setFrameShape(QFrame.NoFrame)

        page_layout = QVBoxLayout()
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)

        page.setLayout(page_layout)
        return page

    def build_profile_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()

        title = QLabel("Commander Profile")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Commander identity, squadron status, and rank detection")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        self.profile_welcome_label = QLabel("Welcome, CMDR")
        self.profile_welcome_label.setAlignment(Qt.AlignCenter)
        self.profile_welcome_label.setStyleSheet("font-size: 22px; font-weight: bold; padding: 15px;")

        grid = QGridLayout()
        grid.setVerticalSpacing(12)
        grid.setHorizontalSpacing(12)
        grid.setContentsMargins(10, 10, 10, 10)

        self.profile_commander_card = InfoCard("Commander", [
            ("CMDR", "Not detected"),
            ("Ship", "Not detected"),
            ("Suit", "Not detected"),
        ])

        self.profile_squadron_card = InfoCard("Squadron", [
            ("Squadron", "Not detected"),
            ("Rank", "Not detected"),
            ("UNTA Status", "Unknown"),
        ])

        grid.addWidget(self.profile_commander_card, 0, 0)
        grid.addWidget(self.profile_squadron_card, 0, 1)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addWidget(self.profile_welcome_label)
        main_layout.addLayout(grid)
        main_layout.addStretch()

        page.setLayout(main_layout)
        return page

    def build_delivery_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()

        title = QLabel("Delivery Tracker")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Track commodities, deliveries, market IDs, and session totals")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        grid = QGridLayout()

        self.delivery_summary_card = InfoCard("Delivery Summary", [
            ("Session Delivered", "0 t"),
            ("Deliveries", "0"),
            ("Profit / Loss", "0 CR"),
            ("Last Commodity", "None"),
        ])

        self.delivery_location_card = InfoCard("Last Delivery Location", [
            ("System", "None"),
            ("Station", "None"),
            ("Market ID", "None"),
            ("Type", "None"),
        ])

        self.delivery_source_card = InfoCard("Last Known Source", [
            ("System", "Unknown"),
            ("Station", "Unknown"),
            ("Market ID", "Unknown"),
            ("Buy Price", "Unknown"),
        ])

        self.delivery_notes_card = InfoCard("Tracker Status", [
            ("Status", "Waiting for delivery events"),
            ("Database", "Local only"),
            ("Export", "Not configured"),
            ("Mode", "Session tracking"),
        ])

        grid.addWidget(self.delivery_summary_card, 0, 0)
        grid.addWidget(self.delivery_location_card, 0, 1)
        grid.addWidget(self.delivery_source_card, 1, 0)
        grid.addWidget(self.delivery_notes_card, 1, 1)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addLayout(grid)

        # --- Reset button ---
        button_layout = QHBoxLayout()

        self.reset_delivery_button = QPushButton("Reset Deliveries")
        self.reset_delivery_button.clicked.connect(self.reset_delivery_stats)

        button_layout.addWidget(self.reset_delivery_button)

        self.delivery_test_button = QPushButton("Test Delivery Send")
        self.delivery_test_button.clicked.connect(self.send_test_delivery)
        button_layout.addWidget(self.delivery_test_button)

        button_layout.addStretch()

        main_layout.addLayout(button_layout)

        main_layout.addStretch()
        
        page.setLayout(main_layout)
        return page

    def build_rescue_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()

        title = QLabel("Rescue Tracker")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Track evacuation passengers rescued from completed missions")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        grid = QGridLayout()

        self.rescue_summary_card = InfoCard("Rescue Summary", [
            ("Passengers Rescued", "0"),
            ("Rescue Missions", "0"),
            ("Credits Earned", "0 CR"),
            ("Average Pax / Mission", "0"),
        ])

        self.rescue_last_card = InfoCard("Last Rescue", [
            ("Passengers", "0"),
            ("Reward", "0 CR"),
            ("Destination", "Unknown"),
            ("Mission", "None"),
        ])

        grid.addWidget(self.rescue_summary_card, 0, 0)
        grid.addWidget(self.rescue_last_card, 0, 1)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addLayout(grid)

        button_layout = QHBoxLayout()

        self.reset_rescue_button = QPushButton("Reset Rescue Stats")
        self.reset_rescue_button.clicked.connect(self.reset_rescue_stats)

        self.rescue_test_button = QPushButton("Test Rescue Send")
        self.rescue_test_button.clicked.connect(self.send_test_rescue)

        button_layout.addWidget(self.reset_rescue_button)
        button_layout.addWidget(self.rescue_test_button)
        button_layout.addStretch()

        main_layout.addLayout(button_layout)
        main_layout.addStretch()

        page.setLayout(main_layout)
        return page

    def build_mining_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()

        title = QLabel("Mining Tracker")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Track refined mining commodities and session totals")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        grid = QGridLayout()

        self.mining_summary_card = InfoCard("Mining Summary", [
            ("Tons Refined", "0 t"),
            ("Refine Events", "0"),
            ("Last Commodity", "None"),
        ])

        self.mining_location_card = InfoCard("Last Mining Location", [
            ("System", "Unknown"),
            ("Body", "Unknown"),
        ])

        grid.addWidget(self.mining_summary_card, 0, 0)
        grid.addWidget(self.mining_location_card, 0, 1)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addLayout(grid)

        button_layout = QHBoxLayout()

        self.reset_mining_button = QPushButton("Reset Mining Stats")
        self.reset_mining_button.clicked.connect(self.reset_mining_stats)

        self.mining_test_button = QPushButton("Test Mining Send")
        self.mining_test_button.clicked.connect(self.send_test_mining)

        button_layout.addWidget(self.reset_mining_button)
        button_layout.addWidget(self.mining_test_button)
        button_layout.addStretch()

        main_layout.addLayout(button_layout)
        main_layout.addStretch()

        page.setLayout(main_layout)
        return page

    def build_combat_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()

        title = QLabel("Combat Tracker")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Track bounty claims, combat bonds, kills, and credits")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        grid = QGridLayout()

        self.combat_summary_card = InfoCard("Combat Summary", [
            ("Kills", "0"),
            ("Kill Bonds", "0"),
            ("Credits Earned", "0 CR"),
        ])

        self.combat_last_card = InfoCard("Last Combat Event", [
            ("Type", "None"),
            ("Victim Faction", "Unknown"),
            ("Reward", "0 CR"),
            ("System", "Unknown"),
        ])

        grid.addWidget(self.combat_summary_card, 0, 0)
        grid.addWidget(self.combat_last_card, 0, 1)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addLayout(grid)

        button_layout = QHBoxLayout()

        self.reset_combat_button = QPushButton("Reset Combat Stats")
        self.reset_combat_button.clicked.connect(self.reset_combat_stats)

        self.combat_test_button = QPushButton("Test Combat Send")
        self.combat_test_button.clicked.connect(self.send_test_combat)

        button_layout.addWidget(self.reset_combat_button)
        button_layout.addWidget(self.combat_test_button)
        button_layout.addStretch()

        main_layout.addLayout(button_layout)
        main_layout.addStretch()

        page.setLayout(main_layout)
        return page

    def build_settings_page(self):
        page = QWidget()
        main_layout = QVBoxLayout()
        main_layout.setSpacing(12)
        self.settings_status_card = InfoCard("Current Configuration", [
            ("Journal Folder", "Not set"),
            ("Inara API Key", "Not set"),
            ("Google Script URL", "Not set"),
            ("Google Secret Key", "Not set"),
        ])

        title = QLabel("Settings")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        subtitle = QLabel("Configure UNTA Nexus, integrations, tools, and app options")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("font-size: 14px; color: grey; padding-bottom: 10px;")

        grid = QGridLayout()
        grid.setVerticalSpacing(12)
        grid.setHorizontalSpacing(12)

        integrations_card = QGroupBox("Integrations")
        integrations_layout = QVBoxLayout()

        self.settings_inara_button = QPushButton("Set Inara API Key")
        self.settings_inara_button.clicked.connect(self.set_inara_api_key)

        self.settings_google_url_button = QPushButton("Set Google Script URL")
        self.settings_google_url_button.clicked.connect(self.set_google_script_url)

        self.settings_google_secret_button = QPushButton("Set Google Secret Key")
        self.settings_google_secret_button.clicked.connect(self.set_google_secret_key)

        integrations_layout.addWidget(self.settings_inara_button)
        integrations_layout.addWidget(self.settings_google_url_button)
        integrations_layout.addWidget(self.settings_google_secret_button)
        integrations_card.setLayout(integrations_layout)

        app_card = QGroupBox("App")
        app_layout = QVBoxLayout()

        self.settings_journal_button = QPushButton("Set Journal Folder")
        self.settings_journal_button.clicked.connect(self.set_journal_folder)

        self.settings_reset_session_button = QPushButton("Reset Session")
        self.settings_reset_session_button.clicked.connect(self.reset_session)

        self.settings_exit_button = QPushButton("Exit UNTA Nexus")
        self.settings_exit_button.clicked.connect(self.close)

        app_layout.addWidget(self.settings_journal_button)
        app_layout.addWidget(self.settings_reset_session_button)
        app_layout.addWidget(self.settings_exit_button)
        app_card.setLayout(app_layout)

        tools_card = QGroupBox("Tools")
        tools_layout = QVBoxLayout()

        self.settings_force_scan_button = QPushButton("Force Journal Scan")
        self.settings_force_scan_button.clicked.connect(self.force_journal_scan)

        self.settings_send_inara_button = QPushButton("Send Data to Inara")
        self.settings_send_inara_button.clicked.connect(self.manual_send_to_inara)

        self.settings_update_button = QPushButton("Check for Updates")
        self.settings_update_button.clicked.connect(lambda: self.check_for_updates(manual=True))

        tools_layout.addWidget(self.settings_force_scan_button)
        tools_layout.addWidget(self.settings_send_inara_button)
        tools_layout.addWidget(self.settings_update_button)
        tools_card.setLayout(tools_layout)

        help_card = QGroupBox("Help")
        help_layout = QVBoxLayout()

        self.settings_about_button = QPushButton("About UNTA Nexus")
        self.settings_about_button.clicked.connect(self.show_about)

        help_layout.addWidget(self.settings_about_button)
        help_card.setLayout(help_layout)

        grid.addWidget(self.settings_status_card, 0, 0, 1, 2)
        grid.addWidget(integrations_card, 1, 0)
        grid.addWidget(app_card, 1, 1)
        grid.addWidget(tools_card, 2, 0)
        grid.addWidget(help_card, 2, 1)

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)
        main_layout.addLayout(grid)
        main_layout.addStretch()

        page.setLayout(main_layout)
        return page

    def build_placeholder_page(self, title_text, message_text):
        page = QWidget()
        layout = QVBoxLayout()

        title = QLabel(title_text)
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px; font-weight: bold; padding: 12px;")

        message = QLabel(message_text)
        message.setAlignment(Qt.AlignCenter)
        message.setStyleSheet("font-size: 15px; color: grey;")

        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(message)
        layout.addStretch()

        page.setLayout(layout)
        return page

    def start_journal_thread(self):
        if self.journal_thread:
            self.journal_thread.stop()

        self.journal_thread = JournalThread(self.signals, self.config["journal_folder"])
        self.journal_thread.start()

    def set_inara_api_key(self):
        current_key = self.config.get("inara_api_key", "")

        key, ok = QInputDialog.getText(
            self,
            "Inara API Key",
            "Enter your Inara API key:",
            text=current_key
        )

        if ok:
            self.config["inara_api_key"] = key.strip()
            save_config(self.config)
            QMessageBox.information(self, "Saved", "Inara API key saved.")
            self.update_settings_ui()

    def set_google_script_url(self):
        current_url = self.config.get("google_script_url", "")

        url, ok = QInputDialog.getText(
            self,
            "Google Script URL",
            "Paste your Google Apps Script Web App URL:",
            text=current_url
        )

        if ok:
            self.config["google_script_url"] = url.strip()
            save_config(self.config)
            QMessageBox.information(self, "Saved", "Google Script URL saved.")
            self.update_settings_ui()

    def set_google_secret_key(self):
        current_key = self.config.get("google_secret_key", "")

        key, ok = QInputDialog.getText(
            self,
            "Google Secret Key",
            "Enter your Google Script secret key:",
            text=current_key
        )

        if ok:
            self.config["google_secret_key"] = key.strip()
            save_config(self.config)
            QMessageBox.information(self, "Saved", "Google secret key saved.")
            self.update_settings_ui()

    def set_journal_folder(self):
        current_folder = self.config.get("journal_folder", str(DEFAULT_JOURNAL_FOLDER))

        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Elite Dangerous Journal Folder",
            current_folder
        )

        if folder:
            self.config["journal_folder"] = folder
            save_config(self.config)
            self.start_journal_thread()
            QMessageBox.information(self, "Saved", "Journal folder saved and watcher restarted.")
            self.update_settings_ui()

    def force_journal_scan(self):
        if self.journal_thread:
            self.journal_thread.reader.switch_to_latest_journal()

    def check_for_updates(self, manual=False):
        try:
            response = requests.get(UPDATE_CHECK_URL, timeout=10)
            response.raise_for_status()
            data = response.json()

            latest_version = data.get("latest_version", "").strip()
            download_url = data.get("download_url", "").strip()
            release_notes = data.get("release_notes", "").strip()

            if latest_version and latest_version != APP_VERSION:
                message = (
                    f"UNTA Nexus {latest_version} is available.\n\n"
                    f"Current version: {APP_VERSION}\n\n"
                    f"{release_notes}\n\n"
                    "Open download page?"
                )

                reply = QMessageBox.question(
                    self,
                    "Update Available",
                    message,
                    QMessageBox.Yes | QMessageBox.No
                )

                if reply == QMessageBox.Yes and download_url:
                    import webbrowser
                    webbrowser.open(download_url)

            elif manual:
                QMessageBox.information(
                    self,
                    "No Updates",
                    f"UNTA Nexus is up to date.\n\nCurrent version: {APP_VERSION}"
                )

        except Exception as e:
            if manual:
                QMessageBox.warning(
                    self,
                    "Update Check Failed",
                    f"Could not check for updates:\n\n{e}"
                )

    def show_about(self):
        QMessageBox.information(
            self,
            "About UNTA Nexus",
            "UNTA Nexus\n\nElite Dangerous Squadron Companion Tool\nBuilt for United Trade Alliance."
        )

    def reset_session(self):
        self.state.session_jumps = 0
        self.state.session_ly = 0.0
        self.state.visited_systems.clear()
        self.state.session_start = datetime.now()
        self.refresh_ui()
        self.update_session_timer()
        self.update_inara_panel()

        self.state.delivery_tons = 0
        self.state.delivery_count = 0
        self.state.delivery_profit = 0
        self.state.last_commodity = "None"

        self.state.last_source_system = "Unknown"
        self.state.last_source_station = "Unknown"
        self.state.last_source_market_id = "Unknown"
        self.state.last_source_buy_price = "Unknown"

        self.state.last_delivery_system = "None"
        self.state.last_delivery_station = "None"
        self.state.last_delivery_market_id = "None"
        self.state.last_delivery_type = "None"

        self.update_delivery_tracker_ui()

    def reset_jump_stats(self):
        self.state.session_jumps = 0
        self.state.session_ly = 0.0
        self.state.visited_systems.clear()
        self.refresh_ui()

    def reset_delivery_stats(self):
        self.state.delivery_tons = 0
        self.state.delivery_count = 0
        self.state.delivery_profit = 0
        self.state.last_commodity = "None"

        self.state.last_source_system = "Unknown"
        self.state.last_source_station = "Unknown"
        self.state.last_source_market_id = "Unknown"
        self.state.last_source_buy_price = "Unknown"

        self.state.last_delivery_system = "None"
        self.state.last_delivery_station = "None"
        self.state.last_delivery_market_id = "None"
        self.state.last_delivery_type = "None"

        self.refresh_ui()

    def reset_rescue_stats(self):
        self.state.rescue_passengers = 0
        self.state.rescue_missions = 0
        self.state.rescue_credits = 0
        self.state.last_rescue_passengers = 0
        self.state.last_rescue_reward = 0
        self.state.last_rescue_destination = "Unknown"
        self.state.last_rescue_mission = "None"

        self.refresh_ui()

    def reset_mining_stats(self):
        self.state.mining_tons = 0
        self.state.mining_refines = 0
        self.state.last_mining_commodity = "None"
        self.state.last_mining_system = "Unknown"
        self.state.last_mining_body = "Unknown"

        self.refresh_ui()

    def reset_combat_stats(self):
        self.state.combat_kills = 0
        self.state.combat_bonds = 0
        self.state.combat_credits = 0
        self.state.last_combat_type = "None"
        self.state.last_combat_victim_faction = "Unknown"
        self.state.last_combat_reward = 0
        self.state.last_combat_system = "Unknown"

        self.refresh_ui()

    def update_session_timer(self):
        elapsed = datetime.now() - self.state.session_start
        total_seconds = int(elapsed.total_seconds())

        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60

        self.session_card.update_value("Session Time",f"{hours:02}:{minutes:02}:{seconds:02}")

        self.update_inara_panel()

    def update_activity_feed_ui(self):
        if not hasattr(self, "activity_labels"):
            return

        for i, label in enumerate(self.activity_labels):
            if i < len(self.state.activity_feed):
                label.setText(self.state.activity_feed[i])
            else:
                label.setText("")

    def set_status(self, message):
        self.statusBar().showMessage(message)
        self.commander_card.update_value("Status", message)

    def handle_journal_event(self, event):
        event_type = event.get("event")
        is_live = event.get("_unta_live", False)

        self.process_journal_event(event)

        if event_type == "Commander":
            self.state.cmdr = event.get("Name", "Unknown")

        elif event_type == "SquadronStartup":
            self.state.squadron_name = event.get("SquadronName", "Not detected")
            raw_rank = event.get("CurrentRank", None)

            self.state.is_unta_member = (
                self.state.squadron_name.strip().lower() == "united trade alliance"
            )

            if self.state.is_unta_member and raw_rank is not None:
                self.state.squadron_rank = UNTA_RANK_NAMES.get(
                    int(raw_rank),
                    f"Unknown Rank ({raw_rank})"
                )
            elif raw_rank is not None:
                self.state.squadron_rank = f"Rank {raw_rank}"
            else:
                self.state.squadron_rank = "Not detected"

        elif event_type == "LoadGame":
            self.state.cmdr = event.get("Commander", self.state.cmdr)
            self.state.raw_ship = event.get("Ship", self.state.raw_ship)
            self.state.ship = format_ship_name(self.state.raw_ship)
            self.state.ship_name = event.get("ShipName", self.state.ship_name)
            self.state.ship_id = event.get("ShipID", self.state.ship_id)
            self.state.total_credits = int(event.get("Credits", self.state.total_credits))

            fuel_level = event.get("FuelLevel")
            if isinstance(fuel_level, dict):
                self.state.fuel = float(fuel_level.get("Main", self.state.fuel))
            elif fuel_level is not None:
                self.state.fuel = float(fuel_level)

        elif event_type == "Loadout":
            self.state.raw_ship = event.get("Ship", self.state.raw_ship)
            self.state.ship = format_ship_name(self.state.raw_ship)
            self.state.ship_name = event.get("ShipName", self.state.ship_name)
            self.state.ship_id = event.get("ShipID", self.state.ship_id)
            self.state.total_credits = int(event.get("Credits", self.state.total_credits))

            fuel_level = event.get("FuelLevel")

            if isinstance(fuel_level, dict):
                self.state.fuel = float(
                    fuel_level.get("Main")
                    or fuel_level.get("FuelMain")
                    or fuel_level.get("Value")
                    or self.state.fuel
                )
            elif fuel_level is not None:
                self.state.fuel = float(fuel_level)

            fuel_capacity = event.get("FuelCapacity")
            if isinstance(fuel_capacity, dict):
                self.state.fuel_capacity = float(
                    fuel_capacity.get("Main")
                    or fuel_capacity.get("Capacity")
                    or self.state.fuel_capacity
                )
            elif fuel_capacity is not None:
                self.state.fuel_capacity = float(fuel_capacity)

            if self.state.fuel_capacity > 0:
                if self.state.fuel <= 0 or self.state.fuel > self.state.fuel_capacity:
                    self.state.fuel = self.state.fuel_capacity

            self.state.cargo_capacity = int(event.get("CargoCapacity", self.state.cargo_capacity))

        elif event_type == "SuitLoadout":
            self.state.suit = format_suit_name(event.get("SuitName", self.state.suit))

        elif event_type == "Location":
            self.state.system = event.get("StarSystem", self.state.system)
            self.state.station = event.get("StationName", "Not docked")
            self.state.body = event.get("Body", "Unknown")
            self.state.docked = bool(event.get("Docked", False))
            self.state.market_id = event.get("MarketID", self.state.market_id)

            if self.state.system != "Not detected":
                self.state.visited_systems.add(self.state.system)

        elif event_type == "Docked":
            self.state.station = event.get("StationName", "Unknown station")
            self.state.market_id = event.get("MarketID", self.state.market_id)
            self.state.docked = True

            if is_live:
                location_changed = (
                    self.state.system != self.state.last_inara_system or
                    self.state.station != self.state.last_inara_station
                )

                if location_changed:
                    if self.get_inara_cooldown_remaining() == 0:
                        self.send_data_to_inara(manual=False)
                    else:
                        self.update_inara_panel("Waiting for cooldown")
                else:
                    self.update_inara_panel("Location unchanged")

        elif event_type == "Undocked":
            self.state.station = "Not docked"
            self.state.docked = False

        elif event_type == "FSDJump":
            self.state.system = event.get("StarSystem", self.state.system)
            self.state.station = "Not docked"
            self.state.docked = False

            fuel_used = event.get("FuelUsed")
            if fuel_used is not None:
                self.state.fuel = max(0, self.state.fuel - float(fuel_used))

            if self.state.system != "Not detected":
                self.state.visited_systems.add(self.state.system)

            if is_live:
                self.state.session_jumps += 1

                jump_distance = event.get("JumpDist")
                if jump_distance:
                    self.state.session_ly += float(jump_distance)

        elif event_type == "Cargo":
            self.state.cargo_used = int(event.get("Count", self.state.cargo_used))

        elif event_type == "FuelScoop":
            fuel = event.get("Total")
            if fuel is not None:
                self.state.fuel = float(fuel)

        elif event_type == "RefuelAll":
            fuel = event.get("Total") or event.get("FuelMain")
            if fuel is not None:
                self.state.fuel = float(fuel)

        elif event_type == "RefuelPartial":
            fuel = event.get("FuelMain")
            if fuel is not None:
                self.state.fuel = float(fuel)

        self.refresh_ui()

    def refresh_ui(self):
        self.commander_card.update_value("CMDR", self.state.cmdr)
        self.commander_card.update_value("Suit", self.state.suit)
        self.commander_card.update_value("Ship", self.state.ship)
        self.commander_card.update_value("Ship Name", self.state.ship_name)

        self.location_card.update_value("System", self.state.system)
        self.location_card.update_value("Station", self.state.station)
        self.location_card.update_value("Body", self.state.body)
        self.location_card.update_value("Docked", "Yes" if self.state.docked else "No")

        self.update_dashboard_ui()
        self.update_profile_ui()
        self.update_delivery_tracker_ui()
        self.update_rescue_tracker_ui()
        self.update_mining_tracker_ui()
        self.update_combat_tracker_ui()
        self.update_inara_panel()
        self.update_settings_ui()

        self.session_card.update_value("Jumps", str(self.state.session_jumps))
        self.session_card.update_value("Distance", f"{self.state.session_ly:.2f} LY")
        self.session_card.update_value("Systems Visited", str(len(self.state.visited_systems)))

    def closeEvent(self, event):
        if self.journal_thread:
            self.journal_thread.stop()
        event.accept()


app = QApplication(sys.argv)

window = MainWindow()
window.show()

app.exec()