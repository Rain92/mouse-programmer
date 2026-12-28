"""Which mice are supported, and how to recognise them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..hid import HidNode, HidrawTransport, list_nodes
from .base import Driver
from .compx import CompxDriver
from .redragon import (HOLTEK_X39, PUYA_X39, REDRAGON_M908, UNKNOWN_CLONE, RedragonDriver)


@dataclass(frozen=True)
class Model:
    name: str
    open: Callable[[object], Driver]
    known: bool = True  # False: recognised by its protocol only
    also: tuple[str, ...] = ()  # other USB IDs of the same mouse


def _redragon(name: str, variant, known: bool = True) -> Model:
    return Model(name, lambda transport: RedragonDriver(transport, variant), known)


MODELS = {
    (0x36B7, 0xFD13): _redragon("E-YOOSO X-39 Pro", PUYA_X39),
    (0x04D9, 0xFC55): _redragon("E-YOOSO X-39 / UtechSmart Venus MMO", HOLTEK_X39),
    (0x04D9, 0xFC4D): _redragon("Redragon M908 Impact", REDRAGON_M908),
    # the same controller sits in several mice, which cannot be told apart over USB
    (0x25A7, 0xFA08): Model("Venus Pro / Redragon M913 / E-YOOSO X-33", CompxDriver,
                            also=("25a7:fa07",)),
    (0x25A7, 0xFA07): Model("Venus Pro / Redragon M913 / E-YOOSO X-33 (wireless)", CompxDriver,
                            also=("25a7:fa08",)),
}
_CLONE = _redragon("12-button mouse (untested model)", UNKNOWN_CLONE, known=False)


def _is_redragon(descriptor: bytes) -> bool:
    """Vendor page 0xFFA0 with the feature reports 2 (15 bytes) and 3 (63 bytes)."""
    return (b"\x06\xa0\xff" in descriptor and b"\x85\x02" in descriptor
            and b"\x95\x0f\xb1\x02\x85\x03" in descriptor)


def _is_compx(descriptor: bytes) -> bool:
    return b"\x06\x02\xff" in descriptor and b"\x85\x08" in descriptor


@dataclass(frozen=True)
class FoundMouse:
    node: HidNode
    model: Model

    @property
    def usb_ids(self) -> tuple[str, ...]:
        """Every USB ID this mouse goes by, the current one first."""
        return self.node.usb_id, *self.model.also

    def open(self) -> Driver:
        return self.model.open(HidrawTransport(self.node.path))


def identify(node: HidNode) -> Model | None:
    """The model behind a hidraw node, if it is the node that takes settings."""
    model = MODELS.get((node.vendor, node.product))
    if _is_redragon(node.descriptor):
        return model or _CLONE
    if model and model.open is CompxDriver and _is_compx(node.descriptor):
        return model
    return None


def find_mice() -> list[FoundMouse]:
    """Connected mice, known models first."""
    order = list(MODELS)
    found = [FoundMouse(node, model) for node in list_nodes() if (model := identify(node))]
    return sorted(found, key=lambda m: order.index((m.node.vendor, m.node.product))
                  if m.model.known else len(order))
