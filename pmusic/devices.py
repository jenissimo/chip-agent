"""Read a chip score without importing optional devices in the PM01 path."""


def parse(source):
    for line in source.splitlines():
        tokens = line.partition("//")[0].split()
        if tokens:
            break
    else:
        tokens = []
    if len(tokens) < 2 or tokens[0] != "chip":
        raise ValueError("start a .pmc file with chip followed by the device name")
    name = tokens[1]
    if name == "sid":
        from .sid import Sid
        return Sid(source)
    if name == "genesis":
        from .genesis import Genesis
        return Genesis(source)
    if name in ("opl2", "opl3"):
        from .opl import Opl
        return Opl(source)
    if name == "nes":
        from .nes import Nes
        return Nes(source)
    raise ValueError(f"unknown chip {name}")


def retrigger(plan, gap, opl):
    """Leave a real key-off interval between successive FM attacks.

    Separate the gate edges by a native sample so retriggers also work on
    devices that latch gates at sample boundaries. Never postpone single raw writes.
    """
    pending = {}
    for at, writes in plan:
        for channel, (due, pair) in tuple(pending.items()):
            if due <= at:
                yield due, [pair]
                del pending[channel]
        off = set()
        now = []
        for addr, val in writes:
            if (opl and 0xb0 <= (addr & 255) <= 0xb8) or (not opl and addr == 0x28):
                channel = addr if opl else val & 7
                pending.pop(channel, None)
                if not val & (0x20 if opl else 0xf0):
                    off.add(channel)
                elif channel in off:
                    pending[channel] = (at + gap, (addr, val))
                    continue
            now.append((addr, val))
        yield at, now
    for due, pair in pending.values():
        yield due, [pair]


def schedule(chip, rate, seed, events, mask=511):
    plan = chip.plan(rate, seed, events, mask)
    if chip.model in (2612, 3812, 262):
        return retrigger(plan, max(1, rate // 1000), chip.model != 2612)
    return plan


def chunks(chip, rate, seed, events, mask, frames, block=1024):
    from .chipstream import stream
    if hasattr(chip, "chunks"):
        return chip.chunks(rate, seed, events, mask, frames, block)
    plan = schedule(chip, rate, seed, events, mask)
    return stream(plan, rate, chip.clock, chip.model, 0, frames, block, getattr(chip, "memory", None))
