import time
from typing import Callable

import settings
from source.ASA import config
from source.ASA.player import player_state
from source.ASA.strucutres import bed, inventory, teleporter
from source.logs import gachalogs as logs
from source.utility import utils, utils_simple
from source.utility.types import ObjectAim, ObjectTurn


class ObjectViewMetaData:
    crouch_data = False
    is_zero_center = False
    _precise = False

    yaw: float = 0.0
    pit: float = 0.0

    t_up: float = 0.0
    t_do: float = 0.0
    t_le: float = 0.0
    t_ri: float = 0.0

    def __init__(
        self,
        crouched=False,
        *,
        turn_data: ObjectTurn | None = None,
        precise_data: ObjectAim | None = None,
    ):
        self.crouch_data = crouched

        if precise_data is not None:
            self.yaw = precise_data.get("yaw")
            self.pit = precise_data.get("pitch")
            self._precise = True
        elif turn_data is not None:
            self.t_up = turn_data.get("up", 0.0)
            self.t_do = turn_data.get("down", 0.0)
            self.t_le = turn_data.get("left", 0.0)
            self.t_ri = turn_data.get("right", 0.0)
            self.is_zero_center = {self.t_up, self.t_do, self.t_le, self.t_ri} == {0}

    def look(self, get_yp=True):
        if get_yp:
            utils.get_yaw_pitch()

        if self._precise:
            self._look_precise()
        else:
            self._look_turn()

        time.sleep(0.2)

    def open(self): ...
    def look_open(self): ...

    def crouch(self):
        h = player_state.human
        h.crouch() if self.crouch_data else h.reset_crouch()

    def _look_turn(self):
        logs.logger.debug("Looking with turn...")
        self.crouch()

        utils.zero_center_no_ccc()

        if self.is_zero_center:
            return

        if self.t_up:
            utils.turn_up(self.t_up)
        if self.t_do:
            utils.turn_down(self.t_do)
        if self.t_le:
            utils.turn_left(self.t_le)
        if self.t_ri:
            utils.turn_right(self.t_ri)

    def _look_precise(self):
        logs.logger.debug("Looking with precise y/p...")
        self.crouch()

        utils.turn_to(self.yaw, self.pit)


def open_object_generic(
    teleport: str,
    view_data: ObjectViewMetaData,
    is_open: Callable[..., bool] = inventory.is_open,
    *,
    name="Object",
    open_action: Callable[..., None] = inventory.open,
    #
    max_attempts: int = 3,
    #
    use_deadline: bool = True,
    timeout: int = 0,
    #
    allow_suicide: bool = True,
    ccc: bool = False,
):
    """Aim at an object and retry opening it, recovering by teleport between attempts.

    Each attempt calls view_data.look() and open_action(), then checks is_open().
    The default inventory opener performs its own retries before returning. If
    opening still fails and another attempt is allowed, check the player state
    and retrigger the destination teleport to recover from lag or a wrong location.

    With use_deadline=True (default), ignore max_attempts and stop after a failed
    attempt once timeout has elapsed. A timeout of 0 uses config.timeout_deadline.
    With use_deadline=False, ignore timeout and allow max_attempts opener calls.
    These are outer attempts; the opener's internal retries are counted separately.
    The deadline is checked between operations and cannot interrupt a blocking call.

    Return True if the object is already open or opens successfully, otherwise
    return False when the selected limit is reached. With allow_suicide=True,
    spawn at settings.bed_spawn on exhaustion. False skips that final respawn and
    protects the explicit recovery teleport; nested player-state recovery is not
    covered by that protection and a protected teleport can raise RuntimeError.
    """
    logs.logger.debug(f"Attempting to open {name} at {teleport}...")

    if not timeout:
        timeout = config.timeout_deadline

    if ccc:
        utils.get_yaw_pitch()

    dl = utils_simple.get_default_clock(timeout)

    attempt = 0
    is_opened = is_open()

    while not is_opened:
        attempt += 1

        view_data.look(attempt != 1)
        open_action()

        is_opened = is_open()
        if is_opened:
            return True

        should_stop = (use_deadline and dl()) or (not use_deadline and attempt >= max_attempts)
        if should_stop:
            logs.logger.error(f"Open {name} at {teleport} failed after {attempt} attempts")

            if allow_suicide:
                bed.spawn_in(settings.bed_spawn)

                utils.get_yaw_pitch()
                teleporter.teleport_not_default(teleport)
                view_data.look(True)
            break

        logs.logger.debug(f"Open {name} at {teleport} failed, retrying {attempt}{f' / {max_attempts}' if use_deadline is False else ''}")
        player_state.check_state()
        if allow_suicide:
            teleporter.teleport_not_default(teleport)
        else:
            with teleporter.prevent_suicide_recovery():
                teleporter.teleport_not_default(teleport)

    return is_opened


def _action_chain(): ...
