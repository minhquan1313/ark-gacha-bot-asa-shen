import time

import settings
from source.ASA import common_actions
from source.ASA.player import player_inventory
from source.ASA.strucutres import inventory
from source.utility.debug_screenshots import (
    CAPTURE_GACHA_OVERCAP,
    CAPTURE_GACHA_SEED,
    capture_for,
)

capture_gacha_seed_deposit = capture_for("gacha_seed_deposit", active=CAPTURE_GACHA_SEED)
capture_gacha_overcap_before_drop = capture_for("gacha_overcap_before_drop", active=CAPTURE_GACHA_OVERCAP)


def open(teleporter_name: str, direction, ccc=False):
    turn_constant = 1 if direction == "right" else -1

    view = common_actions.ObjectViewMetaData(turn_data={"up": 15, "right": 40 * turn_constant})
    common_actions.open_object_generic(teleporter_name, view, name="Gacha." + teleporter_name, ccc=ccc)


def drop_off_nocrop(teleporter_name: str, direction: str, collection_item: str = ""):
    # change reberry time or you will run out of crops

    open(teleporter_name, direction, True)
    if inventory.is_open():
        _drop_off_nocrop(teleporter_name, direction, collection_item)
        inventory.close()

        # Ensure process
        open(teleporter_name, direction)
        if inventory.was_server_lag_last_open and inventory.is_open():
            # Server lagged, need redoing
            time.sleep(1)
            _drop_off_nocrop(teleporter_name, direction, collection_item)
        # -=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=
        if collection_item:
            player_inventory.search_and_transfer(settings.berry_type)
        else:
            player_inventory.transfer_all_inventory()
        capture_gacha_seed_deposit(f"{teleporter_name}_{direction}")
    inventory.close()


def _drop_off_nocrop(teleporter_name: str, direction: str, collection_item: str = ""):
    item = collection_item if collection_item else "pell"
    inventory.search_and_transfer(item)

    capture_gacha_overcap_before_drop(f"{teleporter_name}_{direction}")
    time.sleep(0.1)

    if collection_item:
        inventory.search_and_drop(settings.berry_type)
    else:
        inventory.drop_all_obj()
